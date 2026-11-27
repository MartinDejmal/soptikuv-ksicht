"""The physical terminal must reject an unauthenticated ESPHome client."""
import asyncio
import sys
from aioesphomeapi import APIClient, APIConnectionError


async def main():
    client = APIClient(sys.argv[1], 6053, None)
    try:
        await client.connect(login=True)
    except APIConnectionError as error:
        print(f"PASS: missing encryption key rejected ({type(error).__name__})")
    else:
        await client.disconnect()
        raise AssertionError("Device accepted a client without the encryption key")


asyncio.run(main())
