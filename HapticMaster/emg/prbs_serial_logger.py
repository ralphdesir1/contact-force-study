#!/usr/bin/env python
"""
prbs_serial_logger.py - log the PRBS chip stream from the sync board to CSV with a PC timestamp
per chip / packet.

Two input formats, auto-detected:
  text    our own sketch arduino/prbs_sync/prbs_sync.ino (Pico 2, Teensy 4.1, any Arduino):
          lines "P,<tick>,<level>,<t_us>", header lines start with '#'
  binary  Bas Wingen's STM32 firmware: 921600 baud, 500 Hz, 67-byte packets
          sync 0xAA 0x55, t_ms(I), imu_ok(B), imu1(6f), imu2(6f), keys(3H), prbs_tick(I),
          prbs_bits(B: bit0 level, bit1 in_mark), checksum(B) = XOR of bytes 2..65

Typical use
  .venv\\Scripts\\python.exe prbs_serial_logger.py                       (auto-detect port and format)
  .venv\\Scripts\\python.exe prbs_serial_logger.py --port COM5 --name trial01

Output: recordings/<timestamp>_<name>_prbs.csv with columns
  t_pc, t_dev, prbs_tick, prbs_level, in_mark, keys_mask
t_pc is time.time() at arrival on the PC (same clock as the HapticMaster CSV time_s);
t_dev is the board clock (microseconds for text, milliseconds for binary).
"""

from __future__ import annotations

import argparse
import csv
import signal
import struct
import sys
import time
from datetime import datetime
from pathlib import Path

import serial
from serial.tools import list_ports

HERE = Path(__file__).resolve().parent
SYNC = bytes([0xAA, 0x55])
PACKET_SIZE = 67
BIN_FORMAT = "<BBIB6f6f3HIBB"
assert struct.calcsize(BIN_FORMAT) == PACKET_SIZE


def log(msg: str) -> None:
    print(f"[{datetime.now().strftime('%H:%M:%S')}] {msg}", flush=True)


def autodetect_port() -> str | None:
    ports = list(list_ports.comports())
    if not ports:
        return None
    for p in ports:
        text = f"{p.description} {p.manufacturer} {p.product}".lower()
        if any(k in text for k in ("pico", "teensy", "stm", "usb serial", "cdc", "arduino", "rp2")):
            return p.device
    return ports[0].device if len(ports) == 1 else None


def detect_format(sample: bytes) -> str:
    if SYNC in sample:
        return "binary"
    if b"P," in sample or b"#" in sample:
        return "text"
    return "text"


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--port", default=None, help="serial port, e.g. COM5 (auto-detect if omitted)")
    ap.add_argument("--baud", type=int, default=921600, help="only matters for real UARTs; USB CDC ignores it")
    ap.add_argument("--format", choices=["auto", "text", "binary"], default="auto")
    ap.add_argument("--name", default="test")
    ap.add_argument("--out", default=str(HERE / "recordings"))
    ap.add_argument("--duration", type=float, default=0.0, help="seconds; 0 = until Ctrl+C")
    args = ap.parse_args()

    port = args.port or autodetect_port()
    if port is None:
        log("no serial port found. Ports seen: " + ", ".join(f"{p.device} ({p.description})" for p in list_ports.comports()))
        return 1
    log(f"opening {port}")
    try:
        # short timeout + read-what-is-there: each line gets a PC timestamp within a millisecond or two
        # of its arrival, instead of being batched behind a 50 ms read timeout
        ser = serial.Serial(port, args.baud, timeout=0.002)
    except Exception as exc:  # noqa: BLE001
        log(f"could not open {port}: {exc!r}")
        return 1

    Path(args.out).mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    path = Path(args.out) / f"{stamp}_{args.name}_prbs.csv"
    f = open(path, "w", newline="")
    w = csv.writer(f)
    w.writerow(["t_pc", "t_dev", "prbs_tick", "prbs_level", "in_mark", "keys_mask"])
    log(f"writing {path}")

    stop = {"flag": False}
    signal.signal(signal.SIGINT, lambda *_: stop.__setitem__("flag", True))

    fmt = args.format
    buf = bytearray()
    n_ok = n_bad = 0
    t0 = time.time()
    t_report = t0
    last = None
    while not stop["flag"]:
        if args.duration > 0 and time.time() - t0 >= args.duration:
            break
        data = ser.read(4096)
        if not data:
            continue
        t_pc = time.time()
        buf.extend(data)
        if fmt == "auto":
            if len(buf) < 32:
                continue
            fmt = detect_format(bytes(buf))
            log(f"format detected: {fmt}")

        if fmt == "text":
            while True:
                nl = buf.find(b"\n")
                if nl < 0:
                    break
                line = bytes(buf[:nl]).decode("ascii", "replace").strip()
                del buf[:nl + 1]
                if not line:
                    continue
                if line.startswith("#"):
                    log(f"board: {line}")
                    continue
                parts = line.split(",")
                if len(parts) == 4 and parts[0] == "P":
                    try:
                        tick, level, t_us = int(parts[1]), int(parts[2]), int(parts[3])
                    except ValueError:
                        n_bad += 1
                        continue
                    w.writerow([f"{t_pc:.6f}", t_us, tick, level, 0, 0])
                    last = (t_us, tick, level)
                    n_ok += 1
                else:
                    n_bad += 1
        else:
            while True:
                pos = buf.find(SYNC)
                if pos < 0:
                    if len(buf) > 1 and buf[-1] == SYNC[0]:
                        del buf[:-1]
                    else:
                        buf.clear()
                    break
                if pos > 0:
                    del buf[:pos]
                if len(buf) < PACKET_SIZE:
                    break
                pkt = bytes(buf[:PACKET_SIZE])
                cs = 0
                for b in pkt[2:PACKET_SIZE - 1]:
                    cs ^= b
                if cs != pkt[-1]:
                    n_bad += 1
                    del buf[:2]
                    continue
                v = struct.unpack(BIN_FORMAT, pkt)
                t_ms, keys_mask, prbs_tick, prbs_bits = v[2], v[16], v[19], v[20]
                level, in_mark = prbs_bits & 1, (prbs_bits >> 1) & 1
                w.writerow([f"{t_pc:.6f}", t_ms, prbs_tick, level, in_mark, keys_mask])
                last = (t_ms, prbs_tick, level)
                n_ok += 1
                del buf[:PACKET_SIZE]

        if t_pc - t_report >= 1.0:
            rate = n_ok / (t_pc - t0)
            log(f"{fmt}: ok {n_ok} ({rate:.0f}/s)  bad {n_bad}  last t_dev/tick/level = {last}")
            t_report = t_pc
            f.flush()

    f.close()
    ser.close()
    log(f"done: {n_ok} records, {n_bad} bad, file {path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
