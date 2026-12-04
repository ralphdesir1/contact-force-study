#!/usr/bin/env python
"""
signal_check.py - step 2.9 of the session protocol: does every muscle give a good signal?

Double-click protocol/tools/signal_check.bat. It shows what to say and do, one step at a time, measures, and says OK or
what to fix. Everything it measures is recorded like any other EMG recording. To rehearse at home without the Porti7:
protocol/tools/signal_check_PRACTICE.bat.

What it checks:
  Relaxed:  each pair quiet (under cfg.REST_FLOOR_WARN_UV), not flat, connected, no mains hum.
  Moving:   SENIAM's "testing of the connection": a gentle clinical test per muscle. The muscle must answer, at least
            BURST_TIMES its resting level, and more than the other two, or the leads may be swapped.

The lines to say and the numbers are all at the top of this file. The numbers marked GUESS are to be set in the pilot.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
import textwrap
import time

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)
import emg_config as cfg    # noqa: E402
import emg_live             # noqa: E402
import emg_process as ep    # noqa: E402

# ---- the numbers ----------------------------------------------------------------------------------------------------
REST_S = 5.0                # s of relaxed arm measured, GUESS
PUSH_S = 3.0                # s measured while the muscle pushes, GUESS
FLAT_UV = 1.0               # uV, below this a pair has no signal at all, GUESS
BURST_TIMES = 3.0           # the push must reach this many times rest (mvc_reference.py's "no clear contraction" line)
HUM_SHARE = 0.5             # a 50 Hz part over this share of the signal is mains hum, GUESS
BAR_FULL_UV = 300.0         # uV at a full bar on the screen
KEY_PAUSE_S = 0.6           # s after a question appears in which keys do nothing, so a double press, a held key, or a key
                            # pressed during a measurement cannot answer it (Ralph, 6 November: Enter skipped steps)
CLEAR_SCREEN = True         # every step starts on a clean screen
HEADER = ""                 # the line at the top of every step
asking = ()                 # the keys that count right now

# ---- the words ------------------------------------------------------------------------------------------------------
NAME = {"AD": "Front of shoulder", "BB": "Biceps", "TB": "Triceps"}
SHORT = {"AD": "Shoulder", "BB": "Biceps", "TB": "Triceps"}
INPUTS = {"AD": "1 and 2", "BB": "3 and 4", "TB": "5 and 6"}
REST_SAY = "Let your arm rest on the table and relax it completely. Don't move for a few seconds."
PUSH = {    # SENIAM's clinical test of each muscle, gently
    "AD": ("Let your arm hang down. Now lift it a little forward and out to the side, and keep it there "
           "while I press gently on your upper arm.",
           "Put your hand on the front of their upper arm, a little to the inside, just above the elbow. Press gently "
           "down and a little backward."),       # SENIAM: the antero-medial surface, toward adduction and slight
           #                                       extension (seniam.org/deltoideusanterior.html; pilot, 12 November)
    "BB": ("Bend your elbow to a right angle with your palm up. Now pull up against my hand, gently.",
           "Put your hand on their forearm, near the wrist. Press gently down."),
    "TB": ("Keep your elbow bent at a right angle, palm down. Now push down against my hand, gently.",
           "Put your hand under their forearm, near the wrist. Hold it up gently."),
}
RELAX_SAY = "And relax. Thank you."
FIX = {
    "loose": ("Not connected", "Check both snaps on this muscle, then that both leads are pushed in at ports {ports}."),
    "flat":  ("No signal at all", "Check both leads are in ports {ports}. Check the two electrodes do not touch."),
    "noisy": ("Too noisy while relaxed", "Ask them to let the arm rest heavily. Press the edges of both electrodes. "
              "Still noisy: take them off, clean the skin again with alcohol (step 2.5), use new electrodes."),
    "hum":   ("Mains hum (50 Hz)", "Check the ground electrode on the wrist and the green lead in GND. "
              "Move phones and chargers away from the leads."),
    "weak":  ("Did not answer", "Ask for a little more, and check your hand is on the right spot. Still nothing: "
              "check the snaps and ports {ports}."),
    "other": ("Another muscle answered more", "The leads may be swapped: check that this muscle's leads are in ports "
              "{ports}. If they are right, the other muscle just helped: press S to accept."),
}
GREEN, RED, BOLD, YELLOW, OFF = "\033[92m", "\033[91m", "\033[1m", "\033[93m", "\033[0m"


# ---- the checks: plain functions, no screen, no device --------------------------------------------------------------
def pair(data, key):
    """The muscle's signal: proximal minus distal channel, uV."""
    pos, neg, _ = cfg.MUSCLES[key]
    return data[:, pos] - data[:, neg]


def band(x, fs):
    """The band-pass of the analysis, so these numbers mean the same as the analysis' numbers. (signal, NaN count)"""
    x = np.asarray(x, dtype=np.float64)
    n_bad = int((~np.isfinite(x)).sum())
    if n_bad == len(x):
        return np.zeros(len(x)), n_bad
    filled, _ = ep.interpolate_nan(x)
    return ep.bandpass(filled, fs), n_bad


def rms(y):
    return float(np.sqrt(np.mean(np.square(y)))) if len(y) else 0.0


def hum_part(y, fs):
    """uV rms of the 49 to 51 Hz part of a signal."""
    spec = np.fft.rfft(y)
    freq = np.fft.rfftfreq(len(y), 1.0 / fs)
    return float(np.sqrt(2.0 * np.sum(np.abs(spec[np.abs(freq - 50.0) <= 1.0]) ** 2)) / len(y))


def check_rest(data, fs):
    """One entry per muscle: rms (uV), hum (uV), problem (None or a key of FIX)."""
    out = {}
    for key in cfg.MUSCLES:
        y, n_bad = band(pair(data, key), fs)
        level, hum = rms(y), hum_part(y, fs)
        if n_bad:
            problem = "loose"
        elif level < FLAT_UV:
            problem = "flat"
        elif hum > HUM_SHARE * level:
            problem = "hum"
        elif level >= cfg.REST_FLOOR_WARN_UV:
            problem = "noisy"
        else:
            problem = None
        out[key] = {"rms_uv": level, "hum_uv": hum, "nan": n_bad, "problem": problem}
    return out


def check_push(data, fs, key, rest):
    """Did this muscle answer? peak_uv: the highest 500 ms RMS of each muscle, as the MVC reference is taken."""
    peak = {}
    for k in cfg.MUSCLES:
        y, _ = band(pair(data, k), fs)
        peak[k] = float(ep.rms_envelope(y, fs)[1].max())
    times = {k: peak[k] / max(rest[k]["rms_uv"], FLAT_UV) for k in peak}
    best = max(times, key=times.get)
    if best != key and times[best] >= BURST_TIMES:
        problem = "other"
    elif times[key] < BURST_TIMES:
        problem = "weak"
    else:
        problem = None
    return {"muscle": key, "peak_uv": peak, "times_rest": times, "problem": problem}


# ---- the screen ------------------------------------------------------------------------------------------------------
def read_key():
    """The key being pressed, or None: "enter" or a lower-case letter."""
    import msvcrt
    if not msvcrt.kbhit():
        return None
    ch = msvcrt.getwch()
    if ch in ("\x00", "\xe0"):                       # arrow and function keys come in two parts
        msvcrt.getwch()
        return None
    if ch == "\x03":
        raise KeyboardInterrupt
    return "enter" if ch == "\r" else ch.lower()


def write(label, text, colour=""):
    width = 74
    lines = textwrap.wrap(text, width) or [""]
    for i, line in enumerate(lines):
        print(f"  {colour}{label if i == 0 else ' ' * len(label)}  {line}{OFF if colour else ''}")


def enter_held():
    """True while the Enter key is physically down: a held key must not answer the next question."""
    try:
        import ctypes
        return bool(ctypes.windll.user32.GetAsyncKeyState(0x0D) & 0x8000)
    except Exception:                                 # noqa: BLE001
        return False


def clear():
    if CLEAR_SCREEN:
        os.system("cls")


def heading(number, total, title):
    """A clean screen with one step on it."""
    clear()
    print(f"{BOLD}{'=' * 78}\n  {HEADER}\n{'=' * 78}{OFF}\n")
    print(f"  {BOLD}Step {number} of {total}:  {title}{OFF}\n")


def ask(text):
    """What to press now, so it cannot be missed."""
    print(f"\n  {YELLOW}{BOLD}>>> {text}{OFF}", flush=True)


def bars(src):
    """One line, redrawn in place: how loud each muscle is right now."""
    data = src.last(0.5)
    if len(data) < int(0.25 * src.fs):
        return
    parts = []
    for key in cfg.MUSCLES:
        y, _ = band(pair(data, key), src.fs)
        level = rms(y)
        filled = int(min(level / BAR_FULL_UV, 1.0) * 10)
        parts.append(f"{SHORT[key]:<9}{chr(35) * filled:<10}{level:4.0f}")
    print("\r  " + " | ".join(parts) + " uV", end="", flush=True)


def wait(src, allowed, keys, live=True):
    """Keep recording and show the bars until one of the allowed keys is pressed. Whatever was typed before the question
    appeared, and in its first moment, is thrown away."""
    global asking
    asking = allowed
    opens = time.time() + KEY_PAUSE_S
    released = False            # Enter seen up after the question opened: a press from then on is a new one (pilot,
    shown = 0.0                 # 12 November: a tap is read within 10 ms, while still down, and was thrown away)
    while True:
        time.sleep(0.01)
        src.pump()
        if live and time.time() - shown > 0.2:
            bars(src)
            shown = time.time()
        now = time.time()
        if now >= opens and not enter_held():
            released = True
        k = keys()
        if k in allowed and now >= opens and (k != "enter" or released):
            print()
            return k


def measure(src, seconds):
    """Keep recording for this long, showing the bars; returns those seconds of raw data."""
    t_end = time.time() + seconds
    shown = 0.0
    while time.time() < t_end:
        src.pump()
        if time.time() - shown > 0.2:
            bars(src)
            shown = time.time()
        time.sleep(0.01)
    src.pump()
    print()
    return src.last(seconds)


# ---- the steps -------------------------------------------------------------------------------------------------------
def show_problem(key, problem):
    title, fix = FIX[problem]
    write("FIX", f"{NAME[key]}: {title}.", RED)
    write("DO ", fix.format(ports=INPUTS[key]))


def step_rest(src, keys, n, total):
    """Measure until every muscle is quiet, or the person at the laptop accepts it. Returns the last result."""
    while True:
        heading(n, total, "RELAXED")
        write("SAY", f'"{REST_SAY}"')
        ask("Press Enter when the arm is relaxed.")
        wait(src, ("enter",), keys)
        print(f"  Measuring for {REST_S:.0f} seconds. Stay still.")
        result = check_rest(measure(src, REST_S), src.fs)
        for key, r in result.items():
            ok = r["problem"] is None
            text = f"{r['rms_uv']:5.1f} uV  " + ("OK" if ok else FIX[r["problem"]][0].upper())
            print(f"  {GREEN if ok else RED}{NAME[key]:<20}{text}{OFF}")
        bad = [k for k, r in result.items() if r["problem"]]
        if not bad:
            ask("All quiet. Press Enter for the next step.")
            wait(src, ("enter",), keys, live=False)
            return result
        for key in bad:
            show_problem(key, result[key]["problem"])
        ask("Fix it, then press Enter to measure again. Or S to accept it as it is and write it down.")
        if wait(src, ("enter", "s"), keys, live=False) == "s":
            return result


def step_push(src, keys, key, rest, n, total):
    say, do = PUSH[key]
    while True:
        heading(n, total, NAME[key].upper())
        write("DO ", do)
        write("SAY", f'"{say}"')
        ask("Press Enter when they are pushing.")
        wait(src, ("enter",), keys)
        print(f"  Measuring for {PUSH_S:.0f} seconds. They keep pushing.")
        src.tense(key)
        data = measure(src, PUSH_S)
        src.tense(None)
        result = check_push(data, src.fs, key, rest)
        write("SAY", f'"{RELAX_SAY}"')
        peak, times = result["peak_uv"][key], result["times_rest"][key]
        if result["problem"] is None:
            print(f"  {GREEN}{NAME[key]:<20}{peak:5.0f} uV, {times:.0f} x resting level  OK{OFF}")
            ask("Press Enter for the next step.")
            wait(src, ("enter",), keys, live=False)
            return result
        show_problem(key, result["problem"])
        for k in cfg.MUSCLES:
            print(f"    {NAME[k]:<20}{result['peak_uv'][k]:5.0f} uV, {result['times_rest'][k]:.0f} x resting level")
        ask("Press Enter to try again. Or S to accept it as it is and write it down.")
        if wait(src, ("enter", "s"), keys, live=False) == "s":
            return result


def summary(code, rest, pushes):
    bad = [k for k in cfg.MUSCLES if rest[k]["problem"]] + [p["muscle"] for p in pushes if p["problem"]]
    lines = [f"Signal check {code}, {time.strftime('%Y-%m-%d %H:%M')}"]
    for p in pushes:
        k = p["muscle"]
        lines.append(f"{NAME[k]:<20} relaxed {rest[k]['rms_uv']:5.1f} uV   pushing {p['peak_uv'][k]:5.0f} uV   "
                     f"{p['times_rest'][k]:4.0f} x   " + ("OK" if k not in bad else "NOT OK"))
    lines.append("ALL OK." if not bad else "NOT ALL OK: " + ", ".join(sorted({NAME[k] for k in bad})) + ".")
    return lines, not bad


def run(code, src, keys=read_key):
    """The whole check. Returns True if every muscle passed."""
    global HEADER
    HEADER = f"SIGNAL CHECK   {code}" + ("   (PRACTICE: made-up signals)" if getattr(src, "practice", False) else "")
    total = 1 + len(cfg.MUSCLES)
    rest = step_rest(src, keys, 1, total)
    pushes = [step_push(src, keys, key, rest, i + 2, total) for i, key in enumerate(cfg.MUSCLES)]
    lines, ok = summary(code, rest, pushes)
    clear()
    print(f"{BOLD}{'=' * 78}{OFF}")
    for line in lines:
        print(f"  {line}")
    print(f"{BOLD}{'=' * 78}{OFF}")
    write("   ", "Write the three lines on the session sheet (step 2.9)." +
          (" Next: step 3, the MVC." if ok else " Decide before going on: fix it, or write down why not."),
          GREEN if ok else RED)
    print(f"\n  Saved in {src.folder}")
    with open(src.folder / "signal_check.txt", "w") as f:
        f.write("\n".join(lines) + "\n")
    with open(src.folder / "signal_check.json", "w") as f:
        json.dump({"participant": code, "rest": rest, "pushes": pushes, "all_ok": ok,
                   "config": cfg.config_snapshot()}, f, indent=2)
    return ok


STUDY_CODES = r"P\d\d|PILOT\d|REH\d"     # study/ORDER_TABLE.csv: P01 to P12, PILOT1 to 4, REH1 to 4 (Ralph, 12 November)


def ask_code():
    while True:
        code = input("  Participant code, like P07, PILOT1 or REH1, then Enter: ").strip().upper()
        if re.fullmatch(STUDY_CODES, code):
            return code
        print("  A code like P07, PILOT1 or REH1, please.")


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--participant", help="code like P07; asked for if left out")
    ap.add_argument("--practice", action="store_true", help="made-up signals, no Porti7, saved to a temporary folder")
    ap.add_argument("--bad", choices=("noisy", "loose", "flat", "hum", "swap"), help="practice: see what a problem looks like")
    args = ap.parse_args(argv)
    os.system("")                                     # lets the Windows console show the colours
    print(f"\n{BOLD}{'=' * 78}\n  SIGNAL CHECK   step 2.9" + ("   (PRACTICE: made-up signals)" if args.practice else "") +
          f"\n{'=' * 78}{OFF}")
    code = (args.participant or ask_code()).upper()
    fault = None
    if args.bad:
        fault = ("swap", "BB", "TB") if args.bad == "swap" else (args.bad, "BB")
    print("  Starting the EMG ...")
    try:
        src = emg_live.open_source(f"{code}_check", practice=args.practice, fault=fault)
    except emg_live.Problem as problem:
        print(f"\n{RED}{problem}{OFF}")
        return 1
    try:
        return 0 if run(code, src) else 2
    finally:
        src.close()


if __name__ == "__main__":
    sys.exit(main())
