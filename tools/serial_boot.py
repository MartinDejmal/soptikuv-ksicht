"""Capture USB boot diagnostics locally. Opening the port resets this board."""
import argparse
from pathlib import Path
import time
import serial

parser = argparse.ArgumentParser()
parser.add_argument("--port", default="COM3")
parser.add_argument("--output", type=Path, required=True)
parser.add_argument("--seconds", type=float, default=12)
args = parser.parse_args()
connection = serial.Serial(args.port, 115200, timeout=0.2)
connection.dtr = False
connection.rts = False
data = bytearray()
deadline = time.monotonic() + args.seconds
while time.monotonic() < deadline:
    data.extend(connection.read(4096))
connection.close()
text = data.decode(errors="replace")
args.output.parent.mkdir(parents=True, exist_ok=True)
args.output.write_text(text, encoding="utf-8")
for line in text.splitlines():
    if any(marker in line for marker in ("Xiaozhi", "[sys]", "[i2s]", "[lcd]", "PSRAM", "hardware_test", "setup() finished", "[E][", "No networks", "Connected", "Boot SPI", "SPI Flash Size")):
        print(line)
