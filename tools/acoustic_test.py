"""Play synthetic Czech speech on this PC into the physical ESP32 microphone.

Requires the nearby PC speaker as the acoustic source, and a working HA pipeline.
The ESPHome API only operates PTT and observes the same state shown on the face.
No PC microphone is used. Output latency is an API state proxy, not an acoustic
measurement of the first sound from the terminal's speaker.
"""
import argparse
import asyncio
import json
from pathlib import Path
import time
import winsound
import yaml
from aioesphomeapi import APIClient


async def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("host")
    parser.add_argument("wav", nargs="+", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    credentials = yaml.safe_load(Path("secrets.yaml").read_text(encoding="utf-8"))
    client = APIClient(args.host, 6053, None, noise_psk=credentials["api_encryption_key"])
    await client.connect(login=True)
    events = []
    results = []
    status = ""
    changed = asyncio.Event()
    ptt = None
    try:
        entities, _ = await client.list_entities_services()
        ptt = next(e for e in entities if e.name == "Test PTT")
        state_entity = next(e for e in entities if e.name == "Stav terminálu")

        def on_state(state):
            nonlocal status
            if state.key == state_entity.key and state.state != status:
                status = state.state
                events.append({"time": time.monotonic(), "state": status})
                print(json.dumps(events[-1], ensure_ascii=False), flush=True)
                changed.set()

        async def wait_for(expected, timeout):
            async with asyncio.timeout(timeout):
                while status != expected:
                    if status == "Chyba hlasu":
                        raise RuntimeError("Terminal reported a voice pipeline error")
                    changed.clear()
                    await changed.wait()

        client.subscribe_states(on_state)
        await wait_for("Jsem tu", 20)
        for wav in args.wav:
            assert wav.is_file(), f"Missing audio fixture {wav}"
            client.button_command(ptt.key)
            await wait_for("Poslouchám", 15)
            await asyncio.sleep(0.4)
            await asyncio.to_thread(winsound.PlaySound, str(wav.resolve()), winsound.SND_FILENAME)
            await asyncio.sleep(0.4)
            stopped = time.monotonic()
            client.button_command(ptt.key)
            await wait_for("Mluvím", 100)
            speaking = time.monotonic()
            await wait_for("Jsem tu", 100)
            results.append({"fixture": wav.name, "stop_to_speaking_state_seconds": speaking - stopped,
                            "turn_finished": True})
            await asyncio.sleep(1)
        print(json.dumps({"results": results, "passed": True}, ensure_ascii=False), flush=True)
    finally:
        # Explicitly end a capture if a test fails, without starting another one.
        if ptt is not None and status in ("Poslouchám", "Přemýšlím", "Mluvím"):
            client.button_command(ptt.key)
            await asyncio.sleep(0.5)
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(json.dumps({"results": results, "events": events}, indent=2,
                                           ensure_ascii=False), encoding="utf-8")
        await client.disconnect()


if __name__ == "__main__":
    asyncio.run(main())
