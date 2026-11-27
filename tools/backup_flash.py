"""Read twice in 256 KiB chunks; never write to the connected device.

Run with the project's Python environment. Dumps contain device secrets: keep local.
An existing matching pair is reused, allowing an interrupted backup to resume.
"""
import argparse
import hashlib
import json
from pathlib import Path
import esptool


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    manifest = {"port": args.port, "size": 16 * 1024 * 1024, "chunks": []}
    size = 256 * 1024
    esp = None

    def read_part(offset):
        nonlocal esp
        for attempt in range(5):
            try:
                if esp is None:
                    esp = esptool.detect_chip(args.port)
                    esp = esp.run_stub()
                    esp.change_baud(921600)
                    esp.flash_spi_attach(0)
                return esp.read_flash(offset, size)
            except Exception as exc:
                if esp is not None:
                    esp._port.close()
                esp = None
                print(f"USB retry {attempt + 1}: {offset:#x} ({exc!r})", flush=True)
        raise RuntimeError(f"Cannot read flash at {offset:#x}")

    for offset in range(0, manifest["size"], size):
        paths = [args.output / f"{offset:08x}.{n}.bin" for n in (1, 2)]
        for path in paths:
            if path.exists() and path.stat().st_size == size:
                continue
            data = read_part(offset)
            path.write_bytes(data)
        data = [path.read_bytes() for path in paths]
        if data[0] != data[1]:
            raise RuntimeError(f"Readback mismatch at {offset:#x}; preserve files and investigate")
        manifest["chunks"].append({"offset": offset, "sha256": hashlib.sha256(data[0]).hexdigest()})
        print(f"Verified {offset + size:#x} / {manifest['size']:#x}", flush=True)
    destination = args.output / "original-flash-16MB.bin"
    with destination.open("wb") as stream:
        for offset in range(0, manifest["size"], size):
            stream.write((args.output / f"{offset:08x}.1.bin").read_bytes())
    manifest["sha256"] = hashlib.sha256(destination.read_bytes()).hexdigest()
    (args.output / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    print(f"COMPLETE: {destination}; SHA256 {manifest['sha256']}", flush=True)
    if esp is not None:
        esp.hard_reset()
        esp._port.close()


if __name__ == "__main__":
    main()
