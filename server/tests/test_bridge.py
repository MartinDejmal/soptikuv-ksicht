import http.client
import json
from pathlib import Path
import tempfile
import threading
import unittest
from server.bridge import Bridge, BridgeError, Server, parse_agent_reply, validate_turn
from server.limited_tools.contract import POLICY, PLUGIN


class BridgeTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.root = Path(self.directory.name)
        (self.root / "token").write_text("test-" + "a" * 40)
        self.policy = {"agents": {"entries": {"ksicht": {
            "workspace": str(self.root / "workspace"), "tools": json.loads(json.dumps(POLICY))}}},
            "plugins": {"entries": {PLUGIN: {"enabled": True, "config": {"workspace": str(self.root / "workspace")}}}},
            "tools": {"web": {"search": {"provider": "codex"}}}}
        (self.root / "runtime.json").write_text('{"version":"2026.11.3"}')
        (self.root / "plugin").write_text("reviewed")
        self.config_path = self.root / "openclaw.json"
        self.config_path.write_text(json.dumps(self.policy))
        self.bridge = Bridge({"token_file": str(self.root / "token"),
                              "openclaw_config": str(self.config_path),
                              "workspace": str(self.root / "workspace"),
                              "runtime_package_json": str(self.root / "runtime.json"),
                              "plugin_sha256": {str(self.root / "plugin"): __import__('hashlib').sha256(b'reviewed').hexdigest()}})
        self.calls = []
        self.bridge.run_agent = lambda text, cid: self.calls.append((text, cid)) or "Pět."

    def tearDown(self):
        self.directory.cleanup()

    def test_request_cannot_choose_agent_model_or_main_session(self):
        for payload in ({"text": "hello", "agent": "main"}, {"text": "hello", "model": "other"},
                        {"text": "hello", "conversation_id": "agent:main:telegram:123"},
                        {"text": "x" * 1501}, {"text": "\x00"}, {"text": "  "}):
            with self.subTest(payload_keys=list(payload)), self.assertRaises(BridgeError):
                validate_turn(payload)
        self.assertFalse(self.calls)

    def test_continuity_is_explicit_and_new_conversations_are_random(self):
        first = self.bridge.turn({"text": "one"})
        second = self.bridge.turn({"text": "two", "conversation_id": first["conversation_id"]})
        third = self.bridge.turn({"text": "other"})
        self.assertEqual(first["conversation_id"], second["conversation_id"])
        self.assertNotEqual(first["conversation_id"], third["conversation_id"])

    def test_policy_change_fails_closed(self):
        self.policy["agents"]["entries"]["ksicht"]["tools"]["allow"].append("exec")
        self.config_path.write_text(json.dumps(self.policy))
        with self.assertRaises(BridgeError) as error:
            self.bridge.turn({"text": "hello"})
        self.assertEqual(error.exception.code, "unsafe_agent_policy")
        self.assertFalse(self.calls)

    def test_new_native_configuration_fails_closed_before_model(self):
        config=self.root/'agents/ksicht/agent/codex-home/config.toml'
        config.parent.mkdir(parents=True);config.write_text('[features]\ncode_mode_host=false\n')
        with self.assertRaises(BridgeError) as error:self.bridge.turn({'text':'hello'})
        self.assertEqual(error.exception.code,'unreviewed_native_configuration')
        self.assertFalse(self.calls)

    def test_failed_remote_history_is_not_reused(self):
        def fail(*_):
            raise BridgeError(504, "agent_timeout")
        self.bridge.run_agent = fail
        with self.assertRaises(BridgeError):
            self.bridge.turn({"text": "hello", "conversation_id": "fixed"})
        self.bridge.run_agent = lambda *_: self.fail("Must not call the remote agent again")
        with self.assertRaises(BridgeError) as error:
            self.bridge.turn({"text": "again", "conversation_id": "fixed"})
        self.assertEqual(error.exception.code, "conversation_expired")

    def test_concurrent_request_is_rejected_without_a_second_agent_call(self):
        entered = threading.Event()
        release = threading.Event()
        def slow(*_):
            entered.set()
            release.wait(5)
            return "done"
        self.bridge.run_agent = slow
        thread = threading.Thread(target=lambda: self.bridge.turn({"text": "first"}))
        thread.start()
        try:
            self.assertTrue(entered.wait(2))
            with self.assertRaises(BridgeError) as error:
                self.bridge.turn({"text": "second"})
            self.assertEqual(error.exception.status, 429)
        finally:
            release.set()
            thread.join(2)

    def test_only_final_text_is_exported(self):
        envelope = {"status": "ok", "result": {"payloads": [{"text": "Pět.", "mediaUrl": "ignored"}],
                                                  "meta": {"private": "never-export"}}}
        self.assertEqual(parse_agent_reply("startup log\n" + json.dumps(envelope)), "Pět.")
        for invalid in ('{"status":"error","result":{"payloads":[{"text":"bad"}]}}',
                        '{"status":"ok","result":{"payloads":[]}}'):
            with self.assertRaises(BridgeError):
                parse_agent_reply(invalid)

    def test_http_requires_scoped_bearer_and_rejects_extra_operations(self):
        server = Server(("127.0.0.1", 0), self.bridge)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            connection = http.client.HTTPConnection("127.0.0.1", server.server_port, timeout=3)
            connection.request("GET", "/health")
            response = connection.getresponse()
            self.assertEqual(response.status, 401)
            response.read()
            connection.close()
            connection = http.client.HTTPConnection("127.0.0.1", server.server_port, timeout=3)
            connection.request("POST", "/turn", json.dumps({"text": "hello", "agent": "main"}),
                               {"Authorization": "Bearer " + self.bridge.token,
                                "Content-Type": "application/json"})
            response = connection.getresponse()
            self.assertEqual(response.status, 400)
            response.read()
            connection.close()
            self.assertFalse(self.calls)
        finally:
            server.shutdown()
            server.server_close()
            thread.join(2)


if __name__ == "__main__":
    unittest.main()
