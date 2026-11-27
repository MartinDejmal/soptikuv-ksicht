"""Test real-device HA proxy against tests/mock_ha.py without production access.

Run before provisioning a production HA token. Restores every changed setting.
"""
import argparse
import json
from pathlib import Path
import time
import urllib.error
import urllib.request


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("host")
    parser.add_argument("--mock-url", default="http://192.168.0.10:18821")
    args = parser.parse_args()
    base = "http://" + args.host

    def request(path, body=None, expected=200):
        req = urllib.request.Request(base + path,
            data=None if body is None else json.dumps(body).encode(),
            headers={} if body is None else {"Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=10) as response:
                status, data = response.status, response.read()
        except urllib.error.HTTPError as error:
            status, data = error.code, error.read()
        assert status == expected, f"{path}: HTTP {status}, expected {expected}"
        return json.loads(data)

    def save(config, clear=()):
        revision = request("/api/config")["revision"]
        return request("/api/config", {"revision": revision, "config": config, "clear_secrets": list(clear)})

    def job(endpoint, body, expected=200):
        created = request(endpoint, body, 202)
        deadline = time.monotonic() + 30
        while time.monotonic() < deadline:
            time.sleep(0.1)
            result = request("/api/ha/job")
            assert result["id"] == created["id"], "Unexpected concurrent job"
            if result["busy"]:
                continue
            assert result["status"] == expected, f"HA response {result['status']}, expected {expected}: {result['body']}"
            assert "test-ha-credential-for-device" not in result["body"], "HA credential leaked"
            return json.loads(result["body"])
        raise AssertionError("HA proxy did not finish within 30 seconds")

    def ws(kind, expected=200, **data):
        return job("/api/ha/ws", {"type": kind, **data}, expected)

    original = request("/api/config")
    assert not original["configured"]["ha_token"] and not original["configured"]["bridge_token"], "Refusing to replace existing integration credentials"
    checks = []
    try:
        save({"ha_url": args.mock_url, "ha_token": "test-ha-credential-for-device",
              "bridge_token": "test-bridge-credential-for-device"})
        for path, body in (("/api/config", None), ("/api/export", {"include_secrets": True})):
            result = request(path, body)
            assert result["config"]["ha_token"] == result["config"]["bridge_token"] == ""
        request("/api/ha/session", {}, 404)
        checks.append("integration_tokens_never_returned")
        pipelines = ws("assist_pipeline/pipeline/list")
        assert pipelines["preferred_pipeline"] == "unchanged-default"
        assert ws("conversation/agent/list")[0]["id"] == "conversation.soptik_hlas"
        assert ws("stt/engine/list")["providers"][0]["engine_id"] == "stt.faster_whisper"
        assert ws("tts/engine/list")["providers"][0]["engine_id"] == "tts.piper"
        assert ws("tts/engine/voices", engine_id="tts.piper", language="cs_CZ")["voices"]
        for domain in ("esphome", "wyoming", "soptik_voice"):
            assert ws("config_entries/get", domain=domain)[0]["domain"] == domain
        checks.append("native_websocket_discovery")
        selected = dict(pipelines["pipelines"][0])
        selected.pop("id")
        selected["name"] = "Soptík test created"
        created = ws("assist_pipeline/pipeline/create", **selected)
        selected["name"] = "Soptík test updated"
        changed = ws("assist_pipeline/pipeline/update", pipeline_id=created["id"], **selected)
        assert changed["name"] == selected["name"]
        ws("call_service", domain="select", service="select_option",
           service_data={"entity_id": "select.soptikuv_ksicht_assistant", "option": selected["name"]})
        satellite = job("/api/ha/request", {"method": "GET", "path": "/api/states/select.soptikuv_ksicht_assistant"})
        assert satellite["state"] == selected["name"]
        assert ws("assist_pipeline/pipeline/list")["preferred_pipeline"] == "unchanged-default"
        checks.append("pipeline_create_update_assign")
        root = "/api/config/config_entries/flow"
        flow = job("/api/ha/request", {"method": "POST", "path": root,
                   "data": {"handler": "soptik_voice", "entry_id": "test-soptik_voice"}})
        assert "must-not-leak" not in json.dumps(flow)
        updated = job("/api/ha/request", {"method": "POST", "path": root + "/" + flow["flow_id"],
                      "data": {"url": "https://192.168.0.245:18790", "token": "", "certificate": "test-public-certificate"}})
        assert updated["reason"] == "reconfigure_successful"
        assert "test-bridge-credential-for-device" not in json.dumps(updated)
        checks.append("reconfigure_injects_and_redacts_credential")
        for command in ({"type": "get_states"}, {"type": "config_entries/get", "domain": "person"},
                        {"type": "call_service", "domain": "homeassistant", "service": "turn_off"},
                        {"type": "call_service", "domain": "select", "service": "select_option", "service_data": {"entity_id": "select.other", "option": "x"}}):
            request("/api/ha/ws", command, 400)
        request("/api/ha/request", {"method": "GET", "path": "/api/states/person.someone"}, 400)
        request("/api/ha/request", {"method": "POST", "path": root + "/unknown", "data": {}}, 400)
        checks.append("unrelated_ha_operations_blocked")
        pending = request("/api/ha/ws", {"type": "assist_pipeline/pipeline/get", "pipeline_id": "slow"}, 202)
        request("/api/ha/ws", {"type": "assist_pipeline/pipeline/list"}, 409)
        while request("/api/ha/job")["busy"]:
            time.sleep(0.15)
        checks.append("concurrent_job_rejected")
        ws("assist_pipeline/pipeline/get", expected=503, pipeline_id="big")
        checks.append("response_size_limit")
        save({"ha_token": "invalid-synthetic-token"})
        ws("assist_pipeline/pipeline/list", expected=401)
        save({"ha_token": "test-ha-credential-for-device"})
        assert ws("assist_pipeline/pipeline/list")["pipelines"]
        checks.append("invalid_auth_and_recovery")
        save({"ha_url": "http://192.168.0.10:18822"})
        assert request("/api/config")["configured"]["ha_token"] is False
        checks.append("credential_not_forwarded_to_new_origin")
    finally:
        save(original["config"], clear=("ha_token", "bridge_token"))
        restored = request("/api/config")
        assert restored["config"] == original["config"], "Original settings not restored"
    result = {"passed": True, "checks": checks, "original_settings_restored": True}
    Path(".local/web-integration-test.json").write_text(json.dumps(result, indent=2), encoding="utf-8")
    print(json.dumps(result))


if __name__ == "__main__":
    main()
