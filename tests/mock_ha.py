"""Disposable HA protocol peer for hardware tests, with synthetic credentials."""
import asyncio
from aiohttp import web

TOKEN = "test-ha-credential-for-device"
BRIDGE_TOKEN = "test-bridge-credential-for-device"
SATELLITE = "select.soptikuv_ksicht_assistant"
PIPELINE = dict(id="test-pipeline", name="Test Soptík", language="cs",
    conversation_engine="conversation.soptik_hlas", conversation_language="cs",
    stt_engine="stt.faster_whisper", stt_language="cs", tts_engine="tts.piper",
    tts_language="cs_CZ", tts_voice=None, wake_word_entity=None, wake_word_id=None)


def create_app():
    app = web.Application()
    app["pipelines"] = {PIPELINE["id"]: dict(PIPELINE)}
    app["flows"] = {}
    app["assigned"] = "Test Soptík"

    async def websocket(request):
        ws = web.WebSocketResponse()
        await ws.prepare(request)
        await ws.send_json({"type": "auth_required", "ha_version": "test"})
        auth = await ws.receive_json()
        if auth.get("access_token") != TOKEN:
            await ws.send_json({"type": "auth_invalid", "message": "Invalid access token"})
            await ws.close()
            return ws
        await ws.send_json({"type": "auth_ok", "ha_version": "test"})
        async for item in ws:
            if item.type != web.WSMsgType.TEXT:
                continue
            import json
            message = json.loads(item.data)
            kind = message["type"]
            if kind == "assist_pipeline/pipeline/list":
                result = {"pipelines": list(app["pipelines"].values()), "preferred_pipeline": "unchanged-default"}
            elif kind == "assist_pipeline/pipeline/get":
                if message.get("pipeline_id") == "slow":
                    await asyncio.sleep(0.8)
                if message.get("pipeline_id") == "big":
                    result = {"value": "x" * 70000}
                else:
                    result = dict(PIPELINE)
            elif kind in ("assist_pipeline/pipeline/create", "assist_pipeline/pipeline/update"):
                identity = message.get("pipeline_id", "created-pipeline")
                result = {key: value for key, value in message.items() if key not in ("id", "type", "pipeline_id")}
                result["id"] = identity
                app["pipelines"][identity] = result
            elif kind == "conversation/agent/list":
                result = [{"id": "conversation.soptik_hlas", "name": "Soptík – test"}]
            elif kind in ("stt/engine/list", "tts/engine/list"):
                result = {"providers": [{"engine_id": "stt.faster_whisper" if kind.startswith("stt") else "tts.piper", "name": "Local test", "supported_languages": ["cs", "cs_CZ"]}]}
            elif kind == "tts/engine/voices":
                result = {"voices": [{"voice_id": "cs_CZ-jirka-medium", "name": "Jiří"}]}
            elif kind == "config_entries/get":
                result = [{"domain": message["domain"], "entry_id": "test-" + message["domain"], "title": "Test " + message["domain"], "state": "loaded"}]
            elif kind == "call_service":
                assert message["domain"] == "select" and message["service"] == "select_option"
                assert message["service_data"]["entity_id"] == SATELLITE
                app["assigned"] = message["service_data"]["option"]
                result = {"context": {"id": "test-service"}}
            else:
                await ws.send_json({"id": message["id"], "type": "result", "success": False, "error": {"message": "Unsupported test command"}})
                continue
            await ws.send_json({"id": message["id"], "type": "result", "success": True, "result": result})
        return ws

    async def rest(request):
        if request.headers.get("Authorization") != "Bearer " + TOKEN:
            return web.json_response({"error": "unauthorized"}, status=401)
        if request.path == "/api/states/" + SATELLITE:
            return web.json_response({"entity_id": SATELLITE, "state": app["assigned"], "attributes": {"friendly_name": "Test terminal", "options": [p["name"] for p in app["pipelines"].values()]}})
        if request.path.endswith("/flow"):
            data = await request.json()
            handler = data["handler"]
            if handler.startswith("test-"):
                handler = handler[5:]
            identity = "flow-" + str(len(app["flows"]) + 1)
            app["flows"][identity] = handler
            if handler == "soptik_voice":
                schema = [{"name": "url", "type": "string", "required": True, "default": "https://192.168.0.245:18790"},
                          {"name": "token", "type": "string", "required": False, "default": "must-not-leak-from-flow"},
                          {"name": "certificate", "type": "string", "required": True, "default": "test-public-certificate"}]
            else:
                schema = [{"name": "host", "type": "string", "required": True},
                          {"name": "noise_psk", "type": "string", "required": False, "default": "must-not-leak-api-key"}]
            return web.json_response({"type": "form", "flow_id": identity, "step_id": "reconfigure", "data_schema": schema, "errors": {}})
        identity = request.match_info.get("tail", "").split("/")[-1]
        if identity not in app["flows"]:
            return web.json_response({"error": "unknown flow"}, status=404)
        data = await request.json() if request.method == "POST" else {}
        if app["flows"][identity] == "soptik_voice":
            assert data.get("token") == BRIDGE_TOKEN, "Device did not substitute the stored bridge token"
        return web.json_response({"type": "abort", "reason": "reconfigure_successful", "data": {"token": BRIDGE_TOKEN, "password": "must-not-leak-password"}})

    app.router.add_get('/api/websocket', websocket)
    app.router.add_route('*', '/api/{tail:.*}', rest)
    return app


if __name__ == "__main__":
    web.run_app(create_app(), host="0.0.0.0", port=18821, print=lambda _: None, access_log=None)
