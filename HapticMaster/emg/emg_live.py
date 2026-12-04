#!/usr/bin/env python
"""
emg_live.py - live EMG for the guided session tools (signal_check.py and the ones after it).

Two sources, used the same way, in one loop with no threads:

    src = Porti("P07_check")        the real Porti7
    src = Practice("P07_check")     made-up signals, so a tool can be rehearsed at home without the Porti7

    src.pump()              fetch what has arrived and save it. Call it often.
    src.last(seconds)       the newest samples: one row per sample, one column per channel
    src.between(a, b)       samples a up to b of the recording, while they are still in memory
    src.samples             how many samples are saved so far: where "now" is in recording.csv
    src.tense("AD")         practice only: the made-up person tenses this muscle (None = relaxed). No effect on the Porti7.
    src.close()

Both save the same three files as emg_record.py (recording.csv, chunks.csv, metadata.json), so everything that reads a
recording reads these too. Practice saves to a temporary folder, never to recordings/.
"""
from __future__ import annotations

import csv
import json
import os
import tempfile
import time
from datetime import datetime
from pathlib import Path

import numpy as np

import emg_config as cfg

HERE = Path(__file__).resolve().parent
RECORDINGS = HERE / "recordings"
KEEP_S = 20.0                   # s of newest samples kept in memory for the meters

NOT_FOUND = """The Porti7 was not found. Check, in this order:
  1. The Porti7 screen says "Connect". Blank? Pull the power plug out and put it back.
  2. The Fusbi LED next to the USB plug is green.
  3. "Test Mode" shows in the bottom-right corner of the laptop screen.
     Not there? Run emg/docs/mode_emg.ps1, then Restart (never Shut down).
  4. Orange fibre in at both ends.
Then start this again."""


class Problem(Exception):
    """Something the person at the laptop can fix. The text says how."""


class Recording:
    """The files of emg_record.py: the same columns, the same names."""

    def __init__(self, outdir, chans, rate, meta):
        self.outdir = Path(outdir)
        self.outdir.mkdir(parents=True, exist_ok=True)
        self.rate = rate
        self.meta = dict(meta, channels=chans, actual_rate_hz=rate)
        self.t_start = time.time()
        self.meta["start_time_pc"] = self.t_start
        self.meta["start_time_iso"] = datetime.fromtimestamp(self.t_start).isoformat()
        self.n_total = 0
        self.n_chunks = 0
        header = ["sample_index", "time_s"] + [f"ch{c['index']}_{c['name']}".replace(" ", "_") for c in chans]
        self.f_rec = open(self.outdir / "recording.csv", "w", newline="")
        self.f_chunk = open(self.outdir / "chunks.csv", "w", newline="")
        self.f_rec.write(",".join(header) + "\n")
        self.chunks = csv.writer(self.f_chunk)
        self.chunks.writerow(["first_sample_index", "n_samples", "t_pc"])

    def add(self, samples, t_pc):
        n = samples.shape[0]
        idx = np.arange(self.n_total, self.n_total + n, dtype=np.int64)
        np.savetxt(self.f_rec, np.column_stack([idx, idx / self.rate, samples]), delimiter=",", fmt="%.7g")
        self.chunks.writerow([self.n_total, n, f"{t_pc:.6f}"])
        self.n_total += n
        self.n_chunks += 1

    def close(self):
        t_stop = time.time()
        self.f_rec.close()
        self.f_chunk.close()
        self.meta.update(stop_time_pc=t_stop, n_samples=self.n_total, n_chunks=self.n_chunks,
                         duration_pc_s=t_stop - self.t_start, duration_samples_s=self.n_total / self.rate)
        with open(self.outdir / "metadata.json", "w") as f:
            json.dump(self.meta, f, indent=2)


class _Source:
    """What both sources share: save what arrives, keep the newest seconds in memory."""
    practice = False

    def _keep(self, samples, t_pc):
        self.rec.add(samples, t_pc)
        self.buf.append(samples)
        self.n_buf += samples.shape[0]
        limit = int(KEEP_S * self.fs)
        while self.n_buf - self.buf[0].shape[0] >= limit:
            self.n_buf -= self.buf.pop(0).shape[0]

    def last(self, seconds):
        if not self.buf:
            return np.empty((0, self.n_channels))
        return np.vstack(self.buf)[-int(seconds * self.fs):]

    def between(self, first, last):
        """Samples first up to last of the recording, as far as they are still in memory."""
        if not self.buf:
            return np.empty((0, self.n_channels))
        data = np.vstack(self.buf)
        first_kept = self.rec.n_total - len(data)
        return data[max(first - first_kept, 0):max(last - first_kept, 0)]

    def tense(self, key, strength=1.0):
        pass

    @property
    def samples(self):
        """How many samples are saved so far: where "now" is in recording.csv."""
        return self.rec.n_total

    @property
    def folder(self):
        return self.rec.outdir


class Porti(_Source):
    """The real Porti7, opened as emg_record.py opens it."""

    def __init__(self, name, out_root=RECORDINGS, rate=2000, tries=5):
        import emg_record as er                       # imported here: practice must run without the TMSi software
        if not er.TMSI_AVAILABLE:
            raise Problem(f"The TMSi software did not load: {er.TMSI_IMPORT_ERROR!r}.\n"
                          "Use the Python in emg/.venv (the .bat files do).")
        self.device = er.discover_device("usb", tries, 1.0)
        if self.device is None:
            raise Problem(NOT_FOUND)
        if not er.open_device(self.device, tries, 1.0):
            raise Problem("The Porti7 was found but would not open.\n"
                          "Pull the Porti7's power plug, unplug the Fusbi, wait 10 seconds, put both back, try again.")
        chans = er.channel_table(self.device)
        self.n_channels = len(chans)
        self.meas = er.SignalMeasurement(self.device)
        self.meas.set_sample_rate(rate)
        try:
            self.meas.set_reference_calculation(False)
        except Exception:                             # noqa: BLE001  emg_record.py goes on as well
            pass
        self.meas.start()
        try:
            self.fs = float(self.meas.get_device_sample_rate())
        except Exception:                             # noqa: BLE001
            self.fs = float(rate)
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        self.rec = Recording(Path(out_root) / f"{stamp}_{name}", chans, self.fs, {
            "device": str(er._safe(self.device.get_device_name)), "serial": str(er._safe(self.device.get_device_serial_number)),
            "requested_rate_hz": rate, "base_rate_hz": str(er._safe(self.device.get_device_base_sample_rate)),
            "reference_calculation": False, "trigger_channel_index": er.find_trigger_channel(chans),
            "interface": "usb", "script": "emg_live.py"})
        self.buf, self.n_buf = [], 0

    def pump(self):
        try:
            samples = self.meas.get_samples(blocking=False)
        except Exception as exc:                      # noqa: BLE001  one bad read must not end a session; emg_record.py goes on too
            print(f"  get_samples failed: {exc!r}")
            return
        if samples is None or len(samples) == 0:
            return
        samples = np.asarray(samples, dtype=np.float64)
        self._keep(samples[None, :] if samples.ndim == 1 else samples, time.time())

    def close(self):
        try:
            self.meas.stop()
        finally:
            self.rec.close()
            self.device.close()


class Practice(_Source):
    """Made-up signals with the Porti7's layout. fault shows what a bad electrode looks like:
    ("noisy" | "loose" | "flat" | "hum", muscle) or ("swap", muscle_a, muscle_b)."""
    practice = True
    N_CHANNELS = 38                                   # the Porti7's table of 2026-09-08
    REST_UV, TENSE_UV, CROSSTALK = 27.0, 380.0, 0.12  # white noise here, so 17 and 240 uV after the band-pass; GUESS from
                                                      # the self-tests of 16 September (rest 15 to 25 uV)
    COMMON_UV = 85.0                                  # the common-mode noise those tests saw on single channels

    def __init__(self, name, fault=None, seed=None):
        self.fs = 2000.0
        self.n_channels = self.N_CHANNELS
        self.fault = fault
        self.active, self.strength = None, 1.0
        self.rng = np.random.default_rng(seed)
        chans = [{"index": i, "name": "Dig" if i == 36 else "ExG", "type": "practice", "unit": "uV"}
                 for i in range(self.N_CHANNELS)]
        folder = Path(tempfile.mkdtemp(prefix="emg_practice_")) / name
        self.rec = Recording(folder, chans, self.fs, {"device": "practice", "script": "emg_live.py", "practice": True})
        self.buf, self.n_buf = [], 0
        self.t_last = time.time()

    def tense(self, key, strength=1.0):
        self.active, self.strength = key, strength

    def _pair(self, key, n, t):
        level = self.REST_UV
        if self.active:
            tensed = self.TENSE_UV * self.strength
            level = tensed if key == self.active else max(level, tensed * self.CROSSTALK)
        s = self.rng.normal(0.0, level, n)
        kind = self.fault[0] if self.fault else None
        if self.fault and key in self.fault[1:]:
            if kind == "noisy":
                s = s + self.rng.normal(0.0, 70.0, n)
            elif kind == "flat":
                s = s * 0.0
            elif kind == "hum":
                s = s + 60.0 * np.sin(2 * np.pi * 50.0 * t)
        return s

    def pump(self):
        now = time.time()
        n = int((now - self.t_last) * self.fs)
        if n <= 0:
            return
        self.t_last += n / self.fs
        data = np.full((n, self.N_CHANNELS), np.nan)
        data[:, 36] = 2.0                             # Dig: the trigger bit off
        t = (self.rec.n_total + np.arange(n)) / self.fs
        keys = list(cfg.MUSCLES)
        if self.fault and self.fault[0] == "swap":    # the leads of two muscles on each other's ports
            a, b = keys.index(self.fault[1]), keys.index(self.fault[2])
            keys[a], keys[b] = keys[b], keys[a]
        for key, (pos, neg, _) in zip(keys, cfg.MUSCLES.values()):
            common = self.rng.normal(0.0, self.COMMON_UV, n)
            s = self._pair(key, n, t)
            data[:, pos], data[:, neg] = common + s / 2.0, common - s / 2.0
            if self.fault and self.fault[0] == "loose" and key == self.fault[1]:
                data[:, neg] = np.nan
        self._keep(data, now)

    def close(self):
        self.rec.close()


def open_source(name, practice=False, fault=None):
    return Practice(name, fault=fault) if practice else Porti(name)


if __name__ == "__main__":
    print(__doc__)
    os._exit(0)
