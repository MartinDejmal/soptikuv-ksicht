"""Disconnect this terminal's Wi-Fi or restart it; verify API and HA recovery."""
import argparse
import asyncio
import json
from pathlib import Path
import time
import yaml
from aioesphomeapi import APIClient, APIConnectionError


async def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("host")
    parser.add_argument("--restart", action="store_true")
    args = parser.parse_args()
    credentials = yaml.safe_load(Path("secrets.yaml").read_text(encoding="utf-8"))
    def new_client():
        return APIClient(args.host, 6053, None, noise_psk=credentials["api_encryption_key"])
    client = new_client()
    await client.connect(login=True)
    entities, _ = await client.list_entities_services()
    button = next(e for e in entities if e.name == ("Restart" if args.restart else "Test obnovení Wi-Fi"))
    started = time.monotonic()
    client.button_command(button.key)
    await asyncio.sleep(1)
    disconnected = False
    try:
        await asyncio.wait_for(client.list_entities_services(), 1)
    except (APIConnectionError, TimeoutError):
        disconnected = True
    assert disconnected, "Wi-Fi test did not interrupt the existing API connection"
    await client.disconnect()
    recovered = None
    deadline = started + 45
    while time.monotonic() < deadline:
        client = new_client()
        try:
            await asyncio.wait_for(client.connect(login=True), 3)
            recovered = time.monotonic()
            break
        except (APIConnectionError, TimeoutError):
            await client.disconnect()
            await asyncio.sleep(0.5)
    assert recovered is not None, "Encrypted API did not recover"
    try:
        entities, _ = await client.list_entities_services()
        state_entity = next(e for e in entities if e.name == "Stav terminálu")
        ready = asyncio.Event()
        observed = []
        def on_state(state):
            if state.key == state_entity.key:
                if not observed or observed[-1] != state.state:
                    observed.append(state.state)
                if state.state == "Jsem tu":
                    ready.set()
        client.subscribe_states(on_state)
        await asyncio.wait_for(ready.wait(), 25)
        result = {"disconnect_confirmed": disconnected, "encrypted_api_recovered_seconds": recovered - started,
                  "voice_ready_seconds": time.monotonic() - started, "observed_states": observed}
        result["operation"] = "restart" if args.restart else "wifi"
        Path(f".local/{result['operation']}-recovery.json").write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
        print(json.dumps(result, ensure_ascii=False), flush=True)
    finally:
        await client.disconnect()


asyncio.run(main())
