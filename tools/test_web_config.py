"""Exercise the actual ESP32 configuration API; restore original settings.

Never prints secrets. Includes validation, optimistic concurrency, persistence,
privacy/PTT and encrypted API availability after a web-triggered restart.
"""
import argparse
import asyncio
import json
from pathlib import Path
import time
import urllib.error
import urllib.request

from aioesphomeapi import APIClient


def request(base, path, payload=None, expected=200):
    data = None if payload is None else json.dumps(payload).encode()
    req = urllib.request.Request(base + path, data=data,
        headers={"Content-Type": "application/json"} if data is not None else {})
    try:
        with urllib.request.urlopen(req, timeout=8) as response:
            status, body = response.status, response.read()
    except urllib.error.HTTPError as error:
        status, body = error.code, error.read()
    assert status == expected, f"{path}: HTTP {status}, expected {expected}"
    return json.loads(body)


async def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("host")
    parser.add_argument("--restart", action="store_true")
    args = parser.parse_args()
    base = "http://" + args.host
    original = request(base, "/api/export", {"include_secrets": True})["config"]
    checks = []

    def save(config, expected=200, revision=None):
        if revision is None:
            revision = request(base, "/api/config")["revision"]
        return request(base, "/api/config", {"revision": revision, "config": config}, expected)

    try:
        public = request(base, "/api/config")
        assert all(public["config"][key] == "" for key in ("api_key", "wifi_password", "ota_password", "ha_token", "bridge_token"))
        safe = request(base, "/api/export", {})
        assert safe["config"]["api_key"] == ""
        checks.append("secret_redaction")
        invalid = [
            {"volume": 101}, {"volume": -1}, {"volume": True}, {"volume": "80"},
            {"volume": 1.5}, {"record_limit": 0}, {"mic_gain": 65},
            {"mirror_x": "true"}, {"api_key": "bad"}, {"unknown": 1},
            {"ha_url": "http://user:password@example.com"},
            {"bridge_url": "http://192.168.0.245:18790"},
            {"dhcp": False, "ip": "invalid"},
            {"api_port": 80.0}, {"web_port": 3232},
        ]
        for config in invalid:
            before = request(base, "/api/config")
            save(config, expected=400, revision=before["revision"])
            after = request(base, "/api/config")
            assert after["config"] == before["config"], "Invalid update partially applied"
            assert after["revision"] == before["revision"], "Invalid update changed revision"
        checks.append("invalid_updates_atomic")
        stale = public["revision"] - 1
        save({"volume": 70}, expected=409, revision=stale)
        checks.append("revision_conflict")
        save({"api_key": "", "wifi_password": "", "ota_password": "", "ha_token": "", "bridge_token": ""})
        preserved = request(base, "/api/export", {"include_secrets": True})["config"]
        assert all(preserved[k] == original[k] for k in ("api_key", "wifi_password", "ota_password", "ha_token", "bridge_token"))
        checks.append("blank_secrets_preserved")
        changes = {"device_label": "Soptík – test konfigurace", "brightness_day": 53,
                   "brightness_night": 11, "volume": 72, "mic_gain": 5,
                   "fps": 10, "record_limit": 29, "response_timeout": 61}
        save(changes)
        await asyncio.sleep(1)
        current = request(base, "/api/config")["config"]
        assert all(current[k] == v for k, v in changes.items()), "Saved runtime values differ"
        checks.append("runtime_values_saved")
        client = APIClient(args.host, 6053, None, noise_psk=original["api_key"])
        await client.connect(login=True)
        try:
            entities, _ = await client.list_entities_services()
            light = next(e for e in entities if type(e).__name__ == "LightInfo")
            player = next(e for e in entities if type(e).__name__ == "MediaPlayerInfo")
            states = {}
            client.subscribe_states(lambda state: states.update({state.key: state}))
            await asyncio.sleep(1.5)
            assert abs(states[light.key].brightness - .53) < .01, "Web brightness not applied to light"
            assert abs(states[player.key].volume - .72) < .01, "Web volume not applied to player"
            save({"night_mode": True})
            await asyncio.sleep(1)
            assert abs(states[light.key].brightness - .11) < .01, "Night brightness not applied"
            assert request(base, "/api/config")["config"]["brightness_day"] == 53, "Night mode overwrote day brightness"
            save({"night_mode": False})
            await asyncio.sleep(1)
            assert abs(states[light.key].brightness - .53) < .01
            checks.append("native_light_volume_and_night_mode")
        finally:
            await client.disconnect()
        save({"privacy": True})
        await asyncio.sleep(0.8)
        assert request(base, "/api/status")["state"] == "Mikrofon vypnut"
        request(base, "/api/action", {"action": "ptt"}, expected=202)
        await asyncio.sleep(0.8)
        assert request(base, "/api/status")["state"] == "Mikrofon vypnut"
        save({"privacy": False})
        checks.append("web_privacy_blocks_ptt")
        if args.restart:
            request(base, "/api/action", {"action": "restart"}, expected=202)
            started = time.monotonic()
            await asyncio.sleep(3)
            recovered = False
            while time.monotonic() - started < 60:
                try:
                    current = request(base, "/api/config")["config"]
                    assert all(current[k] == v for k, v in changes.items()), "Settings lost on restart"
                    recovered = True
                    break
                except (OSError, TimeoutError):
                    await asyncio.sleep(1)
            assert recovered, "Web did not recover after restart"
            checks.append("nvs_persistence_after_restart")
            client = APIClient(args.host, 6053, None, noise_psk=original["api_key"])
            await client.connect(login=True)
            await client.device_info()
            await client.disconnect()
            checks.append("encrypted_api_after_restart")
    finally:
        save(original)
        await asyncio.sleep(1)
        restored = request(base, "/api/export", {"include_secrets": True})["config"]
        assert restored == original, "Original settings not fully restored"
    result = {"passed": True, "checks": checks, "original_settings_restored": True}
    Path(".local").mkdir(exist_ok=True)
    Path(".local/web-config-test.json").write_text(json.dumps(result, indent=2), encoding="utf-8")
    print(json.dumps(result))


asyncio.run(main())
