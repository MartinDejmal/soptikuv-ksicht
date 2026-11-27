"""Authenticated TLS text bridge to one narrowly allowlisted OpenClaw agent.

Only the HA integration's scoped bearer token crosses the network. OpenClaw
credentials stay in their existing local store. Request bodies are never logged.
"""
import argparse
import hashlib
import hmac
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import re
import secrets
import ssl
import subprocess
import tempfile
import threading
import time
if __package__:
    from .limited_tools.policy import check_config, check_runtime_report, PolicyError
else:
    from limited_tools.policy import check_config, check_runtime_report, PolicyError

AGENT = "ksicht"
MAX_BODY = 8192
MAX_TEXT = 1500
MAX_REPLY = 8000
CID = re.compile(r"[A-Za-z0-9_-]{1,80}\Z")


class BridgeError(Exception):
    def __init__(self, status, code):
        self.status = status
        self.code = code


def validate_turn(payload):
    if not isinstance(payload, dict) or set(payload) - {"text", "conversation_id"}:
        raise BridgeError(400, "invalid_request")
    text = payload.get("text")
    if not isinstance(text, str) or not text.strip() or len(text) > MAX_TEXT or "\x00" in text:
        raise BridgeError(400, "invalid_text")
    conversation_id = payload.get("conversation_id")
    if conversation_id is None:
        conversation_id = secrets.token_hex(16)
    if not isinstance(conversation_id, str) or not CID.fullmatch(conversation_id):
        raise BridgeError(400, "invalid_conversation_id")
    return text, conversation_id


def parse_agent_reply(stdout, validate_report=None):
    # CLI logs may precede its stable JSON envelope. Do not return metadata,
    # tool output, stderr, media URLs, or any other agent/runtime fields to HA.
    decoder = json.JSONDecoder()
    for match in re.finditer(r"\{", stdout):
        try:
            value, _ = decoder.raw_decode(stdout[match.start():])
        except json.JSONDecodeError:
            continue
        if not isinstance(value, dict) or value.get("status") != "ok":
            continue
        if validate_report is not None:
            validate_report(value.get("result", {}).get("meta", {}).get("systemPromptReport"))
        payloads = value.get("result", {}).get("payloads", [])
        if not isinstance(payloads, list):
            continue
        text = "\n".join(p["text"] for p in payloads if isinstance(p, dict) and isinstance(p.get("text"), str)).strip()
        if text and len(text) <= MAX_REPLY:
            return text
    raise BridgeError(502, "invalid_agent_response")


class Bridge:
    def __init__(self, config):
        self.config = config
        self.token = Path(config["token_file"]).read_text().strip()
        if len(self.token) < 32:
            raise ValueError("Bridge token must have at least 32 characters")
        self.lock = threading.Lock()
        self.poisoned = {}

    def authorized(self, value):
        return hmac.compare_digest((value or "").encode(), ("Bearer " + self.token).encode())

    def check_policy(self):
        config = json.loads(Path(self.config["openclaw_config"]).read_text())
        try:
            check_config(config, self.config["workspace"])
            runtime = json.loads(Path(self.config["runtime_package_json"]).read_text())
            if runtime.get("version") != "2026.11.3":
                raise PolicyError("unreviewed_runtime_version")
            native_config = Path(self.config["openclaw_config"]).parent / "agents" / AGENT / "agent" / "codex-home" / "config.toml"
            if native_config.exists():
                raise PolicyError("unreviewed_native_configuration")
            files = self.config.get("plugin_sha256")
            if not isinstance(files, dict) or not files:
                raise PolicyError("missing_plugin_integrity")
            for path, expected in files.items():
                if hashlib.sha256(Path(path).read_bytes()).hexdigest() != expected:
                    raise PolicyError("plugin_integrity_mismatch")
        except PolicyError as error:
            raise BridgeError(503, str(error)) from None
        except (OSError, KeyError, ValueError, TypeError):
            raise BridgeError(503, "runtime_policy_unavailable") from None

    def run_agent(self, text, conversation_id):
        key = hmac.new(self.token.encode(), conversation_id.encode(), hashlib.sha256).hexdigest()[:32]
        session_key = f"agent:{AGENT}:voice:{key}"
        with tempfile.TemporaryDirectory(prefix="soptik-voice-") as directory:
            prompt = Path(directory) / "prompt.txt"
            prompt.write_text(text, encoding="utf-8")
            os.chmod(prompt, 0o600)
            try:
                result = subprocess.run([
                    self.config["openclaw"], "agent", "--agent", AGENT,
                    "--session-key", session_key,
                    "--message-file", str(prompt), "--json", "--thinking", "low",
                    "--timeout", str(self.config.get("timeout_seconds", 90)),
                ], capture_output=True, text=True, encoding="utf-8",
                    timeout=self.config.get("timeout_seconds", 90) + 10,
                    cwd=self.config["workspace"])
            except subprocess.TimeoutExpired:
                raise BridgeError(504, "agent_timeout") from None
        if result.returncode != 0 or len(result.stdout) > 1024 * 1024:
            raise BridgeError(502, "agent_failed")
        # A missing/partial/expanded actual runtime catalog is a failed turn,
        # never evidence that a configured plugin was callable.
        def validate(report):
            try:
                check_runtime_report(report, self.config["workspace"], session_key)
            except PolicyError as error:
                raise BridgeError(503, str(error)) from None
            print(json.dumps({"event":"ksicht_runtime_catalog", "session":hashlib.sha256(session_key.encode()).hexdigest()[:24],
                "tools":[item["name"] for item in report["tools"]["entries"]], "workspace_verified":True}), flush=True)
        return parse_agent_reply(result.stdout, validate)

    def turn(self, payload):
        text, conversation_id = validate_turn(payload)
        if not self.lock.acquire(blocking=False):
            raise BridgeError(429, "busy")
        try:
            now = time.monotonic()
            self.poisoned = {key: expiry for key, expiry in self.poisoned.items() if expiry > now}
            if conversation_id in self.poisoned:
                raise BridgeError(409, "conversation_expired")
            self.check_policy()
            try:
                reply = self.run_agent(text, conversation_id)
            except BridgeError:
                # A timed out/failed remote turn may still settle in OpenClaw;
                # never append a new request to its uncertain history.
                self.poisoned[conversation_id] = now + 3600
                raise
            return {"text": reply, "conversation_id": conversation_id}
        finally:
            self.lock.release()


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, *_):
        pass

    def send_json(self, status, value):
        data = json.dumps(value, ensure_ascii=False).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("Connection", "close")
        self.end_headers()
        self.wfile.write(data)
        self.close_connection = True

    def do_GET(self):
        if not self.server.bridge.authorized(self.headers.get("Authorization")):
            return self.send_json(401, {"error": "unauthorized"})
        if self.path != "/health":
            return self.send_json(404, {"error": "not_found"})
        try:
            self.server.bridge.check_policy()
        except BridgeError as error:
            return self.send_json(error.status, {"error": error.code})
        return self.send_json(200, {"status": "ok", "agent": AGENT})

    def do_POST(self):
        if not self.server.bridge.authorized(self.headers.get("Authorization")):
            return self.send_json(401, {"error": "unauthorized"})
        if self.path != "/turn":
            return self.send_json(404, {"error": "not_found"})
        started = time.monotonic()
        try:
            if self.headers.get("Transfer-Encoding"):
                raise BridgeError(400, "unsupported_transfer_encoding")
            try:
                length = int(self.headers.get("Content-Length", "0"))
            except ValueError:
                raise BridgeError(400, "invalid_length") from None
            if not 0 < length <= MAX_BODY:
                raise BridgeError(413, "invalid_length")
            if self.headers.get_content_type() != "application/json":
                raise BridgeError(415, "content_type")
            raw = self.rfile.read(length)
            if len(raw) != length:
                raise BridgeError(400, "incomplete_body")
            try:
                payload = json.loads(raw)
            except (UnicodeError, json.JSONDecodeError):
                raise BridgeError(400, "invalid_json") from None
            response = self.server.bridge.turn(payload)
            self.send_json(200, response)
            print(f"turn_ok duration={time.monotonic() - started:.2f}s", flush=True)
        except BridgeError as error:
            self.send_json(error.status, {"error": error.code, "conversation_id": secrets.token_hex(16)})
            print(f"turn_error code={error.code}", flush=True)
        except Exception as error:
            self.send_json(503, {"error": "bridge_unavailable", "conversation_id": secrets.token_hex(16)})
            print(f"turn_error type={type(error).__name__}", flush=True)


class Server(ThreadingHTTPServer):
    daemon_threads = True
    request_queue_size = 8

    def __init__(self, address, bridge, context=None):
        self.bridge = bridge
        self.context = context
        self.connections = threading.BoundedSemaphore(8)
        super().__init__(address, Handler)

    def get_request(self):
        connection, address = super().get_request()
        connection.settimeout(5)
        if self.context is not None:
            try:
                connection = self.context.wrap_socket(connection, server_side=True)
            except Exception:
                connection.close()
                raise
        connection.settimeout(10)
        return connection, address

    def process_request(self, request, client_address):
        if not self.connections.acquire(blocking=False):
            self.shutdown_request(request)
            return
        try:
            super().process_request(request, client_address)
        except BaseException:
            self.connections.release()
            raise

    def process_request_thread(self, request, client_address):
        try:
            super().process_request_thread(request, client_address)
        finally:
            self.connections.release()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("config", type=Path)
    args = parser.parse_args()
    config = json.loads(args.config.read_text())
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.minimum_version = ssl.TLSVersion.TLSv1_2
    context.load_cert_chain(config["tls_certificate"], config["tls_key"])
    bridge = Bridge(config)
    bridge.check_policy()
    server = Server((config["listen_host"], config["listen_port"]), bridge, context)
    print(f"Soptik voice bridge ready on {config['listen_host']}:{config['listen_port']}", flush=True)
    server.serve_forever()


if __name__ == "__main__":
    main()
