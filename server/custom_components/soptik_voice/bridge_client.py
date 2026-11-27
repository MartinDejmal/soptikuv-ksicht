"""Text-only client with a pinned trust store and normal hostname validation."""
import json
import ssl
from urllib.parse import urlsplit
import aiohttp


class BridgeClientError(Exception):
    def __init__(self, code, conversation_id=None):
        self.code = code
        self.conversation_id = conversation_id


def make_ssl_context(certificate):
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    context.minimum_version = ssl.TLSVersion.TLSv1_2
    # No system CA bundle and no verify_ssl=False: trust only the supplied PEM.
    context.load_verify_locations(cadata=certificate)
    return context


class BridgeClient:
    def __init__(self, session, url, token, context):
        parsed = urlsplit(url)
        if (parsed.scheme != "https" or not parsed.hostname or parsed.username or parsed.password
                or parsed.query or parsed.fragment or parsed.path not in ("", "/")):
            raise ValueError("Expected an HTTPS origin without credentials or path")
        self.session = session
        self.url = url.rstrip("/")
        self.token = token
        self.context = context

    async def request(self, method, path, payload=None):
        try:
            async with self.session.request(
                method, self.url + path, json=payload, ssl=self.context,
                headers={"Authorization": "Bearer " + self.token},
                timeout=aiohttp.ClientTimeout(total=105), allow_redirects=False,
            ) as response:
                raw = bytearray()
                async for chunk in response.content.iter_chunked(8192):
                    raw.extend(chunk)
                    if len(raw) > 32768:
                        raise BridgeClientError("invalid_response")
                try:
                    data = json.loads(raw)
                except (UnicodeError, json.JSONDecodeError):
                    raise BridgeClientError("invalid_response") from None
                if not isinstance(data, dict):
                    raise BridgeClientError("invalid_response")
                if response.status != 200:
                    raise BridgeClientError(data.get("error", "bridge_error"), data.get("conversation_id"))
                return data
        except (aiohttp.ClientError, TimeoutError, ssl.SSLError):
            raise BridgeClientError("cannot_connect") from None

    async def health(self):
        data = await self.request("GET", "/health")
        if data.get("status") != "ok" or data.get("agent") != "ksicht":
            raise BridgeClientError("invalid_response")

    async def turn(self, text, conversation_id):
        data = await self.request("POST", "/turn", {"text": text, "conversation_id": conversation_id})
        if not isinstance(data.get("text"), str) or not data["text"].strip() or not isinstance(data.get("conversation_id"), str):
            raise BridgeClientError("invalid_response")
        return data
