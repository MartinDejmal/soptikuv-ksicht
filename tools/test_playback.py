"""Play one synthetic HA TTS URL and verify the actual speaker's full duration."""
import argparse
import asyncio
import json
from pathlib import Path
import time
import yaml
from aioesphomeapi import APIClient, LogLevel


async def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("host")
    parser.add_argument("url")
    parser.add_argument("--minimum-seconds", type=float, default=20)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    secret = yaml.safe_load(Path("secrets.yaml").read_text(encoding="utf-8"))
    client = APIClient(args.host, 6053, None, noise_psk=secret["api_encryption_key"])
    await client.connect(login=True)
    status = ""
    changed = asyncio.Event()
    events = []
    errors = []
    try:
        entities, _ = await client.list_entities_services()
        player = next(e for e in entities if type(e).__name__ == "MediaPlayerInfo")
        text = next(e for e in entities if e.name == "Stav terminálu")

        def on_state(state):
            nonlocal status
            if state.key == text.key and state.state != status:
                status = state.state
                events.append({"time": time.monotonic(), "state": status})
                print(json.dumps(events[-1], ensure_ascii=False), flush=True)
            changed.set()

        def on_log(entry):
            value = entry.message.decode(errors="replace")
            if "[E][" in value:
                errors.append(value)

        async def until(predicate, timeout):
            async with asyncio.timeout(timeout):
                while not predicate():
                    changed.clear()
                    await changed.wait()

        client.subscribe_states(on_state)
        client.subscribe_logs(on_log, log_level=LogLevel.LOG_LEVEL_INFO, dump_config=False)
        await until(lambda: status == "Jsem tu", 15)
        client.media_player_command(player.key, media_url=args.url, announcement=True)
        await until(lambda: status == "Mluvím", 15)
        started = time.monotonic()
        await until(lambda: status == "Jsem tu", 180)
        duration = time.monotonic() - started
        assert duration >= args.minimum_seconds, f"Playback ended too early: {duration:.2f}s"
        assert not errors, f"Speaker reported {len(errors)} errors"
        args.output.write_text(json.dumps({"passed": True, "playback_seconds": duration,
            "events": events}, ensure_ascii=False, indent=2), encoding="utf-8")
        print(json.dumps({"passed": True, "playback_seconds": duration}))
    finally:
        await client.disconnect()


asyncio.run(main())
