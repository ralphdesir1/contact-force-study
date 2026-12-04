#!/usr/bin/env python
"""
emg_record.py - record a TMSi Porti7 (legacy TMSi device) to CSV with PC timestamps.

Built on the TMSi Python Interface legacy module vendored in Bas Wingen's thesis repo
(external/Thesis/tmsi-python-interface, Apache 2.0 / MIT) and on the recorder patterns from
Bas's setup_scripts/signal_acquisition_testing.py and Alette van der Vlugt's EMG/EMG.py.

Requirements
  * Windows, TMSi PC Driver 7.2.144 installed (the Fusbi USB driver), Porti7 on the fibre.
  * The venv in HapticMaster/emg/.venv (numpy, scipy, pyserial).

Typical use
  .venv\\Scripts\\python.exe emg_record.py --list-only
  .venv\\Scripts\\python.exe emg_record.py --name selftest_forearm --duration 30 --meter 0,1,2,3
  .venv\\Scripts\\python.exe emg_record.py --name trial01           (Ctrl+C stops it)

Output (in recordings/<timestamp>_<name>/)
  recording.csv   sample_index, time_s (= sample_index / actual_rate), one column per channel,
                  named ch<idx>_<name>. All channels are stored, including STATUS and COUNTER.
  chunks.csv      first_sample_index, n_samples, t_pc  (time.time() when the chunk arrived on the PC)
  metadata.json   device, serial, requested and actual sample rate, channel table, trigger channel,
                  reference-calculation flag, start/stop wall-clock times.

Nothing in this script has been run against the device yet (2026-09-03). First hardware test: tomorrow.
"""

from __future__ import annotations

import argparse
import csv
import json
import os
import signal
import sys
import time
from datetime import datetime
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
TMSI_ROOT = HERE / "external" / "Thesis" / "tmsi-python-interface"
if str(TMSI_ROOT) not in sys.path:
    sys.path.insert(0, str(TMSI_ROOT))

try:
    from TMSiSDK.device.devices.legacy.legacy_device import LegacyDevice
    from TMSiSDK.device.devices.legacy.measurements.signal_measurement import SignalMeasurement
    TMSI_AVAILABLE = True
    TMSI_IMPORT_ERROR = None
except Exception as exc:  # noqa: BLE001
    TMSI_AVAILABLE = False
    TMSI_IMPORT_ERROR = exc


# --------------------------------------------------------------------------------------
# helpers
# --------------------------------------------------------------------------------------

def log(msg: str) -> None:
    print(f"[{datetime.now().strftime('%H:%M:%S')}] {msg}", flush=True)


def channel_table(device):
    """Return a list of dicts describing the device channels."""
    rows = []
    for i, ch in enumerate(device.get_device_channels()):
        name = _safe(ch.get_channel_name)
        ctype = _safe(ch.get_channel_type)
        unit = _safe(ch.get_channel_unit_name)
        rows.append({"index": i, "name": str(name), "type": str(ctype), "unit": str(unit)})
    return rows


def _safe(fn):
    try:
        return fn()
    except Exception as exc:  # noqa: BLE001
        return f"<{type(exc).__name__}>"


def find_trigger_channel(chans):
    """Best guess of the channel that carries the TRIG bit (STATUS / Dig / Trig)."""
    for row in chans:
        text = f"{row['name']} {row['type']}".lower()
        if any(key in text for key in ("status", "dig", "trig")):
            return row["index"]
    return None


def discover_device(interface: str, tries: int, wait_s: float):
    """Discover legacy devices with retries. Skips obvious placeholder entries (Bas's 'USB -' quirk)."""
    for attempt in range(1, tries + 1):
        try:
            devices = LegacyDevice.discover(interface)
        except Exception as exc:  # noqa: BLE001
            log(f"discover attempt {attempt}/{tries} raised {exc!r}")
            devices = []
        devices = list(devices or [])
        real = [d for d in devices if not str(_safe(d.get_device_name)).strip().startswith("USB -")]
        if real:
            return real[0]
        if devices:
            log(f"attempt {attempt}/{tries}: only placeholder device(s) found: "
                f"{[str(_safe(d.get_device_name)) for d in devices]}")
        else:
            log(f"attempt {attempt}/{tries}: no legacy device found")
        time.sleep(wait_s)
    return None


def open_device(device, tries: int, wait_s: float) -> bool:
    for attempt in range(1, tries + 1):
        try:
            device.open()
            return True
        except Exception as exc:  # noqa: BLE001
            log(f"open attempt {attempt}/{tries} failed: {exc!r}")
            time.sleep(wait_s)
    return False


# --------------------------------------------------------------------------------------
# main
# --------------------------------------------------------------------------------------

def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--name", default="test", help="recording name (folder suffix)")
    ap.add_argument("--out", default=str(HERE / "recordings"), help="output root folder")
    ap.add_argument("--rate", type=int, default=2000, help="requested sample rate [Hz] (2000 for our unit, 2048 on others)")
    ap.add_argument("--duration", type=float, default=0.0, help="seconds to record; 0 = until Ctrl+C")
    ap.add_argument("--interface", default="usb", help="usb | bluetooth | network | wifi | optical")
    ap.add_argument("--reference", action="store_true", help="enable the driver's common-average reference (default off)")
    ap.add_argument("--meter", default="", help="comma-separated channel indices for the live RMS meter, e.g. 0,1,2,3")
    ap.add_argument("--pairs", default="", help="unipolar pairs for the meter as differences, e.g. 0-1,2-3")
    ap.add_argument("--list-only", action="store_true", help="discover, print the channel table, exit")
    ap.add_argument("--tries", type=int, default=5, help="discovery / open retries")
    args = ap.parse_args()

    if not TMSI_AVAILABLE:
        log(f"TMSi Python interface not importable from {TMSI_ROOT}: {TMSI_IMPORT_ERROR!r}")
        return 2

    log(f"discovering legacy TMSi device over {args.interface} ...")
    device = discover_device(args.interface, args.tries, wait_s=1.0)
    if device is None:
        log("no device. Check: Porti7 on (LCD lit), fibre both ends, Fusbi USB in, TMSi driver installed "
            "(Device Manager shows the Fusbi without a warning).")
        return 1
    log(f"found: {_safe(device.get_device_name)}  serial {_safe(device.get_device_serial_number)}")

    if not open_device(device, args.tries, wait_s=1.0):
        log("could not open the device. Power-cycle the Porti7, unplug/replug the Fusbi, try again.")
        return 1

    try:
        chans = channel_table(device)
        base_rate = _safe(device.get_device_base_sample_rate)
        log(f"channels: {len(chans)}   base sample rate: {base_rate}")
        print(f"{'idx':>4}  {'name':<20} {'type':<24} unit")
        for row in chans:
            print(f"{row['index']:>4}  {row['name']:<20} {row['type']:<24} {row['unit']}")
        trig_idx = find_trigger_channel(chans)
        log(f"trigger/STATUS channel guess: {trig_idx}")
        if args.list_only:
            return 0

        # ---------------- output folder ----------------
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        outdir = Path(args.out) / f"{stamp}_{args.name}"
        outdir.mkdir(parents=True, exist_ok=True)
        log(f"writing to {outdir}")

        meas = SignalMeasurement(device)
        meas.set_sample_rate(args.rate)
        try:
            meas.set_reference_calculation(bool(args.reference))
        except Exception as exc:  # noqa: BLE001
            log(f"set_reference_calculation not applied: {exc!r}")

        meta = {
            "device": str(_safe(device.get_device_name)),
            "serial": str(_safe(device.get_device_serial_number)),
            "requested_rate_hz": args.rate,
            "base_rate_hz": str(base_rate),
            "reference_calculation": bool(args.reference),
            "channels": chans,
            "trigger_channel_index": trig_idx,
            "interface": args.interface,
            "script": "emg_record.py",
        }

        # ---------------- start ----------------
        meas.start()
        t_start_pc = time.time()
        actual_rate = None
        try:
            actual_rate = float(meas.get_device_sample_rate())
        except Exception:  # noqa: BLE001
            actual_rate = float(args.rate)
        meta["actual_rate_hz"] = actual_rate
        meta["start_time_pc"] = t_start_pc
        meta["start_time_iso"] = datetime.fromtimestamp(t_start_pc).isoformat()
        log(f"sampling at {actual_rate} Hz (requested {args.rate}). Ctrl+C to stop.")

        header = ["sample_index", "time_s"] + [f"ch{r['index']}_{r['name']}".replace(" ", "_") for r in chans]
        rec_path = outdir / "recording.csv"
        chunk_path = outdir / "chunks.csv"
        f_rec = open(rec_path, "w", newline="")
        f_chunk = open(chunk_path, "w", newline="")
        f_rec.write(",".join(header) + "\n")
        chunk_writer = csv.writer(f_chunk)
        chunk_writer.writerow(["first_sample_index", "n_samples", "t_pc"])

        # live meter setup
        meter_idx = [int(x) for x in args.meter.split(",") if x.strip() != ""]
        pairs = []
        for p in args.pairs.split(","):
            if "-" in p:
                a, b = p.split("-")
                pairs.append((int(a), int(b)))
        meter_buf = []          # list of recent chunks for the meter
        meter_last = time.time()

        stop = {"flag": False}

        def _sigint(_sig, _frm):
            stop["flag"] = True

        signal.signal(signal.SIGINT, _sigint)

        n_total = 0
        n_chunks = 0
        while not stop["flag"]:
            if args.duration > 0 and (time.time() - t_start_pc) >= args.duration:
                break
            try:
                samples = meas.get_samples(blocking=False)
            except Exception as exc:  # noqa: BLE001
                log(f"get_samples failed: {exc!r}")
                samples = None
            if samples is None or len(samples) == 0:
                time.sleep(0.005)
                continue
            t_pc = time.time()
            samples = np.asarray(samples, dtype=np.float64)
            if samples.ndim == 1:
                samples = samples[None, :]
            n = samples.shape[0]
            idx = np.arange(n_total, n_total + n, dtype=np.int64)
            block = np.column_stack([idx, idx / actual_rate, samples])
            np.savetxt(f_rec, block, delimiter=",", fmt="%.7g")
            chunk_writer.writerow([n_total, n, f"{t_pc:.6f}"])
            n_total += n
            n_chunks += 1

            # ---- live meter (every 0.5 s) ----
            if meter_idx or pairs:
                meter_buf.append(samples)
                if t_pc - meter_last >= 0.5:
                    buf = np.vstack(meter_buf[-40:])
                    parts = []
                    for i in meter_idx:
                        if i < buf.shape[1]:
                            x = buf[:, i]
                            x = x[np.isfinite(x)]
                            parts.append(f"ch{i}:{np.sqrt(np.mean((x - x.mean()) ** 2)) if x.size else float('nan'):7.1f}")
                    for a, b in pairs:
                        if a < buf.shape[1] and b < buf.shape[1]:
                            x = buf[:, a] - buf[:, b]
                            x = x[np.isfinite(x)]
                            parts.append(f"{a}-{b}:{np.sqrt(np.mean((x - x.mean()) ** 2)) if x.size else float('nan'):7.1f}")
                    print(f"  t={t_pc - t_start_pc:6.1f}s  n={n_total:8d}  RMS uV  " + "  ".join(parts), flush=True)
                    meter_last = t_pc
                    meter_buf = meter_buf[-40:]

        # ---------------- stop ----------------
        t_stop_pc = time.time()
        try:
            meas.stop()
        except Exception as exc:  # noqa: BLE001
            log(f"stop raised {exc!r}")
        f_rec.close()
        f_chunk.close()
        meta["stop_time_pc"] = t_stop_pc
        meta["n_samples"] = n_total
        meta["n_chunks"] = n_chunks
        meta["duration_pc_s"] = t_stop_pc - t_start_pc
        meta["duration_samples_s"] = n_total / actual_rate if actual_rate else None
        with open(outdir / "metadata.json", "w") as f:
            json.dump(meta, f, indent=2)
        log(f"done: {n_total} samples in {n_chunks} chunks, {t_stop_pc - t_start_pc:.1f} s wall clock "
            f"({n_total / actual_rate:.1f} s of samples). Files in {outdir}")
        return 0
    finally:
        try:
            device.close()
        except Exception:  # noqa: BLE001
            pass


if __name__ == "__main__":
    sys.exit(main())
