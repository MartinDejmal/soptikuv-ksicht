"""Fixed HTTPS origins, public DNS only, pinned connection, no redirects/proxies.

The voice model never selects an HTTP method, host, path, header or credential.
This transport deliberately does not fetch search-result URLs.
"""
import http.client
import ipaddress
import json
import socket
import ssl
from urllib.parse import urlencode
from .contract import ToolError

HOSTS = frozenset({"api.open-meteo.com",
    "geocoding-api.open-meteo.com", "www.googleapis.com", "oauth2.googleapis.com"})


def public_addresses(host):
    try:
        records = socket.getaddrinfo(host, 443, type=socket.SOCK_STREAM)
    except OSError:
        raise ToolError("dns_unavailable", 503) from None
    if not records:
        raise ToolError("dns_unavailable", 503)
    for _, _, _, _, address in records:
        ip = ipaddress.ip_address(address[0])
        if (not ip.is_global or ip.is_multicast or ip.is_reserved
                or (ip.version == 6 and (ip.sixtofour or ip.teredo))
                or (ip.version == 6 and ip.ipv4_mapped and not ip.ipv4_mapped.is_global)):
            raise ToolError("non_public_address", 403)
    return records


class PinnedHTTPS(http.client.HTTPSConnection):
    def connect(self):
        # Use exactly the validated sockaddr, never resolve it again at connect.
        records = public_addresses(self.host)
        for family, kind, proto, _, address in records:
            connection = socket.socket(family, kind, proto)
            connection.settimeout(self.timeout)
            try:
                connection.connect(address)
                self.sock = self._context.wrap_socket(connection, server_hostname=self.host)
                return
            except OSError:
                connection.close()
        raise ToolError("upstream_unavailable", 503)


def json_request(host, path, *, query=None, headers=None, form=None):
    if host not in HOSTS or not path.startswith("/") or "?" in path or "#" in path:
        raise ToolError("forbidden_origin", 403)
    if form is not None and (host, path) != ("oauth2.googleapis.com", "/token"):
        raise ToolError("forbidden_method", 403)
    target = path + ("?" + urlencode(query) if query else "")
    body = urlencode(form).encode() if form is not None else None
    request_headers = {"Accept": "application/json", "User-Agent": "SoptikKsicht/1.0", **(headers or {})}
    if body is not None:
        request_headers["Content-Type"] = "application/x-www-form-urlencoded"
    connection = PinnedHTTPS(host, timeout=15, context=ssl.create_default_context())
    try:
        connection.request("POST" if form is not None else "GET", target, body=body, headers=request_headers)
        response = connection.getresponse()
        if response.status != 200:
            # Do not include provider bodies/URLs/headers in errors or audit.
            if response.status in (401, 403):
                raise ToolError("upstream_access_denied", response.status)
            raise ToolError("upstream_http_error", 503)
        raw = response.read(2_000_001)
        if len(raw) > 2_000_000:
            raise ToolError("upstream_response_too_large", 503)
        value = json.loads(raw)
        if not isinstance(value, dict):
            raise ToolError("invalid_upstream_response", 503)
        return value
    except (OSError, ValueError, http.client.HTTPException):
        raise ToolError("upstream_unavailable", 503) from None
    finally:
        connection.close()
