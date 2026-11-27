"""Observe a physical PTT turn while a dedicated provider is unavailable.

The caller must restore the provider in a finally block. This tool changes no
server configuration. Test input, if needed, must be synthetic LAN audio.
"""
import argparse
import asyncio
import json
from pathlib import Path
import time
import yaml
from aioesphomeapi import APIClient


async def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("host")
    parser.add_argument("--input-url")
    parser.add_argument("--expect", choices=["error", "speech"], default="error")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    secret = yaml.safe_load(Path("secrets.yaml").read_text(encoding="utf-8"))
    client = APIClient(args.host, 6053, None, noise_psk=secret["api_encryption_key"])
    await client.connect(login=True)
    status = ""
    player_state = None
    events = []
    changed = asyncio.Event()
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

        async def until(predicate, timeout=15):
            async with asyncio.timeout(timeout):
                while not predicate():
                    changed.clear()
                    await changed.wait()

        client.subscribe_states(on_state)
        await until(lambda: status == "Jsem tu")
        client.button_command(ptt.key)
        await until(lambda: status in ("Poslouchám", "Chyba hlasu"))
        if status == "Poslouchám" and args.input_url:
            await asyncio.sleep(0.4)
            client.media_player_command(player.key, media_url=args.input_url, announcement=True)
            await until(lambda: player_state in (2, 4) or status == "Chyba hlasu")
            await until(lambda: player_state == 1 or status == "Chyba hlasu", 25)
        expected = "Chyba hlasu" if args.expect == "error" else "Mluvím"
        await until(lambda: status == expected, 100)
        await until(lambda: status == "Jsem tu", 100)
        result = {"passed": True, "expected_outcome": expected, "events": events}
        args.output.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
        print(json.dumps({"passed": True, "expected_outcome": expected}, ensure_ascii=False))
    finally:
        if ptt is not None and status in ("Poslouchám", "Přemýšlím", "Mluvím"):
            client.button_command(ptt.key)
            await asyncio.sleep(0.5)
        await client.disconnect()


asyncio.run(main())
