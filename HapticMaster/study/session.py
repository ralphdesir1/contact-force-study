"""The session program's shell (PLAN section 3): one double-click per participant.

    python study/session.py CODE [--stand-in] [--sound] [--headless] [--auto] [--quick] [--one-of-each] [--skip]
                                 [--data-root PATH] [--approve-build] [--faults FILE] [--seed N]

It opens the laptop window (the Tk root: the laptop panel, which holds both keyboards) and the TV window (a Toplevel on
the other monitor, borderless, that never takes the focus; with no other monitor a normal window on the laptop), runs the
session engine every FRAME_MS, starts and watches the processes the engine asks for, and passes their events back. It
holds no logic of the session: that is the engine's (engine.py), which the tests drive alone.

The processes it starts, and how it watches each:
    round       one per round: round_proc.run_round, the build's loop with the round's steps (spawn, not a daemon), on a
                fresh Shared (never an older round's status). Every tick: the window's heartbeat, the loop's messages
                drained (fatal -> loop_fatal, saved -> round_saved with the header's end and stop_confirmed, a "shake"
                event -> shake, a "safe" event whose words are not U -> safe_stop, the LOG FULL text -> log_full, the
                process's own "loaded" -> its fingerprints, a beep -> the sound), the status (readings at the log's
                rows -> log_full) and the new ring rows to the engine. Its process ends before its loop finished: LOOP
                DIED, the program saves what the shared log holds (study_save_run, never over a save), then round_failed
                (and round_saved for the record). Up, not stopping and silent past LOOP_HUNG_S: LOOP HUNG, the save,
                then the process is ended, then round_failed. A second round's process never starts while an older one
                lives, nor a real round's while another program is connected to the robot (the start waits, said on the
                laptop). round.pid names the live one. U goes on every live round's key queue before the engine
    helper      the EMG and sync helper, all session (the EMG venv's Python at the robot, this Python on the stand-in):
                JSON lines both ways, a reader thread; asked for its status every HELPER_ASK_S (the laptop's dots, the
                start checks); its exit is an EMG fault on the laptop (it announces nothing when it dies), and the
                engine hears helper_gone, as for a helper that never started, so the lamps run after each save. No
                answer for HELPER_SILENT_S (HELPER_OPEN_S at its start, while it opens the Porti7): THE EMG HELPER DOES
                NOT ANSWER on the laptop, and the dots and the start checks no longer show its last answer
    beat        one per round (spawn): beat.run_beat; beat_stop sets its stop event; its death is logged and shown on
                the laptop, and the round goes on
    lamps       one per round: lamps.py as a subprocess; its one JSON line is the lamps event (no answer: a red result)
    zero check  hm_force_zero_check.py at the robot, never while a round's process lives, and a round's start waits
                while it runs (one program on the robot); skipped on the stand-in
    signal      in a pause (S): the helper lets the Porti7 go, emg/signal_check.py runs in its own console with the
    check       venv's Python, the helper opens it again; segments asked for meanwhile wait; signal_check_done always.
                While the Porti7 is let go (or a segment waits) the dots are empty and, outside the pause, the laptop
                says NO EMG IS BEING RECORDED; past SIGNAL_CHECK_MAX_S it asks to close the check's window (the program
                never closes it)

Red lines, on the laptop only, in the build's order (window.alarm): LOOP DIED, LOOP HUNG, THE ROBOT DID NOT CONFIRM THE
STOP, a fatal message of the loop, LOOP STOPPED, NO LINK TO THE ROBOT, A COMMAND WAS NOT TAKEN, CLICK THIS WINDOW; then
the shell's own (a start waiting for an older process or another program on the robot, CLOSING while the close waits
for the lift, the EMG helper or the beat stopped, an error of the program); then the engine's. While a robot line is up
in a round the TV shows "Please wait".

At start: refused (nothing started) for an unknown code, a build without the names the study swaps or a status field it
reads, too little disk, another session program running on the same data (LOCK_FILE in the data root, its pid and
creation time), the stand-in's switches at the robot, or --one-of-each or --skip with a participant code. If round.pid (or
helper.pid) names a live process, nothing starts until it has ended (the laptop names it, and what to do if it stays).
A session already in the folder is resumed (the engine then holds until N). The laptop is kept awake; the start checks
(mains power, disk, the helper opened, three pairs alive, sync chips, the TV found) show on the laptop at the checks
step, and the experimenter decides (Ralph's rule: the program never stops the experiment by itself).

The close (the close button's second press, Ctrl+C, the session's end): a round still on gets "end", then Esc once its
tool is clear of the pipe or after LIFT_TIMEOUT_S, as at a round's normal end, then it saves (the final review's M7).

Every number is in settings.py. Decision 1 of the reviews: Tk, the TV, matplotlib and the EMG modules are imported in
the functions that use them, never at the top, because every spawned process (the round, the beat) runs this file's top
again.
"""
from __future__ import annotations

import sys

sys.dont_write_bytecode = True          # first: the spawned processes run this file's top again, before their imports

import argparse  # noqa: E402
import csv  # noqa: E402
import dataclasses  # noqa: E402
import json  # noqa: E402
import math  # noqa: E402
import multiprocessing  # noqa: E402
import os  # noqa: E402
import queue  # noqa: E402
import shutil  # noqa: E402
import signal  # noqa: E402
import struct  # noqa: E402
import subprocess  # noqa: E402
import threading  # noqa: E402
import time  # noqa: E402
import traceback  # noqa: E402
from pathlib import Path  # noqa: E402

HERE = Path(__file__).resolve().parent                  # study/
HM = HERE.parent                                        # HapticMaster
BUILD = HM / "analysis_20261105_build"
EMG = HM / "emg"
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))
for _p in (BUILD, EMG):                                 # read only, after study, as the tests' conftest has them
    if str(_p) not in sys.path:
        sys.path.append(str(_p))

import settings as S  # noqa: E402  (plain numbers: light enough for every spawned process)

EXIT_OK, EXIT_REFUSED = 0, 2            # main's return code: the session ran; refused before anything started
CLICK = "CLICK THIS WINDOW: the keys do not reach it"
WAIT_TEXT = "The last round's process is still saving: waiting"
WAIT_HELPER = "The last session's EMG helper is still closing: waiting"
# the build's red lines (window.py alarm); "Esc closes." is left out: in the study Esc cancels R's question, and the
# engine's own line under it says what to do (R, N)
LOOP_DIED = "LOOP DIED: E-STOP if it still pushes."
LOOP_HUNG = "LOOP HUNG: E-STOP if it still pushes."
NOT_CONFIRMED = "THE ROBOT DID NOT CONFIRM THE STOP: E-STOP"
LOOP_STOPPED = "LOOP STOPPED: E-STOP if it still pushes"
NO_LINK = "NO LINK TO THE ROBOT: E-STOP"
NOT_TAKEN = "A COMMAND WAS NOT TAKEN: E-STOP if it pushes"
SAID = "THE ROBOT'S LOOP SAID: "        # the engine's line for a fatal message (engine._red): shown once, in its place
# the shell's own red lines about the EMG (review of Task 10, findings 2 and 3), the zero check and the close button
HELPER_SILENT = ("THE EMG HELPER DOES NOT ANSWER (nothing for %.0f s): EMG and sync may not be recorded, and its dots "
                 "are empty. If it stays: Q ends the session, and starting it again starts the helper again.")
NO_EMG_CHECK = ("NO EMG IS BEING RECORDED: the signal check holds the Porti7. The EMG goes on once the check's window "
                "is closed.")
NO_EMG_REOPEN = ("NO EMG IS BEING RECORDED: the Porti7 was not opened again after the signal check. In a pause S runs "
                 "the check again and opens it after; or Q ends the session, and starting it again opens it.")
SIGNAL_LONG = ("THE SIGNAL CHECK HAS BEEN OPEN %d MIN: finish it and close its window (the program never closes it). "
               "Until then the Porti7 stays with it.")
ZERO_WAIT = ("The zero check is still running: the next round starts once it has ended (one program at a time on the "
             "robot).")
CLOSE_AGAIN = ("To end the session: Q, then Y (a round ends safely first). The close button again closes the program "
               "now: a round still on ends safely and saves first; starting the same code again resumes the session.")
# the final review of 12 November: I3 (one program at a time), M5 (a restart's wait), M7 (the close waits for the lift)
LOCK_FILE = "session_program.lock"      # in the data root: the session program that runs there, its pid and creation
ROBOT_BUSY = ("ANOTHER PROGRAM IS CONNECTED TO THE ROBOT: %s. Close it: this round's robot loop starts once no other "
              "program talks to the robot (two programs on the robot at once are never safe).")
WAIT_HINT_HELPER = "If it stays, end it in Task Manager: process %s%s."
WAIT_HINT_ROUND = "If it stays: E-STOP if the robot still pushes, then end it in Task Manager: process %s%s."
CLOSING = ("CLOSING: a round is still on. Ask them to lift the tool off the pipe: its robot loop gets Esc once the tool "
           "is clear, or in %g s at the latest, then saves.")
STAND_IN_ONLY = (("quick", "--quick"), ("auto", "--auto"), ("headless", "--headless"), ("faults", "--faults"))
# switches for a run alone or a rehearsal, never a participant's session: one round of each kind; N as the skip key
ALONE_ONLY = (("one_of_each", "--one-of-each"), ("skip", "--skip"))
VENV_PYTHON = EMG / ".venv" / "Scripts" / "python.exe"
CREATE_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)
CREATE_NEW_CONSOLE = getattr(subprocess, "CREATE_NEW_CONSOLE", 0)
GB = 1024 ** 3                          # bytes in a GB, as Windows counts them
EPS = 1e-9                              # s: a float's rounding; a time counts as reached within it
SPECIAL_KEYS = {"space": "space", "Left": "left", "Right": "right", "Return": "enter", "KP_Enter": "enter",
                "Escape": "esc"}
# signal_check.py's exit codes (its main): 0 every muscle passed, 2 not all, anything else it could not run
SIGNAL_RESULT = {0: "all OK", 2: "NOT ALL OK: see the signal check's window and write it on the session sheet"}
CHECK_ORDER = ("hooks", "disk", "power", "awake", "tv", "helper", "pairs", "sync")

# the heavy modules, imported by _load() (decision 1)
np = engine = order = store = words = approvals = round_proc = tv = tv_panel = geometry = None
I = RING = LOOP_SILENT_S = None


def _load() -> None:
    global np, engine, order, store, words, approvals, round_proc, tv, tv_panel, geometry, I, RING, LOOP_SILENT_S
    if engine is not None:
        return
    import numpy as np_
    import approvals as approvals_
    import engine as engine_
    import geometry as geometry_
    import order as order_
    import round_proc as round_proc_
    import store as store_
    import tv as tv_
    import tv_panel as tv_panel_                         # emg/: other_monitor, never_take_focus, dpi_aware (read only)
    import words as words_
    from loop import I as I_, LOOP_SILENT_S as silent, RING as ring
    np, engine, order, store, words, approvals = np_, engine_, order_, store_, words_, approvals_
    round_proc, tv, tv_panel, geometry = round_proc_, tv_, tv_panel_, geometry_
    I, RING, LOOP_SILENT_S = I_, ring, silent


class Refused(Exception):
    """The program does not start: nothing was started and nothing was written but the console's line."""


class UnderTest(RuntimeError):
    """The tests are running (settings.TEST_GUARD_ENV, set by tests/conftest.py) and something real was asked for: the
    program without --stand-in, a window, the real EMG helper, a round that is not the stand-in's, the zero check on
    the robot or the signal check (a console window). Raised at once, before anything is made (controller ruling of
    11 November, after a test started the real program)."""


def under_test() -> bool:
    return bool(os.environ.get(S.TEST_GUARD_ENV))


def _guard(what: str) -> None:
    if under_test():
        raise UnderTest("%s never runs under the tests (%s is set)" % (what, S.TEST_GUARD_ENV))


# ---- the command line ---------------------------------------------------------------------------------------------
def parse_args(argv=None):
    ap = argparse.ArgumentParser(prog="session.py", description="The study's session program (PLAN section 3).")
    ap.add_argument("code", help="the participant's code: P01 to P12, PILOT1 to PILOT4, REH1 to REH4")
    ap.add_argument("--stand-in", action="store_true", help="no robot: the stand-in device, made-up EMG and sync")
    ap.add_argument("--sound", action="store_true", help="the stand-in plays the beat and the beeps (the robot always)")
    ap.add_argument("--headless", action="store_true", help="stand-in only: no window")
    ap.add_argument("--auto", action="store_true", help="stand-in only: a scripted participant and experimenter press")
    ap.add_argument("--quick", action="store_true", help="stand-in only: short rounds (settings.QUICK)")
    ap.add_argument("--one-of-each", action="store_true", help="one round of each kind (the first robot run)")
    ap.add_argument("--skip", action="store_true", help="a walk-through: N also ends a round's time or a rest at once, "
                                                        "and passes the 0 to 10 question and the TLX (never with a "
                                                        "participant code)")
    ap.add_argument("--data-root", default=None, help="where the session folder goes (experiments/study at the robot, "
                                                      "study/dry_runs on the stand-in)")
    ap.add_argument("--approve-build", action="store_true", help="ask to approve this controller and study version")
    ap.add_argument("--faults", default=None, help="stand-in only: a JSON list of [when, round_nr, action]")
    ap.add_argument("--seed", type=int, default=0, help="stand-in only: the scripted answers' random seed")
    return ap.parse_args(argv)


def refusal(args) -> str:
    """Why these switches cannot run, or "". The stand-in's switches never run at the robot: short rounds, a scripted
    person, no window (and so no U key), faults on purpose. --one-of-each (one round of each kind, the first robot run
    alone) never runs with a participant code, at the robot or on the stand-in (the final review's M1); nor does --skip
    (N also ends a round's time or a rest at once: a walk-through, the rehearsal of 12 November)."""
    alone = [flag for name, flag in ALONE_ONLY if getattr(args, name, False)]
    if alone:
        import order                                    # light: the order table only
        row = order.load_table().get(str(args.code).upper())
        if row is not None and row.kind not in ("pilot", "rehearsal"):
            return ("Refused: %s with %s, a participant code. One round of each kind (--one-of-each) is the first robot "
                    "run, alone, and N as the skip key (--skip) is for a walk-through: both with a REH or PILOT code "
                    "(REH1), never in a participant's session. Nothing was started." %
                    (", ".join(alone), str(args.code).upper()))
    if args.stand_in:
        return ""
    bad = [flag for name, flag in STAND_IN_ONLY if getattr(args, name, None)]
    if not bad:
        return ""
    return ("Refused: %s only with --stand-in. Short rounds, a scripted participant, no window (so no U key) and faults "
            "on purpose are for the stand-in, never at the robot. Nothing was started." % ", ".join(bad))


def main(argv=None) -> int:
    args = parse_args(argv)
    why = refusal(args)
    if why:
        print(why)
        return EXIT_REFUSED
    try:
        shell = Shell(args)
    except Refused as e:
        print(str(e))
        return EXIT_REFUSED
    code = shell.run()
    if shell.engine is not None and shell.engine.closed_refused:
        print("Session %s: %s, and the program closed; the session stays at its start checks. %s Its folder: %s" % (
            shell.code, shell.engine.close_what, shell.engine.close_words, shell.sdir))
    elif shell.engine is not None:
        print("Session %s: %s. Its folder: %s" % (shell.code, shell.engine.outcome, shell.sdir))
    return code


# ---- pure pieces (the tests call them) ---------------------------------------------------------------------------
def key_name(keysym, state=0) -> str | None:
    """A Tk keysym as the engine's key name: space, the arrows, Return and the keypad's Enter, Escape, letters and
    digits (the keypad's too). A key pressed with Ctrl or Alt (state: Tk's event.state) is not passed on, so Ctrl+C is
    not C; the build's window passed none either (matplotlib names them "ctrl+c", "alt+c", which its KEYMAP does not
    hold). Shift, Caps Lock and Num Lock do not matter. Anything else is not passed on."""
    try:
        mods = int(state or 0)
    except (TypeError, ValueError):                     # not a number: no modifier known
        mods = 0
    if mods & (S.TK_KEY_MODIFIERS["ctrl"] | S.TK_KEY_MODIFIERS["alt"]):
        return None
    s = str(keysym or "")
    if s in SPECIAL_KEYS:
        return SPECIAL_KEYS[s]
    if len(s) == 1 and s.isascii() and s.isalnum():
        return s.lower()
    if s.startswith("KP_") and len(s) == 4 and s[3].isdigit():
        return s[3]
    return None


def loop_hung(st, quiet_s: float) -> bool:
    """window.loop_hung: up, not stopping, not finished, and no beat for longer than the slowest stop. The save comes
    after `stopped` and the set-up has its own timeouts, so neither counts."""
    _load()
    return bool(st[I["ready"]] > 0 and not st[I["stopped"]] > 0 and not st[I["finished"]] > 0
                and quiet_s > S.LOOP_HUNG_S)


def red_lines(st, *, alive: bool, hung: bool, quiet_s: float, beat_seen: bool, fatal: str,
              focus_lost: bool) -> list:
    """The shell's red lines for the current round's status, worst first, in the order of the build's window.alarm()
    (which shows the first only; the laptop has room for all). A loop that died or hung shows none of the three lines
    of a running loop under it. Each line once."""
    _load()
    out = []
    if st is not None:
        finished = st[I["finished"]] > 0
        if not alive and not finished and not hung:
            out.append(LOOP_DIED)
        if hung and not finished:
            out.append(LOOP_HUNG)
        if st[I["unconfirmed"]] > 0:
            out.append(NOT_CONFIRMED)
        if fatal:
            out.append(str(fatal))
        if alive and not hung and st[I["ready"]] > 0 and not st[I["stopped"]] > 0:
            if beat_seen and quiet_s > LOOP_SILENT_S:
                out.append(LOOP_STOPPED)
            if st[I["missed"]] > S.NO_REPLY_RED:
                out.append(NO_LINK)
            if not st[I["link_ok"]] > 0:
                out.append(NOT_TAKEN)
    if focus_lost:
        out.append(CLICK)
    lines = []
    for line in out:
        if line not in lines:
            lines.append(line)
    return lines


def tv_for(view, state: str, robot_red: bool):
    """The TV's view: "Please wait" while a robot line is up in a round (the red line itself is the laptop's)."""
    _load()
    if robot_red and state in engine.PIPE_STATES:
        return tv.TvView(screen="wait")
    return view


def tv_placement(monitor, screen) -> dict:
    """Where the TV window goes: full screen and borderless on the other monitor (left, top, width, height), or with no
    other monitor a normal 16:9 window on the laptop's screen (width, height)."""
    if monitor is not None:
        x, y, w, h = monitor
        return {"borderless": True, "geometry": "%dx%d+%d+%d" % (w, h, x, y), "on_tv": True}
    sw, sh = screen
    p = S.TV_ON_LAPTOP
    w = round(p["w"] * sw)
    return {"borderless": False, "geometry": "%dx%d+%d+%d" % (w, round(w * p["h_per_w"]), round(p["x"] * sw),
                                                              round(p["y"] * sh)), "on_tv": False}


def fit_tv_figure(fig, width_px, height_px) -> bool:
    """The TV's figure takes the size of the widget it is drawn in, pixel for pixel, whatever its dpi; True when that
    changed it. matplotlib's Tk canvas multiplies the figure's dpi by Tk's scaling once its widget is mapped (this
    laptop at 225 %: 100 to 225 dpi, the inches kept) and asks Tk for a widget that much bigger. The TV's window has a
    fixed size, so its widget stays as it is, no resize follows, and the figure stayed 2.25 times the TV: 4320 x 2430 px
    drawn and its top left 1920 x 1080 shown, so the pipe (the right half) was off the screen and the text column was
    1987 px wide (the rehearsal of 12 November; measured on this laptop the same day). The TV's layout is in shares of
    the figure's pixels (tv.py), so only the pixels count. A widget not drawn yet (1 x 1) is left alone."""
    w, h = int(width_px), int(height_px)
    if w <= 1 or h <= 1:
        return False
    if (round(fig.bbox.width), round(fig.bbox.height)) == (w, h):
        return False
    fig.set_size_inches(w / fig.dpi, h / fig.dpi, forward=False)
    return True


def apply_tv_placement(top, placement: dict, never_take_focus) -> bool:
    """Puts the TV's Toplevel where tv_placement says, and makes it a window that is never activated, so the keys stay
    in the laptop window (emg/tv_panel.never_take_focus), on the TV or on the laptop. Returns whether that took."""
    if placement["borderless"]:
        top.overrideredirect(True)
    top.geometry(placement["geometry"])
    top.update_idletasks()
    try:
        never_take_focus(top)
        return True
    except Exception:                                    # the focus check (CLICK THIS WINDOW) still tells
        return False


def _kernel32():
    import ctypes
    from ctypes import wintypes
    k = ctypes.WinDLL("kernel32", use_last_error=True)
    k.OpenProcess.restype = wintypes.HANDLE
    k.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
    k.GetExitCodeProcess.argtypes = [wintypes.HANDLE, ctypes.POINTER(wintypes.DWORD)]
    k.GetProcessTimes.argtypes = [wintypes.HANDLE] + [ctypes.POINTER(wintypes.FILETIME)] * 4
    k.CloseHandle.argtypes = [wintypes.HANDLE]
    return ctypes, wintypes, k


QUERY_LIMITED = 0x1000                  # PROCESS_QUERY_LIMITED_INFORMATION (Windows)
STILL_ACTIVE = 259                      # GetExitCodeProcess of a process that has not ended (Windows)


def process_created(pid) -> int | None:
    """The process's creation time (a Windows FILETIME as one number), so a pid reused by another process is not taken
    for the one that was named; None when there is no such process."""
    try:
        ctypes, wintypes, k = _kernel32()
        h = k.OpenProcess(QUERY_LIMITED, False, int(pid))
        if not h:
            return None
        try:
            t = [wintypes.FILETIME() for _ in range(4)]
            if not k.GetProcessTimes(h, *[ctypes.byref(x) for x in t]):
                return None
            return (t[0].dwHighDateTime << 32) | t[0].dwLowDateTime
        finally:
            k.CloseHandle(h)
    except (OSError, ValueError, TypeError, AttributeError):
        return None


def pid_alive(pid, created=None) -> bool:
    """The process is running, and is the one named (its creation time, when given, is the same)."""
    if not pid:
        return False
    try:
        ctypes, wintypes, k = _kernel32()
        h = k.OpenProcess(QUERY_LIMITED, False, int(pid))
        if not h:
            return False
        try:
            code = wintypes.DWORD()
            if not k.GetExitCodeProcess(h, ctypes.byref(code)) or code.value != STILL_ACTIVE:
                return False
        finally:
            k.CloseHandle(h)
    except (OSError, ValueError, TypeError, AttributeError):
        return False
    return created is None or process_created(pid) == created


def process_name(pid) -> str:
    """The program file's name of a running process ("python.exe"), or "" when it cannot be read."""
    try:
        ctypes, wintypes, k = _kernel32()
        k.QueryFullProcessImageNameW.argtypes = [wintypes.HANDLE, wintypes.DWORD, wintypes.LPWSTR,
                                                 ctypes.POINTER(wintypes.DWORD)]
        h = k.OpenProcess(QUERY_LIMITED, False, int(pid))
        if not h:
            return ""
        try:
            size = wintypes.DWORD(S.PATH_CHARS)
            buf = ctypes.create_unicode_buffer(size.value)
            if not k.QueryFullProcessImageNameW(h, 0, buf, ctypes.byref(size)):
                return ""
            return os.path.basename(buf.value)
        finally:
            k.CloseHandle(h)
    except (OSError, ValueError, TypeError, AttributeError):
        return ""


# The TCP table of Windows (iphlpapi GetExtendedTcpTable, AF_INET, TCP_TABLE_OWNER_PID_ALL): a count, then one row of six
# DWORDs per connection (state, local address, local port, remote address, remote port, owning process). The states that
# mean a program holds the connection open (MIB_TCP_STATE): opening (SYN_SENT 3, SYN_RCVD 4), established (5), and
# closed by the other side but not yet by the program (CLOSE_WAIT 8). TIME_WAIT (11) and the other closing states are a
# socket its program has closed already.
TCP_HELD = {3: "opening", 4: "opening", 5: "established", 8: "close_wait"}
AF_INET, TCP_TABLE_OWNER_PID_ALL, ERROR_INSUFFICIENT_BUFFER = 2, 5, 122      # Windows' own values (winsock, iphlpapi)
TCP_ROW = struct.Struct("<6I")                                                # MIB_TCPROW_OWNER_PID


def _describe(c: dict) -> str:
    """One connection as the laptop names it: "python.exe (process 4242, port 7654)"."""
    return "%s (process %s, port %s)" % (c.get("name") or "a program", c.get("pid"), c.get("port"))


def parse_tcp_table(raw: bytes, ip: str) -> list:
    """The rows of a MIB_TCPTABLE_OWNER_PID buffer whose remote address is ip and whose state means a program holds them
    open: [{"pid", "port" (the remote one), "state"}]."""
    import socket
    want = struct.unpack("<I", socket.inet_aton(ip))[0]           # the address as the table holds it (network order)
    n = struct.unpack_from("<I", raw, 0)[0]
    out = []
    for k in range(n):
        state, _laddr, _lport, raddr, rport, pid = TCP_ROW.unpack_from(raw, 4 + TCP_ROW.size * k)
        if raddr == want and state in TCP_HELD:
            out.append({"pid": int(pid), "port": socket.ntohs(rport & 0xFFFF), "state": TCP_HELD[state]})
    return out


def tcp_connections(ip: str) -> list | None:
    """Every TCP connection of this laptop to ip that a program holds open, each with its program's name; None when the
    table cannot be read. It only reads the table Windows keeps: no socket is opened."""
    try:
        import ctypes
        from ctypes import wintypes
        iphlp = ctypes.WinDLL("iphlpapi")
        size = wintypes.DWORD(0)
        iphlp.GetExtendedTcpTable(None, ctypes.byref(size), False, AF_INET, TCP_TABLE_OWNER_PID_ALL, 0)
        for _ in range(S.TCP_TABLE_TRIES):
            buf = ctypes.create_string_buffer(max(size.value, TCP_ROW.size))
            rc = iphlp.GetExtendedTcpTable(buf, ctypes.byref(size), False, AF_INET, TCP_TABLE_OWNER_PID_ALL, 0)
            if rc == 0:
                found = parse_tcp_table(buf.raw, ip)
                for c in found:
                    c["name"] = process_name(c["pid"])
                return found
            if rc != ERROR_INSUFFICIENT_BUFFER:
                return None
        return None
    except (OSError, ValueError, AttributeError, struct.error):
        return None


def read_header(path) -> dict:
    """The "# key: value" lines at the top of a samples.csv; {} when it cannot be read."""
    head = {}
    try:
        with open(path, encoding="utf-8", errors="replace") as fh:
            for line in fh:
                if not line.startswith("# "):
                    break
                k, _, v = line[2:].partition(": ")
                head[k.strip()] = v.strip()
    except OSError:
        pass
    return head


def _true(text):
    return {"True": True, "False": False}.get(str(text).strip()) if text is not None else None


def mains_power() -> bool | None:
    """True on mains power, False on battery, None when Windows does not say."""
    try:
        import ctypes

        class Status(ctypes.Structure):
            _fields_ = [("ACLineStatus", ctypes.c_ubyte), ("BatteryFlag", ctypes.c_ubyte),
                        ("BatteryLifePercent", ctypes.c_ubyte), ("SystemStatusFlag", ctypes.c_ubyte),
                        ("BatteryLifeTime", ctypes.c_ulong), ("BatteryFullLifeTime", ctypes.c_ulong)]
        s = Status()
        if not ctypes.windll.kernel32.GetSystemPowerStatus(ctypes.byref(s)):
            return None
        return {0: False, 1: True}.get(s.ACLineStatus)            # 0 offline, 1 online, 255 unknown (Windows)
    except (OSError, AttributeError):
        return None


def disk_free_gb(path) -> float | None:
    """GB free on the disk that holds path (its nearest folder that exists)."""
    p = Path(path).resolve()
    while not p.exists() and p.parent != p:
        p = p.parent
    try:
        return shutil.disk_usage(p).free / GB
    except OSError:
        return None


def live_from(st):
    """engine.Live from the round's shared status (loop.STATUS): every field by its name, the flags as booleans."""
    _load()
    vals = {}
    for f in dataclasses.fields(engine.Live):
        v = float(st[I[f.name]])
        vals[f.name] = v > 0.0 if isinstance(f.default, bool) else v
    return engine.Live(**vals)


def _read_json(path):
    try:
        with open(path, encoding="utf-8") as fh:
            d = json.load(fh)
        return d if isinstance(d, dict) else None
    except (OSError, ValueError):
        return None


# ---- the processes ------------------------------------------------------------------------------------------------
class RoundProc:
    """One round's process, as the build's window holds it: a fresh Shared (never an older round's status), the key and
    message queues, what the window keeps for an emergency save (the loop's events and trials), the frames drawn while
    it ran, and where the shell is with it. hand: the stand-in's hand for this round (round_proc.run_round's); None is the
    stand-in's usual hand, and at the robot it is always None."""

    def __init__(self, ctx, cfg, minutes: float, clock, hand=None):
        _load()
        self.cfg, self.clock = cfg, clock
        self.folder = str(cfg.out)
        self.name = os.path.basename(self.folder)
        self.shared = round_proc.new_shared(ctx, minutes)
        self.status, self.ring, _ = self.shared.views()
        self.keys, self.msgs = ctx.SimpleQueue(), ctx.SimpleQueue()
        self.proc = ctx.Process(target=round_proc.run_round, args=(cfg, self.shared, self.keys, self.msgs, hand),
                                name="round " + self.name)
        self.started, self.t_start = False, None
        self.events, self.results, self.frames = [], [], []
        self.fatal, self.saved, self.report = "", None, ""
        self.beat, self.t_beat = 0.0, clock()
        self.seen = 0                       # ring rows already passed to the engine
        self.emergency = None               # None; "red shown" (the save comes the next tick); "done"
        self.hung = False
        self.t_finished = None              # its loop's finished flag first seen while the process still lived
        self.frames_written = False
        self.ended = False                  # its process is over and the shell is done with it
        self.log_full = False               # the engine has been told that its log is full (once)
        self.busy = []                      # a real round held: the other programs connected to the robot
        self.busy_unknown = False           # the TCP table could not be read before it (logged once)

    def alive(self) -> bool:
        return self.started and self.proc.is_alive()

    def read_beat(self, now: float) -> None:
        b = float(self.status[I["beat_loop"]])
        if b != self.beat:
            self.beat, self.t_beat = b, now

    def quiet(self, now: float) -> float:
        """Seconds since the loop's beat last moved, as window.quiet_s."""
        return now - self.t_beat

    def new_rows(self):
        """The ring's rows since the last call, (time_s, x, y, z); None when there are none."""
        n1 = int(self.shared.ring_n.value)
        n0 = max(self.seen, n1 - RING)
        self.seen = n1
        if n1 <= n0:
            return None
        return self.ring[np.arange(n0, n1) % RING].copy()


class HelperProc:
    """The EMG and sync helper's process: JSON lines to its stdin, its events read by a thread of their own."""

    def __init__(self, cmd, stderr_path):
        try:
            self.err = open(stderr_path, "a", encoding="utf-8")
        except OSError:
            self.err = subprocess.DEVNULL
        self.p = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=self.err, text=True,
                                  encoding="utf-8", errors="replace", creationflags=CREATE_NO_WINDOW)
        self.q = queue.Queue()
        self.exit_code = None
        threading.Thread(target=self._read, daemon=True, name="helper reader").start()

    def _read(self):
        try:
            for line in self.p.stdout:
                line = line.strip()
                if not line:
                    continue
                try:
                    ev = json.loads(line)
                except ValueError:
                    ev = {"ev": "error", "text": "the helper wrote an unreadable line: %r" % line[:200]}
                if not isinstance(ev, dict):            # JSON, but not an event: an error event, never queued as it is
                    ev = {"ev": "error", "text": "the helper wrote a line that is not an event: %r" % line[:200]}
                self.q.put(ev)
        except (OSError, ValueError):
            pass

    def send(self, cmd: dict) -> bool:
        try:
            self.p.stdin.write(json.dumps(cmd) + "\n")
            self.p.stdin.flush()
            return True
        except (OSError, ValueError):
            return False

    def poll_events(self) -> list:
        out = []
        while True:
            try:
                out.append(self.q.get_nowait())
            except queue.Empty:
                return out

    def alive(self) -> bool:
        rc = self.p.poll()
        if rc is not None:
            self.exit_code = rc
        return rc is None

    def close(self, timeout: float) -> None:
        """quit, then its stdin closed (end of file is quit too); killed only if it has not ended by then."""
        self.send({"cmd": "quit"})
        try:
            self.p.stdin.close()
        except OSError:
            pass
        try:
            self.p.wait(timeout=timeout)
        except subprocess.TimeoutExpired:
            self.p.kill()
        if self.err is not subprocess.DEVNULL:
            self.err.close()


class Job:
    """A short subprocess (the lamps, the zero check), read to its end in a thread of its own so that a full pipe can
    never block it; done once it has ended."""

    def __init__(self, what: str, cmd, cwd=None, **info):
        self.what, self.info, self.cmd = what, info, cmd
        self.done, self.rc, self.out, self.err, self.proc = False, None, "", "", None
        threading.Thread(target=self._run, args=(cmd, cwd), daemon=True, name=what).start()

    def _run(self, cmd, cwd):
        try:
            self.proc = subprocess.Popen(cmd, cwd=cwd, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                         stderr=subprocess.PIPE, text=True, encoding="utf-8", errors="replace",
                                         creationflags=CREATE_NO_WINDOW)
            self.out, self.err = self.proc.communicate()
            self.rc = self.proc.returncode
        except Exception as e:                           # it could not run: the result says so
            self.err = "%s: %s" % (type(e).__name__, e)
        self.done = True

    def kill(self) -> None:
        if self.proc is not None and self.proc.poll() is None:
            self.proc.kill()


# ---- the shell ----------------------------------------------------------------------------------------------------
class Shell:
    """The program: tick() is one FRAME_MS step, run() the whole session. The tests give it a clock, a focus probe and
    the steps; helper=False runs it without the EMG helper."""

    def __init__(self, args, steps=None, clock=time.perf_counter, focus=None, helper=True, windows=None, kill=None):
        windows = (not args.headless) if windows is None else bool(windows)
        if not args.stand_in:
            _guard("the session program without --stand-in")
        if windows:
            _guard("a window of the session program")
        _load()
        self.args, self.clock = args, clock
        self.code = str(args.code).upper()
        self.stand_in = bool(args.stand_in)
        self.sound = (bool(args.sound) or not self.stand_in) and not under_test()      # the tests are silent
        table = order.load_table()
        if self.code not in table:
            raise Refused("Refused: %s is not a code in ORDER_TABLE.csv (%s). Nothing was started." % (
                self.code, ", ".join(sorted(table))))
        self.row = table[self.code]
        self.faults = None
        if args.faults:
            import stand_in                                 # the stand-in only (refused at the robot)
            try:
                self.faults = stand_in.FaultScript(json.loads(Path(args.faults).read_text(encoding="utf-8")))
            except (OSError, ValueError, TypeError) as e:
                raise Refused("Refused: the fault script %s cannot be used: %s. Nothing was started." % (args.faults, e))
        gone = round_proc.check_hooks()
        if gone:
            raise Refused("Refused: the build no longer has what the study swaps or needs: %s. Nothing was started."
                          % "; ".join(gone))
        self.root = Path(args.data_root) if args.data_root else (
            HERE / "dry_runs" if self.stand_in else HM / "experiments" / "study")
        free = disk_free_gb(self.root)
        if free is not None and free < S.MIN_FREE_GB:
            raise Refused("Refused: %.1f GB free on the disk of %s, under %g GB (a session takes about 6 GB). Free some "
                          "space first. Nothing was started." % (free, self.root, S.MIN_FREE_GB))
        self.lock = None
        self._take_lock()                   # one session program on these data at a time (the final review's I3)
        self.steps = list(steps) if steps is not None else order.build_steps(
            self.row, S.WEIGHT_CLEARED, quick=bool(args.quick), one_of_each=bool(args.one_of_each))
        self.words = words.load()
        self.store = store.Store(self.root, self.code)
        self.sdir = self.store.session_dir
        self.windows = windows
        self.epoch = time.time() if self.stand_in else 0.0       # the stand-in's sync signal (the device and the helper)
        self.approval_path = self.root / "approval.json"
        self.build_fp = approvals.fingerprint(approvals.controller_files())
        self.study_fp = approvals.fingerprint(approvals.study_files())
        self.ctx = multiprocessing.get_context("spawn")
        self.log_minutes = S.LOG_MINUTES
        self.engine = None
        self.live = None
        self.rnd = None                     # the current round: from its start_round until the next one
        self.watched = []                   # rounds whose process was started and is not over for the shell
        self.held_start = None              # a round whose process waits for an older one to end
        self.beat_proc, self.beat_stop = None, None
        self.want_helper, self.helper, self.helper_opened, self.helper_status = helper, None, None, {}
        self.helper_up = False              # the helper has said something: its opening has ended (well or not)
        self.asking = False                 # the helper is asked for its status (not while it has let the Porti7 go)
        self.t_heard = -math.inf            # its last status answer, or when asking it began (again)
        self.helper_silent = False          # THE EMG HELPER DOES NOT ANSWER is up
        self.released = False               # the helper has let the Porti7 go and not opened it again
        self.jobs = []
        self.signal = None                  # the signal check under way
        self.held_segments = []             # segments asked for while the helper had let the Porti7 go
        self.flat = False                   # the stand-in EMG's AD pair is flat (the fault script)
        self.dip = False                    # the next round has the stand-in's dipping hand (the fault script)
        self.sent = []                      # every command of the engine, in order
        self.notices = {}                   # the shell's own red lines besides the build's
        self.errors = set()
        self.done, self.closed, self.exit_code, self.start_error = False, False, EXIT_OK, ""
        self.closing = False                # close() waits for a round's lift: only U acts, the TV says "lift"
        self._u_first = []                  # the rounds this key's U went to before the engine (M4)
        self._approved = False              # --approve-build: Y has approved this version in this session
        self.driver = None
        self.kill = kill if kill is not None else (lambda: os._exit(S.DRIVER["kill_exit"]))
        self.focus = focus                  # a function: do the keys reach the program? (None: nothing to check)
        self.focus_lost = False
        self.t_focus = self.t_ask = self.t_checks = -math.inf
        self.t_read = None
        self.tk_root = self.panel = self.screen = self.canvas = None
        self._t_end = None                  # run(max_s): when Tk's loop ends (the tests)
        self._checks_logged = None
        if self.stand_in:
            from loop import set_priority
            set_priority(True)              # idle: the laptop may run a robot script (constraints)
        from loop import keep_awake
        awake = keep_awake()
        self.monitor = self._other_monitor()        # read again once the process counts real pixels (_real_pixels)
        self.checks = {
            "hooks": (True, "the build still has every name the study swaps (round_proc.check_hooks)"),
            "disk": (None, "free disk unknown") if free is None else (
                True, "%.0f GB free on the data disk (at least %g)" % (free, S.MIN_FREE_GB)),
            "awake": (bool(awake), "the laptop is kept awake" if awake else
                      "the laptop could NOT be kept awake: set its power plan to never sleep"),
            "tv": self._tv_check(),
            "helper": (None, "the EMG helper starts with the session"), "pairs": (None, "no EMG status yet"),
            "sync": (None, "no sync status yet")}
        self._check_power()
        self._steps = (("rounds", self._watch_rounds), ("helper", self._watch_helper), ("jobs", self._watch_jobs),
                       ("signal", self._watch_signal), ("beat", self._watch_beat), ("checks", self._watch_checks),
                       ("auto", self._auto), ("engine", self._engine_tick), ("commands", self._run_commands),
                       ("focus", self._watch_focus), ("draw", self._draw))
        now = clock()
        self._log("shell_start", now, code=self.code, kind=self.row.kind, stand_in=self.stand_in, sound=self.sound,
                  windows=self.windows, auto=bool(args.auto), quick=bool(args.quick), faults=args.faults,
                  skip=bool(getattr(args, "skip", False)),
                  data_root=str(self.root), python=sys.executable, pid=os.getpid(), build_fp=self.build_fp,
                  study_fp=self.study_fp, prbs_epoch=self.epoch, steps=len(self.steps))
        self.t_wait = now
        self.waiting = self._old_processes()
        self._wait_logged = False
        if not self.waiting:
            self._begin(now)

    # ---- start ------------------------------------------------------------------------------------------------
    def _take_lock(self) -> None:
        """LOCK_FILE in the data root names the session program that runs there: its pid, its creation time (so a pid
        used again by another program is not taken for it), the code and the time. A lock whose program runs refuses
        this start before anything is written (the final review's I3: nothing stopped a second program). A lock whose
        program has ended (it crashed, or was killed) is taken over; so is one of this very process (the tests make
        several programs in one process). Made new ("x"), so two starts at the same moment cannot both take it."""
        path = self.root / LOCK_FILE
        mine = {"pid": os.getpid(), "created": process_created(os.getpid()), "code": self.code,
                "since": time.strftime("%Y-%m-%dT%H:%M:%S"), "stand_in": self.stand_in, "token": id(self)}
        try:
            self.root.mkdir(parents=True, exist_ok=True)
        except OSError as e:
            raise Refused("Refused: the data folder %s cannot be made: %s. Nothing was started." % (self.root, e))
        for _ in range(2):
            try:
                with open(path, "x", encoding="utf-8") as fh:
                    json.dump(mine, fh)
                self.lock = (path, mine["token"])
                return
            except FileExistsError:
                pass
            except OSError as e:
                raise Refused("Refused: the lock %s cannot be written: %s. Nothing was started." % (path, e))
            other = _read_json(path) or {}
            pid = other.get("pid")
            if pid and pid != os.getpid() and pid_alive(pid, other.get("created")):
                raise Refused("Refused: another session program runs on these data (process %s, %s, code %s, since %s). "
                              "Close it first: Q, then Y, ends its session, or its close button closes it. Nothing "
                              "was started." % (pid, process_name(pid) or "a program", other.get("code"),
                                                other.get("since")))
            try:                                          # its program has ended: the lock is taken over
                path.unlink()
            except FileNotFoundError:
                pass
            except OSError as e:
                raise Refused("Refused: the old lock %s cannot be taken over: %s. Nothing was started." % (path, e))
        raise Refused("Refused: another session program took the lock %s at the same moment. Nothing was started."
                      % path)

    def _release_lock(self) -> None:
        """At the end of close(): the lock goes, if it is still this program's own."""
        if self.lock is None:
            return
        path, token = self.lock
        self.lock = None
        d = _read_json(path) or {}
        if d.get("pid") == os.getpid() and d.get("token") == token:
            try:
                path.unlink()
            except OSError as e:
                self._log("lock_not_removed", self.clock(), path=str(path), error="%s: %s" % (type(e).__name__, e))

    def _other_monitor(self):
        try:
            return tv_panel.other_monitor()
        except Exception:                                # no TV found: the TV window opens on the laptop
            return None

    def _tv_check(self):
        return (True, "TV found: the sanding screen is on it") if self.monitor is not None else (
            False, "no TV found: the TV window opens on the laptop")

    def _real_pixels(self) -> None:
        """The process counts real pixels from here on (emg/tv_panel.dpi_aware), then the TV's rectangle and its check
        are read again, as tv_panel.Panel does it: read before, Windows gives the rectangle in scaled pixels (this
        laptop at 225 %: (0, 0, 1280, 800) before, (0, 0, 2880, 1800) after) while Tk places the windows in real
        ones (review of Task 10, finding 1). The windows' code calls this before Tk makes a window."""
        before = self.monitor
        tv_panel.dpi_aware()
        self.monitor = self._other_monitor()
        self.checks["tv"] = self._tv_check()
        self._log("tv_monitor", self.clock(), before=before, real_pixels=self.monitor)

    def _old_processes(self) -> list:
        """The processes a crashed program left that are still running: its round's (still saving) and its helper's
        (still closing the Porti7). Nothing starts until they have ended (two loops on one robot)."""
        out = []
        for name, what in (("round.pid", "round"), ("helper.pid", "helper")):
            d = _read_json(self.sdir / name)
            if d and pid_alive(d.get("pid"), d.get("created")):
                out.append(dict(d, what=what))
        return out

    def _wait(self, now: float) -> None:
        still = [w for w in self.waiting if pid_alive(w.get("pid"), w.get("created"))]
        if not self._wait_logged:
            self._wait_logged = True
            self._log("shell_waits", now, processes=[[w["what"], w.get("pid"), w.get("folder")] for w in still])
        if still:
            self.waiting = still
            return
        self._log("shell_waited", now, s=round(now - self.t_wait, 1))
        self._begin(now)

    def _begin(self, now: float) -> None:
        """The engine (a session in the folder is resumed: it holds until N), then the helper, the scripted keyboard."""
        self.waiting = []
        snap = None
        if (self.sdir / store.STATE_FILE).exists():
            snap = self.store.load_state()
            if snap is None:
                self._cannot_start(now, "%s already has a session in %s, and its session.json cannot be read, so it "
                                        "cannot be resumed: move that folder aside or use another code. Nothing was "
                                        "started." % (self.code, self.sdir))
                return
        try:
            self.engine = engine.Engine(self.code, self.row, self.steps, self.words, self.store, now,
                                        build_fp=self.build_fp, study_fp=self.study_fp, verdict=self.verdict,
                                        resume=snap, prbs_epoch=self.epoch, dry=self.stand_in,
                                        is_saved=lambda folder: (Path(folder) / "samples.csv").exists(),
                                        skip=bool(getattr(self.args, "skip", False)))
        except (engine.SessionExists, ValueError) as e:
            self._cannot_start(now, "%s Nothing was started." % e)
            return
        if snap is not None:
            self._log("shell_resume", now, state=snap.get("state"), step_nr=snap.get("step_nr"))
        if self.want_helper:
            self._start_helper(now)
        else:
            self.checks["helper"] = (False, "the EMG helper was not started (a check of the program)")
        if self.args.auto:
            import stand_in                                 # the stand-in only (refused at the robot)
            self.driver = stand_in.KeyboardDriver(self.engine, lambda: self.live, seed=self.args.seed, press=self._key)

    def _cannot_start(self, now: float, text: str) -> None:
        self.start_error = text
        print(text)
        self._log("shell_cannot_start", now, text=text)
        self.done, self.exit_code = True, EXIT_REFUSED

    def _start_helper(self, now: float) -> None:
        if not self.stand_in:
            _guard("the real EMG helper (the Porti7 and the sync board)")
        py = sys.executable if self.stand_in else self._emg_python()
        if py is None:
            self.helper_opened = (False, "no EMG Python at %s: the EMG helper cannot run" % VENV_PYTHON)
            self._log("helper_not_started", now, why=self.helper_opened[1])
            self._event({"ev": "helper_gone", "why": "never started: no EMG Python at %s" % VENV_PYTHON}, now)  # M9
            return
        cmd = [py, "-B", str(HERE / "emg_sync_helper.py"), "--session-dir", str(self.sdir)]
        if self.stand_in:
            cmd += ["--stand-in", "--prbs-epoch", repr(self.epoch)]
        try:
            self.helper = HelperProc(cmd, self.sdir / "helper_stderr.txt")
        except (OSError, ValueError) as e:
            self.helper_opened = (False, "the EMG helper could not start: %s" % e)
            self._log("helper_not_started", now, why=self.helper_opened[1])
            self._event({"ev": "helper_gone", "why": "could not start: %s" % e}, now)                        # M9
            return
        self._write_pid("helper.pid", self.helper.p.pid)
        self._log("helper_process", now, pid=self.helper.p.pid, cmd=cmd)

    @staticmethod
    def _emg_python():
        return str(VENV_PYTHON) if VENV_PYTHON.exists() else None

    def _write_pid(self, name: str, pid: int, **extra) -> None:
        """round.pid or helper.pid: the process a restart must wait for (its pid and creation time), put in place
        whole (a moment's refusal by Windows is tried again: store.replace_file)."""
        d = dict(pid=pid, created=process_created(pid), written=time.strftime("%Y-%m-%dT%H:%M:%S"), **extra)
        tmp = self.sdir / (name + ".tmp")
        try:
            tmp.write_text(json.dumps(d), encoding="utf-8")
            store.replace_file(tmp, self.sdir / name)
        except OSError as e:
            self._log("pid_not_written", self.clock(), file=name, error="%s: %s" % (type(e).__name__, e))

    def verdict(self, mid):
        """Call 1 (decision 6): the approval's verdict with the fingerprints as they are now, so the check before each
        round sees a file edited on disk. With --approve-build the start asks Y for this version until it is
        approved."""
        cf, sf = approvals.controller_files(), approvals.study_files()
        v = approvals.verdict(self.row.kind, approvals.fingerprint(cf), approvals.fingerprint(sf),
                              approvals.file_hashes(cf + sf), approvals.load(str(self.approval_path)), mid)
        if self.args.approve_build and not mid and not self._approved and v.level != "ok":
            return approvals.Verdict("ask", "Approve this version (--approve-build). %s" % v.text, v.changed)
        return v

    # ---- the tick -----------------------------------------------------------------------------------------------
    def tick(self) -> None:
        """One FRAME_MS step: the rounds (the heartbeat first), the helper, the jobs, the beat, the scripted keys, the
        engine, its commands, the focus, the windows. A step that fails is logged and shown on the laptop; the others
        still run, so the robot loop's heartbeat never stops for another step's error."""
        now = self.clock()
        if self.done:
            return
        if self.waiting:
            self._wait(now)
            if self.waiting or self.done:
                self._guarded("draw", self._draw, now)          # the laptop says why nothing starts
                return
        for name, step in self._steps:
            self._guarded(name, step, now)

    def _guarded(self, name: str, step, now: float) -> None:
        try:
            step(now)
        except Exception as e:
            key = (name, type(e).__name__, str(e))
            if key not in self.errors:
                self.errors.add(key)
                trace = "".join(traceback.format_exception(e))
                print(trace, file=sys.stderr)
                self._log("shell_error", now, step=name, error="%s: %s" % (type(e).__name__, e), trace=trace[-2000:])
            self.notices["error:" + name] = "THE PROGRAM HAD AN ERROR in its %s step (logged): %s: %s" % (
                name, type(e).__name__, e)
            return
        self.notices.pop("error:" + name, None)

    def _log(self, event: str, now: float, **fields) -> None:
        self.store.log(event, now, **fields)

    def _event(self, ev: dict, now: float) -> None:
        if self.engine is not None:
            self.engine.event(ev, now)

    # ---- the rounds ---------------------------------------------------------------------------------------------
    def _watch_rounds(self, now: float) -> None:
        for r in list(self.watched):
            self._watch_round(r, now)
            if r.ended:
                self.watched.remove(r)
        r = self.held_start
        if (r is not None and not any(w.alive() for w in self.watched) and not self._zero_running()
                and not self._robot_busy(r, now)):
            self.held_start = None
            self._log("start_released_by_shell", now, folder=r.name)
            self._start_proc(r, now)

    def _zero_running(self) -> bool:
        """hm_force_zero_check.py talks to the robot ("Run it with no other robot program open"): a round's process
        never starts while it runs (review of Task 10, finding 6)."""
        return any(j.what == "zero_check" and not j.done for j in self.jobs)

    def _watch_round(self, r: RoundProc, now: float) -> None:
        st = r.status
        st[I["beat_window"]] += 1.0                     # the loop's proof that the keys are still heard (window.py)
        self._drain(r, now)
        r.read_beat(now)
        if st[I["readings"]] >= r.shared.rows:           # the log is full: the build records nothing more (I2)
            self._log_full(r, now)
        alive = r.proc.is_alive()                       # first: a loop that ends well sets finished before it exits
        finished = st[I["finished"]] > 0
        if r.emergency == "red shown":                  # the red line was up a tick; now the save (it may take a while)
            self._emergency(r, now)
        elif r.emergency is None and not finished and (not alive or loop_hung(st, r.quiet(now))):
            r.hung, r.emergency = alive, "red shown"
            self._log("round_process", now, folder=r.name, what="hung" if alive else "died",
                      exitcode=None if alive else r.proc.exitcode, quiet_s=round(r.quiet(now), 1))
            return
        elif finished and alive:
            if r.t_finished is None:
                r.t_finished = now
            elif now - r.t_finished > S.PROCESS_END_S:     # it saved and stopped the device; it is stuck in its exit
                r.proc.terminate()
                self._log("round_process", now, folder=r.name, what="ended by the program %.0f s after its loop "
                                                                     "finished" % (now - r.t_finished))
        if not r.proc.is_alive() and (finished or r.emergency == "done"):
            self._drain(r, now)                         # a last message may still be in the pipe
            if not r.frames_written:
                self._write_frames(r)
            r.ended = True
            self._log("round_process", now, folder=r.name, what="ended", exitcode=r.proc.exitcode)

    def _drain(self, r: RoundProc, now: float) -> None:
        """The loop's messages, as window.take_messages: the fatal ones (the red line, loop_fatal), the save
        (round_saved with the header's end and stop_confirmed), events (a "shake" passed on; a "safe" one whose words
        are not U, the loop's own stop of the help, passed on as safe_stop), trials, beeps; the round process's own
        "loaded" (its fingerprints) and the build's "LOG FULL" text (log_full)."""
        while not r.msgs.empty():
            m = r.msgs.get()
            kind = m[0] if m else ""
            if kind == "fatal":
                r.fatal = str(m[1])
                self._event({"ev": "loop_fatal", "folder": r.folder, "text": r.fatal}, now)
            elif kind == "saved":
                r.saved, r.report = str(m[1]), str(m[2]) if len(m) > 2 else ""
                head = read_header(Path(r.saved) / "samples.csv")
                self._event({"ev": "round_saved", "folder": r.saved, "end": head.get("end", ""),
                             "confirmed": _true(head.get("stop_confirmed"))}, now)
            elif kind == "event":
                r.events.append(tuple(m[1:]))
                what, words_ = (m[2] if len(m) > 2 else ""), (str(m[3]) if len(m) > 3 else "")
                if what == "shake":                     # the guard's logged firing (D6): the laptop says it would have
                    self._event({"ev": "shake", "folder": r.folder, "t": m[1], "what": words_}, now)
                elif what == "safe" and words_ != "U":  # the loop stopped the help itself: help off, damper 50 (I1)
                    self._event({"ev": "safe_stop", "folder": r.folder, "t": m[1], "why": words_}, now)
            elif kind == "trial":
                r.results.append(m[1])
            elif kind == "beep":
                if self.sound:                          # the stand-in is silent unless --sound
                    self._beep(int(m[1]))
            elif kind == "loaded":                      # the round's process hashed what it loaded (round_proc, I4)
                r.cfg.loaded_build_fp, r.cfg.loaded_fp = str(m[1]), str(m[2])
                self._log("round_loaded", now, folder=r.name, build_fp=m[1], loaded_fp=m[2], files=m[3],
                          at_start=r.cfg.build_fp, same=m[1] == r.cfg.build_fp)
            elif kind == "text" and str(m[1] if len(m) > 1 else "").startswith("LOG FULL"):
                self._log_full(r, now)
            # other "text", "keys", "end_run": the round's steps put nothing on the build's TV line (round_session)

    def _log_full(self, r: RoundProc, now: float) -> None:
        """The round's log is full (its readings reached the shared log's rows, or the build said "LOG FULL"): the
        engine is told once (the final review's I2)."""
        if r.log_full:
            return
        r.log_full = True
        self._event({"ev": "log_full", "folder": r.folder, "rows": r.shared.rows}, now)

    def _emergency(self, r: RoundProc, now: float, why: str | None = None) -> None:
        """The loop died or hung (decision 3): what the shared log holds is saved into the round's folder (never over a
        save), a hung process is then ended (as the build's window does), and only then is the engine told. why: the
        engine's reason, when it is neither (the program closing)."""
        r.emergency = "saving"
        folder = None
        try:
            folder = self._emergency_save(r)
            self._log("emergency_save", now, folder=folder, readings=min(int(r.shared.n.value), r.shared.rows))
        except Exception as e:
            self._log("emergency_save_failed", now, folder=r.name, error="%s: %s" % (type(e).__name__, e))
        if r.hung:
            try:
                r.proc.terminate()
                r.proc.join(S.PROCESS_END_S)
            except Exception as e:
                self._log("round_process", now, folder=r.name, what="could not end it: %s" % e)
            self._log("round_process", now, folder=r.name, what="ended by the program (hung)",
                      alive=r.proc.is_alive())
        if why is None and r.hung:
            why = ("LOOP HUNG: no beat from the robot's loop for %.0f s; the program saved what it held and ended it"
                   % r.quiet(now))
        elif why is None:
            why = ("LOOP DIED: its process ended (exit code %s) before its loop finished; the program saved what it "
                   "held" % r.proc.exitcode)
        r.emergency = "done"
        self._event({"ev": "round_failed", "folder": r.folder, "why": why}, now)
        if folder:
            head = read_header(Path(folder) / "samples.csv")
            self._event({"ev": "round_saved", "folder": folder, "end": head.get("end", ""), "confirmed": False}, now)
        self._write_frames(r, folder)

    def _emergency_save(self, r: RoundProc):
        """window.emergency_save with the study's saver: the shared log, the events and trials the shell heard."""
        st, ring, log = r.shared.views()
        n = min(int(r.shared.n.value), r.shared.rows)
        meta = {"end": "the loop process died or hung; saved by the session program",
                "date": time.strftime("%Y-%m-%dT%H:%M:%S"), **{"cfg_" + k: v for k, v in r.cfg.as_dict().items()}}
        return round_proc.study_save_run(r.cfg, meta, log, n, list(r.events), list(r.results), float(st[I["t0"]]))

    def _write_frames(self, r: RoundProc, folder=None) -> None:
        """frames.csv beside the round's files: when each TV frame's data was read and when it was drawn, in the round's
        time (window.py); never over a file that is there."""
        r.frames_written = True
        if not r.frames:
            return
        t0 = float(r.status[I["t0"]])
        out = Path(folder or r.saved or r.folder)
        try:
            with store.Store._create(out, "frames.csv") as fh:
                w = csv.writer(fh)
                w.writerow(["t_read_s", "t_drawn_s"])
                w.writerows((round(a - t0, 5), round(b - t0, 5)) for a, b in r.frames)    # window.py's rounding
        except OSError as e:
            self._log("frames_not_written", self.clock(), folder=str(out), error="%s: %s" % (type(e).__name__, e))

    def _start_proc(self, r: RoundProc, now: float) -> None:
        try:
            r.proc.start()
        except Exception as e:
            r.ended = True
            self._log("round_process", now, folder=r.name, what="could not start: %s: %s" % (type(e).__name__, e))
            self._event({"ev": "round_failed", "folder": r.folder,
                         "why": "its process could not start: %s: %s" % (type(e).__name__, e)}, now)
            return
        r.started, r.t_start, r.t_beat = True, now, now
        self.watched.append(r)
        self._write_pid("round.pid", r.proc.pid, folder=r.folder)
        self._log("round_process", now, folder=r.name, what="started", pid=r.proc.pid)

    # ---- the helper, the jobs, the signal check, the beat, the start checks -----------------------------------------
    def _watch_helper(self, now: float) -> None:
        """Its events, its exit, and its status asked every HELPER_ASK_S, except while it has let the Porti7 go (the
        signal check). No answer for HELPER_SILENT_S (HELPER_OPEN_S before it has said anything: at its start it opens
        the Porti7 first) is THE EMG HELPER DOES NOT ANSWER, its dots go empty, and it is logged once (review of Task
        10, finding 2). It is still asked, so its next answer clears it."""
        h = self.helper
        if h is None:
            return
        for ev in h.poll_events():
            self._helper_event(ev, now)
        if not h.alive():
            if "helper" not in self.notices:
                self.notices["helper"] = ("THE EMG HELPER HAS STOPPED (exit code %s): no EMG or sync is recorded from "
                                          "now on. Q ends the session; starting it again opens the EMG again."
                                          % h.exit_code)
                self._log("helper_exit", now, exit_code=h.exit_code)
                self._not_silent(now, "it has stopped")
                self._dots_off(now)
                self._event({"ev": "helper_gone", "why": "stopped, exit code %s" % h.exit_code}, now)   # M9
            return
        asking = self.signal is None and not self.released
        if asking != self.asking:
            self.asking = asking
            if asking:                                   # asked (again) from now on: its silence counts from now
                self.t_heard = now
            else:                                        # the signal check, or the Porti7 let go: not asked
                self._not_silent(now, "not asked during the signal check")
        if not asking:
            return
        if now - self.t_ask >= S.HELPER_ASK_S - EPS:
            self.t_ask = now
            h.send({"cmd": "status"})
        quiet = now - self.t_heard
        if quiet > (S.HELPER_SILENT_S if self.helper_up else S.HELPER_OPEN_S):
            if not self.helper_silent:
                self.helper_silent = True
                self._log("helper_silent", now, quiet_s=round(quiet, 1), opened=self.helper_up)
                self._dots_off(now)
            self.notices["helper_silent"] = HELPER_SILENT % quiet

    def _not_silent(self, now: float, why: str) -> None:
        """THE EMG HELPER DOES NOT ANSWER goes (logged once, with why): it answered, its opening ended, it has stopped
        (its own line says so), or it is not asked (the signal check)."""
        if self.helper_silent:
            self.helper_silent = False
            self.notices.pop("helper_silent", None)
            self._log("helper_silent_end", now, why=why)

    def _dots_off(self, now: float) -> None:
        """The laptop's dots and the start checks stop showing the helper's last answer: the engine hears a status with
        no pair (alive {}), as before its first answer."""
        self.helper_status = {}
        self._event({"ev": "helper", "alive": {}, "rms_uv": {}, "samples": 0, "chips": 0, "device": ""}, now)

    def _helper_event(self, ev: dict, now: float) -> None:
        kind = ev.get("ev")
        if not self.helper_up:                           # its first line: its opening has ended, its silence counts
            self.helper_up, self.t_heard = True, now     # from here (HELPER_SILENT_S)
            self._not_silent(now, "its opening ended")
        if kind == "status":
            self.t_heard = now
            self._not_silent(now, "it answered")
            if self.released:                            # its last second before the release: not the dots
                return
            self.helper_status = ev
            self._event(dict(ev, ev="helper"), now)          # the laptop's dots; the engine does not log these
            return
        if kind == "released":                           # no EMG until it opens the Porti7 again: no dots meanwhile
            self.released = True
            self._dots_off(now)
        elif kind in ("opened", "reopened"):
            self.released = False
        if kind == "opened":
            self.helper_opened = (True, "the EMG helper opened %s at %s a second, %s channels" % (
                ev.get("device"), ev.get("rate"), ev.get("channels")))
        elif kind == "error":
            text = str(ev.get("text", ""))
            if self.helper_opened is None:
                self.helper_opened = (False, "the EMG helper could not open: " + text)
            self.notices["emg"] = "EMG HELPER: %s" % text
        elif kind in ("segment_open", "reopened"):
            self.notices.pop("emg", None)
        s = self.signal
        if s is not None:
            if kind == "released" and s["stage"] == "releasing":
                self._signal_run(now)
            elif kind in ("reopened", "error") and s["stage"] == "reopening":
                if kind == "error":
                    s["notes"].append("the EMG helper said: %s" % ev.get("text", ""))
                self._signal_done(now)
        self._event(ev, now)

    def _helper_send(self, cmd: dict, now: float) -> bool:
        h = self.helper
        if h is None or not h.alive():
            self._log("helper_command_dropped", now, cmd=cmd.get("cmd"), folder=cmd.get("folder"), why="no helper")
            return False
        if not h.send(cmd):
            self._log("helper_command_dropped", now, cmd=cmd.get("cmd"), folder=cmd.get("folder"), why="pipe closed")
            return False
        return True

    def _watch_jobs(self, now: float) -> None:
        for job in [j for j in self.jobs if j.done]:
            self.jobs.remove(job)
            self._log("job_done", now, what=job.what, rc=job.rc, err=job.err[-500:], **job.info)
            if job.what == "lamps":
                self._event({"ev": "lamps", "folder": job.info["folder"], "result": self._lamps_result(job)}, now)
            elif job.what == "zero_check":
                lines = [x.strip() for x in job.out.splitlines() if x.strip()]
                text = "; ".join(lines[-4:]) or job.err.strip() or "no answer (exit code %s)" % job.rc
                self._event({"ev": "zero_check", "ok": job.rc == 0, "text": text}, now)

    @staticmethod
    def _lamps_result(job: Job) -> dict:
        """lamps.py's one JSON line; anything else is a red result that says why (the engine waits for the
        experimenter)."""
        for line in reversed(job.out.splitlines()):
            line = line.strip()
            if line:
                try:
                    d = json.loads(line)
                except ValueError:
                    break
                if isinstance(d, dict):
                    return d
                break
        return {"all_ok": False, "error": "the lamps gave no answer (exit code %s): %s" % (
            job.rc, (job.err.strip() or job.out.strip())[-300:])}

    def _signal_start(self, now: float) -> None:
        if self.signal is not None:
            self._log("signal_check_again", now)
            return
        self.signal = {"stage": "releasing", "t": now, "notes": [], "rc": None, "proc": None}
        self._log("signal_check", now, stage="release")
        if not self._helper_send({"cmd": "release"}, now):
            self.signal["notes"].append("no EMG helper was running")
            self._signal_run(now)

    def _signal_run(self, now: float) -> None:
        s = self.signal
        try:
            s["proc"] = self._spawn_signal_check()
        except Exception as e:
            s["notes"].append("could not run the signal check: %s: %s" % (type(e).__name__, e))
            self._signal_reopen(now)
            return
        s["stage"], s["t"] = "checking", now
        self._log("signal_check", now, stage="running")

    def _spawn_signal_check(self):
        """emg/signal_check.py in its own console (it reads its keys there), with the venv's Python."""
        _guard("the signal check (a console window, and the Porti7 at the robot)")
        py = self._emg_python()
        if py is None:
            raise FileNotFoundError("no EMG Python at %s" % VENV_PYTHON)
        cmd = [py, "-B", str(EMG / "signal_check.py"), "--participant", self.code]
        if self.stand_in:
            cmd.append("--practice")
        return subprocess.Popen(cmd, cwd=str(EMG), creationflags=CREATE_NEW_CONSOLE)

    def _watch_signal(self, now: float) -> None:
        s = self.signal
        if s is None:
            return
        if s["stage"] == "releasing" and now - s["t"] > S.HELPER_REPLY_S:
            s["notes"].append("the EMG helper did not let the Porti7 go within %g s, so the signal check was not run"
                              % S.HELPER_REPLY_S)
            self._signal_reopen(now)
        elif s["stage"] == "checking":
            rc = s["proc"].poll()
            if rc is not None:
                s["rc"] = rc
                self.notices.pop("signal_long", None)
                self._signal_reopen(now)
            elif now - s["t"] > S.SIGNAL_CHECK_MAX_S:     # he is asked to close it: the program never ends it
                if "signal_long" not in self.notices:
                    self._log("signal_check_long", now, open_s=round(now - s["t"], 1))
                self.notices["signal_long"] = SIGNAL_LONG % ((now - s["t"]) // 60.0)     # 60 s a minute
        elif s["stage"] == "reopening" and now - s["t"] > S.HELPER_REPLY_S:
            s["notes"].append("the EMG helper did not say it opened the Porti7 again within %g s" % S.HELPER_REPLY_S)
            self._signal_done(now)

    def _signal_reopen(self, now: float) -> None:
        """The helper opens the Porti7 again, into the first segment asked for meanwhile (or a new gap folder)."""
        s = self.signal
        s["stage"], s["t"] = "reopening", now
        if self.held_segments:
            folder = self.held_segments.pop(0)
        else:
            folder = str(self.store.gap_dir((self.engine.gap_n if self.engine is not None else 0) + 1))
        if not self._helper_send({"cmd": "reopen", "folder": folder}, now):
            s["notes"].append("no EMG helper to open the Porti7 again")
            self._signal_done(now)

    def _signal_done(self, now: float) -> None:
        """Always answered (decision 5); then the segments that waited go to the helper."""
        s, self.signal = self.signal, None
        self.notices.pop("signal_long", None)
        rc = s["rc"]
        result = "not run" if rc is None else SIGNAL_RESULT.get(rc, "it ended with exit code %s" % rc)
        text = "; ".join([result] + s["notes"])
        ok = rc == 0 and not s["notes"]
        held, self.held_segments = self.held_segments, []
        for folder in held:
            self._helper_send({"cmd": "segment", "folder": folder}, now)
        self._log("signal_check", now, stage="done", rc=rc, ok=ok, text=text)
        self._event({"ev": "signal_check_done", "ok": ok, "text": text}, now)

    def _watch_beat(self, now: float) -> None:
        p = self.beat_proc
        if p is None or p.is_alive():
            return
        self.beat_proc = None
        if p.exitcode not in (0, None):
            self.notices["beat"] = ("THE BEAT STOPPED (exit code %s): the round goes on without its ticks; beats.csv "
                                    "shows where they stopped." % p.exitcode)
            self._log("beat_died", now, exit_code=p.exitcode)

    def _check_power(self) -> None:
        mains = mains_power()
        self.checks["power"] = {True: (True, "on mains power"), False: (
            False, "ON BATTERY: plug the laptop in")}.get(mains, (None, "mains power unknown"))

    def _watch_checks(self, now: float) -> None:
        """The start checks, once a second: shown on the laptop at the checks step, logged when they change."""
        if now - self.t_checks < S.HELPER_ASK_S - EPS:
            return
        self.t_checks = now
        self._check_power()
        if self.helper_opened is not None:
            self.checks["helper"] = self.helper_opened
        h, unknown = self.helper, ""                     # why its last answer no longer stands for now
        if h is not None and not h.alive():
            unknown = "the EMG helper has stopped"
            self.checks["helper"] = (False, "%s (exit code %s)" % (unknown, h.exit_code))
        elif self.helper_silent:
            unknown = "the EMG helper does not answer"
            self.checks["helper"] = (False, "%s (nothing for %.0f s)" % (unknown, now - self.t_heard))
        elif self.released:
            unknown = "the signal check has the Porti7"
        if unknown:
            self.checks["pairs"] = (None, "the pairs not known: %s" % unknown)
            self.checks["sync"] = (None, "the sync chips not known: %s" % unknown)
        alive = {} if unknown else self.helper_status.get("alive") or {}
        if alive:
            flat = [m for m, ok in alive.items() if not ok]
            self.checks["pairs"] = (not flat, "the pairs alive: %s" % ", ".join(alive) if not flat else
                                    "pairs FLAT: %s (electrodes, leads)" % ", ".join(flat))
        chips = None if unknown else self.helper_status.get("chips")
        if chips is not None:
            self.checks["sync"] = (chips > 0, "%d sync chips in the last second" % chips if chips else
                                   "NO sync chips in the last second: the sync board (COM3)")
        states = {k: v[0] for k, v in self.checks.items()}       # a count in a text changes every second: not news
        if states != self._checks_logged:
            self._checks_logged = states
            self._log("start_checks", now, **{k: list(v) for k, v in self.checks.items()})

    def _check_lines(self):
        """The start checks as the laptop's do lines, and a red line for each that is not OK."""
        lines, bad = ["The program's start checks:"], []
        for name in CHECK_ORDER:
            ok, text = self.checks.get(name, (None, name))
            lines.append(("OK      " if ok else "NOT OK  " if ok is False else "...     ") + text)
            if ok is False:
                bad.append("START CHECK: " + text)
        return lines, bad

    # ---- the stand-in's scripted keys ----------------------------------------------------------------------------
    def _auto(self, now: float) -> None:
        if self.engine is None:
            return
        if self.faults is not None:
            self.faults.tick(now, self.engine, self._key, self._act)
        if self.driver is not None:
            self.driver.tick(now)

    def _act(self, name: str) -> None:
        now = self.clock()
        self._log("fault_script", now, action=name)
        if name == "flat_AD":
            self.flat = self._helper_send({"cmd": "fault", "kind": "flat", "muscle": "AD"}, now)
        elif name == "dip":
            self.dip = self.stand_in
        elif name == "kill":
            self.kill()

    # ---- the engine, its commands, the keys ---------------------------------------------------------------------
    def _engine_tick(self, now: float) -> None:
        if self.engine is None:
            return
        r = self.rnd
        self.live = live_from(r.status) if r is not None else None      # the round's own status, also after it ended
        if r is not None:
            rows = r.new_rows()
            if rows is not None:
                self.engine.feed(rows)
        self.engine.tick(now, self.live)

    def _run_commands(self, now: float) -> None:
        if self.engine is None:
            return
        for c in self.engine.commands():
            self._do(c, now)

    def _do(self, c: dict, now: float) -> None:
        self.sent.append(c)
        handler = getattr(self, "_cmd_" + str(c.get("do")), None)
        if handler is None:
            self._log("unknown_command", now, command=str(c))
            return
        handler(c, now)

    def _cmd_start_round(self, c: dict, now: float) -> None:
        if not (c.get("cfg") or {}).get("dry"):
            _guard("a round that is not the stand-in's")
        if self.flat:                                    # the fault script's flat pair lasts its own round only
            self.flat = False
            self._helper_send({"cmd": "fault", "kind": "none", "muscle": "AD"}, now)
        hand = None
        if self.dip:                                     # the fault script's light press: this round only
            self.dip = False
            import stand_in                                 # the stand-in only (faults are refused at the robot)
            hand = stand_in.dipping_hand
            self._log("stand_in_hand", now, folder=os.path.basename(str(c.get("folder"))), hand="dipping_hand")
        try:
            r = RoundProc(self.ctx, round_proc.make_cfg(**c["cfg"]), self.log_minutes, self.clock, hand=hand)
        except Exception as e:
            self._log("round_process", now, folder=str(c.get("folder")), what="not made: %s: %s" % (
                type(e).__name__, e))
            self._event({"ev": "round_failed", "folder": c.get("folder"),
                         "why": "its process could not be made: %s: %s" % (type(e).__name__, e)}, now)
            return
        self.rnd = r
        self._start_or_hold(r, now)

    def _start_or_hold(self, r: RoundProc, now: float) -> None:
        """Never two programs on the robot: the start waits while an older round's process lives, while the zero check
        runs, and, before a real round, while another program holds a connection to the robot (the final review's I3:
        the laptop names it, the experimenter closes it). _watch_rounds starts it once none is left."""
        older = [w for w in self.watched if w.alive()]
        zero = self._zero_running()
        busy = self._robot_busy(r, now)
        if older or zero or busy:
            self.held_start = r
            self._log("start_held_by_shell", now, folder=r.name,
                      waits_for=[w.name for w in older] + (["the zero check"] if zero else [])
                      + ["a program connected to the robot: %s" % _describe(c) for c in busy])
            return
        self._start_proc(r, now)

    def _robot_busy(self, r: RoundProc, now: float) -> list:
        """Before a real round (never the stand-in's): every other program's connection to the robot, from Windows' TCP
        table (no socket is opened). A table that cannot be read holds nothing: the round starts and the log says so,
        since the program never stops the experiment on a check that could not be made."""
        cfg = getattr(r, "cfg", None)
        if cfg is None or getattr(cfg, "dry", True):
            return []
        from run_controller import HAPTIC_IP              # the build's own address of the robot
        found = tcp_connections(HAPTIC_IP)
        if found is None:
            if not r.busy_unknown:
                r.busy_unknown = True
                self._log("robot_connections_unknown", now, folder=r.name, ip=HAPTIC_IP)
            return []
        r.busy = [c for c in found if c.get("pid") != os.getpid()]
        return r.busy

    def _cmd_loop_key(self, c: dict, now: float) -> None:
        r, key = self.rnd, str(c.get("key"))
        if key == "u" and r is not None and r in self._u_first:
            return                                       # this U went on its queue already, before the engine (M4)
        if r is None or r.ended or (r.started and not r.proc.is_alive()):
            self._log("loop_key_dropped", now, key=key, folder=r.name if r is not None else "",
                      why="no round process" if r is None else "its process has ended")
            return
        r.keys.put(key)                                  # a round still waiting to start gets it when it starts

    def _cmd_beat(self, c: dict, now: float) -> None:
        import beat
        if self.beat_proc is not None and self.beat_proc.is_alive():
            self.beat_stop.set()
            self._log("beat_replaced", now)
        self.beat_stop = self.ctx.Event()
        path = store.free_name(Path(str(c["csv"])))     # never over a beats file there (the final review's M2)
        p = self.ctx.Process(target=beat.run_beat, args=(float(c["t_b"]), dict(c["timing"]), str(path), self.sound,
                                                         self.beat_stop, bool(c.get("count_only"))), name="beat")
        try:
            p.start()
        except Exception as e:
            self.notices["beat"] = "THE BEAT COULD NOT START: %s: %s. The round goes on without its ticks." % (
                type(e).__name__, e)
            self._log("beat_not_started", now, error=self.notices["beat"])
            return
        self.beat_proc = p
        self.notices.pop("beat", None)
        self._log("beat_process", now, pid=p.pid, lead_s=round(float(c["t_b"]) - self.clock(), 3), csv=str(path),
                  taken=path.name != Path(str(c["csv"])).name)

    def _cmd_beat_stop(self, c: dict, now: float) -> None:
        if self.beat_stop is not None:
            self.beat_stop.set()

    def _cmd_segment(self, c: dict, now: float) -> None:
        folder = str(c.get("folder"))
        if self.signal is not None:                      # the helper has let the Porti7 go: after it opens it again
            self.held_segments.append(folder)
            self._log("segment_held", now, folder=folder)
            return
        self._helper_send({"cmd": "segment", "folder": folder}, now)

    def _cmd_lamps(self, c: dict, now: float) -> None:
        folder = str(c["folder"])
        py = sys.executable if self.stand_in else self._emg_python()
        if py is None:
            self._event({"ev": "lamps", "folder": folder, "result": {
                "all_ok": False, "error": "no EMG Python at %s: the lamps cannot run" % VENV_PYTHON}}, now)
            return
        cmd = [py, "-B", str(HERE / "lamps.py"), folder, "--help-round", "1" if c.get("help") else "0", "--planned",
               repr(float(c.get("planned_s") or 0.0))] + (["--stand-in"] if self.stand_in else [])
        if c.get("helper_gone"):                         # the EMG and sync lamps say why they are red (M9)
            cmd += ["--helper-gone", str(c["helper_gone"])]
        self.jobs.append(Job("lamps", cmd, cwd=str(HERE), folder=folder))

    def _cmd_zero_check(self, c: dict, now: float) -> None:
        if self.stand_in:
            self._log("zero_check_skipped", now, why="the stand-in has no robot")
            self._event({"ev": "zero_check", "ok": True, "text": "skipped on the stand-in (no robot): not checked"},
                        now)
            return
        if any(w.alive() for w in self.watched):
            self._event({"ev": "zero_check", "ok": False, "text": "not checked: a round's robot loop is still on (only "
                                                                  "one program may talk to the robot)"}, now)
            return
        _guard("the zero check on the robot")
        self.jobs.append(Job("zero_check", [sys.executable, "-B", str(HM / "hm_force_zero_check.py")], cwd=str(HM)))

    def _cmd_signal_check(self, c: dict, now: float) -> None:
        self._signal_start(now)

    def _cmd_sound(self, c: dict, now: float) -> None:
        name = str(c.get("name"))
        if not self.sound or name not in S.BEAT_TONES:
            self._log("sound_silent", now, name=name)
            return
        import beat
        import winsound
        freq, ms = S.BEAT_TONES[name]
        wav = beat.make_wav(freq, ms)
        threading.Thread(target=winsound.PlaySound, args=(wav, winsound.SND_MEMORY), daemon=True).start()

    def _beep(self, n: int) -> None:
        try:
            from run_controller import beep             # the build's own beeps (map_orientation.beep_async does this)
        except Exception as e:
            self._log("beep_failed", self.clock(), error="%s: %s" % (type(e).__name__, e))
            return
        threading.Thread(target=beep, args=(n,), daemon=True).start()

    def _cmd_approve(self, c: dict, now: float) -> None:
        """Call 1: Y writes the approval of the version running now into the data root, then the engine asks again."""
        try:
            cf, sf = approvals.controller_files(), approvals.study_files()
            b, s = approvals.fingerprint(cf), approvals.fingerprint(sf)
            approvals.approve(str(self.approval_path), b, s, approvals.file_hashes(cf + sf),
                              "approved with Y at %s (%s) in the session program" % (self.code, self.row.kind))
            self._approved = True
            ev = {"ev": "approved", "ok": True, "text": "approved: controller %s, study %s" % (b, s)}
        except Exception as e:
            ev = {"ev": "approved", "ok": False, "text": "%s: %s" % (type(e).__name__, e)}
        self._log("approval_written", now, ok=ev["ok"], text=ev["text"], path=str(self.approval_path))
        self._event(ev, now)

    def _cmd_quit(self, c: dict, now: float) -> None:
        self.done = True
        self._log("session_over", now, outcome=self.engine.outcome if self.engine is not None else "")

    def _cmd_close(self, c: dict, now: float) -> None:
        """The program closes and the session does not end (a refused start, call 1): close() runs as at a normal end,
        and session.json stays where the engine left it, so the next start of the code resumes there."""
        self.done = True
        self._log("program_closes", now, why=str(c.get("why", "")), state=self.engine.state if self.engine else "")

    def _key(self, name: str, now: float) -> None:
        """A key from either keyboard (or the scripted one) to the engine, and its commands at once. U goes on every live
        round's key queue first, before the engine (whose key writes session.json before its commands go out: the final
        review's M4), and the engine's own U to that loop is then not sent again; U is the build's safe stop, so a loop
        that is ending anyway may have it too. If the engine fails on U, U has reached those loops all the same. While
        the program closes (close()), only U acts."""
        if self.engine is None:
            return
        self.notices.pop("close", None)
        if name == "u":
            self._u_first = [r for r in self.watched if r.alive()]
            for r in self._u_first:
                r.keys.put("u")
            if self._u_first:
                self._log("u_sent_first", now, folders=[r.name for r in self._u_first])
        if self.closing:
            self._u_first = []
            if name != "u":
                self._log("key_while_closing", now, key=name)
            return
        try:
            try:
                self.engine.key(name, now)
            except Exception as e:
                self._log("key_error", now, key=name, error="%s: %s" % (type(e).__name__, e))
                self.notices["error:key"] = "THE PROGRAM HAD AN ERROR on the key %s (logged): %s" % (name, e)
                if name == "u":
                    for r in self.watched:
                        if r.alive() and r not in self._u_first:
                            r.keys.put("u")
                            self._log("u_sent_straight", now, folder=r.name)
                return
            self._guarded("commands", self._run_commands, now)
        finally:
            self._u_first = []

    def _watch_focus(self, now: float) -> None:
        if self.focus is None or now - self.t_focus < S.FOCUS_EVERY_S - EPS:
            return
        self.t_focus = now
        try:
            self.focus_lost = not bool(self.focus())
        except Exception:                                # as window.keyboard_focus: not knowing is not lost
            self.focus_lost = False

    # ---- what the windows show ------------------------------------------------------------------------------------
    def _robot_red(self) -> list:
        r = self.rnd
        if r is None or not r.started:
            return []
        return red_lines(r.status, alive=r.proc.is_alive(), hung=r.hung, quiet_s=r.quiet(self.clock()),
                         beat_seen=r.beat > 0, fatal=r.fatal, focus_lost=False)

    def shell_red(self) -> list:
        """The shell's red lines: the build's, in its order (CLICK THIS WINDOW last of them), then the shell's own."""
        lines = self._robot_red() + ([CLICK] if self.focus_lost else [])
        if self.held_start is not None:
            older = [w.name for w in self.watched if w.alive()]
            if older:
                lines.append("The last round's process is still ending: the next round starts once it has ended "
                             "(%s)." % ", ".join(older))
            if self._zero_running():
                lines.append(ZERO_WAIT)
            busy = getattr(self.held_start, "busy", None)
            if busy:
                lines.append(ROBOT_BUSY % "; ".join(_describe(c) for c in busy))
        if "closing" in self.notices:
            lines.append(self.notices["closing"])
        for key in ("helper", "helper_silent"):
            if key in self.notices:
                lines.append(self.notices[key])
        no_emg = self._no_emg_line()
        if no_emg:
            lines.append(no_emg)
        for key in ("signal_long", "emg", "beat", "close"):
            if key in self.notices:
                lines.append(self.notices[key])
        lines += [text for key, text in sorted(self.notices.items()) if key.startswith("error:")]
        return lines

    def _no_emg_line(self) -> str:
        """NO EMG IS BEING RECORDED while the helper has let the Porti7 go or a segment waits for it, outside the pause
        (in the pause the signal check is what the pause is for; the engine lets P carry on while it runs, review of
        Task 10, finding 3)."""
        if not (self.released or self.held_segments):
            return ""
        if self.engine is not None and self.engine.state == "paused":
            return ""
        return NO_EMG_CHECK if self.signal is not None else NO_EMG_REOPEN

    def laptop_view(self):
        """The engine's laptop view with the shell's red lines on top (the engine's own repeat of a fatal message left
        out) and, at the checks step, the start checks."""
        if self.engine is None:
            title = "%s, %s%s" % (self.code, self.row.kind, ", STAND-IN (no robot)" if self.stand_in else "")
            if self.waiting:
                lines = []
                for w in self.waiting:                   # each with what to do if it stays (the final review's M5)
                    name = process_name(w.get("pid"))
                    hint = WAIT_HINT_ROUND if w["what"] == "round" else WAIT_HINT_HELPER
                    lines.append("%s (process %s, %.0f s). Nothing starts until it has ended. %s" % (
                        WAIT_TEXT if w["what"] == "round" else WAIT_HELPER, w.get("pid"),
                        self.clock() - self.t_wait, hint % (w.get("pid"), ", " + name if name else "")))
                return engine.LaptopView(title=title, step="Starting: the last session's processes first",
                                         prompt="\n".join(lines), red="\n".join(self.shell_red()))
            return engine.LaptopView(title=title, step="Starting", prompt=self.start_error or "Starting.",
                                     red="\n".join(([self.start_error] if self.start_error else []) + self.shell_red()))
        v = self.engine.laptop()
        shell = self.shell_red()
        fatal = self.rnd.fatal if self.rnd is not None else ""
        own = [line for line in v.red.split("\n") if line and line not in shell and not (fatal and line == SAID + fatal)]
        if self.engine.state == "checks":
            lines, bad = self._check_lines()
            v.do = list(v.do) + lines
            shell = shell + bad
        v.red = "\n".join(shell + own)
        return v

    def tv_view(self):
        if self.engine is None:
            return tv.TvView(screen="wait")
        if self.closing:                                 # the close waits for the lift: the round's own last line
            return tv.TvView(screen="message", message="\n".join(self.words.get("round.lift").tv))
        return tv_for(self.engine.tv(), self.engine.state, bool(self._robot_red()))

    def _draw(self, now: float) -> None:
        view, tvv = self.laptop_view(), self.tv_view()
        if self.windows:
            if self.panel is not None:
                self.panel.show(view)
            if self.screen is not None:
                self._fit_tv(now)
                self.screen.show(tvv)
                self.t_read = now
                self.canvas.draw_idle()
            return
        if self.screen is None:                          # headless: the TV's views still go through the TV's code
            self.screen = self._headless_screen()
        if self.screen:
            self.screen.show(tvv)

    def _fit_tv(self, now: float) -> None:
        """Before every frame: the TV's figure at its widget's real size (fit_tv_figure), logged when that changed it.
        The screen lays itself out again by itself (tv.TvScreen.show sees the figure's new size)."""
        fig, widget = self.canvas.figure, self.canvas.get_tk_widget()
        before = [round(fig.bbox.width), round(fig.bbox.height)]
        size = [int(widget.winfo_width()), int(widget.winfo_height())]
        if fit_tv_figure(fig, *size):
            self._log("tv_figure_fitted", now, before=before, after=[round(fig.bbox.width), round(fig.bbox.height)],
                      widget=size, dpi=float(fig.dpi))

    def _headless_screen(self):
        try:
            from matplotlib.backends.backend_agg import FigureCanvasAgg
            from matplotlib.figure import Figure
            fig = Figure(figsize=S.TV_VIEW["ref_inches"], dpi=S.TV_DPI)
            FigureCanvasAgg(fig)
            return tv.TvScreen(fig, self.words)
        except Exception as e:
            self._log("tv_not_made", self.clock(), error="%s: %s" % (type(e).__name__, e))
            return False

    def _on_draw(self, _event) -> None:
        if self.t_read is None:
            return
        r = self.rnd
        if r is not None and r.alive():
            r.frames.append((self.t_read, self.clock()))
        self.t_read = None

    # ---- the windows ----------------------------------------------------------------------------------------------
    def _open_windows(self) -> None:
        """The laptop window (the Tk root: the panel and every key) and the TV window (a Toplevel on the other monitor,
        borderless, never activated; with no other monitor a normal window on the laptop), with the sanding screen."""
        _guard("a window of the session program")
        self._real_pixels()                                 # first: real pixels, then the TV's rectangle again
        import tkinter as tk

        from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg
        from matplotlib.figure import Figure

        import laptop
        try:
            from safety import GUARD_LINE_N                # the build's shake guard line, for the live line
        except ImportError:
            GUARD_LINE_N = None
        root = self.tk_root = tk.Tk()
        root.title("Session %s%s" % (self.code, ", stand-in (no robot)" if self.stand_in else ""))
        sw, sh = root.winfo_screenwidth(), root.winfo_screenheight()
        L = S.LAPTOP
        w, h = round(L["w"] * sw), round(L["h"] * sh)
        root.geometry("%dx%d+%d+%d" % (w, h, round(L["x"] * sw), round(L["y"] * sh)))
        self.panel = laptop.LaptopPanel(root, guard_line=GUARD_LINE_N, width_px=w)
        top = tk.Toplevel(root)
        top.title("TV: the sanding screen")
        top.configure(bg=S.TV_LOOK["background"])
        place = tv_placement(self.monitor, (sw, sh))
        took = apply_tv_placement(top, place, tv_panel.never_take_focus)
        size = place["geometry"].split("+")[0].split("x")
        fig = Figure(figsize=(int(size[0]) / S.TV_DPI, int(size[1]) / S.TV_DPI), dpi=S.TV_DPI,
                     facecolor=S.TV_LOOK["background"])
        self.canvas = FigureCanvasTkAgg(fig, master=top)
        widget = self.canvas.get_tk_widget()
        widget.configure(takefocus=0, highlightthickness=0)
        widget.pack(fill="both", expand=True)
        self.screen = tv.TvScreen(fig, self.words)
        self.canvas.mpl_connect("draw_event", self._on_draw)
        root.bind_all("<KeyPress>", self._on_tk_key)
        for win in (root, top):
            win.protocol("WM_DELETE_WINDOW", self._on_close_window)
        root.update()
        try:
            root.focus_force()
        except tk.TclError:
            pass
        if self.focus is None:
            self.focus = lambda: root.focus_displayof() is not None
        self._fit_tv(self.clock())                          # the widget is mapped now: the figure at its real size
        self._log("windows", self.clock(), tv=place, never_takes_focus=took, laptop=[w, h], screen=[sw, sh],
                  tv_widget=[widget.winfo_width(), widget.winfo_height()],
                  tv_figure=[round(fig.bbox.width), round(fig.bbox.height)], tv_dpi=float(fig.dpi))

    def _on_tk_key(self, event) -> None:
        name = key_name(event.keysym, getattr(event, "state", 0))
        if name is not None:
            self._key(name, self.clock())

    def _on_close_window(self) -> None:
        """The window's close button always closes the program the safe way, also when no tick runs (review of Task
        10, finding 7): Tk's loop is ended here, and run() then closes as at a normal end (close(): a round still on
        gets "end", then Esc, and saves first). When the session is over or has not begun, at the first press; in a
        session at the second, the first saying how Q ends it properly (a key in between asks again), so a slip of the
        mouse does not end a session. At a refused start (call 1) at the first press too, as Q there: the program closes
        and the session stays at its checks (controller ruling, 12 November)."""
        now = self.clock()
        if self.engine is not None and not self.done and self.engine.close_refused(now, "the close button"):
            self._guarded("commands", self._run_commands, now)          # its "close": done, and logged
            self.done = True
            self._quit_tk()
            return
        over = self.engine is None or self.done or self.engine.state == "done"
        if not over and "close" not in self.notices:
            self.notices["close"] = CLOSE_AGAIN
            self._log("close_button", now, what="asked again")
            return
        self._log("close_button", now, what="the program closes", state=self.engine.state if self.engine else "")
        self.done = True
        self._quit_tk()

    def _quit_tk(self) -> None:
        """Ends Tk's loop, so run() goes on to close()."""
        try:
            if self.tk_root is not None:
                self.tk_root.quit()
        except Exception as e:                           # Tk is gone already: run() is past its loop
            self._log("tk_quit_failed", self.clock(), error="%s: %s" % (type(e).__name__, e))

    def _tk_tick(self) -> None:
        """One tick from Tk's loop (review of Task 10, finding 7). Whatever fails in it is logged and shown (the
        laptop's red error line) and the next tick is asked for all the same, so the heartbeat and the keys go on; Tk's
        loop ends once the session is over (or at run's max_s)."""
        t0 = time.monotonic()
        try:
            self._guarded("tick", lambda _now: self.tick(), self.clock())
        finally:
            if self.done or (self._t_end is not None and time.monotonic() >= self._t_end):
                self._quit_tk()
            else:
                wait_ms = (S.FRAME_MS / 1000.0 - (time.monotonic() - t0)) * 1000.0
                try:
                    self.tk_root.after(max(1, int(round(wait_ms))), self._tk_tick)
                except Exception as e:                   # Tk is gone: run() closes once its loop has returned
                    self._log("tick_not_asked", self.clock(), error="%s: %s" % (type(e).__name__, e))

    # ---- run and close ------------------------------------------------------------------------------------------
    def run(self, max_s: float | None = None) -> int:
        """Until the engine says quit (or max_s, for the tests); then close()."""
        t_end = None if max_s is None else time.monotonic() + max_s
        frame = S.FRAME_MS / 1000.0
        try:
            if self.windows and not self.done:
                self._open_windows()
                self._t_end = t_end
                self.tk_root.after(0, self._tk_tick)
                self.tk_root.mainloop()
            else:
                while not self.done and (t_end is None or time.monotonic() < t_end):
                    t0 = time.monotonic()
                    self.tick()
                    time.sleep(max(0.0, frame - (time.monotonic() - t0)))
        except KeyboardInterrupt:
            self._log("interrupted", self.clock())
        finally:
            self.close()
        return self.exit_code

    def close(self) -> None:
        """A round still on ends the build's safe way, as at a round's normal end: "end" (the press ramps off in
        contact), then the lift (the tool LIFT_CLEAR_M clear, at most LIFT_TIMEOUT_S, the laptop, the TV and the console
        saying so), then Esc (the device stops, the round saves), with the heartbeat kept (the final review's M7:
        "end" and "esc" went together, so the pipe went away under a tool still pressed on it). Ctrl+C does nothing
        more meanwhile, and only U acts. Then the beat stops, the lamps still running are waited for and logged, the
        helper closes its files and the lock goes. Never twice."""
        if self.closed:
            return
        self.closed = True
        old_sigint = None
        try:
            old_sigint = signal.signal(signal.SIGINT, signal.SIG_IGN)     # a second Ctrl+C must not stop the saving
        except ValueError:                               # not the main thread: nothing to change
            pass
        try:
            self._close()
        finally:
            if old_sigint is not None:
                try:
                    signal.signal(signal.SIGINT, old_sigint)
                except ValueError:
                    pass

    def _close_lift(self, live: list) -> None:
        """The close's wait for the lift: until every live round's tool is LIFT_CLEAR_M clear of the pipe (or its pipe
        is not on, or its loop has stopped), at most LIFT_TIMEOUT_S, as at a round's normal end; the heartbeat and the
        drain go on, and the windows show it."""
        t0 = time.monotonic()
        self.closing = True
        self.notices["closing"] = CLOSING % S.LIFT_TIMEOUT_S
        print(self.notices["closing"], flush=True)
        self._log("close_lift_wait", self.clock(), folders=[r.name for r in live], limit_s=S.LIFT_TIMEOUT_S)
        lifted = False
        while True:
            waiting = [r for r in live if r.alive() and not self._lifted(r)]
            if not waiting:
                lifted = True
                break
            if time.monotonic() - t0 >= S.LIFT_TIMEOUT_S:
                break
            for r in live:
                r.status[I["beat_window"]] += 1.0
                self._drain(r, self.clock())
            self._close_draw()
            time.sleep(S.FRAME_MS / 1000.0)
        self._log("close_lift", self.clock(), folders=[r.name for r in live], lifted=lifted,
                  waited_s=round(time.monotonic() - t0, 3))
        self.notices.pop("closing", None)

    def _lifted(self, r: RoundProc) -> bool:
        """The round's tool is LIFT_CLEAR_M clear of the pipe (engine._off, from its last position), or nothing presses
        on it: the pipe is not on, or the loop has stopped."""
        st = r.status
        if not st[I["scene_on"]] > 0 or st[I["stopped"]] > 0 or st[I["finished"]] > 0:
            return True
        off = -geometry.contact((float(st[I["x"]]), float(st[I["y"]]), float(st[I["z"]])))[0]
        return off >= S.LIFT_CLEAR_M

    def _close_draw(self) -> None:
        """The windows during the close's wait: drawn as in a tick, and Tk's events taken (the keys then reach _key,
        which lets only U act), so the laptop says what happens and the TV says to lift the tool."""
        try:
            self._draw(self.clock())
            if self.tk_root is not None:
                self.tk_root.update()
        except Exception as e:                           # a window that is gone: the close goes on without it
            self._log("close_draw_failed", self.clock(), error="%s: %s" % (type(e).__name__, e))

    def _close(self) -> None:
        self.done = True                    # a tick that Tk still runs during the wait does nothing (Ctrl+C left it on)
        now = self.clock()
        live = [r for r in self.watched if r.alive()]
        for r in live:
            r.keys.put("end")
            self._log("close_round", now, folder=r.name)
        if live:
            self._close_lift(live)
        for r in live:
            if r.alive():
                r.keys.put("esc")
        self.closing = False
        t_end = time.monotonic() + S.QUIT_WAIT_S
        while any(r.alive() for r in self.watched) and time.monotonic() < t_end:
            for r in self.watched:
                r.status[I["beat_window"]] += 1.0
                self._drain(r, self.clock())
            time.sleep(S.FRAME_MS / 1000.0)
        for r in self.watched:
            why = None
            if r.alive():                                # it did not end the safe way in QUIT_WAIT_S
                r.proc.terminate()
                r.proc.join(S.PROCESS_END_S)
                r.hung = True
                why = "its loop did not end within %g s of the program's close: the program ended it" % S.QUIT_WAIT_S
                self._log("round_process", self.clock(), folder=r.name, what="ended at the close")
            self._drain(r, self.clock())
            if not r.status[I["finished"]] > 0 and r.emergency != "done":     # never finished: what it held is saved
                self._emergency(r, self.clock(), why=why)
            if not r.frames_written:
                self._write_frames(r)
        if self.beat_stop is not None:
            self.beat_stop.set()
        if self.beat_proc is not None:
            self.beat_proc.join(S.HELPER_REPLY_S)
        while any(not j.done for j in self.jobs) and time.monotonic() < t_end:
            self._watch_jobs(self.clock())
            time.sleep(S.FRAME_MS / 1000.0)
        self._watch_jobs(self.clock())
        for j in self.jobs:
            j.kill()
            self._log("job_killed", self.clock(), what=j.what, **j.info)
        if self.helper is not None:
            self.helper.close(S.HELPER_REPLY_S)
            for ev in self.helper.poll_events():
                self._helper_event(ev, self.clock())
        self._log("shell_end", self.clock(), exit_code=self.exit_code,
                  outcome=self.engine.outcome if self.engine is not None else "")
        self._release_lock()
        if self.tk_root is not None:
            try:
                self.tk_root.destroy()
            except Exception:                            # already gone
                pass
            self.tk_root = None


if __name__ == "__main__":
    sys.exit(main())
