"""Exercise real terminal cancellation, privacy and silent-input recovery."""
import asyncio
import json
from pathlib import Path
import sys
import time
import yaml
from aioesphomeapi import APIClient


async def main():
    secret = yaml.safe_load(Path("secrets.yaml").read_text(encoding="utf-8"))
    client = APIClient(sys.argv[1], 6053, None, noise_psk=secret["api_encryption_key"])
    await client.connect(login=True)
    states = {}
    events = []
    changed = asyncio.Event()
    try:
        entities, _ = await client.list_entities_services()
        ptt = next(e for e in entities if e.name == "Test PTT")
        privacy = next(e for e in entities if e.name.startswith("Soukromí"))
        text = next(e for e in entities if e.name == "Stav terminálu")
        player = next(e for e in entities if type(e).__name__ == "MediaPlayerInfo")

        def on_state(state):
            states[state.key] = state.state
            if state.key == text.key and (not events or events[-1]["state"] != state.state):
                events.append({"time": time.monotonic(), "state": state.state})
                print(json.dumps(events[-1], ensure_ascii=False), flush=True)
            changed.set()

        async def until(predicate, timeout=10):
            async with asyncio.timeout(timeout):
                while not predicate():
                    changed.clear()
                    await changed.wait()

        def status(value):
            return states.get(text.key) == value

        client.subscribe_states(on_state)
        await until(lambda: status("Jsem tu"))
        client.media_player_command(player.key, media_url=sys.argv[2], announcement=True)
        await until(lambda: status("Mluvím"))
        started = time.monotonic()
        client.button_command(ptt.key)
        await until(lambda: status("Jsem tu") and states.get(player.key) == 1, 3)
        interruption = time.monotonic() - started
        await asyncio.sleep(2)

        client.button_command(ptt.key)
        await until(lambda: status("Poslouchám"))
        client.switch_command(privacy.key, True)
        await until(lambda: status("Mikrofon vypnut"), 3)
        client.button_command(ptt.key)
        await asyncio.sleep(1)
        assert status("Mikrofon vypnut"), "PTT bypassed privacy"
        client.switch_command(privacy.key, False)
        await until(lambda: status("Jsem tu"))
        # HA acknowledges cancellation asynchronously; do not race a new run
        # against the previous run's final native API event.
        await asyncio.sleep(2)

        client.button_command(ptt.key)
        await until(lambda: status("Poslouchám"))
        started = time.monotonic()
        await until(lambda: not status("Poslouchám"), 33)
        recording = time.monotonic() - started
        assert recording < 32, "Silent capture exceeded the recording limit"
        await until(lambda: status("Jsem tu"), 75)
        result = {"playback_interrupted_seconds": interruption,
                  "privacy_cancels_capture_and_blocks_ptt": True,
                  "silent_capture_ended_seconds": recording}
        Path(".local/controls-result.json").write_text(
            json.dumps({"result": result, "events": events}, ensure_ascii=False, indent=2), encoding="utf-8")
        print(json.dumps(result), flush=True)
    finally:
        client.switch_command(privacy.key, False)
        if states.get(text.key) in ("Poslouchám", "Přemýšlím", "Mluvím"):
            client.button_command(ptt.key)
        await asyncio.sleep(0.5)
        await client.disconnect()


asyncio.run(main())
