"""Exercise both independent I2S buses and compare the onboard microphone peak."""
import asyncio
import json
from pathlib import Path
import re
import sys
import yaml
from aioesphomeapi import APIClient, LogLevel


async def main():
    credentials = yaml.safe_load(Path("secrets.yaml").read_text(encoding="utf-8"))
    client = APIClient(sys.argv[1], 6053, None, noise_psk=credentials["api_encryption_key"])
    await client.connect(login=True)
    try:
        entities, _ = await client.list_entities_services()
        mic = next(e for e in entities if e.name == "Test mikrofonu 3s")
        speaker = next(e for e in entities if e.name == "Test reproduktoru")
        peaks = []
        errors = []

        def on_log(entry):
            text = entry.message.decode(errors="replace")
            peak = re.search(r"Microphone peak \(no audio stored\): (\d+)", text)
            if peak:
                peaks.append(int(peak[1]))
            if "[E][" in text:
                errors.append(text)

        client.subscribe_logs(on_log, log_level=LogLevel.LOG_LEVEL_INFO, dump_config=False)
        client.button_command(mic.key)
        await asyncio.sleep(4)
        assert len(peaks) == 1, "No baseline microphone result"
        client.button_command(mic.key)
        await asyncio.sleep(0.7)
        client.button_command(speaker.key)
        await asyncio.sleep(3.3)
        assert len(peaks) == 2, "No simultaneous I2S microphone result"
        result = {"baseline_peak": peaks[0], "tone_peak": peaks[1], "driver_errors": errors,
                  "tone_above_baseline": peaks[1] > max(peaks[0] * 1.2, 50)}
        Path(".local/audio-loop-result.json").write_text(json.dumps(result, indent=2), encoding="utf-8")
        print(json.dumps(result), flush=True)
        assert not errors, "I2S driver reported errors"
    finally:
        await client.disconnect()


asyncio.run(main())
