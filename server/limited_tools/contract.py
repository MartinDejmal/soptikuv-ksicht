"""One finite contract, shared by the bridge, broker and deployment checks."""
TOOLS = (
    "ksicht_web_search", "ksicht_weather", "ksicht_calendar_list",
    "ksicht_calendar_events", "ksicht_calendar_event",
)
PLUGIN = "ksicht-limited-tools"
POLICY = {"profile": "full", "allow": list(TOOLS), "deny": []}
READ_SCOPES = frozenset({
    "https://www.googleapis.com/auth/calendar.readonly",
    "https://www.googleapis.com/auth/calendar.calendarlist.readonly",
    "https://www.googleapis.com/auth/calendar.events.readonly",
})


class ToolError(Exception):
    def __init__(self, code, status=400):
        self.code, self.status = code, status
        super().__init__(code)


def arguments(value, allowed, required=()):
    if not isinstance(value, dict) or set(value) - set(allowed) or set(required) - set(value):
        raise ToolError("invalid_arguments")
    return value


def string(value, maximum=512, empty=False):
    if not isinstance(value, str) or len(value) > maximum or (not empty and not value.strip()) or any(ord(c) < 32 for c in value):
        raise ToolError("invalid_string")
    return value


def integer(value, minimum, maximum):
    if type(value) is not int or not minimum <= value <= maximum:
        raise ToolError("invalid_number")
    return value
