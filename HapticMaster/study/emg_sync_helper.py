"""The EMG and sync helper: keeps the Porti7 and the sync board open for the whole session and cuts both streams into one
folder per round and per gap, so every sample lands in exactly one file. The session program talks to it with JSON lines.

    python emg_sync_helper.py --session-dir D [--stand-in] [--prbs-epoch E] [--port COM3] [--rate 2000]

Commands on stdin, one JSON object per line (end of file counts as quit):
    {"cmd": "segment", "folder": F}     close the segment, open F (relative folders go under --session-dir)
    {"cmd": "status"}                   alive pairs, RMS, sample and chip counts of the last second
    {"cmd": "release"}                  close the segment and the device and the board
    {"cmd": "reopen", "folder": F}      open them again and a new segment in F (default: the start folder)
    {"cmd": "fault", "kind": "flat" | "none", "muscle": "AD"}   stand-in only; "none" clears that muscle's fault
    {"cmd": "quit"}
Events on stdout, one per line, flushed: opened, error, segment_closed, segment_open, status, released, reopened.

Each segment folder holds emg/recording.csv, emg/chunks.csv, emg/metadata.json (the emg_live.Recording files) and
sync_prbs.csv (the prbs_serial_logger.py columns). The first segment is settings.HELPER["start_folder"], so the samples
before the first command are not lost. Samples are pumped until the device returns nothing just before every cut, so each
sample is in one file only and no sample is in none.

Rules the helper keeps (the review of 11 November):
  - A recorded file is never overwritten: a folder that already holds recording.csv or sync_prbs.csv is refused.
  - No command leaves the helper without an open segment while the device is open: a segment that cannot be opened (missing
    key, existing folder, unwritable folder) is an error event that names the folder still being written ("kept"); if no
    segment is open, a fallback folder (start folder, numbered if taken) is opened and named in the events ("fallback").
  - A failing device or board is told once per distinct failure, not every poll, and the loop goes on.
  - metadata.json is written when a segment opens (provisional) and again at close; the files are flushed every second, so a
    kill loses at most the last second and sync_align can still read the folder. The provisional one goes to a temporary
    file first and is put in place whole, so a kill in the middle of its write leaves the last whole one (D1).
  - A Porti7 whose start fails after its measurement began is stopped, then closed (D2).

Stand-in: made-up EMG with the Porti7's 38 channels (emg_live.Practice's layout, channel 36 "Dig" is the trigger) and a made-up
sync board, both from prbs.level_at at the wall-clock time with the same epoch as the stand-in robot. numpy only: the TMSi
software and pyserial are imported on the real path only.
"""
from __future__ import annotations

import argparse
import csv
import json
import os
import queue
import sys
import threading
import time

HERE = os.path.dirname(os.path.abspath(__file__))
EMG_DIR = os.path.join(os.path.dirname(HERE), "emg")
for _p in (EMG_DIR, HERE):                       # study first, emg after (read only)
    if _p not in sys.path:
        sys.path.insert(0, _p)

import numpy as np  # noqa: E402

import prbs  # noqa: E402
import settings  # noqa: E402
from store import replace_file  # noqa: E402  (study: os.replace, tried again while Windows refuses it a moment)
import emg_config  # noqa: E402  (emg/: MUSCLES, the pairs of channels)
import emg_live  # noqa: E402  (emg/: Recording, Practice's layout, NOT_FOUND; numpy only)

H = settings.HELPER
N_CHANNELS = emg_live.Practice.N_CHANNELS
TRIGGER = 36                                     # emg_live.Practice: channel 36 "Dig"
SYNC_HEADER = ["t_pc", "t_dev", "prbs_tick", "prbs_level", "in_mark", "keys_mask"]
BROKEN = {"stdout": False}                       # set when the session program's end of the pipe is gone


def emit(**ev):
    """One event line, flushed. A closed pipe must not kill the recording: the loop sees BROKEN and ends cleanly."""
    try:
        sys.stdout.write(json.dumps(ev) + "\n")
        sys.stdout.flush()
    except (OSError, ValueError):
        BROKEN["stdout"] = True


class ErrorGate:
    """One error event per distinct failure of a source: a dead device would otherwise say the same thing every poll.
    A good read clears the source, so the next failure is told again."""

    def __init__(self):
        self.last = {}

    def say(self, source, text):
        if self.last.get(source) != text:
            self.last[source] = text
            emit(ev="error", text=text)

    def clear(self, source):
        self.last.pop(source, None)


class StandInEmg:
    """Made-up Porti7: rest level with slow bursts per pair, the trigger channel = 2 plus the PRBS level at each sample's wall time."""
    device_name = "stand-in"

    def __init__(self, rate, epoch, seed=1):
        self.fs = float(rate)
        self.epoch = epoch
        self.rng = np.random.default_rng(seed)
        self.t_next = time.time()                # wall time of the next sample
        self.n = 0
        self.faults = {}
        self.seq = np.array(prbs.prbs15(prbs.PERIOD), dtype=np.int8)
        self.channels = [{"index": i, "name": "Dig" if i == TRIGGER else "ExG", "type": "stand-in", "unit": "uV"}
                         for i in range(N_CHANNELS)]
        self.meta = {"device": "stand-in", "script": "emg_sync_helper.py", "practice": True, "trigger_channel_index": TRIGGER,
                     "requested_rate_hz": int(rate), "reference_calculation": False}

    def pump(self):
        """Samples that have arrived since the last call: (array, wall time of the first sample)."""
        now = time.time()
        n = int((now - self.t_next) * self.fs)
        if n <= 0:
            return None, self.t_next
        t0 = self.t_next
        t = t0 + np.arange(n) / self.fs
        self.t_next = t0 + n / self.fs
        data = np.full((n, N_CHANNELS), np.nan)
        k = np.floor((t - self.epoch) * prbs.CHIP_HZ).astype(np.int64)
        data[:, TRIGGER] = H["stand_in_trigger_base"] + self.seq[k % prbs.PERIOD]
        for j, (key, (pos, neg, _)) in enumerate(emg_config.MUSCLES.items()):
            phase = ((t - self.epoch + j) % H["stand_in_burst_period_s"]) < H["stand_in_burst_len_s"]
            level = emg_live.Practice.REST_UV * np.where(phase, H["stand_in_burst_gain"], 1.0)
            s = self.rng.normal(0.0, 1.0, n) * level
            common = self.rng.normal(0.0, emg_live.Practice.COMMON_UV, n)
            if self.faults.get(key) == "flat":
                s = s * 0.0
            data[:, pos], data[:, neg] = common + s / 2.0, common - s / 2.0
        self.n += n
        return data, t0

    def close(self):
        pass


class StandInPico:
    """Made-up sync board: chip k at epoch + k / 100, t_dev = k * t_dev_step_us, level from prbs.level_at."""

    def __init__(self, epoch):
        self.epoch = epoch
        self.k = max(int(np.ceil((time.time() - epoch) * prbs.CHIP_HZ)), 0)

    def poll(self):
        out = []
        now = time.time()
        while self.epoch + self.k / prbs.CHIP_HZ <= now:
            t_chip = self.epoch + self.k / prbs.CHIP_HZ
            level = prbs.level_at(t_chip + 0.5 / prbs.CHIP_HZ, self.epoch)
            out.append((t_chip, self.k * H["t_dev_step_us"], self.k, level, 0, 0))
            self.k += 1
        return out

    def close(self):
        pass


class RealEmg:
    """The Porti7, opened as emg_live.Porti opens it (the same calls), but the helper owns the files."""

    def __init__(self, rate, tries=H["tries"]):
        import emg_record as er
        if not er.TMSI_AVAILABLE:
            raise RuntimeError(f"The TMSi software did not load: {er.TMSI_IMPORT_ERROR!r}.\n"
                               "Use the Python in emg/.venv (the .bat files do).")
        self.device = er.discover_device("usb", tries, H["retry_s"])
        if self.device is None:
            raise RuntimeError(emg_live.NOT_FOUND)
        if not er.open_device(self.device, tries, H["retry_s"]):
            raise RuntimeError("The Porti7 was found but would not open.\n"
                               "Pull the Porti7's power plug, unplug the Fusbi, wait 10 seconds, put both back, try again.")
        self.measuring = False                   # meas.start() has run: a failure after it stops the measurement first
        try:
            self._start(er, rate)
        except BaseException:                    # the handle must not leak: the next reopen needs the device free
            if self.measuring:                   # the final review's D2: stop the measurement, then close the device
                try:
                    self.meas.stop()
                except Exception:                # noqa: BLE001
                    pass
            try:
                self.device.close()
            except Exception:                    # noqa: BLE001
                pass
            raise

    def _start(self, er, rate):
        self.channels = er.channel_table(self.device)
        self.meas = er.SignalMeasurement(self.device)
        self.meas.set_sample_rate(rate)
        try:
            self.meas.set_reference_calculation(False)
        except Exception:                        # noqa: BLE001  emg_record.py goes on as well
            pass
        self.meas.start()
        self.measuring = True
        try:
            self.fs = float(self.meas.get_device_sample_rate())
        except Exception:                        # noqa: BLE001
            self.fs = float(rate)
        self.device_name = str(er._safe(self.device.get_device_name))
        self.meta = {"device": self.device_name, "serial": str(er._safe(self.device.get_device_serial_number)),
                     "requested_rate_hz": rate, "base_rate_hz": str(er._safe(self.device.get_device_base_sample_rate)),
                     "reference_calculation": False, "trigger_channel_index": er.find_trigger_channel(self.channels),
                     "interface": "usb", "script": "emg_sync_helper.py"}
        self.faults = {}

    def pump(self):
        samples = self.meas.get_samples(blocking=False)      # a failure is Helper.pump's to tell once
        if samples is None or len(samples) == 0:
            return None, time.time()
        samples = np.asarray(samples, dtype=np.float64)
        return (samples[None, :] if samples.ndim == 1 else samples), time.time()

    def close(self):
        try:
            self.meas.stop()
        finally:
            self.device.close()


class RealPico:
    """The sync board's text stream "P,<tick>,<level>,<t_us>" on a serial port, as prbs_serial_logger.py reads it."""

    def __init__(self, port):
        import serial
        import prbs_serial_logger as psl
        port = port or psl.autodetect_port()
        if port is None:
            raise RuntimeError("no serial port found for the sync board")
        self.ser = serial.Serial(port, H["baud"], timeout=H["serial_timeout_s"])
        self.buf = bytearray()
        self.port = port

    def poll(self):
        out = []
        data = self.ser.read(H["read_bytes"])                # a SerialException is Helper.pump's to tell once
        if not data:
            return out
        t_pc = time.time()
        self.buf.extend(data)
        while True:
            nl = self.buf.find(b"\n")
            if nl < 0:
                break
            line = bytes(self.buf[:nl]).decode("ascii", "replace").strip()
            del self.buf[:nl + 1]
            parts = line.split(",")
            if len(parts) == 4 and parts[0] == "P":
                try:
                    out.append((t_pc, int(parts[3]), int(parts[1]), int(parts[2]), 0, 0))
                except ValueError:
                    pass
        return out

    def close(self):
        self.ser.close()


class Segment:
    """One folder: the emg_live.Recording files and sync_prbs.csv. Refuses a folder that already holds either file."""

    def __init__(self, folder, src, t_first):
        self.folder = folder
        for path in (os.path.join(folder, "emg", "recording.csv"), os.path.join(folder, "sync_prbs.csv")):
            if os.path.exists(path):
                raise FileExistsError(f"{path} already exists: a recorded file is never overwritten")
        self.rec = None
        self.f_sync = None
        try:
            self.rec = emg_live.Recording(os.path.join(folder, "emg"), src.channels, src.fs, src.meta)
            self.rec.t_start = t_first           # the wall time of this file's first sample (sync_align's coarse offset)
            self.rec.meta["start_time_pc"] = t_first
            self.f_sync = open(os.path.join(folder, "sync_prbs.csv"), "x", newline="")
            self.sync = csv.writer(self.f_sync)
            self.sync.writerow(SYNC_HEADER)
            self.chips = 0
            self._provisional()
        except BaseException:
            for f in (getattr(self.rec, "f_rec", None), getattr(self.rec, "f_chunk", None), self.f_sync):
                try:
                    if f is not None:
                        f.close()
                except Exception:                # noqa: BLE001
                    pass
            raise

    def _provisional(self):
        """metadata.json before the close, so a killed helper still leaves a folder sync_align can read. Written to a
        temporary file first and put in place whole (os.replace, tried again while Windows refuses it a moment:
        store.replace_file), so a kill in the middle of the write never leaves half a file (the final review's D1)."""
        meta = dict(self.rec.meta, provisional=True, n_samples=self.rec.n_total, n_chunks=self.rec.n_chunks)
        path = os.path.join(self.rec.outdir, "metadata.json")
        tmp = path + ".tmp"
        with open(tmp, "w") as f:
            json.dump(meta, f, indent=2)
        replace_file(tmp, path)

    def add_emg(self, data, t_pc):
        self.rec.add(data, t_pc)

    def add_chips(self, rows):
        for r in rows:
            self.sync.writerow([f"{r[0]:.6f}", r[1], r[2], r[3], r[4], r[5]])
        self.chips += len(rows)

    def flush(self):
        self.rec.f_rec.flush()
        self.rec.f_chunk.flush()
        self.f_sync.flush()
        self._provisional()

    def close(self):
        try:
            self.rec.close()
        finally:
            self.f_sync.close()


class Helper:
    def __init__(self, args):
        self.args = args
        self.session_dir = os.path.abspath(args.session_dir)
        self.epoch = args.prbs_epoch if args.prbs_epoch is not None else time.time()
        self.emg = self.pico = None
        self.seg = None
        self.total_samples = self.total_chips = 0
        self.ring = []                           # the newest samples of the six muscle channels, for status
        self.ring_n = 0
        self.ring_chips = []                     # wall times of the newest chips
        self.queue = queue.Queue()
        self.stop = False
        self.gate = ErrorGate()
        self.t_flush = time.time()

    # -- the device and the board -------------------------------------------------------------------------------------
    def open_devices(self):
        if self.args.stand_in:
            self.emg = StandInEmg(self.args.rate, self.epoch)
            self.pico = StandInPico(self.epoch)
        else:
            if os.environ.get(settings.TEST_GUARD_ENV):            # no test may reach the Porti7 or the sync board
                raise RuntimeError("the real Porti7 and sync board are never opened under the tests (%s is set)"
                                   % settings.TEST_GUARD_ENV)
            self.emg = RealEmg(self.args.rate)
            self.pico = RealPico(self.args.port)
        self.ring, self.ring_n, self.ring_chips = [], 0, []
        emit(ev="opened", device=self.emg.device_name, rate=self.emg.fs, channels=len(self.emg.channels),
             trigger_channel_index=self.emg.meta["trigger_channel_index"])

    def try_open(self):
        try:
            self.open_devices()
            return True
        except Exception as exc:                 # noqa: BLE001  a missing Porti7 is a message, not a crash; reopen retries
            self.close_devices()
            emit(ev="error", text=str(exc))
            return False

    def close_devices(self):
        for d in (self.emg, self.pico):
            if d is not None:
                try:
                    d.close()
                except Exception:                # noqa: BLE001
                    pass
        self.emg = self.pico = None

    # -- one pump: everything that has arrived goes into the open segment --------------------------------------------------
    def pump(self):
        """Take what has arrived from the device and the board. Returns True when anything came (drain loops on it)."""
        if self.emg is None:
            return False
        got = False
        try:
            data, _t0 = self.emg.pump()
            self.gate.clear("emg")
        except Exception as exc:                 # noqa: BLE001  one bad read must not end a session
            self.gate.say("emg", f"EMG read failed: {exc!r}")
            data = None
        if data is not None:
            got = True
            self.total_samples += len(data)
            pairs = [c for p, n, _ in emg_config.MUSCLES.values() for c in (p, n)]
            self.ring.append(data[:, pairs])
            self.ring_n += len(data)
            limit = int(H["status_window_s"] * self.emg.fs)
            while self.ring and self.ring_n - len(self.ring[0]) >= limit:
                self.ring_n -= len(self.ring.pop(0))
            self._write(lambda seg: seg.add_emg(data, time.time()))
        try:
            rows = self.pico.poll()
            self.gate.clear("sync")
        except Exception as exc:                 # noqa: BLE001  COM3 unplugged: no chips, the EMG goes on
            self.gate.say("sync", f"sync board read failed: {exc!r}")
            rows = []
        if rows:
            got = True
            self.total_chips += len(rows)
            self.ring_chips.extend(r[0] for r in rows)
            cut = time.time() - H["status_window_s"]
            self.ring_chips = [t for t in self.ring_chips if t >= cut]
            self._write(lambda seg: seg.add_chips(rows))
        if self.seg is not None and time.time() - self.t_flush >= H["flush_s"]:
            self.t_flush = time.time()
            self._write(lambda seg: seg.flush())
        return got

    def _write(self, fn):
        if self.seg is None:
            return
        try:
            fn(self.seg)
            self.gate.clear("write")
        except OSError as exc:
            self.gate.say("write", f"could not write {self.seg.folder}: {exc!r}")

    def drain(self):
        """Pump until the device and the board return nothing, so a cut leaves no sample behind (bounded)."""
        for _ in range(H["drain_max"]):
            if not self.pump():
                break

    # -- segments ----------------------------------------------------------------------------------------------------------
    def close_segment(self):
        if self.seg is None:
            return
        seg, self.seg = self.seg, None
        try:
            seg.close()
        except OSError as exc:
            emit(ev="error", text=f"could not close {seg.folder}: {exc!r}")
        emit(ev="segment_closed", folder=seg.folder)

    def _new_segment(self, path):
        t_first = self.emg.t_next if hasattr(self.emg, "t_next") else time.time()
        return Segment(path, self.emg, t_first)

    def switch(self, folder):
        """Close the current segment and open folder, or keep the current one when that cannot be done. Returns the
        folder being written afterwards (None only when no folder could be opened at all)."""
        self.drain()
        path = folder if os.path.isabs(folder) else os.path.join(self.session_dir, folder)
        try:
            new = self._new_segment(path)
        except OSError as exc:
            if self.seg is not None:
                emit(ev="error", text=f"could not open {path}: {exc!r}; still writing to {self.seg.folder}",
                     kept=self.seg.folder)
                return self.seg.folder
            return self._fallback(path, exc)
        self.close_segment()
        self.seg = new
        emit(ev="segment_open", folder=path)
        return path

    def _fallback(self, wanted, exc):
        """No segment is open and the wanted folder failed: write to the start folder, numbered if taken."""
        base = os.path.join(self.session_dir, H["start_folder"])
        for i in range(1, H["fallback_tries"] + 1):
            cand = base if i == 1 else f"{base}_{i}"
            try:
                self.seg = self._new_segment(cand)
            except OSError:
                continue
            emit(ev="error", text=f"could not open {wanted}: {exc!r}; writing to {cand} instead", fallback=cand)
            emit(ev="segment_open", folder=cand, fallback=True)
            return cand
        emit(ev="error", text=f"could not open {wanted}: {exc!r}; no fallback folder could be opened either")
        return None

    # -- the commands ------------------------------------------------------------------------------------------------------
    def status(self):
        names = list(emg_config.MUSCLES)
        rms, alive = {}, {}
        data = np.vstack(self.ring) if self.ring else np.empty((0, 2 * len(names)))
        for j, key in enumerate(names):
            if len(data) == 0:
                rms[key], alive[key] = 0.0, False
                continue
            pos, neg = data[:, 2 * j], data[:, 2 * j + 1]
            nan_share = float(np.mean(np.isnan(pos) | np.isnan(neg)))
            diff = pos - neg
            good = diff[~np.isnan(diff)]
            r = float(np.sqrt(np.mean(good ** 2))) if len(good) else 0.0
            rms[key] = round(r, 3)
            alive[key] = bool(r >= settings.LAMP["emg_alive_uv"] and nan_share <= settings.LAMP["emg_nan_share"])
        emit(ev="status", alive=alive, rms_uv=rms, samples=int(self.ring_n), chips=len(self.ring_chips),
             device=self.emg.device_name if self.emg is not None else "")

    def handle(self, msg):
        cmd = msg.get("cmd")
        if cmd == "quit":
            self.stop = True
        elif cmd == "segment":
            folder = msg.get("folder")           # read first: a bad command must not close the open segment
            if not isinstance(folder, str) or not folder.strip():
                emit(ev="error", text="segment needs a folder",
                     kept=self.seg.folder if self.seg is not None else None)
                return
            if self.emg is None:
                emit(ev="error", text="the device is released: reopen first")
                return
            self.switch(folder)
        elif cmd == "status":
            self.pump()
            self.status()
        elif cmd == "release":
            self.drain()
            self.close_segment()
            self.close_devices()
            emit(ev="released")
        elif cmd == "reopen":
            folder = msg.get("folder")
            if folder is not None and (not isinstance(folder, str) or not folder.strip()):
                emit(ev="error", text="reopen: the folder must be a non-empty text",
                     kept=self.seg.folder if self.seg is not None else None)
                return
            if self.emg is None and not self.try_open():
                return
            got = self.switch(folder or H["start_folder"])
            if got is not None:
                emit(ev="reopened", folder=got)
        elif cmd == "fault":
            if not self.args.stand_in or self.emg is None:
                emit(ev="error", text="fault works on the stand-in only")
                return
            muscles = [msg["muscle"]] if msg.get("muscle") else list(emg_config.MUSCLES)
            for m in muscles:
                if msg.get("kind") == "flat":
                    self.emg.faults[m] = "flat"
                else:
                    self.emg.faults.pop(m, None)
        else:
            emit(ev="error", text=f"unknown command {cmd!r}")

    def read_stdin(self):
        try:
            for line in sys.stdin:
                line = line.strip()
                if line:
                    self.queue.put(line)
        except (OSError, ValueError):
            pass
        self.queue.put(None)                     # end of file is quit

    def run(self):
        threading.Thread(target=self.read_stdin, daemon=True).start()
        try:
            if self.try_open():
                self.switch(H["start_folder"])
            while not self.stop and not BROKEN["stdout"]:
                try:
                    line = self.queue.get(timeout=H["poll_s"])
                except queue.Empty:
                    try:
                        self.pump()
                    except Exception as exc:     # noqa: BLE001  pump has its own guards; this one is the last line
                        self.gate.say("pump", f"pump failed: {exc!r}")
                    continue
                if line is None:
                    break
                try:
                    self.handle(json.loads(line))
                except Exception as exc:         # noqa: BLE001  a bad line must not end the recording
                    emit(ev="error", text=f"bad command {line!r}: {exc!r}")
        finally:                                 # whatever ends the loop, the open segment is closed with its metadata
            try:
                self.drain()
            except Exception:                    # noqa: BLE001
                pass
            try:
                self.close_segment()
            finally:
                self.close_devices()
        return 0


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--session-dir", required=True)
    ap.add_argument("--stand-in", action="store_true")
    ap.add_argument("--prbs-epoch", type=float, default=None)
    ap.add_argument("--port", default=H["port"])
    ap.add_argument("--rate", type=int, default=H["rate_hz"])
    args = ap.parse_args(argv)
    if not args.stand_in and os.environ.get(settings.TEST_GUARD_ENV):
        emit(ev="error", text="refused: the real Porti7 and sync board are never opened under the tests (%s is set)"
                              % settings.TEST_GUARD_ENV)
        return 2                                 # refused before anything was opened
    return Helper(args).run()


if __name__ == "__main__":
    sys.exit(main())
