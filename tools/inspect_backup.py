"""Verify the completed dump and print non-secret image metadata only."""
import hashlib
import json
from pathlib import Path
import struct
import sys

root = Path(sys.argv[1])
manifest = json.loads((root / "manifest.json").read_text(encoding="utf-8"))
image = (root / "original-flash-16MB.bin").read_bytes()
assert len(image) == manifest["size"]
assert hashlib.sha256(image).hexdigest() == manifest["sha256"]
partitions = []
for offset in range(0x8000, 0x9000, 32):
    entry = image[offset:offset + 32]
    if entry[:2] != bytes.fromhex("aa50"):
        break
    _, kind, subtype, address, size, label, _ = struct.unpack("<HBBII16sI", entry)
    partitions.append({"name": label.split(b"\0")[0].decode(), "type": kind,
                       "subtype": subtype, "offset": address, "size": size})
app = next(p for p in partitions if p["type"] == 0)
descriptor = image[app["offset"] + 32:app["offset"] + 288]
assert descriptor[:4] == bytes.fromhex("3254cdab")
metadata = {name: descriptor[start:start + size].split(b"\0")[0].decode(errors="replace")
            for name, start, size in [("version", 16, 32), ("project", 48, 32),
                                      ("time", 80, 16), ("date", 96, 16), ("idf", 112, 32)]}
print(json.dumps({"sha256_verified": True, "partitions": partitions, "app": metadata}, indent=2))
