"""Physical speaker -> microphone -> HA/OpenClaw -> speaker acceptance test.

Plays only synthetic fixtures hosted temporarily on a private LAN server. This proves
the real I2S/acoustic path; it does not measure a human at normal desk distance.
"""
import argparse
import asyncio
import json
from pathlib import Path
import time
import yaml
from aioesphomeapi import APIClient, LogLevel, MediaPlayerCommand


async def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("host")
    parser.add_argument("url", nargs="+")
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--recording-limit", action="store_true",
                        help="Use continuous synthetic speech to verify the 30s capture limit")
    args = parser.parse_args()
    secret = yaml.safe_load(Path("secrets.yaml").read_text(encoding="utf-8"))
    client = APIClient(args.host, 6053, None, noise_psk=secret["api_encryption_key"])
    await client.connect(login=True)
    status = ""
    player_state = None
    changed = asyncio.Event()
    events = []
    results = []
    ptt = None
    try:
        entities, _ = await client.list_entities_services()
        ptt = next(e for e in entities if e.name == "Test PTT")
        player = next(e for e in entities if type(e).__name__ == "MediaPlayerInfo")
        text = next(e for e in entities if e.name == "Stav terminálu")

        def on_state(state):
            nonlocal status, player_state
            if state.key == text.key and state.state != status:
                status = state.state
                events.append({"time": time.monotonic(), "state": status})
                print(json.dumps(events[-1], ensure_ascii=False), flush=True)
            elif state.key == player.key:
                player_state = int(state.state)
            changed.set()

        async def wait_for(predicate, timeout):
            async with asyncio.timeout(timeout):
                while not predicate():
                    if status == "Chyba hlasu":
                        raise RuntimeError("Terminal reported pipeline error")
                    changed.clear()
                    await changed.wait()

        def on_log(entry):
            message = entry.message.decode(errors="replace")
            if "[E][" in message:
                print(message, flush=True)

        client.subscribe_states(on_state)
        client.subscribe_logs(on_log, log_level=LogLevel.LOG_LEVEL_INFO, dump_config=False)
        await wait_for(lambda: status == "Jsem tu", 20)
        for url in args.url:
            client.button_command(ptt.key)
            await wait_for(lambda: status == "Poslouchám", 15)
            capture_started = time.monotonic()
            await asyncio.sleep(0.4)
            client.media_player_command(player.key, media_url=url, announcement=True)
            # Native API reports internal ANNOUNCING as PLAYING for compatibility.
            await wait_for(lambda: player_state in (2, 4), 15)
            capture_seconds = None
            if args.recording_limit:
                await wait_for(lambda: status != "Poslouchám", 33)
                capture_seconds = time.monotonic() - capture_started
                assert 29 <= capture_seconds <= 32, f"Unexpected recording limit: {capture_seconds:.2f}s"
                client.media_player_command(player.key, command=MediaPlayerCommand.STOP, announcement=True)
            await wait_for(lambda: player_state == 1, 25)
            # Allow HA's automatic VAD boundary and the 250 ms status sensor
            # to settle; pressing during that transition would cancel a turn.
            await asyncio.sleep(1.5)
            if status == "Poslouchám":
                client.button_command(ptt.key)
                await wait_for(lambda: status == "Přemýšlím", 3)
            else:
                assert status == "Přemýšlím", f"Unexpected state after input: {status}"
            stopped = next(e["time"] for e in reversed(events) if e["state"] == "Přemýšlím")
            await wait_for(lambda: status == "Mluvím", 100)
            speaking = time.monotonic()
            await wait_for(lambda: status == "Jsem tu" and player_state == 1, 100)
            results.append({"fixture": url.rsplit("/", 1)[-1],
                            "stop_to_speaking_state_seconds": speaking - stopped,
                            "continuous_capture_seconds": capture_seconds,
                            "turn_finished": True})
            await asyncio.sleep(1)
        print(json.dumps({"passed": True, "results": results}, ensure_ascii=False), flush=True)
    finally:
        if ptt is not None and status in ("Poslouchám", "Přemýšlím", "Mluvím"):
            client.button_command(ptt.key)
            await asyncio.sleep(0.5)
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(json.dumps({"results": results, "events": events}, ensure_ascii=False, indent=2), encoding="utf-8")
        await client.disconnect()


asyncio.run(main())
