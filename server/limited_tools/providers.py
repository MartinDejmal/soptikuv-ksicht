"""Read-only provider clients. No generic Google API or arbitrary URL tool."""
import json
from pathlib import Path
import threading
import time
import re
from urllib.parse import quote
from .contract import READ_SCOPES, ToolError
from .network import json_request

AUDIT = threading.local()


class GoogleToken:
    def __init__(self, path, allow_broad_scope=False, transport=json_request):
        self.path, self.allow_broad_scope, self.transport = path, allow_broad_scope is True, transport
        self.token, self.until, self.lock = "", 0, threading.Lock()

    def get(self):
        with self.lock:
            if time.monotonic() < self.until:
                return self.token
            try:
                value = json.loads(Path(self.path).read_text())
                if value.get("token_uri", "https://oauth2.googleapis.com/token") != "https://oauth2.googleapis.com/token":
                    raise ToolError("invalid_google_token_uri", 503)
                form = {"grant_type": "refresh_token", "refresh_token": value["refresh_token"],
                    "client_id": value["client_id"], "client_secret": value["client_secret"]}
            except (OSError, ValueError, KeyError):
                raise ToolError("calendar_credentials_unavailable", 503) from None
            response = self.transport("oauth2.googleapis.com", "/token", form=form)
            token = response.get("access_token")
            if not isinstance(token, str) or not token:
                raise ToolError("invalid_google_token", 503)
            # Inspect Google's actual grant; never trust a hand-edited scopes field.
            info = self.transport("oauth2.googleapis.com", "/tokeninfo", query={"access_token": token})
            scopes = frozenset(info.get("scope", "").split())
            can_list = bool(scopes & {"https://www.googleapis.com/auth/calendar.readonly", "https://www.googleapis.com/auth/calendar.calendarlist.readonly", "https://www.googleapis.com/auth/calendar"})
            can_read = bool(scopes & {"https://www.googleapis.com/auth/calendar.readonly", "https://www.googleapis.com/auth/calendar.events.readonly", "https://www.googleapis.com/auth/calendar", "https://www.googleapis.com/auth/calendar.events"})
            if not can_list or not can_read or (not scopes <= READ_SCOPES and not self.allow_broad_scope):
                raise ToolError("google_scope_policy_rejected", 503)
            self.token = token
            self.until = time.monotonic() + max(0, min(int(response.get("expires_in", 300)), int(info.get("expires_in", 300))) - 60)
            return token


class GoogleCalendar:
    def __init__(self, token, transport=json_request):
        self.token, self.transport = token, transport

    def _get(self, path, query, resource):
        status = 503
        try:
            result = self.transport("www.googleapis.com", "/calendar/v3/" + path,
                query=query, headers={"Authorization": "Bearer " + self.token.get()})
            status = 200
            return result
        except ToolError as error:
            status = error.status
            raise
        finally:
            print(json.dumps({"event":"ksicht_google_read", "method":"GET", "resource":resource,
                "call":getattr(AUDIT,"call",None), "status":status}), flush=True)

    def calendars(self, page=None):
        query = {"showHidden": "true", "showDeleted": "false", "maxResults": 250}
        if page: query["pageToken"] = page
        return self._get("users/me/calendarList", query, "calendar_list")

    def events(self, calendar, start, end, page=None, limit=100, query=None):
        parameters = {"timeMin": start, "timeMax": end, "singleEvents": "true",
            "showDeleted": "false", "orderBy": "startTime", "maxResults": limit}
        if page: parameters["pageToken"] = page
        if query: parameters["q"] = query
        return self._get("calendars/" + quote(calendar, safe="") + "/events", parameters, "events_list")

    def event(self, calendar, event):
        if not isinstance(event, str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,1024}", event):
            raise ToolError("invalid_event_id")
        return self._get("calendars/" + quote(calendar, safe="") + "/events/" + quote(event, safe=""), {}, "event_detail")
