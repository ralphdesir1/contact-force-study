"""The beat: one tick a stroke, heard from the laptop's speaker. It runs in its own process so the screen drawing can
never make it late, and it logs every tick's planned and actual time (perf_counter seconds) to beats.csv.
Every number is in settings.py (BEAT_TONES, BEAT_SPIN_LEAD_S, BEAT_WAV)."""
from __future__ import annotations

import csv
import io
import itertools
import math
import os
import struct
import time
import wave

import settings


def beat_times(t_b, timing, count_only=False):
    """(time, kind, n) for one round. Count-in ticks at t_b + i*period (n 1..n_count), one stroke tick per stroke from
    t_b + n_count*period (n 1..n1+n2), the end tone at t_b + length_s. count_only gives the count-in alone (free job)."""
    p = timing.period_s
    rows = [(t_b + i * p, "count", i + 1) for i in range(timing.n_count)]
    if count_only:
        return rows
    for k in range(timing.n1 + timing.n2):
        rows.append((t_b + (timing.n_count + k) * p, "tick", k + 1))
    rows.append((t_b + timing.length_s, "end", 1))
    return rows


def make_wav(freq_hz, ms, rate=None):
    """A RIFF WAVE, 16 bit mono, a sine with a short fade at both ends so it does not click."""
    rate = int(rate or settings.BEAT_WAV["rate_hz"])
    n = int(round(rate * ms / 1000.0))
    fade = max(1, min(n // 2, int(round(rate * settings.BEAT_WAV["fade_ms"] / 1000.0))))
    amp = settings.BEAT_WAV["amplitude"] * 32767.0
    frames = bytearray()
    for i in range(n):
        gain = min(1.0, i / fade, (n - 1 - i) / fade)
        frames += struct.pack("<h", int(amp * gain * math.sin(2.0 * math.pi * freq_hz * i / rate)))
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(bytes(frames))
    return buf.getvalue()


def _idle_priority():
    """Idle class, the same call as the build's loop.set_priority(True); the stand-in and the tests share the laptop."""
    try:
        import ctypes
        from ctypes import wintypes
        k = ctypes.WinDLL("kernel32", use_last_error=True)
        k.GetCurrentProcess.restype = wintypes.HANDLE
        k.SetPriorityClass.argtypes = [wintypes.HANDLE, wintypes.DWORD]
        k.SetPriorityClass.restype = wintypes.BOOL
        k.SetPriorityClass(k.GetCurrentProcess(), 0x00000040)       # IDLE_PRIORITY_CLASS
    except Exception:
        pass


def open_new(path):
    """path opened new ("x"), else the first of path_2, path_3, ... that is not there: a recorded file is never written
    over (the final review's M2; the program picks a free name first and logs it, this only covers a race)."""
    from store import numbered
    folder, name = os.path.split(str(path))
    for k in itertools.count(1):
        try:
            return open(os.path.join(folder, numbered(name, k)), "x", newline="")
        except FileExistsError:
            continue


def run_beat(t_b, timing, out_csv, sound, stop, count_only=False):
    """Process target. timing is dataclasses.asdict(RoundTiming). For each time: wait (the stop event can end it) until
    BEAT_SPIN_LEAD_S before, spin to the time, play when sound, log planned_s, played_s, kind, n. Idle priority when
    not sound. When stop is set, log "stopped" and end. out_csv is opened new: one there already stays as it is."""
    if not sound:
        _idle_priority()
    rows = beat_times(t_b, settings.RoundTiming(**timing), count_only)
    wavs = {}
    if sound:
        import winsound
        wavs = {kind: make_wav(f, ms) for kind, (f, ms) in settings.BEAT_TONES.items()}
    perf = time.perf_counter
    lead = settings.BEAT_SPIN_LEAD_S
    with open_new(out_csv) as f:
        w = csv.writer(f)
        w.writerow(["planned_s", "played_s", "kind", "n"])
        f.flush()
        for planned, kind, n in rows:
            wait = planned - lead - perf()
            if wait > 0 and stop.wait(wait):
                break
            if stop.is_set():
                break
            while perf() < planned:
                pass
            played = perf()
            if sound:
                winsound.PlaySound(wavs[kind], winsound.SND_MEMORY)
            w.writerow(["%.6f" % planned, "%.6f" % played, kind, n])
            f.flush()
        else:
            return
        w.writerow(["%.6f" % perf(), "%.6f" % perf(), "stopped", 0])
        f.flush()
