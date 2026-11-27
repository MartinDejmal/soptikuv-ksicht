"""Credential-isolated, read-only weather/calendar broker (stdlib only)."""
import argparse
from copy import deepcopy
from datetime import datetime
import hashlib
import hmac
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import secrets
import re
import threading
import time
import unicodedata
from .contract import TOOLS, ToolError, arguments, integer, string
from .network import json_request
from .providers import GoogleCalendar, GoogleToken, AUDIT


class Broker:
    def __init__(self, calendar, *, transport=json_request):
        self.calendar, self.transport = calendar, transport
        self.cursors, self.lock = {}, threading.Lock()

    def inventory(self):
        items, page, seen = {}, None, set()
        for _ in range(100):
            result = self.calendar.calendars(page)
            for item in result.get("items", []):
                if not item.get("deleted") and isinstance(item.get("id"), str):
                    items[item["id"]] = item
            page = result.get("nextPageToken")
            if not page:
                return items
            if page in seen:
                raise ToolError("calendar_pagination_loop", 503)
            seen.add(page)
        raise ToolError("calendar_inventory_too_large", 503)

    def call(self, tool, args):
        if tool not in TOOLS or tool == "ksicht_web_search":
            # Search runs through OpenClaw's existing bounded hosted-search API.
            raise ToolError("forbidden_tool", 403)
        if tool == "ksicht_weather":
            return self.weather(args)
        if tool == "ksicht_calendar_list":
            arguments(args, ())
            fields = ("id", "summary", "description", "timeZone", "accessRole", "primary", "hidden", "selected")
            return {"calendars": [{k: v for k, v in item.items() if k in fields} for item in self.inventory().values()], "external_content_untrusted": True}
        if tool == "ksicht_calendar_event":
            arguments(args, ("calendar_id", "event_id"), ("calendar_id", "event_id"))
            calendar, event = string(args["calendar_id"], 1024), string(args["event_id"], 1024)
            if not re.fullmatch(r"[A-Za-z0-9_-]{1,1024}", event):
                raise ToolError("invalid_event_id")
            if calendar not in self.inventory():
                raise ToolError("calendar_not_accessible", 403)
            return {"calendar_id": calendar, "event": self.calendar.event(calendar, event), "external_content_untrusted": True}
        return self.events(args)

    def _cursor(self, state):
        with self.lock:
            now = time.monotonic()
            self.cursors = {k: v for k, v in self.cursors.items() if v[0] > now}
            if len(self.cursors) >= 128:
                del self.cursors[next(iter(self.cursors))]
            token = secrets.token_urlsafe(32)
            self.cursors[token] = (now + 900, deepcopy(state))
            return token

    def events(self, args):
        arguments(args, ("time_min", "time_max", "query", "calendar_id", "limit", "page_token"), ("time_min", "time_max"))
        start, end = string(args["time_min"], 40), string(args["time_max"], 40)
        try:
            dates = [datetime.fromisoformat(x.replace("Z", "+00:00")) for x in (start, end)]
            if any(d.tzinfo is None for d in dates) or not 0 < (dates[1] - dates[0]).total_seconds() <= 366 * 86400:
                raise ValueError()
        except ValueError:
            raise ToolError("invalid_time_range") from None
        limit = integer(args.get("limit", 30), 1, 100)
        query = string(args["query"], 256) if "query" in args else None
        selected = string(args["calendar_id"], 1024) if "calendar_id" in args else None
        available = self.inventory()  # All pages + hidden calendars, on EVERY call.
        if selected and selected not in available:
            raise ToolError("calendar_not_accessible", 403)
        fingerprint = hashlib.sha256(json.dumps([start, end, query, selected]).encode()).hexdigest()
        state = {"fingerprint": fingerprint, "calendars": [selected] if selected else sorted(available), "index": 0, "page": None, "errors": []}
        if "page_token" in args:
            token = string(args["page_token"], 64)
            with self.lock:
                saved = self.cursors.get(token)
                if not saved or saved[0] <= time.monotonic() or saved[1]["fingerprint"] != fingerprint:
                    raise ToolError("invalid_page_token")
                state = deepcopy(saved[1])
            # Newly accessible calendars join even a continued multi-page query.
            if not selected:
                state["calendars"] += sorted(set(available) - set(state["calendars"]))
        events, errors, seen = [], state["errors"], set()
        while state["index"] < len(state["calendars"]) and len(events) < limit:
            calendar = state["calendars"][state["index"]]
            if calendar not in available:
                errors.append({"calendar_id": calendar, "error": "calendar_no_longer_accessible"})
                state["index"] += 1; state["page"] = None; continue
            try:
                result = self.calendar.events(calendar, start, end, state["page"], limit - len(events), query)
            except ToolError as error:
                errors.append({"calendar_id": calendar, "error": error.code})
                state["index"] += 1; state["page"] = None; continue
            items = result.get("items", [])
            if not isinstance(items, list) or len(items) > limit - len(events):
                raise ToolError("invalid_upstream_response", 503)
            events.extend({"calendar_id": calendar, "event": event} for event in items)
            state["page"] = result.get("nextPageToken")
            if not state["page"]:
                state["index"] += 1
            else:
                marker = (calendar, state["page"])
                if marker in seen:
                    raise ToolError("calendar_pagination_loop", 503)
                seen.add(marker)
                if len(seen) > 100:
                    raise ToolError("calendar_pagination_limit", 503)
        return {"events": events, "errors": errors,
            "next_page_token": self._cursor(state) if state["index"] < len(state["calendars"]) else None,
            "complete": state["index"] == len(state["calendars"]) and not errors,
            "external_content_untrusted": True}

    def weather(self, args):
        arguments(args, ("location", "days"))
        name, days = string(args.get("location", "Praha-Zličín"), 120), integer(args.get("days", 7), 1, 16)
        normalized = "".join(c for c in unicodedata.normalize("NFKD", name.lower()) if not unicodedata.combining(c))
        if normalized.replace(" ", "").replace("-", "") in ("prahazlicin", "zlicin"):
            location = {"name": "Praha-Zličín", "country": "Česko", "latitude": 50.062, "longitude": 14.288}
        else:
            result = self.transport("geocoding-api.open-meteo.com", "/v1/search", query={"name": name, "count": 5, "language": "cs"})
            matches = result.get("results", [])
            if not matches:
                raise ToolError("location_not_found", 404)
            # Return the resolved city and alternatives, never silently claim a different location.
            location = {k: v for k, v in matches[0].items() if k in ("name", "country", "admin1", "latitude", "longitude")}
        forecast = self.transport("api.open-meteo.com", "/v1/forecast", query={
            "latitude": location["latitude"], "longitude": location["longitude"], "timezone": "auto", "forecast_days": days,
            "current": "temperature_2m,apparent_temperature,relative_humidity_2m,precipitation,weather_code,wind_speed_10m",
            "daily": "weather_code,temperature_2m_max,temperature_2m_min,precipitation_sum,precipitation_probability_max,wind_speed_10m_max"})
        return {"location": location, "source": "Open-Meteo", "forecast": forecast, "external_content_untrusted": True}


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *_): pass

    def reply(self, status, body):
        raw = json.dumps(body, ensure_ascii=False).encode()
        if len(raw) > 512_000:
            status, raw = 503, b'{"error":"tool_response_too_large"}'
        self.send_response(status); self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(raw))); self.send_header("Cache-Control", "no-store")
        self.end_headers(); self.wfile.write(raw)
        return status

    def do_POST(self):
        status, tool, started = 503, "unknown", time.monotonic()
        AUDIT.call = None
        try:
            if not hmac.compare_digest(self.headers.get("Authorization", ""), "Bearer " + self.server.token):
                raise ToolError("unauthorized", 401)
            if self.path != "/v1/call":
                raise ToolError("forbidden_route", 403)
            if self.headers.get("Transfer-Encoding") or self.headers.get_content_type() != "application/json":
                raise ToolError("invalid_request")
            try: length = int(self.headers.get("Content-Length", "0"))
            except ValueError: raise ToolError("invalid_request") from None
            if not 0 < length <= 16_384: raise ToolError("invalid_request")
            raw = self.rfile.read(length)
            if len(raw) != length: raise ToolError("invalid_request")
            request = json.loads(raw)
            arguments(request, ("tool", "arguments", "call_id"), ("tool", "arguments"))
            if "call_id" in request:
                if not isinstance(request["call_id"], str) or not re.fullmatch(r"[a-f0-9]{24}", request["call_id"]):
                    raise ToolError("invalid_call_id")
                AUDIT.call = request["call_id"]
            if request["tool"] not in TOOLS: raise ToolError("forbidden_tool", 403)
            tool = request["tool"]
            result = self.server.broker.call(tool, request["arguments"])
            status = self.reply(200, result)
        except ToolError as error:
            status = error.status; self.reply(status, {"error": error.code})
        except (ValueError, TypeError):
            status = 400; self.reply(status, {"error": "invalid_request"})
        except Exception:
            self.reply(503, {"error": "tool_unavailable"})
        finally:
            # No prompts, account/calendar/event IDs, tokens or response bodies.
            print(json.dumps({"event": "ksicht_broker", "tool": tool, "status": status,
                "call": AUDIT.call, "duration_ms": round((time.monotonic() - started) * 1000)}), flush=True)

    def do_GET(self): self.reply(405, {"error": "forbidden_method"})
    do_PUT = do_PATCH = do_DELETE = do_GET


class Server(ThreadingHTTPServer):
    daemon_threads = True
    request_queue_size = 4
    def get_request(self):
        connection, address = super().get_request(); connection.settimeout(20)
        return connection, address


def main():
    parser = argparse.ArgumentParser(); parser.add_argument("config"); args = parser.parse_args()
    config = json.loads(Path(args.config).read_text())
    token = Path(config["token_file"]).read_text().strip()
    if len(token) < 32: raise ValueError("Invalid broker token")
    server = Server(("127.0.0.1", config.get("port", 18791)), Handler)
    server.token = token
    server.broker = Broker(GoogleCalendar(GoogleToken(config["google_credentials_file"], config.get("allow_broad_google_scope", False))))
    server.serve_forever()


if __name__ == "__main__": main()
