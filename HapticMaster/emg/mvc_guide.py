#!/usr/bin/env python
"""
mvc_guide.py - step 3 of the session protocol: the maximum contractions, one step at a time.

Double-click protocol/tools/mvc_guide.bat. The laptop shows what to do and, at the right moment, what to say. The TV shows the
count and a live bar of the muscle being tested. One EMG recording runs for the whole MVC, and every attempt gets a line in
mvc_attempts.csv next to it, so nothing has to be started or stopped between attempts.

To rehearse at home, without the Porti7: protocol/tools/mvc_guide_PRACTICE.bat.

Keys on the laptop:   Enter go on    Y or N "Was that your maximum?"    X stop this test at once

The words and the numbers are at the top of this file and match section 3 of protocol/SESSION_PROTOCOL.md.
The reference per muscle is made afterwards from the raw recording: mvc_reference.py --session <folder>.
"""
from __future__ import annotations

import argparse
import csv
import json
import os
import sys
import time
from dataclasses import dataclass

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)
import emg_config as cfg    # noqa: E402
import emg_live             # noqa: E402
import emg_process as ep    # noqa: E402
import signal_check as sc   # noqa: E402
import tv_panel             # noqa: E402

# ---- the numbers ----------------------------------------------------------------------------------------------------
ATTEMPTS = 3                # attempts per test (Schwartz 2017: three; the evidence note: two or three). Always three:
#                             a "no" to "Was that your maximum?" is recorded, and since 13 November no longer adds a
#                             fourth (Ralph, after the pilot: people who want another go say "no"; three are enough)
REST_S = 60.0               # s after each attempt (Ralph, 6 November)
LAST_REST_S = 120.0         # s after the last attempt (Ralph, 6 November)
WEAKER_LINE = 0.8           # the third attempt under this share of the first is flagged: lengthen the rest. GUESS
BAR_FLOOR_UV = 300.0        # uV at a full bar before there is a best to scale to. GUESS
BAR_ROOM = 1.3              # the bar's end sits this far above the best, so there is room to beat it. GUESS
PRACTICE_STRENGTH = 3.0     # practice only: how much harder than the signal check the made-up person pushes

# ---- the words ------------------------------------------------------------------------------------------------------
CUES = ((0.0, "Ready?"), (1.0, "Three."), (2.0, "Two."), (3.0, "One."), (4.0, "Go!"),
        (5.5, "Harder, harder, harder."), (7.5, "Keep going, keep going."), (10.0, "And relax."))   # s after Enter
GO, RELAX = "Go!", "And relax."     # 6 s between them: build up 2 s, hold 4 s
COUNT_ON_TV = {"Ready?": "Ready", "Three.": "3", "Two.": "2", "One.": "1"}
BEFORE = ("In a moment you push as hard as you can. Build up over two seconds, then keep going until I say relax. "
          "Keep your back against the chair. If anything hurts, stop at once.")
ASK_MAX = "Was that your maximum?"
REST_SAY = "Rest now for one minute. You can shake your arm out."
LAST_SAY = "Thank you. That was the hardest part. Now rest for two minutes."
STOP_SAY = "Okay, relax. Are you all right?"


@dataclass(frozen=True)
class Test:
    letter: str
    muscle: str             # the muscle this test is for
    title: str
    do: str                 # how to set up
    say: str                # the position, in words


TESTS = (
    Test("A", "AD", "FRONT OF SHOULDER, ARM OUT TO THE SIDE",
         "Loop around the chair's column, under the seat. Over the towel, two fingers above the elbow. "
         "Set the length so the straight arm stops level, out to the side, palm down. The ratchet fixes the length only.",
         "Lift your straight arm out to the side until it is level, palm down."),
    Test("B", "BB", "BICEPS",
         "Move the loop's bottom to the base arm in front, next to its glide. Over the towel on the forearm, two to three "
         "fingers above the wrist, off the ground electrode. Set the length so the elbow stays at a right angle, upper arm by "
         "the side.",
         "Keep your upper arm by your side, elbow at a right angle, palm up."),
    Test("C", "AD", "FRONT OF SHOULDER, ARM FORWARD AND UP",
         "Loop's bottom back around the column, under the seat. Over the towel, two fingers above the elbow. Set the length "
         "so the straight arm stops 35 degrees above level, forward: the hand about level with the top of the head, thumb up.",
         "Lift your straight arm forward and up, a bit above level, to here, thumb up."),
    Test("D", "TB", "TRICEPS",
         "Arm out of the strap. Move the chair to the table. They sit so the elbow is by the side, at a right angle, with "
         "the palm flat on the table.",
         "Keep your upper arm by your side, elbow at a right angle, and put your palm flat on the table."),
)
COLUMNS = ["participant", "test", "muscle", "attempt", "extra", "start_sample", "end_sample", "t_go", "t_relax", "answer"] + \
          [f"{k}_peak_uv" for k in cfg.MUSCLES]


def peaks(data, fs):
    """The highest 500 ms RMS of each muscle in these samples, as the MVC reference is taken. None if too short."""
    if len(data) < int(cfg.RMS_WINDOW_S * fs):
        return None
    return {k: float(ep.rms_envelope(sc.band(sc.pair(data, k), fs)[0], fs)[1].max()) for k in cfg.MUSCLES}


def weaker_notes(rows):
    """A line for each test whose third attempt fell clearly under its first."""
    notes = []
    for test in TESTS:
        done = [r for r in rows if r["test"] == test.letter and r["answer"] != "stopped"]
        if len(done) >= 3:
            key = f"{test.muscle}_peak_uv"
            if done[2][key] < WEAKER_LINE * done[0][key]:
                notes.append(f"Test {test.letter}: attempt 3 was {100 * done[2][key] / done[0][key]:.0f} % of attempt 1. "
                             "The rest may be too short: write it down.")
    return notes


def summary(code, rows):
    lines = [f"MVC {code}, {time.strftime('%Y-%m-%d %H:%M')}"]
    for test in TESTS:
        key = f"{test.muscle}_peak_uv"
        done = [r for r in rows if r["test"] == test.letter and r["answer"] != "stopped"]
        lines.append(f"Test {test.letter}  {sc.NAME[test.muscle]:<18} " + "  ".join(f"{r[key]:5.0f}" for r in done) + " uV"
                     + ("" if len(done) >= ATTEMPTS else f"   only {len(done)} done"))
    for k in cfg.MUSCLES:
        done = [r for r in rows if r["answer"] != "stopped"]
        if done:
            top = max(done, key=lambda r: r[f"{k}_peak_uv"])
            lines.append(f"Highest {sc.NAME[k]:<18} {top[f'{k}_peak_uv']:5.0f} uV   test {top['test']}, attempt {top['attempt']}")
    not_max = [f"{r['test']}{r['attempt']}" for r in rows if r["answer"] == "no"]
    stopped = [f"{r['test']}{r['attempt']}" for r in rows if r["answer"] == "stopped"]
    if not_max:
        lines.append("Not their maximum: " + ", ".join(not_max))
    if stopped:
        lines.append("Stopped: " + ", ".join(stopped))
    return lines + weaker_notes(rows)


class Guide:
    def __init__(self, code, src, panel, keys=sc.read_key, rest_s=REST_S, last_rest_s=LAST_REST_S):
        self.code, self.src, self.panel, self.read = code, src, panel, keys
        self.rest_s, self.last_rest_s = rest_s, last_rest_s
        self.asking = ()                              # the keys that count right now
        self.rows = []
        self.n = 1                                    # which test of the four
        self.best = {k: 0.0 for k in cfg.MUSCLES}
        self.f_rows = open(src.folder / "mvc_attempts.csv", "w", newline="")
        self.writer = csv.DictWriter(self.f_rows, fieldnames=COLUMNS)
        self.writer.writeheader()
        self.f_events = open(src.folder / "mvc_events.csv", "w", newline="")
        self.events = csv.writer(self.f_events)
        self.events.writerow(["t_pc", "sample", "event"])
        self.t_drawn = 0.0

    # ---- what every loop does ----------------------------------------------------------------------------------------
    def event(self, text):
        """Every step goes into mvc_events.csv with its time, at once."""
        self.events.writerow([f"{time.time():.3f}", self.src.samples, text])
        self.f_events.flush()

    def turn(self):
        """Keep recording, keep the TV alive."""
        self.src.pump()
        self.panel.tick()
        time.sleep(0.005)

    def key(self):
        """The key pressed now, if it is one that counts now."""
        k = self.read() or self.panel.key()
        return k if k in self.asking else None

    def wait(self, allowed):
        """Until one of these keys is pressed. Whatever was typed before, and in the first moment, is thrown away."""
        self.asking = allowed
        opens = time.time() + sc.KEY_PAUSE_S
        released = False        # as signal_check.wait: a held Enter waits for its release, a fresh tap counts at once
        while True:
            self.turn()
            now = time.time()
            if now >= opens and not sc.enter_held():
                released = True
            k = self.key()
            if k and now >= opens and (k != "enter" or released):
                print()
                self.event(f"key {k}")
                return k

    def level(self, key):
        """How loud this muscle is right now: the last 500 ms, band-passed as in the analysis."""
        data = self.src.last(cfg.RMS_WINDOW_S)
        return sc.rms(sc.band(sc.pair(data, key), self.src.fs)[0]) if len(data) > 0.25 * self.src.fs else 0.0

    def draw_push(self, test, small):
        """The TV during a push, ten times a second."""
        if time.time() - self.t_drawn < 0.1:
            return
        self.t_drawn = time.time()
        best = self.best[test.muscle]
        scale = max(BAR_FLOOR_UV, best * BAR_ROOM)
        self.panel.show("PUSH", small, bar=self.level(test.muscle) / scale, best=best / scale if best else None)

    # ---- one attempt -------------------------------------------------------------------------------------------------
    def attempt(self, test, number, total, extra):
        """From the count to "And relax". Returns the line for mvc_attempts.csv; its answer comes later, or is "stopped"."""
        small = f"Attempt {number} of {total}"
        sc.heading(self.n, len(TESTS), f"TEST {test.letter}, ATTEMPT {number} OF {total}: {test.title}")
        self.panel.show("Get ready", small)
        if number == 1:
            sc.write("DO ", test.do)
            sc.write("SAY", f'"{test.say}"')
            sc.write("SAY", f'"{BEFORE}"')
        sc.ask("Press Enter when they are ready: the count starts. Then say each line as it comes up. X stops this test.")
        if self.wait(("enter", "x")) == "x":
            now = self.src.samples
            return self.line(test, number, extra, now, now, time.time(), time.time(), "stopped")
        self.asking = ("x",)
        t0, i, start, t_go = time.time(), 0, None, None
        while True:
            self.turn()
            if self.key():                            # X: stop at once
                self.src.tense(None)
                self.event("stopped by X")
                now = self.src.samples
                return self.line(test, number, extra, now if start is None else start, now,
                                 time.time() if t_go is None else t_go, time.time(), "stopped")
            while i < len(CUES) and time.time() - t0 >= CUES[i][0]:
                cue = CUES[i][1]
                i += 1
                sc.write("SAY", f'"{cue}"')
                if cue == GO:
                    start, t_go = self.src.samples, time.time()
                    self.src.tense(test.muscle, PRACTICE_STRENGTH)
                    self.event(f"go {test.letter} {number}")
                elif cue == RELAX:
                    end, t_relax = self.src.samples, time.time()
                    self.src.tense(None)
                    self.event(f"relax {test.letter} {number}")
                    self.panel.show("RELAX", small)
                    return self.line(test, number, extra, start, end, t_go, t_relax, None)
                elif cue in COUNT_ON_TV:
                    self.panel.show(COUNT_ON_TV[cue], small)
            if start is not None:
                self.draw_push(test, small)

    def line(self, test, number, extra, start, end, t_go, t_relax, answer):
        self.src.pump()
        found = peaks(self.src.between(start, end), self.src.fs)
        row = {"participant": self.code, "test": test.letter, "muscle": test.muscle, "attempt": number, "extra": int(extra),
               "start_sample": start, "end_sample": end, "t_go": f"{t_go:.3f}", "t_relax": f"{t_relax:.3f}", "answer": answer}
        for k in cfg.MUSCLES:
            row[f"{k}_peak_uv"] = round(found[k], 1) if found else 0.0
        return row

    def keep(self, row):
        """Save the line, now that its answer is known."""
        self.rows.append(row)
        self.writer.writerow(row)
        self.f_rows.flush()
        if row["answer"] != "stopped":
            for k in cfg.MUSCLES:
                self.best[k] = max(self.best[k], row[f"{k}_peak_uv"])

    def rest(self, seconds, t_from, ask_max):
        """The rest timer, on the laptop and the TV. With ask_max it also takes Y or N, and returns "yes" or "no".
        Without it, Enter ends the rest early."""
        t_end = t_from + seconds
        answer, shown = None, None
        self.asking = ("y", "n") if ask_max else ("enter",)
        opens = time.time() + sc.KEY_PAUSE_S
        released = False        # as wait(): a held Enter waits for its release, a fresh tap counts at once
        while True:
            self.turn()
            if time.time() >= opens and not sc.enter_held():
                released = True
            left = max(t_end - time.time(), 0.0)
            if round(left) != shown:
                shown = round(left)
                self.panel.show(f"Rest {shown}", "seconds")
                hint = "press Y or N" if ask_max and answer is None else ""
                print(f"\r  Rest {shown:3d} s   {hint:<14}", end="", flush=True)
            k = self.key()
            if time.time() < opens or (k == "enter" and not released):
                k = None
            if k in ("y", "n"):
                answer = "yes" if k == "y" else "no"
                self.event(f"maximum {answer}")
                print(f"\n  Their answer: {answer}.\n")
                self.asking = ()
                sc.write("SAY", f'"{REST_SAY}"')
            if k == "enter" or (left <= 0 and (answer or not ask_max)):
                print()
                return answer

    # ---- one test ----------------------------------------------------------------------------------------------------
    def test(self, test, n, last):
        """All attempts of one test. Returns False if the MVC ends here."""
        self.n = n
        self.event(f"test {test.letter}")
        total, number = ATTEMPTS, 1
        while number <= total:
            row = self.attempt(test, number, total, extra=number > ATTEMPTS)
            if row["answer"] == "stopped":
                self.keep(row)
                self.panel.show("RELAX", "")
                sc.write("SAY", f'"{STOP_SAY}"', sc.RED)
                sc.ask("Press Enter to go on to the next test, or Q to end the MVC here. Write it down.")
                return self.wait(("enter", "q")) == "enter"
            print(f"  {sc.NAME[test.muscle]}: {row[f'{test.muscle}_peak_uv']:.0f} uV")
            sc.write("SAY", f'"{ASK_MAX}"')
            last_of_all = last and number == total    # the two-minute rest follows, so no 60 s here
            if last_of_all:
                sc.ask("Press Y or N.")
                row["answer"] = "yes" if self.wait(("y", "n")) == "y" else "no"
                self.event(f"maximum {row['answer']}")
            else:
                row["answer"] = self.rest(self.rest_s, float(row["t_relax"]), ask_max=True)
            self.keep(row)                            # a "no" is written down only: no extra attempt (Ralph, 13
            number += 1                               # November, after the pilot: three attempts are enough)
        return True

    def close(self):
        self.f_rows.close()
        self.f_events.close()


def run(code, src, panel, keys=sc.read_key, rest_s=REST_S, last_rest_s=LAST_REST_S):
    """The whole MVC. Returns the lines written to mvc_attempts.csv."""
    sc.HEADER = f"MVC   {code}" + ("   (PRACTICE: made-up signals)" if getattr(src, "practice", False) else "")
    g = Guide(code, src, panel, keys, rest_s, last_rest_s)
    try:
        for n, test in enumerate(TESTS, 1):
            if not g.test(test, n, last=n == len(TESTS)):
                break
        sc.clear()
        print(f"{sc.BOLD}{'=' * 78}\n  {sc.HEADER}\n{'=' * 78}{sc.OFF}\n")
        sc.write("SAY", f'"{LAST_SAY}"')
        sc.ask("The timer runs. Press Enter to end it early: the move to the robot counts as rest.")
        g.event("last rest")
        g.rest(last_rest_s, time.time(), ask_max=False)
        g.panel.show("Thank you", "")
    finally:
        g.close()
    lines = summary(code, g.rows)
    sc.clear()
    print(f"{sc.BOLD}{'=' * 78}{sc.OFF}")
    for line in lines:
        print(f"  {line}")
    print(f"{sc.BOLD}{'=' * 78}{sc.OFF}")
    sc.write("   ", "Write the Highest lines on the session sheet (step 3). Next: step 4, the chair.", sc.GREEN)
    print(f"\n  Saved in {src.folder}")
    with open(src.folder / "mvc_summary.txt", "w") as f:
        f.write("\n".join(lines) + "\n")
    with open(src.folder / "mvc_guide.json", "w") as f:
        json.dump({"participant": code, "attempts": ATTEMPTS, "rest_s": rest_s, "last_rest_s": last_rest_s,
                   "cues": CUES, "tests": [t.__dict__ for t in TESTS], "config": cfg.config_snapshot()}, f, indent=2)
    return g.rows


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--participant", help="code like P07; asked for if left out")
    ap.add_argument("--practice", action="store_true", help="made-up signals, no Porti7, saved to a temporary folder")
    ap.add_argument("--fast", action="store_true", help="practice: rests of 5 s")
    args = ap.parse_args(argv)
    os.system("")                                     # lets the Windows console show the colours
    print(f"\n{sc.BOLD}{'=' * 78}\n  MVC GUIDE   step 3" + ("   (PRACTICE: made-up signals)" if args.practice else "") +
          f"\n{'=' * 78}{sc.OFF}")
    code = (args.participant or sc.ask_code()).upper()
    print("  Starting the EMG ...")
    try:
        src = emg_live.open_source(f"{code}_MVC", practice=args.practice)
    except emg_live.Problem as problem:
        print(f"\n{sc.RED}{problem}{sc.OFF}")
        return 1
    panel = tv_panel.open_panel("MVC")
    fast = args.practice and args.fast
    try:
        run(code, src, panel, rest_s=5.0 if fast else REST_S, last_rest_s=5.0 if fast else LAST_REST_S)
        return 0
    finally:
        src.close()
        panel.close()


if __name__ == "__main__":
    sys.exit(main())
