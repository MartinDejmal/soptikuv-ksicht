"""Integration check against the physical terminal over encrypted API."""
import asyncio
import json
from pathlib import Path
import sys
import yaml
from aioesphomeapi import APIClient, LogLevel


async def main():
    credentials = yaml.safe_load(Path("secrets.yaml").read_text(encoding="utf-8"))
    client = APIClient(sys.argv[1], 6053, None, noise_psk=credentials["api_encryption_key"])
    await client.connect(login=True)
    try:
        entities, _ = await client.list_entities_services()
        privacy = next(e for e in entities if e.name.startswith("Soukromí"))
        mic = next(e for e in entities if e.name == "Test mikrofonu 3s")
        states = {}
        reports = []
        client.subscribe_states(lambda state: states.update({state.key: state}))
        client.subscribe_logs(lambda entry: reports.append(entry.message.decode(errors="replace")),
                              log_level=LogLevel.LOG_LEVEL_INFO, dump_config=False)
        client.switch_command(privacy.key, True)
        await asyncio.sleep(1)
        assert states[privacy.key].state is True, "Privacy switch did not confirm ON"
        client.button_command(mic.key)
        await asyncio.sleep(4)
        assert not any("Microphone peak" in report for report in reports), "Microphone test ran during privacy"
        client.switch_command(privacy.key, False)
        await asyncio.sleep(1)
        assert states[privacy.key].state is False, "Privacy switch did not confirm OFF"
        reports.clear()
        client.button_command(mic.key)
        await asyncio.sleep(4)
        assert any("Microphone peak" in report for report in reports), "Microphone test did not run after unmuting"
        print(json.dumps({"privacy_on_confirmed": True, "capture_blocked_in_privacy": True,
                          "privacy_off_confirmed": True, "capture_restored": True}), flush=True)
    finally:
        await client.disconnect()


asyncio.run(main())
