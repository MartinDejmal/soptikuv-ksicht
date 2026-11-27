"""Local encrypted ESPHome diagnostics; never print credentials or transcripts."""
import argparse
import asyncio
import json
from pathlib import Path

import yaml
from aioesphomeapi import APIClient, LogLevel


async def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("host")
    parser.add_argument("action", choices=["info", "speaker", "microphone", "privacy-on", "privacy-off", "ptt", "volume"])
    parser.add_argument("--volume", type=float, default=0.75)
    parser.add_argument("--secrets", type=Path, default=Path("secrets.yaml"))
    args = parser.parse_args()
    credentials = yaml.safe_load(args.secrets.read_text(encoding="utf-8-sig"))
    client = APIClient(args.host, 6053, None, noise_psk=credentials["api_encryption_key"])
    await client.connect(login=True)
    try:
        info = await client.device_info()
        entities, _ = await client.list_entities_services()
        summary = {"name": info.name, "mac": info.mac_address, "version": info.esphome_version}
        if args.action == "info":
            summary["entities"] = [{"name": e.name, "key": e.key, "type": type(e).__name__} for e in entities]
        print(json.dumps(summary,
                         ensure_ascii=False), flush=True)
        if args.action == "info":
            return
        logs = []

        def log_entry(entry):
            message = entry.message.decode(errors="replace")
            if "[hardware_test" in message or "[E][" in message:
                logs.append(message)
                print(message, flush=True)

        client.subscribe_logs(log_entry, log_level=LogLevel.LOG_LEVEL_INFO, dump_config=False)
        if args.action == "volume":
            assert 0.0 <= args.volume <= 1.0
            entity = next(e for e in entities if type(e).__name__ == "MediaPlayerInfo")
            client.media_player_command(entity.key, volume=args.volume)
            await asyncio.sleep(1)
        elif args.action.startswith("privacy"):
            entity = next(e for e in entities if e.name.startswith("Soukromí"))
            client.switch_command(entity.key, args.action == "privacy-on")
            await asyncio.sleep(1)
        else:
            name = {"speaker": "Test reproduktoru", "microphone": "Test mikrofonu 3s", "ptt": "Test PTT"}[args.action]
            entity = next(e for e in entities if e.name == name)
            client.button_command(entity.key)
            await asyncio.sleep(5 if args.action == "microphone" else 2)
        print(json.dumps({"command_sent": args.action, "diagnostic_log_count": len(logs)}), flush=True)
    finally:
        await client.disconnect()


if __name__ == "__main__":
    asyncio.run(main())
