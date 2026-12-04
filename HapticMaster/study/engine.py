"""The session program's brain: the state machine that walks one participant through every step in the drawn order
(PLAN sections 4 to 8), with the experimenter's controls (section 6), the restart after a crash and the approvals
(call 1). It has no window, no process and no socket, so the shell (session.py) can call it every 50 ms and the tests
can drive it in virtual time. It never imports Tk, a matplotlib backend, multiprocessing or the build's loop.

What the shell does with it, every tick (FRAME_MS):
    engine.event(ev, now)     what the round's process, the EMG and sync helper, the lamps and the zero check report
    engine.key(name, now)     a key from either keyboard (both land in the laptop window; the TV never takes them)
    engine.feed(rows)         the robot's positions since the last tick, (time_s, x, y, z) in the round's robot time base
    engine.tick(now, live)    time moves on; live is the round's shared status, None between rounds
    engine.commands()         what the shell must do now; drained
    engine.tv(), laptop()     what the TV and the laptop show now
Engine(...) raises SessionExists when the code's folder holds a session already, so its session.json is never written
over; the shell then offers Engine(..., resume=store.load_state(), is_saved=...), built only once the crashed round's
process has ended. is_saved(folder) says whether a round's folder holds its saved robot files (samples.csv). verdict is
the shell's function verdict(mid) -> approvals.Verdict (level, text, changed), closed over the code's kind, the
fingerprints as they are when it is called, the files and the approval file. The engine calls it and commands
{"do": "approve"}; it never reads or writes the file.

One round, as states (PLAN section 4; the phase numbers are round_session.PHASES):
    spawn      the round's folder takes the EMG segment, then the round's process starts
    scene      until the loop has the pipe on (the handle 1 cm clear); then phase 2
    ready      the strip, its start mark and "Press Space when you are ready" (the feel round: the bare pipe and its
               own line); Space starts the beat BEAT_LEAD_S ahead
    countin    from the first tick: phase 3, "3, 2, 1" with the ticks
    strip1     phase 4 (phase 7, free, in the free job and the feel round): the paint, the warnings and the timer
               (the feel round has only the timer)
    strip2     phase 5: the up-and-down strip
    lift       "end" (D3: the press ramps off over 1 s while touching) and phase 6; "Stop. Lift the tool off the pipe."
               until the tool is LIFT_CLEAR_M clear (from its position), then Esc. After LIFT_TIMEOUT_S the laptop
               asks, and only N sends Esc with the tool still on the pipe (the program never acts on its own)
    question   from Esc on, while the robot saves (spec section 4: at "tool 2 cm clear"): the 0 to 10 question, after
               main and weight rounds whose strokes ran to their end
    saving     answered (or no question) and the save not in yet. At the save the EMG goes on into the next gap folder;
               the rest waits for both the answer and the save
    rest       rest_s; the lamps run once the round's EMG segment is closed. A repeat follows a rest too (below)
    lamps_wait the rest is over and the lamps are not in yet
    lamps_red  a lamp is red: REDO on the laptop, "Please wait" on the TV; the experimenter decides (R or N)
    stopped    the run failed (U; its process died; its loop ended before the round's end or without a save; the loop
               stopped the help itself, or its log was full, while the strokes ran: its strokes ended the one way) or
               the round is lost; the laptop says what broke and what to do; the experimenter decides
A step without a round has its kind as the state (checks, words, chat, group_start, tlx, break, zero_check, end); then
done. paused is P's pause: "Short pause. Please wait." on the TV until P again.

The experimenter's controls (PLAN section 6). Ralph's rule (11 November): the program never stops, skips or changes the
experiment by itself; it offers choices and the experimenter decides. A lamp never repeats a round.
    R   in or after a round: the laptop asks why (1 they said wait, 2 distracted or did not focus, 3 something broke,
        4 they said stop); the digit confirms. A round still running ends ("end", the lift, Esc, the save). The run
        fails with its reason (in the log, NOTE_repeated_<reason>.txt in its folder, the next run's repeat_of) and the
        same round runs as the next attempt, after a rest of rest_s from its save (controller ruling: the repeat is the
        analysed attempt); R in a rest lets that rest run on
    U   the build's U first ("u": help off at once, damper 50), then the same end; then R, P, Q, H or N. After the
        strokes ran to their end, U only reaches the robot and the round stays good
    H   after U only, Y confirms: every later help-on round of this person runs with help off, labelled "withdrawn"
    P   in a round: a pause right after its question (right after the save when there is none); the lamps run meanwhile
        and P again goes on as at the rest's end, the pause having been the rest. Where nothing runs and nobody answers,
        or in a rest: a pause at once. In a pause S runs the signal check; P carries on even while it runs
    X   one extra round, not analysed: of the current round's kind, once that round's group or part is done (after a
        group's TLX and break, before the next group); at a step without a round, of the next round's kind, right
        before it. X again cancels
    Q   Y confirms: a round ends safely ("end", the lift, Esc), then the end step; session.json says "ended early". At a
        refused start (call 1), and at the approval question (no approved version yet), before any round, Q closes the
        program at once and the session stays at its checks (controller ruling, 12 November; the final review's C1):
        the next start of the code takes a fresh verdict there. At the question only Y, N and Q act
    C   when the clock is more than BEHIND_OFFER_S behind the plan: the uncut step ahead with the lowest cut rank is cut
    N   goes on at the steps that wait for it, at a red lamp, after a stop and after the lift timeout (logged)
        With skip (the shell's --skip: a walk-through alone, never a participant's session; the rehearsal of
        12 November) N also ends the wait in front of it (_skip): a round's time ends now, the round's one way ("end",
        the lift, Esc, the save), before its strokes too, and its question and rest follow as after any round; a rest
        ends now; the 0 to 10 question and the TLX are passed by, unanswered. Never the lift (Esc under a pressed tool),
        the robot's save or a pause. The log ("skip"), the run's record (skipped) and its outcome say what was skipped
While R, Q or H waits for its answer only its own keys act (R: 1 to 4, Esc cancels; Q and H: Y, N or Esc cancels); the
participant's keys and every other key are ignored and logged, except U, the robot's safe stop, which acts and closes
the question. The session does not move on meanwhile. A round runs at most MAX_RUNS times in all, whatever ended a run
(R, U, a break, the program closing: call 3); after the last failed run it is lost and N goes on.

A restart (resume) keeps everything before. A run that waited for the experimenter (stopped, a red lamp, lamps not in,
a pause) comes back as it was. A run whose loop had not finished is judged by is_saved: its strokes ran to their end
and its files are saved, so it is complete (its question asked if it had none yet); otherwise it failed ("program
closed", after a reason R had chosen) and runs again after a rest. Call 1 fails closed at the start for a participant
code: no check, or one that raises, refuses the start.

Every way a round's strokes end goes through _end_round, so "end" always comes before "esc" (RoundSession's end
protection). After a run's loop is over everything goes through _post; the session moves on through _advance, where
the pause set in a step without a round, the extra rounds and the cuts hook in.
"""
from __future__ import annotations

import dataclasses
import math
import time
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np

import geometry
import order
import paint
import settings as S
from store import STATE_FILE, Store, now_iso
from tv import TvView

PHASE = {"arm": 1, "ready": 2, "countin": 3, "strip1": 4, "strip2": 5, "ending": 6, "free": 7}   # round_session.PHASES
N_STEPS = ("checks", "words", "chat", "group_start", "break", "zero_check", "end")      # steps that wait for N
RUNNING = ("spawn", "scene", "ready", "countin", "strip1", "strip2", "free")           # the round's loop still runs
STROKES = ("strip1", "strip2", "free")                                                  # the paint and the warnings run
PIPE_STATES = RUNNING + ("lift",)                                                       # the TV shows the round
NUMBER_STATES = ("ready", "countin", "strip1", "strip2")                                # a learn round shows its number
WAIT_STATES = ("saving", "lamps_wait", "lamps_red", "stopped", "restarted")             # the TV says "Please wait"
HOLD_STATES = ("checks", "words", "chat", "group_start", "break", "zero_check", "stopped", "lamps_red",
               "lamps_wait")                            # nothing runs and nobody answers: P pauses at once
KEYS = ("n", "r", "p", "x", "u", "q", "h", "c", "y", "s", "1", "2", "3", "4", "esc", "space", "left", "right", "enter")
KEY_NAMES = {"return": "enter", "escape": "esc", " ": "space"}                         # Tk keysyms the shell may pass
PARTICIPANT_KEYS = ("space", "left", "right", "enter")                                  # never answer the experimenter
# at the 0 to 10 question and the TLX only, A and D move the marker as Left and Right do (Ralph, 12 November: the
# participant's keyboard, a 60 % one, has no arrow keys); anywhere else they are no key of the session
MARKER_KEYS = {"a": "left", "d": "right"}
# each question to the experimenter takes only these keys: those that answer it, those that cancel it (U aside)
CTL_KEYS = {"repeat": (("1", "2", "3", "4"), ("esc",)), "quit": (("y",), ("n", "esc")),        # R's digits: REASONS
            "help_off": (("y",), ("n", "esc"))}
UNLOCKED = ("pilot", "rehearsal")               # code kinds the approval never locks (call 1, approvals.verdict)
TLX_KEYS = ("tlx.mental", "tlx.physical", "tlx.temporal", "tlx.performance", "tlx.effort", "tlx.frustration")  # 6.7
EXTRA_WORDS = {"sit.down": ("sit.stop_rule",)}         # shown with the step's own words (the stop rule: protocol 4.7)
# a group's start shows its own words (_group_start_words): the posture, the ready question at groups 2 to 4, the line
LINE_STATES = ("spawn", "scene", "ready")               # a round's group or help line: from its spawn to its count-in
HELP_LINE_KINDS = ("weight_warmup", "weight", "free")   # rounds with a help line before them (protocol 6.9, 6.10, O40)
PART_NAMES = {"feel": "feeling the pipe", "learn": "learning the paint", "first": "first try, nobody explains", "teach": "teaching",
              "weight": "weight block", "free": "free job", "extra": "extra round"}
BARE_PARTS = ("sit", "feel")     # the TV shows the bare pipe, no strips, until learning the paint (Ralph, 12 November)
LAMPS = ("robot", "emg", "sync", "help")
# R's reasons (BUILD_PLAN Task 7, spec section 6): the digit, the note file's name part, the words
REASONS = {"1": ("wait", "they said wait"), "2": ("distracted", "distracted or did not focus"),
           "3": ("broke", "something broke"), "4": ("stop", "they said stop")}
CLOSED = ("program_closed", "program closed")           # a restart: a round whose loop had not finished runs again
NOT_AGAIN = "not run again: the session ended with Q"   # a chosen repeat that Q came before
SKIPPED = "skipped ahead (N)"                           # a run's outcome when N cut a wait of it short (skip)
LIFT_ASK = "The tool is still on the pipe: ask them to lift it off, or N to end the round anyway."    # the controller
AGAIN = "R runs the round again; N goes on without it."
APPROVE_ASK = "Approve this controller and study version for every participant? Y"   # BUILD_PLAN Task 7 (call 1)
# a refused start (call 1): Q closes the program and the session stays at its checks (controller ruling, 12 November);
# where the version check itself failed, approving cannot help
CLOSE_REFUSED = "Q closes the program. Approve with --approve-build, then start this code again."
CLOSE_UNCHECKED = "Q closes the program; start this code again once the version can be checked."
REFUSED_CLOSED = "refused start, program closed"        # the log's words for it
# the approval question (call 1: no approved version yet) holds the same way: Q closes the program and the session stays
# at its checks; its next start asks again (the final review's C1, 12 November: Q there ended the session, and the code
# could never start again)
CLOSE_ASK = "Q closes the program; the session stays at its start checks, and its next start asks again."
NOT_APPROVED_CLOSED = "start not approved, program closed"     # the log's words for it
REFUSED_WHAT, NOT_APPROVED_WHAT = "the start was refused", "the version was not approved"     # the console's last line
ASK_ONLY = "approve this version first (Y), or Q closes the program"     # any other key at the approval question
# the robot loop's own stop (a "safe" event that is not U: the build's watchdog, "window silent") and a full log end the
# round's strokes the one way; the experimenter decides after the save (the final review's I1 and I2, 12 November)
LOOP_STOP_RED = "THE ROBOT LOOP STOPPED THE HELP ITSELF (%s): help off, damper 50, for the rest of this round."
LOOP_STOP_WHY = {"window silent": "window silent: the program's beat to the loop stopped, so the build's watchdog "
                                  "stopped the help"}
LOG_FULL_RED = "THE ROBOT LOOP'S LOG IS FULL: its readings from here on are not recorded."
ENDED_THERE = "Its strokes ended there."
FAILED_ENDS = ("u", "r", "q", "safe", "log_full")      # the ways a run's strokes end that fail the run
# the study numbers SUMMARY.md lists with their status (settings.SOURCES), beside settings.CONTROLLER
SUMMARY_SETTINGS = ("TEMPO_PER_MIN", "COUNT_IN", "SPLIT", "ROUND_S", "WEIGHT_WARMUP_S", "REST_S", "F_LO", "F_HI",
                    "WARN_DELAY_S", "WARN_SHOW_S", "F_OFF_PIPE", "PAINT_SHARE", "FREE_CLEAN_AT", "FREE_MAX_S", "W_BLOCK",
                    "WEIGHT_CLEARED", "MAX_RUNS", "LIFT_CLEAR_M", "LIFT_TIMEOUT_S", "BEHIND_OFFER_S",
                    "USE_PROPOSED_MESSAGES")
EPS = 1e-9          # s: a float's rounding; a planned time counts as reached within it, so a tick on it is not late
# the free job's patch in the up-and-down strip's shape, so that paint.strip_distance measures how far off it the tool is
PATCH_AREA = {"y": (S.PATCH["y_from"] + S.PATCH["y_to"]) / 2, "half_width_m": (S.PATCH["y_to"] - S.PATCH["y_from"]) / 2,
              "theta_from": S.PATCH["theta_from"], "theta_to": S.PATCH["theta_to"]}


class SessionExists(Exception):
    """The code's folder holds a session already: a fresh start would write over its session.json. Nothing was written;
    the shell offers to resume it (Engine(..., resume=store.load_state()))."""


@dataclass
class Live:
    """The round's shared status (the build's loop.STATUS), read by the shell every tick from the round's own Shared,
    also after its process has ended (finished), until the next round's. t0 is the perf_counter time of the round's
    time 0 (samples.csv's time_s); a new Shared holds zeros until the loop sets it, and a status whose t0 is older than
    the run's spawn is an older round's and is not taken. The engine judges the tool's height from x, y, z itself
    (geometry.contact), so one source decides the lift."""
    scene_on: bool = False
    touching: bool = False
    contact_N: float = 0.0
    p_h: float = 0.0
    p_r: float = 0.0
    h_press: bool = False
    h_stroke: bool = False
    err: float = 0.0
    trips: float = 0.0
    sigma: float = 0.0
    rate: float = 0.0
    gaps: float = 0.0
    safe: bool = False
    flagged: bool = False
    finished: bool = False
    stopped: bool = False
    error: bool = False
    ready: bool = False
    x: float = 0.0
    y: float = 0.0
    z: float = 0.0
    W: float = 0.0
    t0: float = 0.0
    link_ok: bool = True
    missed: float = 0.0
    speed: float = 0.0


@dataclass
class LaptopView:
    """What the laptop shows now (PLAN section 1). red is the engine's own red lines; the shell puts its own (LOOP DIED,
    ...) above them."""
    title: str = ""
    step: str = ""
    say: list = field(default_factory=list)
    do: list = field(default_factory=list)
    draft: bool = False
    next: str = ""
    clock: str = ""
    prompt: str = ""
    red: str = ""
    lamps: dict = field(default_factory=dict)
    live: dict = field(default_factory=dict)
    keys: str = ""


@dataclass(eq=False)
class Run:
    """One run of one round: an attempt, or an extra round (X)."""
    step: order.Step
    spec: order.RoundSpec
    attempt: int
    folder: Path
    help: bool                       # the help this run really has (the order's, unless H withdrew it)
    setting: str                     # the folder's setting: "off", "on" or "withdrawn"
    timing: S.RoundTiming
    t_spawn: float
    side: paint.StripPaint
    updown: paint.StripPaint
    patch: paint.PatchPaint | None
    warn: paint.Warnings
    step_i: int = 0                  # the step in the drawn list whose round this is (an extra: the round it copies)
    extra_nr: int | None = None
    repeat_of: str = ""
    t0: float = 0.0                  # the round's time 0 in perf_counter seconds, once its loop reports it
    t_b: float | None = None         # the first count-in tick
    t_end: float | None = None       # "end" sent
    t_lift: float | None = None
    lift_late: bool = False          # LIFT_TIMEOUT_S passed with the tool still on the pipe: the laptop asks
    t_esc: float | None = None       # Esc sent: the tool clear, or N after the lift timeout
    t_finished: float | None = None  # the loop's finished flag first seen while no save had come
    fatal: str = ""                  # the loop's own fatal text, if it sent one
    phase: int = 0                   # the last phase sent to the loop
    strip: int = 1                   # the strip in use: 1 sideways, 2 up and down
    warning: str | None = None       # the warning's words key shown now
    last_row_t: float | None = None
    ended: str = ""                  # how the strokes ended: "end" (their time), "clean" (the free job), "u", "r", "q",
    #                                  or from the loop's side "safe" (its own stop) or "log_full"
    fault: str = ""                  # the round broke: why
    saved: dict | None = None        # the round_saved event
    segment_closed: bool = False
    lamps_sent: bool = False
    lamps: dict | None = None
    answer: int | None = None
    shake: bool = False              # the shake guard would have fired in this run (it only logs, D6)
    u: bool = False                  # U while its strokes ran: the run counts as failed
    u_sent: bool = False             # U reached this run's loop (the laptop's live line says "SAFE (U)" only then)
    safe_stop: str = ""              # the robot loop stopped the help itself, not U: its words ("window silent")
    log_full: bool = False           # the robot loop's log was full: its later readings were not recorded
    repeat: str = ""                 # R's reason (or "program closed"): the run failed and the round runs again
    reason_slug: str = ""            # the reason in the note's name: NOTE_repeated_<slug>.txt
    reason_key: str = ""             # R's digit ("" for a restart)
    closed: bool = False             # the program closed before this run's loop had finished (a restart)
    t_over: float | None = None      # its loop was over: the save came, or it broke; a repeat's rest counts from here
    lost: bool = False               # no run was left after this one failed (MAX_RUNS): the round is lost
    skipped: str = ""                # what N cut short in this run (skip): its time, its question, its rest
    outcome: str = "running"

    def record(self) -> dict:
        ok, why = lamps_verdict(self.lamps) if self.lamps is not None else (None, "")
        base = self.step.round
        return {"round_nr": self.step.round_nr, "step_nr": self.step.nr, "step_i": self.step_i, "kind": self.spec.kind,
                "base_kind": base.kind if base is not None else "", "analysed": self.spec.analysed,
                "setting": self.setting, "help": self.help, "attempt": self.attempt, "extra_nr": self.extra_nr,
                "repeat_of": self.repeat_of, "folder": self.folder.name, "t_b": self.t_b, "t_end": self.t_end,
                "t_esc": self.t_esc, "t_over": self.t_over, "lift_late": self.lift_late, "ended": self.ended,
                "fault": self.fault, "fatal": self.fatal, "saved": self.saved, "lamps_sent": self.lamps_sent,
                "lamps_ok": ok, "lamps_why": why, "lamps": self.lamps, "answer": self.answer, "shake": self.shake,
                "u": self.u, "safe_stop": self.safe_stop, "log_full": self.log_full, "repeat": self.repeat,
                "reason_slug": self.reason_slug, "reason_key": self.reason_key, "closed": self.closed,
                "lost": self.lost, "skipped": self.skipped, "outcome": self.outcome}


# a run's record fields that a restart puts back as they were (session.json, Run.record); the perf times among them
# are the old process's and are moved onto the new one's clock
RESTORED = ("t_b", "t_end", "t_esc", "t_over", "lift_late", "ended", "fault", "fatal", "saved", "lamps", "answer",
            "shake", "u", "safe_stop", "log_full", "repeat", "reason_slug", "reason_key", "closed", "lost", "skipped",
            "outcome")
PERF_FIELDS = ("t_b", "t_end", "t_esc", "t_over")


def count_in_timing(length_s: float) -> S.RoundTiming:
    """The beat of a round without one (the free job, the feel round): the count-in alone (beat.run_beat's
    count_only), so no strokes: n1 = n2 = 0."""
    period = 60.0 / S.TEMPO_PER_MIN                      # s a tick, as settings.round_timing (60 s a minute)
    t = S.COUNT_IN * period
    return S.RoundTiming(period_s=period, n_count=S.COUNT_IN, n1=0, n2=0, length_s=float(length_s), t_strokes_s=t,
                         t_switch_s=t)


def extra_spec(base: order.RoundSpec) -> order.RoundSpec:
    """X: one more round like base, not analysed: no 0 to 10 question and no group line. Its help, weight, length,
    beat, strips, rest and force number are base's: an extra of the learn kind shows the number as the learn rounds do
    (controller ruling: the number belongs to learning the paint)."""
    return dataclasses.replace(base, kind="extra", analysed=False, question=False, group=None, index_in_group=None)


def lamps_verdict(result) -> tuple[bool, str]:
    """(all OK, what is red). A result that is not the lamps' dict, or says nothing, counts as red: it was not checked."""
    if not isinstance(result, dict):
        return False, "the lamps gave no result"
    why = []
    for name in LAMPS:
        lamp = result.get(name)
        if isinstance(lamp, dict) and not lamp.get("ok", False):
            why.append("%s: %s" % (name, lamp.get("why") or "red"))
    ok = result.get("all_ok") is True and not why
    if not ok and not why:
        why.append(str(result.get("error") or "the lamps could not be checked"))
    return ok, "; ".join(why)


def _whole(x: float) -> int:
    return int(math.floor(x + 0.5))                      # as the TV rounds a shown number (tv.py)


def _mmss(s: float) -> str:
    m, sec = divmod(int(round(abs(s))), 60)
    return "%d:%02d" % (m, sec)


def _end_words(line: str) -> str:
    """'0: no effort at all' -> 'no effort at all': the 0 to 10 scale draws its own digits under the marks (tv.py)."""
    head, sep, tail = line.partition(": ")
    return tail if sep and head.strip().isdigit() else line


def _plain(v):
    """A command's value as the log can hold it: a dataclass (the RoundSpec) as its fields."""
    if dataclasses.is_dataclass(v) and not isinstance(v, type):
        return dataclasses.asdict(v)
    if isinstance(v, dict):
        return {k: _plain(x) for k, x in v.items()}
    return v


def _exists_text(code: str, store: Store) -> str:
    snap = store.load_state()
    if snap is None:
        what = ("; its session.json cannot be read, so it cannot be resumed: move that folder aside or use another "
                "code")
    else:
        what = " (step %s of %s, %s). Resume it (the program offers it) or use another code" % (
            snap.get("step_nr"), len(snap.get("steps") or []), snap.get("state"))
    return "%s already has a session in %s%s. Nothing was written." % (code, store.session_dir, what)


class Engine:
    def __init__(self, code: str, row: order.Row, steps: list, words, store: Store, now: float, build_fp: str = "",
                 study_fp: str = "", verdict=None, resume: dict | None = None, prbs_epoch: float = 0.0,
                 dry: bool = False, is_saved=None, skip: bool = False):
        if not steps:
            raise ValueError("no steps for " + str(code))
        if resume is None and (store.session_dir / STATE_FILE).exists():
            raise SessionExists(_exists_text(str(code), store))       # its session.json is never written over
        self.code, self.row, self.steps, self.words, self.store = str(code), row, list(steps), words, store
        self.build_fp, self.study_fp, self.verdict, self.is_saved = build_fp, study_fp, verdict, is_saved
        self.prbs_epoch, self.dry = float(prbs_epoch), bool(dry)
        self.skip = bool(skip)               # the shell's --skip: N also ends the wait in front of it (_skip)
        self._state = ""
        self.i = 0
        self.run: Run | None = None          # the round now, from its spawn until the session moves on
        self.last_run: Run | None = None
        self.runs: list[Run] = []
        self.help_withdrawn = False          # H: this person's remaining help-on rounds run with help off
        self.outcome = "running"
        self.ended_early = False             # Q
        self.closed_refused = False          # Q or the close button closed the program at a refused start
        self.gap_n = 0
        self.extra_n = 0
        self.t_start = now
        self.started_iso = now_iso()
        self.t_clock: float | None = None    # the participant's part began: the start checks are over
        self._attempts: dict[int, int] = {}
        self._cmds: list[dict] = []
        self._now = now
        self._t_step = now
        self._t_key: dict[str, float] = {}
        self._held: list | None = None       # log lines held back while a key acts, so that the key's own line is first
        self._why_not = ""                   # why the key now acting did nothing, for its log line
        self._dirty = False
        self._live: Live | None = None
        self._helper: dict = {}
        self._zero: dict | None = None
        self._ask: dict | None = None
        self._tlx: dict | None = None
        self._t_rest_end = now
        self._why = ""                       # the red line of a stopped round: what broke and what to do
        self._fatal = ""                     # the round's loop's own fatal text, until the next run starts
        self._fails_at_step = store.fail_count
        self._screen_sig = None
        self._ctl: dict | None = None        # R's, Q's or H's question, waiting for its answer
        self._pause_set = False              # P in a round: a pause right after its question (or save)
        self._paused: dict | None = None     # the pause now: its start, what comes after it, a red line it holds
        self._pauses: list[dict] = []
        self._signal = False                 # S: the signal check runs (the helper has let the Porti7 go)
        self._signal_last: dict | None = None
        self._extra: dict | None = None      # X: the round it copies (base_i), and the step it runs before
        self._helper_gone = ""               # the EMG helper is gone (the shell says why): the lamps run after the save
        self._cut: list[int] = []            # C: the steps cut, as indices
        self._cuts: list[dict] = []
        self._quit = False                   # Q confirmed: the end step, once a round has ended safely
        self._withdrawn_at: dict | None = None
        self._approval: dict | None = None   # the start checks' verdict (call 1): level, text, changed, cause
        self._mid_warn = ""                  # a version warning before the last round, when it is news
        self._mid_failed = False             # that warning is a check that raised, not a changed version
        self._mid_log: list[str] = []
        self._reds: list[list] = []          # every red line seen, with its session time (for the summary)
        self._red_set: set = set()
        self._summary_done = False           # SUMMARY.md written (it waits at the end step for the runs' lamps)
        self._old_failures: list[dict] = []  # files not written before a restart (session.json kept them)
        self._loop_run: Run | None = None    # the run whose robot loop is live: start_round sent, no save, no break
        self._held_start: tuple | None = None  # a start that waits for that loop to be over (never two loops)
        self._resume_to = None               # a restart: what N carries on to (controller ruling: hold until N)
        self._resume_what = ""
        self._restart_from = ""              # the state the snapshot had, kept while the restart holds
        self._fresh = (paint.StripPaint(*paint.strip_ranges(S.STRIP_SIDE)),
                       paint.StripPaint(*paint.strip_ranges(S.STRIP_UPDOWN)))      # the strips shown between rounds
        self._plan_start, total = [], 0.0
        for s in self.steps:                 # the plan's clock: each step's planned start, in seconds
            self._plan_start.append(total)
            total += s.minutes * 60.0
        self._where = self._places()
        if resume is not None:
            self._restore(resume, now)
        else:
            self._log("session_start", now, code=self.code, kind=row.kind, main=row.main, free=row.free,
                      steps=len(self.steps), rounds=len([s for s in self.steps if s.kind == "round"]), dry=self.dry,
                      build_fp=build_fp, study_fp=study_fp, prbs_epoch=self.prbs_epoch, skip=self.skip,
                      weight_block=any(s.round is not None and s.round.weight for s in self.steps))
            self._segment_gap(now)           # R12: everything recorded, between the rounds too, from the start
            self._enter_step(0, now)
        self._after_call(now)

    # ---- what the shell reads ------------------------------------------------------------------------------------
    @property
    def state(self) -> str:
        return self._state

    @property
    def step(self) -> order.Step:
        return self.steps[self.i]

    @property
    def phase(self) -> int:
        return self.run.phase if self.run is not None else 0

    @property
    def attempts(self) -> dict[int, int]:
        return dict(self._attempts)

    @property
    def asking(self) -> str | None:
        """The question open to the experimenter ("repeat", "quit", "help_off"), or None. While one is open the
        participant's keys are ignored, so the stand-in's keyboard waits."""
        return self._ctl["what"] if self._ctl is not None else None

    @property
    def refused(self) -> bool:
        """The start is refused (call 1) and no round has run: Q, or the close button, closes the program and the session
        stays at its checks (controller ruling, 12 November)."""
        return self._refused() and not self.runs

    @property
    def closes_on_q(self) -> bool:
        """Q, or the close button at its first press, closes the program and the session stays at its checks: at a
        refused start, and at the approval question (no approved version yet), before any round. At the question Q
        took the normal quit path before, and its Y ended the session, so the code could never start again (the final
        review's C1, 12 November)."""
        return (self._refused() or self._asks_approval()) and not self.runs

    @property
    def close_words(self) -> str:
        """What to do once the program has closed at its checks: at the approval question, start again and answer it; at
        a refused start, approve again when a file changed; where the check itself failed, approving cannot help."""
        a = self._approval or {}
        if a.get("level") in ("ask", "approving"):
            return CLOSE_ASK
        return CLOSE_REFUSED if a.get("cause") == "changed" else CLOSE_UNCHECKED

    @property
    def close_what(self) -> str:
        """Why the program closed at its checks, for the console's last line."""
        return NOT_APPROVED_WHAT if (self._approval or {}).get("level") in ("ask", "approving") else REFUSED_WHAT

    def close_refused(self, now: float, how: str) -> bool:
        """At a refused start or the approval question (closes_on_q): the program closes without ending the session.
        session.json stays at the checks step, the log says so, and {"do": "close"} goes to the shell; the next start of
        the code resumes at the checks and takes a fresh verdict there (_restore), so --approve-build, Y at the question
        or the approved version lets it go on. how: what closed it ("Q", "the close button"). False, and nothing done,
        anywhere else."""
        self._now = now
        if not self.closes_on_q:
            return False
        self._close_refused(now, how)
        self._after_call(now)
        return True

    def _close_refused(self, now: float, how: str) -> str:
        a = self._approval or {}
        ask = a.get("level") in ("ask", "approving")
        self.closed_refused = True
        self._log("refused_start_closed", now, text=NOT_APPROVED_CLOSED if ask else REFUSED_CLOSED, key=how,
                  level=a.get("level"), cause=a.get("cause"), changed=a.get("changed"), step_nr=self.step.nr)
        self._command(now, do="close", why="start not approved" if ask else "refused start")
        self._dirty = True
        return "the program closes (%s); the session stays at its checks" % (
            "the version is not approved" if ask else "the start is refused")

    def commands(self) -> list[dict]:
        out, self._cmds = self._cmds, []
        return out

    def behind_s(self) -> float:
        """Seconds behind the plan (negative when ahead); 0 before the clock starts."""
        if self.t_clock is None:
            return 0.0
        return (self._now - self.t_clock) - self._plan_now()

    # ---- what the shell tells it ---------------------------------------------------------------------------------
    def tick(self, now: float, live: Live | None) -> None:
        """live is taken for the run now only when its loop has reported a time 0 at or after the run's spawn: an older
        round's status (a slow shell) never moves a new round on. Its finished flag counts also while t0 is still 0
        (a loop that ended in its set-up never set one)."""
        self._now = now
        self._live = None
        run = self.run
        if run is not None and live is not None:
            fresh = live.t0 > 0.0 and live.t0 >= run.t_spawn - EPS
            if fresh:
                run.t0 = live.t0
                self._live = live
            if live.finished and (fresh or live.t0 == 0.0):
                self._finished(now, run)
        if run is not None and self.run is run:
            self._round_tick(now, self._live, run)
        self._after_call(now)

    def key(self, name: str, now: float) -> None:
        """A key from either keyboard. A key that acts arms its guard: the same key again within KEY_GUARD_S (an arrow
        within ARROW_GUARD_S) is ignored, and each such repeat keeps the guard armed, so a key held down for seconds
        acts once (the build's rule). A press that does nothing arms nothing: a Space before the pipe is on must not
        block the real Space a moment later."""
        self._now = now
        name = str(name).lower()
        name = KEY_NAMES.get(name, name)
        if name in MARKER_KEYS and self._ctl is None and self._open_ask() is not None:
            name = MARKER_KEYS[name]                        # A and D move the marker as the arrows do
        state = self.state
        guard = S.ARROW_GUARD_S if name in ("left", "right") else S.KEY_GUARD_S
        last = self._t_key.get(name)
        if last is not None and now - last < guard:
            self._t_key[name] = now
            self._ask_key(name, "ignored", now)
            self._log("key", now, key=name, state=state, what="ignored: held or pressed again within %g s" % guard)
            self._after_call(now)
            return
        self._held, self._why_not = [], ""
        try:
            what = self._dispatch(name, now)
        finally:
            held, self._held = self._held, None
        if what:
            self._t_key[name] = now
            self._dirty = True
        else:
            what = "ignored: " + (self._why_not or ("not used here" if name in KEYS else "not a key of the session"))
        self._log("key", now, key=name, state=state, what=what)
        for (event, t), fields in held:
            self._log(event, t, **fields)
        self._after_call(now)

    def event(self, ev: dict, now: float) -> None:
        """round_saved, round_failed, loop_fatal, segment_closed, lamps, zero_check, helper, signal_check_done, approved
        (and shake, the loop's "the shake guard would have fired"; safe_stop, the loop's own stop of the help; log_full,
        the loop's log is full; helper_gone, the EMG helper has stopped or never started). Every event but the helper's
        once-a-second status goes into the log."""
        self._now = now
        kind = str(ev.get("ev", ""))
        if kind != "helper":
            self._log("event", now, **ev)
        handle = getattr(self, "_ev_" + kind, None) if kind.isidentifier() else None
        if handle is not None:
            handle(ev, now)
        self._dirty = True
        self._after_call(now)

    def feed(self, rows) -> None:
        """The ring's rows since the last tick, (time_s, x, y, z). They paint the strip in use and drive the warnings,
        only while stroking (strip1, strip2, free); the contact force is the build's TV's, K times the depth. The feel
        round (strips "none", protocol 5.0) has no paint and no warnings."""
        run, st = self.run, self.state
        if run is None or st not in STROKES or rows is None or run.spec.strips == "none":
            return
        rows = np.asarray(rows, dtype=float)
        if rows.size == 0:
            return
        key = run.warning
        for t, x, y, z in rows.reshape(-1, 4):
            p = (x, y, z)
            depth, theta, y_rel = geometry.contact(p)
            f_c = geometry.contact_force(p)
            if st == "free":
                dt = 0.0 if run.last_row_t is None else max(0.0, t - run.last_row_t)
                run.patch.feed(theta, y_rel, f_c, dt)
                off = paint.strip_distance(theta, y_rel, PATCH_AREA)
            else:
                run.side.feed(theta, y_rel, f_c, st == "strip1")
                run.updown.feed(theta, y_rel, f_c, st == "strip2")
                off = paint.strip_distance(theta, y_rel, S.STRIP_SIDE if st == "strip1" else S.STRIP_UPDOWN)
            run.last_row_t = float(t)
            key = run.warn.update(float(t), f_c, off)
        run.warning = key

    # ---- the steps ----------------------------------------------------------------------------------------------
    def _enter_step(self, i: int, now: float) -> None:
        self.i = i
        step = self.steps[i]
        self._t_step = now
        self._fails_at_step = self.store.fail_count
        if self.t_clock is None and step.kind != "checks":
            self.t_clock = now
        self._log("step", now, nr=step.nr, of=len(self.steps), kind=step.kind, part=step.part, words=step.words,
                  round_nr=step.round_nr)
        if step.kind == "round":
            self._start_run(now, i, self._attempts.get(step.round_nr, 0) + 1)
            return
        if step.kind == "tlx":
            group, label = self._tlx_of(i)
            self._tlx = {"group": group, "label": label, "i": 0, "rows": [],
                         "ask": self._new_ask(now, S.TLX_START, S.TLX_MARKS)}
        if step.kind == "zero_check":
            self._zero = None
        if step.kind == "checks":
            self._check_version(now, mid=False)
        self._set_state(now, step.kind)
        if step.kind == "end":
            self._maybe_summary(now)

    def _advance(self, now: float) -> None:
        """The next step in the drawn order: the one place the session moves on. A pause set with P in a step without a
        round (the TLX) comes first, then an extra round set with X when it is due; a step cut with C is passed by and
        logged."""
        if self._pause_set:
            self._pause(now, "advance")
            return
        x = self._extra
        if x is not None and self.i + 1 >= x["before"]:
            self._extra = None
            self._start_extra(now, x["base_i"])
            return
        k = self.i + 1
        while k < len(self.steps) and (k in self._cut or self._cut_rounds_tlx(k)):
            s = self.steps[k]
            self._log("step_cut", now, step_nr=s.nr, round_nr=s.round_nr, part=s.part, rank=s.cut_rank)
            k += 1
        if k < len(self.steps):
            self._enter_step(k, now)
        else:
            self._finish(now, "ended early" if self.ended_early else "complete")

    def _finish(self, now: float, outcome: str) -> None:
        self.outcome = outcome
        self._log("session_end", now, outcome=outcome, runs=len(self.runs),
                  ok=len([r for r in self.runs if r.outcome == "ok"]))
        self._set_state(now, "done")
        self._maybe_summary(now, force=True)                    # lamps still not in are marked pending
        self._command(now, do="quit")

    def _go_end(self, now: float) -> None:
        """Q: on to the end step at once (the end chat and every round left are not run); session.json says "ended
        early"."""
        self.ended_early = True
        ends = [k for k, s in enumerate(self.steps) if s.kind == "end"]
        self._log("ended_early", now, from_step=self.step.nr, to_step=self.steps[ends[-1]].nr if ends else None)
        if ends:
            self._enter_step(ends[-1], now)
        else:
            self._finish(now, "ended early")

    def _tlx_of(self, i: int) -> tuple:
        """(group, label) of a TLX step. A main group's TLX: its group, label "group2" (its file P01_tlx_group2.csv, as
        before). A free-job TLX (Ralph, 13 November, after the pilot: one after each free-job round, each round a
        condition of its own): no group, labelled by the round right before it, "free_round21"."""
        if self.steps[i].part == "free":
            rnd = next(s for s in reversed(self.steps[:i]) if s.kind == "round")
            return None, "free_round%02d" % rnd.round_nr
        group = self._group_of(i)
        return group, "group%d" % group

    def _cut_rounds_tlx(self, k: int) -> bool:
        """A free-job round's own TLX, right after that round, is passed by when the round was cut (C)."""
        s = self.steps[k]
        return s.kind == "tlx" and s.part == "free" and (k - 1) in self._cut

    def _group_of(self, i: int) -> int:
        """The group a TLX step belongs to: the group of the last round before it."""
        for s in reversed(self.steps[:i]):
            if s.round is not None and s.round.group is not None:
                return s.round.group
        return len([s for s in self.steps[:i] if s.kind == "group_start"])

    # ---- a round ------------------------------------------------------------------------------------------------
    def _start_run(self, now: float, i: int, attempt: int, extra_nr: int | None = None, repeat_of: str = "",
                   spec: order.RoundSpec | None = None) -> None:
        """A run of step i's round: its folder, its EMG segment, its process. spec: another round than the step's own (an
        extra round); attempt: the run's number, moved on when a folder of that name exists already. The version is
        checked first (call 1: before every round it only warns and logs)."""
        step = self.steps[i]
        spec = spec or step.round
        self._check_version(now, mid=True)
        withdrawn = bool(spec.help and self.help_withdrawn)
        setting = "withdrawn" if withdrawn else spec.setting
        folder = self.store.round_dir(step, attempt, extra_nr, setting=setting)
        attempt = Store.number_of(folder) or attempt          # a name already taken moved the attempt on
        if extra_nr is None:
            self._attempts[step.round_nr] = attempt
        patch = None
        if spec.strips == "patch":
            patch = paint.PatchPaint((S.PATCH["theta_from"], S.PATCH["theta_to"]), (S.PATCH["y_from"], S.PATCH["y_to"]))
        run = Run(step=step, spec=spec, attempt=attempt, folder=folder, help=bool(spec.help and not withdrawn),
                  setting=setting, timing=S.round_timing(spec.length_s) if spec.beat else count_in_timing(spec.length_s),
                  t_spawn=now, side=paint.StripPaint(*paint.strip_ranges(S.STRIP_SIDE)),
                  updown=paint.StripPaint(*paint.strip_ranges(S.STRIP_UPDOWN)), patch=patch, warn=paint.Warnings(),
                  step_i=i, extra_nr=extra_nr, repeat_of=repeat_of)
        self.run = run
        self.runs.append(run)
        self._fatal = ""                                    # an earlier loop's fatal text is that run's, kept in its record
        self._why = ""
        cfg = dict(spec=spec, code=self.code, folder=str(folder), attempt=attempt, dry=self.dry, build_fp=self.build_fp,
                   study_fp=self.study_fp, help_withdrawn=self.help_withdrawn, repeat_of=repeat_of,
                   prbs_epoch=self.prbs_epoch)              # exactly round_proc.make_cfg's keyword arguments
        self._log("round_start", now, folder=folder.name, round_nr=step.round_nr, kind=spec.kind, setting=setting,
                  help=run.help, attempt=attempt, extra_nr=extra_nr, repeat_of=repeat_of, length_s=spec.length_s)
        if self._paused is not None:                        # a round never starts under a pause: none may be left over
            self._log("pause_left_over", now, back=self._paused["back"])
            self._end_pause(now)
        self._send_start(now, run, cfg)
        self._set_state(now, "spawn")

    def _send_start(self, now: float, run: Run, cfg: dict) -> None:
        """The one place a robot loop starts. The invariant: from a run's start_round until its round_saved or its
        round_failed (or its loop's end without a save) that loop is live (_loop_run); U always reaches it, and no
        other start_round is sent. A start that would break it waits, with a red line, until that loop is over; then
        _loop_over sends it, or drops it when its run has ended meanwhile."""
        if self._loop_run is not None and self._loop_run is not run:
            self._held_start = (run, cfg)
            self._log("start_held", now, folder=run.folder.name, live=self._loop_run.folder.name)
            return
        self._loop_run = run
        self._command(now, do="segment", folder=str(run.folder))
        self._command(now, do="start_round", cfg=cfg, folder=str(run.folder))

    def _loop_over(self, now: float, run: Run) -> None:
        """run's loop is over (its save came, it broke, or its process failed): no loop is live, and a start held for it
        goes out now, but only to the run now that has not ended, not broken and is not under a confirmed Q. Any other
        held start is dropped (logged), never sent; a run now that R or Q ended while its start was held then fails as
        one whose loop never started, and goes on to what R or Q asked for (_round_broke)."""
        if self._loop_run is not run:
            return
        self._loop_run = None
        if self._held_start is None:
            return
        held, self._held_start = self._held_start, None
        nxt = held[0]
        if nxt is self.run and not (nxt.ended or nxt.fault or self._quit):
            self._log("start_released", now, folder=nxt.folder.name, after=run.folder.name)
            self._send_start(now, *held)
            return
        self._log("start_dropped", now, folder=nxt.folder.name, after=run.folder.name, ended=nxt.ended,
                  fault=nxt.fault, quit=self._quit, current=nxt is self.run)
        if nxt is self.run and not nxt.fault:
            self._round_broke(now, "its loop never started: the robot loop of %s was still on" % run.folder.name,
                              "THE ROUND'S LOOP NEVER STARTED: the robot loop of %s was still on." % run.folder.name)

    def _start_extra(self, now: float, base_i: int) -> None:
        self.extra_n += 1
        base = self.steps[base_i].round
        self._log("extra_start", now, extra_nr=self.extra_n, like_step=self.steps[base_i].nr, kind=base.kind,
                  setting=base.setting)
        self._start_run(now, base_i, 1, extra_nr=self.extra_n, spec=extra_spec(base))

    def _round_tick(self, now: float, live: Live | None, run: Run) -> None:
        st = self.state
        if st == "spawn" and live is not None and live.ready:
            st = self._set_state(now, "scene")
        if st == "scene" and live is not None and live.scene_on:
            self._phase_key(now, "ready")
            st = self._set_state(now, "ready")
        if st == "ready" and run.t_b is not None and now >= run.t_b - EPS:
            self._phase_key(now, "countin")
            st = self._set_state(now, "countin")
        if st == "countin" and now >= run.t_b + run.timing.t_strokes_s - EPS:
            name = "strip1" if run.spec.beat else "free"
            self._phase_key(now, name)
            run.warn.reset()
            st = self._set_state(now, name)
        if st == "strip1" and now >= run.t_b + run.timing.t_switch_s - EPS:
            self._phase_key(now, "strip2")
            run.strip = 2
            run.warn.reset()
            run.warning = None
            st = self._set_state(now, "strip2")
        if st == "strip2" and now >= run.t_b + run.spec.length_s - EPS:
            self._end_round(now, "end")
            st = self.state
        if st == "free":                                    # the free job, or the feel round (no patch: its time)
            if run.patch is not None and run.patch.clean() >= S.FREE_CLEAN_AT:
                self._end_round(now, "clean")
            elif now >= run.t_b + run.spec.length_s - EPS:
                self._end_round(now, "end")
            st = self.state
        if st == "lift":
            off = self._off(live)
            if off is not None and off >= S.LIFT_CLEAR_M:
                self._send_esc(now)
                st = self.state
            elif not run.lift_late and now - run.t_lift >= S.LIFT_TIMEOUT_S - EPS:
                run.lift_late = True                # the laptop asks; nothing goes to the robot (controller ruling)
                self._log("lift_timeout", now, folder=run.folder.name, waited_s=now - run.t_lift, off_m=off)
                self._dirty = True
        # last, as the session may move on here; not while R, Q or H waits for its answer
        if st == "rest" and now >= self._t_rest_end - EPS and self._ctl is None:
            if run.repeat and not run.lost:                 # the rest before a repeat
                self._repeat_now(now)
            else:
                self._lamps_decide(now)
        elif st == "lamps_wait" and run.lamps is not None and self._ctl is None:
            self._lamps_decide(now)

    def _off(self, live: Live | None) -> float | None:
        """m from the pipe's surface outward to the tool, from the tool's position (geometry.contact); None unknown."""
        if live is None:
            return None
        return -geometry.contact((live.x, live.y, live.z))[0]

    def _send_esc(self, now: float) -> None:
        """Esc: the loop takes the press off once more, shuts the device down and saves (the build's own end)."""
        self.run.t_esc = now
        self._loop_key(now, "esc")
        self._after_esc(now)

    def _finished(self, now: float, run: Run) -> None:
        """The run's loop has ended. Its "saved" message can come after the flag (the queue), so it gets
        FINISHED_GRACE_S. A loop that ended and saved nothing (set_up_device failed: not initialised after an E-stop,
        sensor not zeroed, no connection) breaks the run; the laptop says what to do."""
        if run.saved is not None or run.fault:
            return
        if run.t_finished is None:
            run.t_finished = now
            return
        if now - run.t_finished < S.FINISHED_GRACE_S - EPS:
            return
        fatal = run.fatal or self._fatal
        if run.t0 == 0.0:                                   # its loop never reported a time 0: the set-up failed
            self._round_broke(now, "the robot run did not start" + (": " + fatal if fatal else ""),
                              "THE ROBOT RUN DID NOT START: %s. Check the robot (initialised after an E-stop, sensor "
                              "zeroed, cable)." % (fatal or "its loop ended without a save"))
        else:
            self._round_broke(now, "its loop ended without saving" + (": " + fatal if fatal else ""),
                              "THE ROUND'S LOOP ENDED WITHOUT SAVING%s." % (": " + fatal if fatal else ""))

    def _end_round(self, now: float, why: str) -> None:
        """The one way a round's strokes end, whatever ends them: "end" (D3) and phase 6 once, the beat stopped if it still
        runs, then the lift; Esc follows once the tool is clear (tick). why: "end" (its time), "clean" (the free job),
        the control that ended it ("u", "r", "q"), or the robot loop's own stop ("safe") or full log ("log_full")."""
        run = self.run
        if run is None or self.state not in RUNNING:
            return
        run.ended = run.ended or why
        if run.t_end is None:
            run.t_end = now
            self._loop_key(now, "end")                    # D3: the press ramps off over 1 s while the tool touches
            self._phase_key(now, "ending")
        if self._beat_runs(run, now):
            self._command(now, do="beat_stop")
        elif not run.spec.beat and why in ("end", "clean"):
            self._command(now, do="sound", name="end")    # the free job has no beat to play the rounds' end tone
        run.t_lift = now
        run.warning = None
        self._log("round_end", now, folder=run.folder.name, why=why)
        self._set_state(now, "lift")

    def _beat_runs(self, run: Run, now: float) -> bool:
        """The beat's process still has ticks to play: its end tone comes at length_s, the free job's last count-in tick
        at (n_count - 1) periods."""
        if run.t_b is None:
            return False
        last = run.spec.length_s if run.spec.beat else (run.timing.n_count - 1) * run.timing.period_s
        return now < run.t_b + last - EPS

    def _good(self, run: Run) -> bool:
        """The strokes ran to their end, the run did not break, and no control (U, R, Q) asks for anything else:
        question, rest, lamps. A run that broke is never good, whenever it broke (Task 6's ruling)."""
        return run.ended in ("end", "clean") and not (run.fault or run.u or run.repeat or self._quit)

    @staticmethod
    def _failed(run: Run) -> bool:
        """The run has failed already: U, a break, R's repeat, the program closed, a control, the loop's own stop or a
        full log that ended its strokes, or an outcome that says so. Its lamps are recorded (lamps.json, the log, its
        record) but raise no REDO and no red line: the run is failed already, and a red "help did not start" after a
        deliberate U is noise (Ralph's rule, the lamps flag only what broke; controller ruling, 12 November)."""
        return bool(run.u or run.fault or run.repeat or run.closed or run.lost or run.ended in FAILED_ENDS
                    or run.outcome.startswith("failed"))

    @staticmethod
    def _loop_broke(run: Run) -> str:
        """What ended the run's strokes from the robot loop's side, in the outcome's words: its own stop of the help (not
        U; the build's watchdog) or its full log. "" when neither did (the final review's I1 and I2)."""
        if run.ended == "safe":
            return "the robot loop stopped the help itself (%s)" % run.safe_stop
        if run.ended == "log_full":
            return "the robot loop's log was full"
        return ""

    @staticmethod
    def _loop_red(run: Run) -> str:
        """The red line of the robot loop's own stop or full log, while its run is the one shown."""
        lines = []
        if run.safe_stop:
            lines.append(LOOP_STOP_RED % LOOP_STOP_WHY.get(run.safe_stop, run.safe_stop))
        if run.log_full:
            lines.append(LOG_FULL_RED)
        return " ".join(lines)

    def _after_esc(self, now: float) -> None:
        """Esc is sent (or the loop ended by itself after the end): the 0 to 10 question shows at once while the robot
        saves (spec section 4: at "tool 2 cm clear"). The rest waits for both the answer and the save, in either
        order."""
        run = self.run
        if self._good(run) and run.spec.question and run.answer is None:
            self._ask = self._new_ask(now, S.QUESTION_START, S.QUESTION_MARKS)
            self._set_state(now, "question")
        elif run.saved is not None:
            self._both_in(now)
        else:
            self._set_state(now, "saving")

    def _saved(self, now: float) -> None:
        """The round's files are saved: its EMG segment closes into the next gap; the lamps follow once it has, or at
        once with the EMG helper gone (no segment closes then: the final review's M9)."""
        run = self.run
        self._segment_gap(now)
        if run.segment_closed or self._helper_gone:
            self._send_lamps(now, run)

    def _both_in(self, now: float) -> None:
        """Saved, and answered (or no question)."""
        self._post(now)

    def _post(self, now: float, red: str | None = None) -> None:
        """The run's loop is over (saved, or broken; red: what broke) and its question answered, or it had none. A pause
        set with P starts here, the brief's place: right after the question, or right after the save. The lamps run
        meanwhile, and P again goes on from here (_after_post). Not while a question to the experimenter is open: then
        the session goes on to its waiting point and the pause starts once the question is answered or cancelled
        (_pause_if_set)."""
        if self._pause_set and not self._quit and self._ctl is None:
            self._pause(now, "post", red=red)
            return
        self._after_post(now, red)

    def _after_post(self, now: float, red: str | None = None) -> None:
        """A good round rests; anything else is what a control asked for, or a break (_over)."""
        if self._good(self.run):
            self._start_rest(now)
        else:
            self._over(now, red)

    def _round_broke(self, now: float, why: str, red: str) -> None:
        """The run failed: its process died, its loop ended before the round's end, or it ended without a save. No
        question, no rest; its EMG segment still closes and the lamps still run, for the record. red: what broke (and
        what to check); _over adds what to do."""
        run = self.run
        run.fault = why
        run.outcome = "failed: " + why
        self._ask = None                                    # an open 0 to 10 question goes with the broken run
        if run.t_over is None:
            run.t_over = now
        self._loop_over(now, run)
        if self._beat_runs(run, now):
            self._command(now, do="beat_stop")
        self._segment_gap(now)
        if run.segment_closed or self._helper_gone:
            self._send_lamps(now, run)
        self._log("round_broke", now, folder=run.folder.name, why=why)
        self._post(now, red)

    def _over(self, now: float, red: str | None = None) -> None:
        """The run is over, but not as a good round. Q goes on to the end step and R to the next attempt: the
        experimenter's own choices. After U or a break the experimenter decides (R, P, Q, H or N); red: what broke and
        what to do. A failed run that leaves its round no run makes the round lost."""
        run = self.run
        if self._quit:
            self._close_for_quit(now, run)
            self._go_end(now)
            return
        broke = self._loop_broke(run)                      # the robot loop's own stop or its full log (I1, I2)
        if run.u and not run.fault:
            self._fail_with(run, "stopped (U)")             # kept also when R was chosen after the U
        if broke and not run.fault:
            self._fail_with(run, broke)                     # kept also when R was chosen after it
        if run.repeat:
            self._repeat(now)
            return
        if not run.fault and not run.u:
            if broke:
                if red is None:
                    red = "%s %s" % (self._loop_red(run), ENDED_THERE)
            else:
                run.outcome = "failed: stopped (%s)" % run.ended
                if red is None:
                    red = "THE ROUND WAS STOPPED (%s)." % run.ended
        self._lose(now, run)
        if red and not run.lost:
            red += " " + AGAIN                              # a lost round has no run left: its own line says N
        self._stop(now, red)

    def _stop(self, now: float, red: str | None = None) -> None:
        if red is not None:
            self._why = red
        self._set_state(now, "stopped")

    def _start_rest(self, now: float) -> None:
        self._t_rest_end = now + self.run.spec.rest_s
        self._set_state(now, "rest")

    def _send_lamps(self, now: float, run: Run) -> None:
        if run.lamps_sent:
            return
        run.lamps_sent = True
        planned = run.spec.length_s                         # the stroke phases, phase 3 to phase 6, last this long
        if (not run.spec.beat or run.skipped) and run.t_b is not None and run.t_end is not None:
            planned = run.t_end - run.t_b                   # the free job ends when clean, a skipped round at N: as
            #                                                 long as it ran
        gone = {"helper_gone": self._helper_gone} if self._helper_gone else {}     # the EMG and sync lamps then say it
        self._command(now, do="lamps", folder=str(run.folder), help=run.help, planned_s=planned, **gone)

    def _segment_gap(self, now: float) -> None:
        path = self.store.gap_dir(self.gap_n + 1)
        self.gap_n = Store.number_of(path) or self.gap_n + 1
        self._command(now, do="segment", folder=str(path))

    def _lamps_decide(self, now: float) -> None:
        """At the rest's end: on when all lamps are OK; a red lamp waits for the experimenter; lamps not in yet wait. A
        run that broke never comes here as a good round; were it to, it goes to its stop: nothing turns it into "ok"."""
        run = self.run
        if run.fault:
            self._over(now)
            return
        if run.lamps is None:
            if self.state != "lamps_wait":
                self._set_state(now, "lamps_wait")
            return
        if lamps_verdict(run.lamps)[0]:
            self._run_done(now, "ok")
        else:
            self._set_state(now, "lamps_red")

    def _close_run(self, now: float, outcome: str) -> None:
        run = self.run
        if run.skipped and SKIPPED not in outcome:          # N cut a wait of it short (skip): its outcome says so
            outcome += "; %s: %s" % (SKIPPED, run.skipped)
        run.outcome = outcome
        self._log("run_done", now, folder=run.folder.name, outcome=outcome)
        self.last_run, self.run = run, None
        self._ask = None

    def _run_done(self, now: float, outcome: str) -> None:
        self._close_run(now, outcome)
        self._advance(now)

    # ---- repeats and the runs of a round (call 3) -----------------------------------------------------------------
    def _runs_of(self, run: Run) -> list[Run]:
        """Every run of run's round in this session, before a restart too: its attempts, or the runs of one extra."""
        if run.extra_nr is not None:
            return [r for r in self.runs if r.extra_nr == run.extra_nr]
        return [r for r in self.runs if r.extra_nr is None and r.step_i == run.step_i]

    def _runs_left(self, run: Run) -> int:
        return S.MAX_RUNS - len(self._runs_of(run))

    def _next_attempt(self, run: Run) -> int:
        return max(r.attempt for r in self._runs_of(run)) + 1

    def _lose(self, now: float, run: Run) -> None:
        """The run failed and its round has no run left (MAX_RUNS in all, whatever ended them): the round is lost, and
        the experimenter goes on with N (the program never moves on by itself)."""
        if run.lost or self._runs_left(run) > 0:
            return
        run.lost = True
        run.outcome += "; the round is lost (it ran %d times)" % len(self._runs_of(run))
        self._log("round_lost", now, folder=run.folder.name, round_nr=run.step.round_nr, extra_nr=run.extra_nr,
                  runs=len(self._runs_of(run)))

    def _reason(self, run: Run) -> str:
        """The reason in the next run's header, the note and the summary: R's words, with "program closed" after them
        when the program closed before that run's loop had finished (a restart)."""
        return run.repeat + ("; " + CLOSED[1] if run.closed and run.reason_key else "")

    def _fail_with(self, run: Run, why: str) -> None:
        if why not in run.outcome:
            run.outcome = "failed: " + why if run.outcome == "running" else run.outcome + "; " + why

    def _why_failed(self, run: Run) -> str:
        """How the outcome says it: "R (they said wait)", "R (they said wait); program closed", or "program closed"."""
        if not run.reason_key:
            return run.repeat
        return "R (%s)" % run.repeat + ("; " + CLOSED[1] if run.closed else "")

    def _repeat(self, now: float) -> None:
        """The run failed with its reason (R, or the program closed). With runs left the same round runs as the next
        attempt after a rest of rest_s from the run's save or break (controller ruling: the repeat is the analysed
        attempt, and every analysed round follows the same rest); a rest already on runs on to its end. Without, the
        round is lost and N goes on. The reason goes into the log now, and into the note and the next run's header
        (repeat_of) once the repeat starts."""
        run = self.run
        self._fail_with(run, self._why_failed(run))
        if self._runs_left(run) <= 0:
            self._note(now, run, "No run is left (a round runs at most %d times in all): the round is lost." % (
                S.MAX_RUNS))
            self._lose(now, run)
            self._stop(now)
            return
        self._log("repeat", now, folder=run.folder.name, reason=self._reason(run), key=run.reason_key,
                  next_attempt=self._next_attempt(run))
        if self.state != "rest":                            # R in a rest lets that rest run on
            self._t_rest_end = (run.t_over if run.t_over is not None else now) + run.spec.rest_s
        if now >= self._t_rest_end - EPS:
            self._repeat_now(now)
        elif self.state != "rest":
            self._set_state(now, "rest")

    def _repeat_now(self, now: float) -> None:
        """The rest before a repeat is over: the next attempt starts. A pause set with P comes first (the run stays on,
        so Q in that pause still says the repeat did not run)."""
        run = self.run
        if self._pause_set:
            self._pause(now, "rest")
            return
        nxt = self._next_attempt(run)
        run.outcome += "; ran again as attempt %d" % nxt
        self._note(now, run, "It ran again as attempt %d, after a rest." % nxt)
        self._close_run(now, run.outcome)
        self._start_repeat(now, run)

    def _start_repeat(self, now: float, old: Run) -> None:
        self._start_run(now, old.step_i, self._next_attempt(old), extra_nr=old.extra_nr,
                        repeat_of="%s: %s" % (old.folder.name, self._reason(old)), spec=old.spec)

    def _note(self, now: float, run: Run, then: str) -> None:
        """NOTE_repeated_<reason>.txt beside the failed run's files (spec section 7), written once its fate is known: it
        ran again, the round was lost, or Q ended the session first."""
        how = "R, reason %s: %s" % (run.reason_key, self._reason(run)) if run.reason_key else run.repeat
        self.store.write_note(run.folder, "NOTE_repeated_%s.txt" % run.reason_slug,
                              "%s failed: %s.\nAt %s of the session; run %d of at most %d of this round.\n%s\n" % (
                                  run.folder.name, how, _mmss(now - self.t_start), len(self._runs_of(run)),
                                  S.MAX_RUNS, then))

    def _close_for_quit(self, now: float, run: Run) -> None:
        """Q ends the session with this run on, and its outcome says so. A repeat it had chosen keeps its reason and
        gets its note: "not run again: the session ended with Q", never "lost"."""
        if run.repeat and not run.lost:
            self._fail_with(run, self._why_failed(run))
            self._note(now, run, "Not run again: the session ended with Q.")
            outcome = run.outcome + "; " + NOT_AGAIN
        elif run.outcome != "running":
            outcome = run.outcome + "; the session ended (Q)"
        elif run.ended in ("end", "clean") and run.saved is not None:
            outcome = "strokes complete; the session ended (Q)"
        else:
            outcome = "failed: the session ended (Q) during the round"
        self._close_run(now, outcome)

    # ---- the keys -----------------------------------------------------------------------------------------------
    def _dispatch(self, name: str, now: float):
        """An open question to the experimenter (R's, Q's, H's) takes only its own keys (CTL_KEYS); every other key,
        the participant's and unknown names too, is ignored and logged. U is the one exception: the robot's safe stop
        acts at once and closes the question. A refused version lets only Q through (call 1), which closes the program
        (close_refused); the approval question lets only Y, N and Q through, Q doing the same. Otherwise the key's own
        method; None: it did nothing."""
        if self._ctl is not None:
            if name != "u" or self._loop_run is None:       # U closes the question only when it reaches a live loop
                return self._answer_ctl(name, now)
            self._log("question_cancelled", now, what=self._ctl["what"], key=name)
            self._ctl = None
        if self.state == "restarted" and name not in ("n", "q"):
            self._why_not = "restarted: N carries on first"
            return None
        if self._refused() and name != "q":
            self._why_not = "this is not the approved version; only Q works"
            return None
        if self._asks_approval() and not self.runs and name not in ("y", "n", "q"):
            self._why_not = ASK_ONLY                       # P paused here, and Q in the pause ended the session (C1)
            return None
        act = getattr(self, "_key_" + name, None) if name in KEYS else None
        return act(now) if act is not None else None

    def _answer_ctl(self, name: str, now: float):
        ctl = self._ctl
        answers, cancels = CTL_KEYS[ctl["what"]]
        if name in answers:
            self._ctl = None
            if ctl["what"] == "repeat":
                what = self._repeat_chosen(ctl["run"], name, now)
            elif ctl["what"] == "quit":
                what = self._quit_confirmed(now)
            else:
                what = self._help_off(ctl["run"], now)
            self._pause_if_set(now)
            return what
        if name in cancels:
            self._ctl = None
            self._log("question_cancelled", now, what=ctl["what"], key=name)
            self._pause_if_set(now)
            return "the question (%s) cancelled" % ctl["what"]
        self._ask_key(name, "ignored", now)                 # a participant's key on the way to an answer: recorded
        self._why_not = "a question is open: %s, %s" % (
            "1 to 4 answer it" if ctl["what"] == "repeat" else "Y answers it",
            "Esc cancels it" if ctl["what"] == "repeat" else "N or Esc cancels it")
        return None

    def _key_space(self, now: float):
        run = self.run
        if self.state != "ready" or run is None or run.t_b is not None:
            return None
        run.t_b = now + S.BEAT_LEAD_S
        t = run.timing
        self._command(now, do="beat", t_b=run.t_b, timing=dataclasses.asdict(t), count_only=not run.spec.beat,
                      csv=str(run.folder / "beats.csv"))
        self._loop_key(now, "beat:%.6f:%g:%d:%d:%d" % (run.t_b, t.period_s, t.n_count, t.n1, t.n2))
        return "the count-in starts at %.3f" % run.t_b

    def _key_left(self, now: float):
        return self._move(now, "left", -1)

    def _key_right(self, now: float):
        return self._move(now, "right", 1)

    def _move(self, now: float, name: str, step: int):
        ask = self._open_ask()
        if ask is None:
            return None
        ask["marker"] = min(max(ask["marker"] + step, 0), ask["n_marks"] - 1)
        self._ask_key(name, str(ask["marker"]), now)
        return "marker %d" % ask["marker"]

    def _key_enter(self, now: float):
        if self.state == "question" and self._ask is not None:
            return self._answer(now)
        if self.state == "tlx" and self._tlx is not None:
            return self._tlx_answer(now)
        return None

    def _key_n(self, now: float):
        st, run = self.state, self.run
        if st == "restarted":                               # the experimenter carries on from the restored point
            go, self._resume_to = self._resume_to, None
            self._log("restart_carry_on", now, to=self._resume_what)
            go(now)
            return "carried on after the restart: " + self._resume_what
        if st == "end":
            self._finish(now, "ended early" if self.ended_early else "complete")
            return "the session is over" if self.ended_early else "the session is complete"
        if st == "checks" and not self._version_lets_on(now):
            return None
        if st in N_STEPS:
            if st == "zero_check" and self._zero is None:
                self._log("zero_check_not_run", now, step_nr=self.step.nr)
            self._advance(now)
            return "next step"
        if st == "lift" and run.lift_late:                  # the experimenter ends the round with the tool still on
            self._log("lift_ended_by_n", now, folder=run.folder.name, off_m=self._off(self._live))
            self._send_esc(now)
            return "Esc sent with the tool still on the pipe"
        if st == "lamps_red":
            why = lamps_verdict(run.lamps)[1]
            self._log("lamps_red_go_on", now, folder=run.folder.name, why=why)
            self._run_done(now, "lamps red, went on (N): " + why)
            return "went on with a red lamp"
        if st == "lamps_wait":
            self._log("lamps_not_in_go_on", now, folder=run.folder.name)
            self._run_done(now, "lamps not in, went on (N)")
            return "went on without the lamps"
        if st == "stopped":
            self._log("stopped_go_on", now, folder=run.folder.name, why=run.fault or self._why or run.outcome)
            self._run_done(now, run.outcome + "; went on (N)")
            return "went on after the round stopped"
        return self._skip(now) if self.skip else None

    def _skip_what(self) -> str:
        """What N would skip now, as the keys line says it; "" when it would skip nothing: without skip, while a
        question to the experimenter is open, and in every state whose wait is not one to cut (the lift, the robot's
        save, a pause, the lamps)."""
        st = self.state
        if not self.skip or self._ctl is not None or (self.run is None and st != "tlx"):
            return ""
        if st in RUNNING:
            return "N end the round now"
        if st == "rest":
            return "N end the rest now"
        if st == "question" and self._ask is not None:
            return "N skip the question"
        if st == "tlx" and self._tlx is not None:
            return "N skip the TLX"
        return ""

    def _skip(self, now: float):
        """N with skip on (a walk-through; the rehearsal of 12 November: every wait had to run out). It ends the wait in
        front of it, and only that:
          - a round still running: its time ends now, the round's one way (_end_round: "end", the lift, Esc, the
            save), before its strokes too; its question and its rest follow as after any round;
          - a rest: it ends now (the tick goes on from it: the lamps, or the repeat);
          - the 0 to 10 question, the TLX: passed by, nothing written.
        Never the lift (Esc under a tool still pressed on the pipe takes the pipe from under it: only N after
        LIFT_TIMEOUT_S, as always), the robot's save, or a pause (P). What was skipped goes into the log, the run's
        record and its outcome."""
        st, run = self.state, self.run
        what = self._skip_what()
        if not what:
            return None
        if st in RUNNING:
            if st in ("countin",) + STROKES and run.t_b is not None:
                cut = "its time ended at %.0f of %.0f s" % (max(0.0, now - run.t_b), run.spec.length_s)
            else:
                cut = "ended before its strokes (%s)" % st
            self._skipped(now, run, st, cut)
            self._end_round(now, "end")
            return "skipped: the round " + cut
        if st == "rest":
            cut = "its rest ended with %.0f s left" % max(0.0, self._t_rest_end - now)
            self._skipped(now, run, st, cut)
            self._t_rest_end = now                          # the next tick goes on: the lamps, or the repeat
            return "skipped: " + cut
        if st == "question":
            self._skipped(now, run, st, "its question not answered")
            self._ask = None
            if run.saved is not None:
                self._both_in(now)
            else:
                self._set_state(now, "saving")              # the robot is still saving: the rest waits for it
            return "skipped: the 0 to 10 question, not answered"
        label, done = self._tlx["label"], self._tlx["i"]    # the TLX: no file, its answers so far are in the log
        self._log("skip", now, state=st, folder="", what="the TLX of %s not answered (%d of %d scales were)" % (
            label, done, len(TLX_KEYS)), marks=[r["mark"] for r in self._tlx["rows"]])
        self._tlx = None
        self._advance(now)
        return "skipped: the TLX of %s" % label

    def _skipped(self, now: float, run: Run, state: str, cut: str) -> None:
        run.skipped = (run.skipped + "; " if run.skipped else "") + cut
        self._log("skip", now, state=state, folder=run.folder.name, what=cut)

    def _key_y(self, now: float):
        st = self.state
        if st == "checks" and self._approval is not None and self._approval["level"] == "ask":
            self._command(now, do="approve")            # the shell writes the approval file (approvals.approve)
            self._approval = dict(self._approval, level="approving")
            self._log("approve", now, build_fp=self.build_fp, study_fp=self.study_fp)
            return "approval asked: the program writes it"
        if st == "zero_check":
            self._zero = {"ok": None, "text": "checking, hands off the handle"}       # until the zero_check event
            self._command(now, do="zero_check")
            return "zero check asked (hands off the handle)"
        return None

    def _key_r(self, now: float):
        run = self.run
        if self.state == "paused":
            self._why_not = "the session is paused: P carries on first"
        elif run is None:
            self._why_not = "no round to repeat here"
        elif run.lost:
            self._why_not = "the round is lost: it ran %d times" % len(self._runs_of(run))
        elif run.repeat:
            self._why_not = "the round runs again already"
        elif self._quit:
            self._why_not = "the session is ending"
        else:
            self._ctl = {"what": "repeat", "run": run}
            return "asked why (runs left after this one: %d)" % max(0, self._runs_left(run))
        return None

    def _repeat_chosen(self, run: Run, key: str, now: float):
        """R's digit: the run fails with its reason. A round still running ends ("end", the lift, Esc, the save); one
        whose loop is saving waits for the save; one that is over runs again at once."""
        if run is not self.run or run.repeat or run.lost:
            self._why_not = "the round has moved on"
            return None
        run.reason_slug, run.repeat = REASONS[key]
        run.reason_key = key
        st = self.state
        self._log("repeat_chosen", now, folder=run.folder.name, reason=run.repeat, key=key, state=st)
        if self._paused is not None:                        # a chosen repeat ends any pause first: none is left over
            self._end_pause(now)
            self._repeat(now)
        elif st in RUNNING:
            self._end_round(now, "r")
        elif st == "question":
            self._ask = None
            if run.saved is not None:
                self._both_in(now)
            else:
                self._set_state(now, "saving")
        elif st not in ("lift", "saving"):
            self._repeat(now)
        return "repeat: %s" % run.repeat

    def _key_u(self, now: float):
        """The build's U. It reaches whichever loop is live (the invariant, _loop_run), whatever the state. While the
        current run's strokes run, the round also ends and the run counts as failed. Once its strokes have ended (the
        lift, the question, the save) U still reaches the loop (help off at once), but the round keeps its outcome."""
        loop, run, st = self._loop_run, self.run, self.state
        if loop is None:
            self._why_not = "no robot loop runs now"
            return None
        self._loop_key(now, "u")                         # the robot's safe stop: help off at once, damper 50
        loop.u_sent = True                                # the live line says "SAFE (U)" for this loop
        self._log("stop_u", now, folder=loop.folder.name, state=st)
        if loop is run and st in RUNNING:
            run.u = True
            self._end_round(now, "u")
            return "U: the robot's safe stop; the round ends"
        if loop is run and st in ("lift", "question", "saving"):
            return "U sent to the robot: help off at once; the strokes had ended, so the round keeps its outcome"
        return "U sent to the live loop of %s: help off at once" % loop.folder.name

    def _key_h(self, now: float):
        run = self.run
        if self.state == "paused":
            self._why_not = "the session is paused: P carries on first"
        elif run is None or not run.u:
            self._why_not = "H works after U only"
        elif self.help_withdrawn:
            self._why_not = "help is already off for this person"
        else:
            self._ctl = {"what": "help_off", "run": run}
            return "asked: help off for this person? Y confirms"
        return None

    def _help_off(self, run: Run, now: float):
        self.help_withdrawn = True
        self._withdrawn_at = {"after": run.folder.name if run is not None else "", "at_s": round(now - self.t_start, 1)}
        self._log("help_withdrawn", now, **self._withdrawn_at)
        return "help off for this person from here on"

    def _key_q(self, now: float):
        if self.closes_on_q:                                # call 1: nothing ran; the session stays at its checks
            return self._close_refused(now, "Q")
        if self.state in ("end", "done"):
            self._why_not = "the session is at its end: N ends it"
        elif self._quit:
            self._why_not = "the session is ending already"
        else:
            self._ctl = {"what": "quit", "run": self.run}
            return "asked: end the session? Y confirms"
        return None

    def _quit_confirmed(self, now: float):
        """Q and Y: a round ends safely first ("end", the lift, Esc, the save), then the end step."""
        run, st = self.run, self.state
        self._log("quit", now, state=st, folder=run.folder.name if run is not None else "")
        self._quit = True
        self._pause_set = False
        self._resume_to = None                              # Q in a restart's hold: the end step, not its point
        if self._extra is not None:
            self._log("extra_dropped", now, like_step=self.steps[self._extra["base_i"]].nr)
            self._extra = None
        if self._paused is not None:
            self._end_pause(now)
        if run is None:
            self._go_end(now)
        elif st in RUNNING:
            self._end_round(now, "q")
        elif st == "question":
            self._ask = None
            if run.saved is not None:
                self._both_in(now)
            else:
                self._set_state(now, "saving")
        elif st not in ("lift", "saving"):                  # the round's files are in: on to the end step now
            self._close_for_quit(now, run)
            self._go_end(now)
        return "the session ends (Q)"

    def _key_p(self, now: float):
        """In a round, P sets a pause for right after its question, or its save (P again cancels it). Where nothing runs
        and nobody answers, or in a rest, the pause starts at once. In a pause, P carries on."""
        st = self.state
        if self._paused is not None:
            return self._carry_on(now)
        if st in ("end", "done") or self._quit:
            self._why_not = "the session is at its end"
            return None
        if st in HOLD_STATES or st == "rest":
            self._pause(now, "rest" if st == "rest" else st)
            return "paused"
        self._pause_set = not self._pause_set
        self._log("pause_set" if self._pause_set else "pause_unset", now, state=st)
        return "a pause after this round's question" if self._pause_set else "the pause after this round is cancelled"

    def _key_s(self, now: float):
        if self.state != "paused":
            self._why_not = "S runs the signal check in a pause (P first)"
        elif self._signal:
            self._why_not = "the signal check is running already"
        else:
            self._signal = True
            self._command(now, do="signal_check")       # the helper lets the Porti7 go first, and opens it again
            return "the signal check starts"
        return None

    def _key_x(self, now: float):
        if self._extra is not None:
            self._log("extra_cancelled", now, like_step=self.steps[self._extra["base_i"]].nr)
            self._extra = None
            return "the extra round is cancelled"
        if self.state in ("end", "done") or self._quit:
            self._why_not = "the session is at its end"
            return None
        run = self.run
        if run is not None:                                   # the current round's kind, once its group or part is done
            base_i, before = run.step_i, self._after_part(self.i, self.steps[run.step_i].part)
        else:
            base_i = next((k for k in range(self.i + 1, len(self.steps))
                           if self.steps[k].kind == "round" and k not in self._cut), None)
            if base_i is None:
                self._why_not = "no round is left to copy"
                return None
            before = base_i                                   # the next round's kind, right before it
        self._extra = {"base_i": base_i, "before": before}
        base = self.steps[base_i].round
        self._log("extra_set", now, like_step=self.steps[base_i].nr, kind=base.kind, setting=base.setting,
                  before_step=self.steps[before].nr if before < len(self.steps) else None)
        return "one extra %s round (help %s), not analysed, before the next round" % (base.kind, base.setting)

    def _after_part(self, i: int, part: str) -> int:
        """Where an extra round of the round at step i runs: before the first later step that is a round, a group's
        start or of another part. So a group's TLX and break (and the zero check) come first, and the extra is never
        between the next group's line and its rounds, nor in another part (controller ruling)."""
        for k in range(i + 1, len(self.steps)):
            s = self.steps[k]
            if s.kind in ("round", "group_start") or s.part != part:
                return k
        return len(self.steps)

    def _key_c(self, now: float):
        k = self._cut_offer()
        if k is None:
            self._why_not = "no cut is offered (not %s behind the plan, or nothing left to cut)" % _mmss(
                S.BEHIND_OFFER_S)
            return None
        s = self.steps[k]
        self._cut.append(k)
        rec = {"step_nr": s.nr, "round_nr": s.round_nr, "part": s.part, "rank": s.cut_rank,
               "behind_s": round(self.behind_s(), 1), "at_s": round(now - self.t_start, 1)}
        self._cuts.append(rec)
        self._log("cut", now, **rec)
        return "step %d cut (cut rank %d)" % (s.nr, s.cut_rank)

    # ---- the pause (P), the cuts (C), the version (call 1) ----------------------------------------------------------
    def _pause(self, now: float, back: str, red: str | None = None) -> None:
        """Nothing runs until P again. back: "post" (right after a round's question or save: the pause is its rest),
        "rest" (in a rest, also the rest before a repeat), "advance" (the next step) or the state the pause came from.
        red: a broken run's red line, shown in the pause."""
        self._pause_set = False
        self._paused = {"t": now, "back": back, "red": red}
        self._log("pause", now, back=back, folder=self.run.folder.name if self.run is not None else "")
        self._set_state(now, "paused")

    def _pause_if_set(self, now: float) -> None:
        """A pause set with P that an open question held back (_post) starts once the question is closed, at the
        round's waiting point: its rest (also the rest before a repeat), a stop, or lamps that wait."""
        if (self._pause_set and self._ctl is None and self._paused is None and not self._quit
                and self.state in ("rest", "stopped", "lamps_red", "lamps_wait")):
            self._pause(now, "rest" if self.state == "rest" else self.state)

    def _end_pause(self, now: float) -> dict:
        p, self._paused = self._paused, None
        self._pauses.append({"at_s": round(p["t"] - self.t_start, 1), "s": round(now - p["t"], 1), "back": p["back"]})
        self._log("pause_end", now, s=now - p["t"], back=p["back"])
        return p

    def _carry_on(self, now: float):
        """P in a pause. It carries on even while the signal check runs (logged), so a lost done event never traps
        the pause; the shell reopens the helper by itself."""
        what = "carry on"
        if self._signal:
            self._signal = False
            what = "carried on before the signal check finished"
        p = self._end_pause(now)
        back, run = p["back"], self.run
        if back == "advance":
            self._advance(now)
        elif back == "post":                                # the pause took the rest's place
            if self._good(run):
                self._lamps_decide(now)
            else:
                self._over(now, p.get("red"))
        elif back == "rest":
            if run.repeat and not run.lost:                 # what is left of the rest before the repeat, if anything
                if now >= self._t_rest_end - EPS:
                    self._repeat_now(now)
                else:
                    self._set_state(now, "rest")
            else:
                self._lamps_decide(now)                     # the pause was the rest
        else:
            self._set_state(now, back)
        return what

    def _cut_offer(self) -> int | None:
        """The step C would cut: when the clock is more than BEHIND_OFFER_S behind the plan (the cuts already taken
        count as time saved), the uncut step ahead with the lowest cut rank (order.Step.cut_rank)."""
        if self.t_clock is None or self.state in ("end", "done") or self._quit:
            return None
        saved = 60.0 * sum(self.steps[k].minutes for k in self._cut if k > self.i)        # 60 s a minute
        if self.behind_s() - saved <= S.BEHIND_OFFER_S:
            return None
        ahead = [k for k in range(self.i + 1, len(self.steps)) if self.steps[k].cut_rank is not None
                 and k not in self._cut]
        return min(ahead, key=lambda k: (self.steps[k].cut_rank, k)) if ahead else None

    def _check_version(self, now: float, mid: bool) -> None:
        """Call 1. At the start checks (mid False) the verdict decides: ask (Y approves; Q closes the program and keeps
        the session at its checks), refuse (only Q, which does the same), warn or ok (N goes on). It is a lock, so it
        fails closed: for a participant code a check that raises, or no check at all, refuses the start (controller
        ruling); pilot and rehearsal codes warn. Before every round (mid True) a difference or a failed check only warns
        and logs, never blocks (Ralph, 11 November); the laptop shows it when it says more than the start did. cause:
        "changed" (a refuse from the approval), "error" (the check raised or answered nonsense) or "missing" (no check
        given)."""
        strict = self.row.kind not in UNLOCKED and not mid
        cause, changed = "", []
        if self.verdict is None:
            if mid:
                return
            level, cause = ("refuse" if strict else "warn"), "missing"
            text = "no version check was given, so the approved version cannot be checked"
        else:
            try:
                v = self.verdict(mid=mid)
                level, text = str(getattr(v, "level", "")), str(getattr(v, "text", ""))
                changed = [str(c) for c in (getattr(v, "changed", None) or [])]
                cause = "changed" if level == "refuse" else ""
            except Exception as e:
                level, cause = ("refuse" if strict else "warn"), "error"
                text = "the version check failed: %s: %s" % (type(e).__name__, e)
            if level not in ("ok", "ask", "refuse", "warn"):
                text = "the version check failed: it said %r: %s" % (level, text)
                level, cause = ("refuse" if strict else "warn"), "error"
        if mid:
            if level == "ok":
                self._mid_warn, self._mid_failed = "", False
                return
            self._log("version_mid", now, level="warn", text=text, changed=changed)
            self._mid_warn = text if text != (self._approval or {}).get("text") else ""
            self._mid_failed = cause == "error"
            if self._mid_warn and text not in self._mid_log:
                self._mid_log.append(text)
            return
        new = {"level": level, "text": text, "changed": changed, "cause": cause}
        if new != self._approval:
            self._log("version", now, **new)
        self._approval = new

    def _version_lets_on(self, now: float) -> bool:
        """N at the start checks: the verdict again (an approval may just have been written); ask and refuse hold."""
        self._check_version(now, mid=False)
        level = self._approval["level"]
        if level in ("ask", "approving"):
            self._why_not = ASK_ONLY
        elif level == "refuse":
            self._why_not = "this is not the approved version; only Q works"
        return level not in ("ask", "approving", "refuse")

    def _refused(self) -> bool:
        return self.state == "checks" and self._approval is not None and self._approval["level"] == "refuse"

    def _asks_approval(self) -> bool:
        """The start checks ask for the version's approval (call 1: no approved version yet, or --approve-build), or
        the approval asked for is being written."""
        return self.state == "checks" and self._approval is not None and self._approval["level"] in ("ask", "approving")

    # ---- the 0 to 10 question and the TLX -----------------------------------------------------------------------
    def _new_ask(self, now: float, start: int, n_marks: int) -> dict:
        return {"marker": start, "start": start, "n_marks": n_marks, "t": now, "keys": []}

    def _open_ask(self) -> dict | None:
        if self.state == "question":
            return self._ask
        if self.state == "tlx" and self._tlx is not None:
            return self._tlx["ask"]
        return None

    def _ask_key(self, name: str, what: str, now: float) -> None:
        """Every key on the way to an answer: name:what@seconds since the question showed (what = the marker after it,
        or "ignored" for a key the guard held back)."""
        ask = self._open_ask()
        if ask is not None and name in ("left", "right", "enter"):
            ask["keys"].append("%s:%s@%.3f" % (name, what, now - ask["t"]))

    def _answer(self, now: float):
        run, ask = self.run, self._ask
        self._ask_key("enter", str(ask["marker"]), now)
        keys = " ".join(ask["keys"])
        row = {"question": "question.effort", "value": ask["marker"], "start": ask["start"], "n_marks": ask["n_marks"],
               "asked_s": self._robot_s(ask["t"]), "answered_s": self._robot_s(now), "perf_asked": "%.6f" % ask["t"],
               "perf_answered": "%.6f" % now, "keys": keys}
        self.store.write_answer(run.folder, row)
        run.answer = ask["marker"]
        self._log("answer", now, folder=run.folder.name, value=ask["marker"], keys=keys)
        self._ask = None
        if run.saved is not None:
            self._both_in(now)
        else:
            self._set_state(now, "saving")                  # the robot is still saving: the rest waits for it
        return "answered %d" % run.answer

    def _tlx_answer(self, now: float):
        t = self._tlx
        ask = t["ask"]
        scale = TLX_KEYS[t["i"]]
        self._ask_key("enter", str(ask["marker"]), now)
        t["rows"].append({"group": t["group"], "label": t["label"], "scale": scale, "title": self.words.get(scale).tv[0],
                          "mark": ask["marker"], "start": ask["start"], "n_marks": ask["n_marks"],
                          "perf_asked": "%.6f" % ask["t"], "perf_answered": "%.6f" % now, "keys": " ".join(ask["keys"])})
        t["i"] += 1
        if t["i"] < len(TLX_KEYS):
            t["ask"] = self._new_ask(now, S.TLX_START, S.TLX_MARKS)
            return "TLX %s: %d" % (scale, ask["marker"])
        self.store.write_tlx(t["label"], t["rows"])
        self._log("tlx", now, group=t["group"], label=t["label"], marks=[r["mark"] for r in t["rows"]])
        self._tlx = None
        self._advance(now)
        return "TLX done"

    # ---- the events ---------------------------------------------------------------------------------------------
    def _ev_round_saved(self, ev: dict, now: float) -> None:
        run = self.run
        saved = {"folder": ev.get("folder"), "end": ev.get("end"), "confirmed": ev.get("confirmed")}
        if run is None or not self._is_folder(run, ev.get("folder"), saved_too=True):
            past = self._find_run(ev.get("folder"), saved_too=True)
            if past is not None and past.saved is None:
                past.saved = saved                          # a late save of an earlier run: kept for the record
            if past is not None:
                self._loop_over(now, past)                  # its loop is over (were it still taken for live)
            return
        if run.saved is not None:
            return
        run.saved = saved
        if run.t_over is None:
            run.t_over = now                                # a repeat's rest counts from here
        self._loop_over(now, run)
        if run.fault:                                       # it broke before: the shell's save of what the loop held
            return
        st = self.state
        if st in RUNNING:                                   # the loop ended before the round's end (it saved)
            self._round_broke(now, "its loop ended before the round's end: %s" % ev.get("end"),
                              "THE ROUND ENDED EARLY: %s." % ev.get("end"))
            return
        self._saved(now)
        if st == "lift":                                    # the loop ended by itself after the end, before Esc
            self._after_esc(now)
        elif st == "saving":                                # answered (or no question): on to the rest
            self._both_in(now)
        # in the question the rest waits for the answer

    def _ev_round_failed(self, ev: dict, now: float) -> None:
        """The round's process died or never started. A failure of the live loop (its folder, or none: the shell runs
        that one process) always ends that loop, whatever the state (the invariant): in its round's states the run
        breaks as before; otherwise (an earlier run's loop, or the state machine out of step) the run keeps the
        failure, it is logged, and a held start goes on as _loop_over says. Any other failure must be this run's, in
        its round."""
        run, live = self.run, self._loop_run
        folder, why = ev.get("folder"), ev.get("why", "")
        if live is not None and self._is_folder(live, folder):
            if live is run and self.state in PIPE_STATES + ("question", "saving"):
                self._round_broke(now, "its process failed: %s" % why, "THE ROUND FAILED: %s." % why)
                return
            live.fault = live.fault or "its process failed: %s" % why
            if live is run:                                 # out of step: a failed run, its loop over from now
                self._fail_with(run, live.fault)
                if run.t_over is None:
                    run.t_over = now
            self._log("live_loop_failed", now, folder=live.folder.name, state=self.state, why=why)
            self._loop_over(now, live)
            return
        if run is None or not self._is_folder(run, folder) or run.saved is not None or run.fault:
            return
        if self.state not in PIPE_STATES + ("question", "saving"):
            return
        self._round_broke(now, "its process failed: %s" % why, "THE ROUND FAILED: %s." % why)

    def _ev_loop_fatal(self, ev: dict, now: float) -> None:
        """The loop's own fatal text (the shell passes it on), shown on the laptop's red line until the next run."""
        self._fatal = str(ev.get("text", ""))
        if self.run is not None:
            self.run.fatal = self._fatal

    def _ev_segment_closed(self, ev: dict, now: float) -> None:
        run = self._find_run(ev.get("folder"))
        if run is None:                                     # a gap's segment
            return
        run.segment_closed = True
        if run.saved is not None or run.fault:              # the round is over: its files are all in
            self._send_lamps(now, run)

    def _ev_lamps(self, ev: dict, now: float) -> None:
        run = self._find_run(ev.get("folder"))
        if run is None:
            return
        result = ev.get("result")
        run.lamps = result if isinstance(result, dict) else {"all_ok": False, "error": "no result: %r" % (result,)}
        ok, why = lamps_verdict(run.lamps)
        self._log("lamps", now, folder=run.folder.name, all_ok=ok, why=why)
        if run is self.run and self.state == "lamps_wait" and self._ctl is None:
            self._lamps_decide(now)
        if self.state in ("end", "done"):                   # the summary may have been waiting for these
            self._maybe_summary(now)

    def _ev_zero_check(self, ev: dict, now: float) -> None:
        self._zero = {"ok": bool(ev.get("ok")), "text": str(ev.get("text", ""))}

    def _ev_helper(self, ev: dict, now: float) -> None:
        self._helper = dict(ev)

    def _ev_shake(self, ev: dict, now: float) -> None:
        if self.run is not None:
            self.run.shake = True

    def _ev_safe_stop(self, ev: dict, now: float) -> None:
        """The robot loop stopped the help itself (a "safe" event whose words are not U; the build's one such stop is its
        watchdog's, "window silent": the program's beat to the loop stopped while the help was on): help off and damper
        50 for the rest of that loop. While its run's strokes run, the strokes end the one way ("end", the lift, Esc,
        the save) and the run fails; the experimenter decides after the save, usually R (_over). Once the strokes have
        ended the round keeps its outcome, as after U there, and the robot lamp shows the stop. The final review's I1:
        before, nobody heard of it and a good round was recorded that ran with the help off."""
        run = self._find_run(ev.get("folder"))
        if run is None or run.safe_stop:
            return
        run.safe_stop = str(ev.get("why") or "no reason given")
        self._log("loop_safe_stop", now, folder=run.folder.name, why=run.safe_stop, t=ev.get("t"), state=self.state)
        if run is self.run and self.state in RUNNING:
            self._end_round(now, "safe")

    def _ev_log_full(self, ev: dict, now: float) -> None:
        """The robot loop's log is full (its readings reached the shared log's rows): the build records no reading after
        it and only said "LOG FULL", which nobody heard. As _ev_safe_stop: while its run's strokes run they end the one
        way and the run fails; after them the round keeps its outcome and the robot lamp shows it (the final review's
        I2)."""
        run = self._find_run(ev.get("folder"))
        if run is None or run.log_full:
            return
        run.log_full = True
        self._log("loop_log_full", now, folder=run.folder.name, rows=ev.get("rows"), state=self.state)
        if run is self.run and self.state in RUNNING:
            self._end_round(now, "log_full")

    def _ev_helper_gone(self, ev: dict, now: float) -> None:
        """The EMG helper is gone (it stopped, or never started): no EMG segment closes any more, so the lamps of every
        saved or broken run that waited for one run now, and from here on right after each save; they are told why
        (the final review's M9: before, no lamp ran at all, the robot's neither)."""
        self._helper_gone = str(ev.get("why") or "the EMG helper is gone")
        for r in self.runs:
            if not r.lamps_sent and (r.saved is not None or r.fault):
                self._send_lamps(now, r)

    def _ev_signal_check_done(self, ev: dict, now: float) -> None:
        """The signal check has ended and the helper has the Porti7 again: P may carry on."""
        self._signal = False
        self._signal_last = {"ok": ev.get("ok"), "text": str(ev.get("text", ""))}

    def _ev_approved(self, ev: dict, now: float) -> None:
        """The shell wrote the approval (or could not): the verdict again."""
        if self.state == "checks":
            self._check_version(now, mid=False)

    def _is_folder(self, run: Run, folder, saved_too: bool = False) -> bool:
        """folder names this run's folder (None: the shell did not say, so the run now). saved_too: also the saver's
        <folder>_saved_again... when a save was in the folder already (round_proc.free_folder)."""
        if folder is None:
            return True
        name = Path(str(folder)).name
        return name == run.folder.name or (saved_too and name.startswith(run.folder.name + "_saved_again"))

    def _find_run(self, folder, saved_too: bool = False) -> Run | None:
        if folder is None:
            return self.run
        for run in reversed(self.runs):
            if self._is_folder(run, folder, saved_too):
                return run
        return None

    # ---- the TV -------------------------------------------------------------------------------------------------
    def tv(self) -> TvView:
        st, run = self.state, self.run
        if st == "done":
            return TvView(screen="blank")
        if st == "paused":
            return TvView(screen="pause")                   # "Short pause. Please wait." (tv.pause)
        if st in WAIT_STATES:
            return TvView(screen="wait")                    # red lines are the laptop's; the participant waits
        if st == "question" and self._ask is not None:
            return TvView(screen="question", question=self._question_view())
        if st == "rest":
            if self._now >= self._t_rest_end - EPS:         # the rest is over and the experimenter decides: no "0 s"
                return TvView(screen="wait")
            left = max(0, math.ceil(self._t_rest_end - self._now - EPS))
            return TvView(screen="message", message=self._text("rest").format(s=left))
        if st == "tlx" and self._tlx is not None:
            return TvView(screen="tlx", question=self._tlx_view())
        if run is not None and st in PIPE_STATES:
            return self._round_view(run, st)
        step = self.step
        v = TvView(screen="pipe", strips="none" if step.part in BARE_PARTS else "both", active=0,
                   paint1=self._fresh[0].p, paint2=self._fresh[1].p)
        if step.kind == "group_start":
            v.big = self._group_line(step.words == "group.on")
        elif step.words:
            v.words = self._text(step.words)
        return v

    def _round_view(self, run: Run, st: str) -> TvView:
        now, spec, live = self._now, run.spec, self._live
        bare = spec.strips == "none"                        # the feel round: the bare pipe (protocol 5.0)
        v = TvView(screen="pipe", strips=spec.strips, active=run.strip if spec.strips == "both" else 0,
                   paint1=run.side.p, paint2=run.updown.p,
                   patch=run.patch.p if run.patch is not None else None, tool=self._tool(),
                   touching=bool(live.touching) if live is not None else False)
        job = self._text("round.words" if spec.beat else "feel.round" if bare else "free.round")
        help_key = self._help_key(run)
        if spec.group is not None and spec.index_in_group == 1:
            line = self._group_line(spec.help)              # a group's first round (protocol 6.2)
        else:
            line = self._text(help_key) if help_key else ""     # a weight block or free job round (6.9, 6.10)
        if st in ("spawn", "scene"):
            v.big, v.words = line, self._text("round.hold_handle")
        elif st == "ready":                                 # 5.0's screen names only its own line: no start mark
            v.big = line
            v.words = job if run.t_b is not None or bare else job + "\n" + self._text("round.to_start")
            v.timer = (0.0, spec.length_s)
        elif st == "countin":
            k = max(0, int(math.floor((now - run.t_b) / run.timing.period_s + EPS)))
            v.big = str(max(1, run.timing.n_count - k))
            v.words, v.timer = job, (max(0.0, now - run.t_b), spec.length_s)
        elif st in STROKES:
            v.words, v.timer = job, (max(0.0, now - run.t_b), spec.length_s)
            v.warning = self._text(run.warning) if run.warning else ""
            v.warning_key = run.warning or ""               # its box's colour (TV_LOOK, Ralph, 12 November)
        elif st == "lift":
            v.words = self._text("free.done" if run.ended == "clean" else "round.lift")
        if spec.show_number and st in NUMBER_STATES and live is not None:
            v.number = float(live.contact_N)                # "contact 15 N": the two learn rounds only
        return v

    def _question_view(self) -> dict:
        ask = self._ask
        lines = self.words.get("question.effort").tv
        return {"title": lines[0], "low": _end_words(lines[1]), "high": _end_words(lines[2]), "n_marks": ask["n_marks"],
                "marker": ask["marker"], "hint": self._text("question.keys")}

    def _tlx_view(self) -> dict:
        t = self._tlx
        title, text, ends = self.words.get(TLX_KEYS[t["i"]]).tv[:3]
        low, _, high = ends.partition("|")
        return {"title": title, "text": text, "low": low, "high": high, "n_marks": t["ask"]["n_marks"],
                "marker": t["ask"]["marker"], "hint": self._text("question.keys")}

    def _group_key(self, helped: bool) -> str:
        """The group's line as its rounds will run: no help once H withdrew the help (protocol 6.2)."""
        return "group.on" if helped and not self.help_withdrawn else "group.off"

    def _group_line(self, helped: bool) -> str:
        return self._text(self._group_key(helped))

    def _help_key(self, run: Run | None) -> str:
        """The help line of a weight block or free job round, the warm-up too (protocol 6.9, 6.10, O40): shown on the TV
        and said, from the round's spawn until its count-in. It follows the help the run really has, so after H it says
        no help. Also a main round outside any group, which only the one-of-each run has: its group's line never came, so
        it had no line at all (Ralph, 12 November). "" for every other round, an extra one included (an extra has no
        group line either)."""
        if run is None:
            return ""
        lone_main = run.spec.kind == "main" and run.spec.group is None
        if run.spec.kind not in HELP_LINE_KINDS and not lone_main:
            return ""
        return "round.helps" if run.help else "round.no_help"

    def _tool(self):
        """(theta in deg, y in m from the middle, m outward of the surface) from the round's last position."""
        live = self._live
        if live is None or self.run is None:
            return None
        depth, theta, y_rel = geometry.contact((live.x, live.y, live.z))
        return (theta, y_rel, -depth)

    def _text(self, key: str) -> str:
        return "\n".join(self.words.get(key).tv)

    # ---- the laptop ---------------------------------------------------------------------------------------------
    def laptop(self) -> LaptopView:
        say, do, draft = self._words_now()
        return LaptopView(title="%s, %s%s%s" % (self.code, self.row.kind, ", STAND-IN (no robot)" if self.dry else "",
                                                ", SKIP ON: N also ends a round or a rest at once" if self.skip else ""),
                          step=self._now_text(), say=say, do=do, draft=draft, next=self._next_text(),
                          clock=self._clock(), prompt=self._prompt(), red=self._red(), lamps=self._lamps_view(),
                          live=self._live_view(), keys=self._keys_line())

    def _places(self) -> dict:
        """Each round step's place in its part, (k, n): the k-th of n rounds of its kind (main: in its group)."""
        out = {}
        for i, s in enumerate(self.steps):
            if s.round is None:
                continue
            if s.round.kind == "main":
                same = [t for t in self.steps if t.round is not None and t.round.kind == "main"
                        and t.round.group == s.round.group]
            else:
                same = [t for t in self.steps if t.round is not None and t.round.kind == s.round.kind]
            out[i] = (same.index(s) + 1, len(same))
        return out

    def _step_text(self, i: int) -> str:
        s = self.steps[i]
        if s.round is None:
            return "%d of %d: %s (%s)" % (s.nr, len(self.steps), s.kind.replace("_", " "), s.words or s.part)
        spec = s.round
        k, n = self._where[i]
        if spec.kind == "main" and spec.group is not None:
            where = "main, group %s, round %d of %d" % (spec.group, k, n)
        elif spec.kind == "main":                           # --one-of-each: a main round outside any group
            where = "main, round %d of %d" % (k, n)
        elif spec.kind == "weight_warmup":
            where = "weight block, warm-up"
        else:
            where = "%s, round %d of %d" % (PART_NAMES.get(spec.kind, spec.kind), k, n)
            if spec.kind == "free" and spec.weight:         # the free job's first pair (12 November, after the pilot)
                where += ", with the tool weight"
        helped = "help ON" if spec.help else "help OFF"
        if spec.help and self.help_withdrawn:
            helped = "help WITHDRAWN (runs with help off)"
        run = self.run if self.run is not None and self.run.step is s and self.run.extra_nr is None else None
        return "%d of %d: %s, %s%s" % (s.nr, len(self.steps), where, helped,
                                       ", attempt %d" % run.attempt if run is not None else "")

    def _now_text(self) -> str:
        run = self.run
        if run is None or run.extra_nr is None:
            return self._step_text(self.i)
        return "extra round x%d: one more %s round like step %d, help %s, not analysed, attempt %d" % (
            run.extra_nr, PART_NAMES.get(run.step.round.kind, run.step.round.kind), run.step.nr, run.setting,
            run.attempt)

    def _next_text(self) -> str:
        k = self.i + 1
        while k < len(self.steps) and k in self._cut:
            k += 1
        nxt = "Next: " + (self._step_text(k) if k < len(self.steps) else "the session ends")
        if self._extra is not None:
            nxt += " (an extra round first, before the next round)"
        return nxt

    def _group_start_words(self, i: int) -> list:
        """A group's start on the laptop (protocol 6.2): the posture check; at groups 2 to 4 "Ready for the next group?",
        starting only on a yes (moved here from the break: 6.8, Appendix G item 4); then the group's line, said as the TV
        shows it. The say lines come in 6.2's order: the question, then the line. The group is that of the first round
        after the start."""
        group = next((s.round.group for s in self.steps[i + 1:] if s.round is not None and s.round.group is not None),
                     None)
        ready = ["group.ready"] if group is not None and group > 1 else []
        return ["group.posture"] + ready + [self._group_key(self.steps[i].words == "group.on")]

    def _words_now(self) -> tuple[list, list, bool]:
        st, step, run = self.state, self.step, self.run
        if st == "group_start":
            keys = self._group_start_words(self.i)
        elif st in N_STEPS or st == "tlx":
            keys = ([step.words] if step.words else []) + list(EXTRA_WORDS.get(step.words, ()))
        elif run is not None and run.u and st in ("lift", "saving", "stopped"):
            keys = ["stop.after_u"]
        elif run is not None and run.extra_nr is not None and st in ("spawn", "scene"):
            keys = ["extra.round"]
        elif st == "ready":
            keys = ["round.to_start"]
        elif st == "lift":
            keys = ["round.lift"]
        elif st in RUNNING:
            keys = ["round.silent"]
        else:
            keys = []
        help_key = self._help_key(run) if st in LINE_STATES else ""
        if help_key:
            keys = [help_key] + keys                        # said as the TV shows it (protocol 6.9, 6.10)
        if run is not None and run.spec.weight and st in LINE_STATES:     # Ralph, 12 November: never forgotten
            at = 1 if help_key else 0
            keys = keys[:at] + ["weight.remind"] + keys[at:]
        entries = [self.words.get(k) for k in keys]
        return ([line for e in entries for line in e.say], [line for e in entries for line in e.do],
                any(e.draft for e in entries))

    def _plan_now(self) -> float:
        return self._plan_start[self.i] + min(self._now - self._t_step, self.step.minutes * 60.0)

    def _clock(self) -> str:
        if self.t_clock is None:
            return "The clock starts after the start checks."
        gone, plan = self._now - self.t_clock, self._plan_now()
        behind = gone - plan
        text = "%s gone, plan %s: %s %s" % (_mmss(gone), _mmss(plan), _mmss(behind),
                                            "behind" if behind > 0 else "ahead")
        k = self._cut_offer()
        if k is not None:
            text += ". C cuts %s (cut rank %d)" % (self._step_text(k), self.steps[k].cut_rank)
        return text

    def _prompt(self) -> str:
        lines = [self._ctl_prompt() if self._ctl is not None else self._state_prompt()]
        if self._pause_set:
            lines.append("A pause is set: it starts right after this round's question (or its save); P again cancels "
                         "it.")
        if self._extra is not None:
            base = self.steps[self._extra["base_i"]].round
            helped = "withdrawn" if base.help and self.help_withdrawn else base.setting
            lines.append("An extra round is set: one more %s round (help %s), not analysed, before the next round (X "
                         "again cancels it)." % (PART_NAMES.get(base.kind, base.kind), helped))
        if self.help_withdrawn:
            lines.append("Help is off for this person (H): their help-on rounds run with help off.")
        if self._quit and self.state == "lift":            # what Q waits for (the rehearsal of 12 November: Q then Y
            late = self.run is not None and self.run.lift_late     # at a lift that had run out seemed to do nothing)
            lines.append("The session ends (Q) once the tool is off the pipe%s." % (
                ": lift it off, or N ends the round now" if late else ""))
        elif self._quit and self.state not in ("end", "done"):
            lines.append("The session ends (Q) once the round has ended safely.")
        return "\n".join(line for line in lines if line)

    def _ctl_prompt(self) -> str:
        what, run = self._ctl["what"], self._ctl.get("run")
        if what == "quit":
            return "End the session now? Y confirms (a round ends safely first); N or Esc cancels."
        if what == "help_off":
            return "Help off for this person from here on? Y confirms; N or Esc cancels."
        text = ("Repeat this round: why? 1 they said wait, 2 distracted or did not focus, 3 something broke, 4 they "
                "said stop. The digit confirms; Esc cancels.")
        if self.state == "lamps_red" or (run is not None and run.fault):
            text += " (A red lamp or a broken round: 3.)"
        if run is not None and self._runs_left(run) <= 0:
            text += " This is its last run (%d in all): it will be LOST, not run again." % S.MAX_RUNS
        return text

    def _state_prompt(self) -> str:
        st, run = self.state, self.run
        if st == "restarted":
            return "Restarted at %s: N to carry on. Then: %s. Q ends the session." % (self._now_text(),
                                                                                      self._resume_what)
        if st == "checks":
            a = self._approval
            if a is None or a["level"] == "none":
                return "Start checks. N when all are done."
            if a["level"] == "ask":                         # call 1: the version and the study's own numbers
                return ("%s %s The study's numbers: tempo %g a minute, rounds of %g s, force window %g to %g N, paint "
                        "share %g a pass, rest %g s. %s" % (
                            APPROVE_ASK, a["text"], S.TEMPO_PER_MIN, S.ROUND_S, S.F_LO, S.F_HI, S.PAINT_SHARE,
                            S.REST_S, CLOSE_ASK))
            if a["level"] == "approving":
                return "Approving this version: the program writes the approval. Start checks: N when all are done."
            if a["level"] == "refuse":
                return "The start is refused (the red line says why). " + self.close_words
            return "Version%s: %s Start checks: N when all are done." % (
                " (a warning, logged)" if a["level"] == "warn" else "", a["text"])
        if st == "zero_check":
            if self._zero is None:
                return "Hands off the handle, then Y checks the zero. N goes on."
            return "Zero: %s. Y checks again; N goes on." % self._zero["text"]
        if st == "end":
            waiting = [r.folder.name for r in self.runs if r.lamps is None] if not self._summary_done else []
            return "N ends the session." + (" SUMMARY.md waits for the lamps of %s (N writes it now, those marked "
                                            "pending)." % ", ".join(waiting) if waiting else "")
        if st in N_STEPS:
            return "N when done."
        if st == "tlx":
            return "TLX: scale %d of %d, the participant answers." % (self._tlx["i"] + 1, len(TLX_KEYS))
        if st == "done":
            return "The session is over (%s)." % self.outcome
        if st == "paused":
            text = "Paused for %s. P carries on; S runs the signal check; Q ends the session." % _mmss(
                self._now - self._paused["t"])
            if self._paused["back"] in ("post", "rest"):
                text += " The pause is the rest: P goes on as at the rest's end."
            if self._signal:
                text += " The signal check is running (P carries on anyway)."
            elif self._signal_last is not None:
                text += " Signal check: %s." % (self._signal_last["text"] or ("OK" if self._signal_last["ok"] else
                                                                              "not OK"))
            return text
        if run is None:
            return ""
        if st == "spawn":
            return "Starting the round's robot loop."
        if st == "scene":
            return "Waiting for the pipe: the handle 1 cm clear of it (two beeps)."
        if st == "ready":
            return "Waiting for the participant's Space." if run.t_b is None else "The count-in starts."
        if st in ("countin",) + STROKES:
            return "Round running: %.0f of %.0f s." % (max(0.0, self._now - run.t_b), run.spec.length_s)
        if st == "lift":
            if run.lift_late:
                return LIFT_ASK
            return "Waiting for the lift-off: the tool %.0f cm clear." % (S.LIFT_CLEAR_M * 100.0)
        if st == "saving":
            return "The robot is saving the round."
        if st == "question":
            return "The participant answers the 0 to 10 question." + (
                " The robot is saving the round." if run.saved is None else "")
        if st == "rest":
            left = max(0, math.ceil(self._t_rest_end - self._now - EPS))
            if run.repeat and not run.lost:
                return "Rest before the repeat: %d s left; then attempt %d of this round." % (left,
                                                                                                self._next_attempt(run))
            return "Rest: %d s left." % left
        if st == "lamps_wait":
            return "The lamps are not in yet. N goes on without them."
        if st == "lamps_red":
            return "REDO: R repeats the round (reason 3, something broke); N goes on."
        if st == "stopped":
            if run.lost:
                return "The round is lost: it ran %d times. N goes on." % len(self._runs_of(run))
            if run.u:
                return ("Stopped (U). Check the person. Then R repeat, P pause, Q end, or H help off for this person; "
                        "N goes on without it.")
            return "The round stopped. R repeats it; N goes on."
        return ""

    def _red(self) -> str:
        lines, run, st = [], self.run, self.state
        a = self._approval
        if self._refused():
            if a.get("cause") == "error":
                lines.append("THE VERSION CANNOT BE CHECKED: %s. %s" % (a["text"], CLOSE_UNCHECKED))
            elif a.get("cause") == "missing":
                lines.append("NO VERSION CHECK: %s. %s" % (a["text"], CLOSE_UNCHECKED))
            else:
                missing = [c for c in a["changed"] if c not in a["text"]]
                line = "NOT THE APPROVED VERSION: %s%s" % (a["text"], " Changed: %s." % ", ".join(missing) if missing
                                                           else "")
                lines.append(line if CLOSE_REFUSED in line else line + " " + CLOSE_REFUSED)
        if self._mid_warn:
            lines.append("%s (logged; the session goes on): %s" % (
                "THE VERSION CHECK FAILED" if self._mid_failed else "THE VERSION CHANGED SINCE THE START",
                self._mid_warn))
        if run is not None and run.lamps is not None and not self._failed(run):      # a failed run's: recorded only
            ok, why = lamps_verdict(run.lamps)
            if not ok:
                lines.append(("REDO: " if st == "lamps_red" else "A LAMP IS RED (R or N after the rest): ") + why)
        if st == "stopped" and self._why:
            lines.append(self._why)
        if st == "paused" and self._paused.get("red"):     # a run that broke while a pause was set
            lines.append(self._paused["red"])
        loop_line = self._loop_red(run) if run is not None else ""      # the loop's own stop, its full log (I1, I2)
        if loop_line and not any(loop_line in line for line in lines):
            lines.append(loop_line)
        if self._held_start is not None and self._loop_run is not None:
            lines.append("THE ROBOT LOOP OF %s IS STILL ON: the next round starts once it has saved. U stops the robot."
                         % self._loop_run.folder.name)
        if run is not None and run.lost:
            lines.append("THE ROUND IS LOST: it ran %d times, the most a round runs. N goes on." % len(
                self._runs_of(run)))
        if st == "lift" and run is not None and run.lift_late:
            lines.append(LIFT_ASK)
        if self._fatal and not any(self._fatal in line for line in lines):
            lines.append("THE ROBOT'S LOOP SAID: " + self._fatal)
        if self._zero is not None and self._zero["ok"] is False:
            lines.append("SENSOR ZERO: " + self._zero["text"])
        new = self.store.fail_count - self._fails_at_step
        if new > 0:
            lines.append("A FILE WAS NOT WRITTEN: %s (%d failed writes in this step)" % (self.store.last_failure, new))
        return "\n".join(lines)

    def _lamps_view(self) -> dict:
        run = self.run if self.run is not None and self.run.lamps_sent else self.last_run
        if run is None:
            return {}
        if run.lamps is None:
            return {"folder": run.folder.name, "pending": run.lamps_sent}
        if self._failed(run):                               # recorded only: no REDO for a run failed already
            return {"folder": run.folder.name, "recorded": True}
        out = {"folder": run.folder.name, "all_ok": lamps_verdict(run.lamps)[0]}
        for name in LAMPS:
            lamp = run.lamps.get(name)
            if isinstance(lamp, dict):
                out[name] = "OK" if lamp.get("ok") else "RED: %s" % (lamp.get("why") or "")
        return out

    def _live_view(self) -> dict:
        lv, run = self._live, self.run
        out = {"alive": dict(self._helper.get("alive") or {})}            # per muscle a dot, alive or flat
        if lv is not None:
            out.update(contact_N=lv.contact_N, hand_N=lv.p_h, robot_N=lv.p_r,
                       help="on" if (lv.h_press or lv.h_stroke) else "off", err_deg=lv.err, trips=lv.trips,
                       sigma_N=lv.sigma, rate=lv.rate, gaps=lv.gaps, link_ok=lv.link_ok, missed=lv.missed,
                       speed=lv.speed, W=lv.W, safe=lv.safe, touching=lv.touching)
        if run is not None:
            out["shake_would_fire"] = run.shake
            # what made the loop safe, for the live line: "U" only when U reached it (the final review's I1)
            out["safe_why"] = "U" if run.u_sent else run.safe_stop
        return out

    def _keys_line(self) -> str:
        """The keys that act now: the state's own first, then the controls (PLAN section 6)."""
        st, run = self.state, self.run
        if self._ctl is not None:
            u = "   U stop" if self._loop_run is not None else ""
            if self._ctl["what"] == "repeat":
                return "1 they said wait   2 distracted   3 something broke   4 they said stop   Esc cancel" + u
            return "Y yes   N or Esc cancel" + u
        if self._refused():
            return "Q close the program"
        if self._asks_approval() and not self.runs:
            return "Y approve   Q close the program"
        if st == "restarted":
            return "N carry on   Q end"
        keys = []
        if st == "paused":
            keys = ["P carry on", "S signal check"]
        elif st == "zero_check":
            keys = ["Y check the zero", "N next"]
        elif st == "end":
            keys = ["N end the session"]
        elif st == "checks" and self._approval is not None and self._approval["level"] == "ask":
            keys = ["Y approve"]
        elif st in N_STEPS:
            keys = ["N next"]
        elif st == "ready":
            keys = ["Space (participant): start"]
        elif st == "lift" and run is not None and run.lift_late:
            keys = ["N end the round anyway"]
        elif st in ("question", "tlx"):
            keys = ["A, D (or the arrows), Enter (participant)"]
        elif st == "lamps_red":
            keys = ["R repeat (reason 3)", "N go on"]
        elif st == "stopped":
            keys = ["N go on"] if run is not None and run.lost else ["R repeat", "N go on"]
            if run is not None and run.u and not self.help_withdrawn:
                keys.append("H help off")
        elif st == "lamps_wait":
            keys = ["N go on"]
        skip = self._skip_what()                            # skip on: what N would end now
        if skip:
            keys.append(skip)
        if self._loop_run is not None:                      # a robot loop is live: U always reaches it
            keys = ["U stop"] + keys
        if run is not None and not run.repeat and not run.lost and st in PIPE_STATES + ("question", "saving", "rest",
                                                                                     "lamps_wait"):
            keys.append("R repeat")
        if st not in ("paused", "end", "done") and not self._quit:
            keys.append("P pause" if st in HOLD_STATES + ("rest",) else "P no pause" if self._pause_set else
                        "P pause after")
            keys.append("X no extra" if self._extra is not None else "X extra")
        if st not in ("end", "done") and not self._quit:
            keys.append("Q end")
        if self._cut_offer() is not None:
            keys.append("C cut")
        return "   ".join(keys)

    # ---- the records --------------------------------------------------------------------------------------------
    def _set_state(self, now: float, name: str) -> str:
        self._state = name
        self._log("state", now, name=name, step_nr=self.step.nr, folder=self.run.folder.name if self.run else "")
        self._dirty = True
        return name

    def _command(self, now: float, **c) -> None:
        self._cmds.append(c)
        self._log("cmd", now, **{k: _plain(v) for k, v in c.items()})

    def _loop_key(self, now: float, key: str) -> None:
        self._command(now, do="loop_key", key=key)

    def _phase_key(self, now: float, name: str) -> None:
        self.run.phase = PHASE[name]
        self._loop_key(now, "phase:%d:%s" % (PHASE[name], name))

    def _log(self, event: str, now: float, /, **fields) -> None:
        """A line of session_log.csv (held back while a key acts). A field named like Store.log's own two arguments
        (an event from the shell may carry any names) is renamed with a leading underscore."""
        fields = {("_" + k if k in ("event", "now") else k): v for k, v in fields.items()}
        if self._held is not None:
            self._held.append(((event, now), fields))
            return
        self.store.log(event, now, **fields)

    def _robot_s(self, t: float) -> str:
        """t in the round's robot time base (samples.csv's time_s): perf minus the round's t0; empty when unknown."""
        run = self.run
        return "%.6f" % (t - run.t0) if run is not None and run.t0 > 0.0 else ""

    def _after_call(self, now: float) -> None:
        self._screen(now)
        self._see_reds(now)
        if self._dirty:
            self._dirty = False
            self.store.save_state(self._snapshot())

    def _see_reds(self, now: float) -> None:
        """Every red line the laptop shows, once each with its session time, for the summary (a file not written is
        in the store's failures)."""
        for line in self._red().split("\n"):
            if line and not line.startswith("A FILE WAS NOT WRITTEN") and line not in self._red_set:
                self._red_set.add(line)
                self._reds.append([round(now - self.t_start, 1), line])
                self._dirty = True

    def _screen(self, now: float) -> None:
        """A line in screen.csv whenever what the TV shows changes, or the state or the phase does: in the round's folder
        while a round is on, else in the session folder."""
        v, run = self.tv(), self.run
        q = v.question or {}
        timer = "" if v.timer is None else self._text("tv.timer").format(s=_whole(v.timer[0]), total=_whole(v.timer[1]))
        number = "" if v.number is None else self._text("tv.number").format(n=_whole(v.number))
        sig = (self.state, self.phase, v.screen, v.big, v.words, v.warning, timer, number, v.strips, v.active,
               q.get("title"), q.get("marker"), v.message)
        if sig == self._screen_sig:
            return
        self._screen_sig = sig
        row = {"time_s": self._robot_s(now), "perf_s": "%.6f" % now, "state": self.state, "phase": self.phase or "",
               "screen": v.screen, "big": v.big, "words": v.words, "warning": v.warning, "timer": timer,
               "number": number, "strips": v.strips, "active": v.active, "question": q.get("title", ""),
               "marker": q.get("marker", ""), "message": v.message}
        if run is not None:
            row.update(paint1_left="%.4f" % run.side.left(), paint2_left="%.4f" % run.updown.left(),
                       patch_clean="%.4f" % run.patch.clean() if run.patch is not None else "")
        self.store.write_screen(run.folder if run is not None else self.store.session_dir, row)

    def _index(self, run: Run | None) -> int | None:
        return next((k for k, r in enumerate(self.runs) if r is run), None) if run is not None else None

    def _failures(self) -> list[dict]:
        """Every file not written in this session: before a restart (session.json kept them) and since."""
        return self._old_failures + [{k: f[k] for k in ("what", "path", "error", "count")} for f in self.store.failures]

    def _snapshot(self) -> dict:
        """session.json: the drawn order and where the session is, for a restart and the summary. Its perf times are
        this process's; with t_start a restart moves them onto its own clock."""
        p = self._paused
        return {"version": 3, "code": self.code, "kind": self.row.kind, "main": self.row.main, "free": self.row.free,
                "dry": self.dry, "build_fp": self.build_fp, "study_fp": self.study_fp, "prbs_epoch": self.prbs_epoch,
                "steps": [[s.nr, s.kind, s.part, s.words, s.round_nr] for s in self.steps],
                "step_i": self.i, "step_nr": self.step.nr, "state": self.state, "outcome": self.outcome,
                "ended_early": self.ended_early, "closed_refused": self.closed_refused,
                "attempts": {str(k): v for k, v in self._attempts.items()},
                "runs": [r.record() for r in self.runs], "run": self._index(self.run),
                "gap_n": self.gap_n, "extra_n": self.extra_n, "help_withdrawn": self.help_withdrawn,
                "withdrawn_at": self._withdrawn_at, "zero": self._zero, "fatal": self._fatal,
                "answer_marker": self._ask["marker"] if self._ask is not None else None,
                "tlx": None if self._tlx is None else {"group": self._tlx["group"], "label": self._tlx["label"],
                                                       "i": self._tlx["i"], "rows": self._tlx["rows"]},
                "approval": self._approval, "mid_warnings": self._mid_log, "quit": self._quit,
                "pause_set": self._pause_set, "pauses": self._pauses,
                "paused": None if p is None else {"back": p["back"], "s": self._now - p["t"], "red": p.get("red")},
                "extra": self._extra, "cut": self._cut, "cuts": self._cuts, "reds": self._reds,
                "why": self._why, "rest_end": self._t_rest_end, "summary_done": self._summary_done,
                "restart_from": self._restart_from if self._state == "restarted" else None,
                "failures": self._failures(), "started_iso": self.started_iso, "wall": time.time(),
                "t_start": self.t_start, "step_s": self._now - self._t_step, "elapsed_s": self._now - self.t_start,
                "clock_s": None if self.t_clock is None else self._now - self.t_clock}

    def _run_from(self, rec: dict, offset: float = 0.0) -> Run:
        """A run from session.json, for a restart: as it was, for the counts, the late events and the summary. offset
        moves its perf times onto this process's clock."""
        i = rec.get("step_i")
        if i is None:
            i = next(k for k, s in enumerate(self.steps) if s.round_nr == rec.get("round_nr"))
        step = self.steps[int(i)]
        extra_nr = rec.get("extra_nr")
        spec = extra_spec(step.round) if extra_nr is not None else step.round
        run = Run(step=step, spec=spec, attempt=int(rec.get("attempt") or 1),
                  folder=self.store.session_dir / str(rec.get("folder")), help=bool(rec.get("help")),
                  setting=str(rec.get("setting") or spec.setting),
                  timing=S.round_timing(spec.length_s) if spec.beat else count_in_timing(spec.length_s), t_spawn=0.0,
                  side=paint.StripPaint(*paint.strip_ranges(S.STRIP_SIDE)),
                  updown=paint.StripPaint(*paint.strip_ranges(S.STRIP_UPDOWN)), patch=None, warn=paint.Warnings(),
                  step_i=int(i), extra_nr=extra_nr, repeat_of=str(rec.get("repeat_of") or ""))
        for name in RESTORED:
            if name in rec:
                setattr(run, name, rec[name])
        for name in PERF_FIELDS:
            if getattr(run, name) is not None:
                setattr(run, name, float(getattr(run, name)) + offset)
        run.lamps_sent, run.segment_closed = run.lamps is not None, True
        return run

    def _restore(self, snap: dict, now: float) -> None:
        """A restart (resume, from Store.load_state; the shell builds it once the crashed round's process has ended).
        Everything before is kept, and the session holds at the restored point until N (controller ruling: no robot
        loop starts before it); then it goes on where it was (_resume_plan):
          - a run that waited for the experimenter (stopped after U or a break, a lost round, a red lamp, lamps not in,
            a pause, its rest) comes back as it was: no rerun, no new note, its outcome unchanged;
          - a run whose loop had not finished is judged by its saved files (_judge_running);
          - a confirmed Q goes on to the end step;
          - no run on: the step again (a TLX keeps its answers, a zero check its result), or the pause it was in;
          - closed at a refused start (Q or the close button, call 1): no hold, the checks again at once with a fresh
            verdict (controller ruling, 12 November).
        Every run's lamps not in are asked again at once, since the old shell's went with it. session.json's perf times
        are the old process's: offset moves them onto this clock, together with the time the program was closed (the
        wall clock), which counts on the session's clock, in a pause and in a rest."""
        steps = [[s.nr, s.kind, s.part, s.words, s.round_nr] for s in self.steps]
        if snap.get("code") != self.code or snap.get("steps") != steps:
            raise ValueError("this session.json is for %r with %d steps, not for %s with these %d steps: restart with "
                             "the same code and the same settings" % (snap.get("code"), len(snap.get("steps") or []),
                                                                      self.code, len(steps)))
        down = max(0.0, time.time() - float(snap.get("wall") or time.time()))
        self.t_start = now - float(snap.get("elapsed_s") or 0.0) - down
        offset = self.t_start - float(snap.get("t_start", self.t_start))       # an old perf time + offset: this clock
        self.t_clock = None if snap.get("clock_s") is None else now - float(snap["clock_s"]) - down
        self.started_iso = snap.get("started_iso") or self.started_iso
        self.gap_n, self.extra_n = int(snap.get("gap_n") or 0), int(snap.get("extra_n") or 0)
        self.help_withdrawn, self._withdrawn_at = bool(snap.get("help_withdrawn")), snap.get("withdrawn_at")
        self.ended_early, self._quit = bool(snap.get("ended_early")), bool(snap.get("quit"))
        self._attempts = {int(k): int(v) for k, v in (snap.get("attempts") or {}).items()}
        self.runs = [self._run_from(r, offset) for r in snap.get("runs") or []]
        self._approval, self._mid_log = snap.get("approval"), list(snap.get("mid_warnings") or [])
        self._cut, self._cuts = [int(k) for k in snap.get("cut") or []], list(snap.get("cuts") or [])
        self._pause_set, self._pauses = bool(snap.get("pause_set")), list(snap.get("pauses") or [])
        self._extra, self._zero = snap.get("extra"), snap.get("zero")
        self._reds = [list(x) for x in snap.get("reds") or []]
        self._red_set = {x[1] for x in self._reds}
        self._why, self._summary_done = str(snap.get("why") or ""), bool(snap.get("summary_done"))
        self._old_failures = [dict(f) for f in snap.get("failures") or []]
        self._t_rest_end = now if snap.get("rest_end") is None else float(snap["rest_end"]) + offset
        self.i = min(max(int(snap.get("step_i") or 0), 0), len(self.steps) - 1)
        self._t_step = now - float(snap.get("step_s") or 0.0) - down
        state, paused = snap.get("state"), snap.get("paused")
        if state == "restarted":                            # it closed again in a restart's hold: the same point
            state = snap.get("restart_from") or "checks"
        cur = self._valid_run(snap.get("run"))              # a damaged index is left out (logged), never a crash
        if cur is None:                                     # a run still "running" is the one that was on
            cur = next((k for k in reversed(range(len(self.runs))) if self.runs[k].outcome == "running"), None)
        self._log("session_resume", now, code=self.code, step_nr=self.step.nr, state=state,
                  run=self.runs[cur].folder.name if cur is not None else "", runs=len(self.runs), down_s=down,
                  build_fp=self.build_fp, study_fp=self.study_fp, prbs_epoch=self.prbs_epoch,
                  was_build_fp=snap.get("build_fp"), was_study_fp=snap.get("study_fp"))
        if state == "done":
            self.outcome = snap.get("outcome") or "complete"
            self._set_state(now, "done")
            self._command(now, do="quit")
            return
        self._segment_gap(now)               # R12: everything recorded, from the restart on
        run = self.run = self.runs[cur] if cur is not None else None
        for r in self.runs:                                 # lamps not in: the old shell's went with it; ask again
            if r.lamps is None:
                r.lamps_sent = False
                self._send_lamps(now, r)
        if run is not None and run.t_over is None:
            run.t_over = now - down                         # its loop was over by the time the program closed
        if paused is not None:                              # the pause, with the time it has run (also in the hold)
            self._paused = {"t": now - float(paused.get("s") or 0.0) - down, "back": paused.get("back"),
                            "red": paused.get("red")}
        elif state == "checks" and snap.get("closed_refused") and run is None and not self.runs and not self._quit:
            # the program was closed at a refused start (call 1): nothing has run, and the checks wait for N themselves,
            # so no hold. The checks again at once, with a fresh verdict, so --approve-build or the approved version
            # lets the session go on (controller ruling, 12 November). A crash anywhere else holds, as before
            self._log("resume_at_checks", now, was=(snap.get("approval") or {}).get("level"))
            self._enter_step(self.i, now)
            return
        self._restart_from = state
        self._resume_to, self._resume_what = self._resume_plan(snap, state, run, paused)
        self._log("restart_hold", now, then=self._resume_what)
        self._set_state(now, "restarted")                   # controller ruling: nothing moves until N

    def _resume_plan(self, snap: dict, state: str, run: Run | None, paused: dict | None):
        """What N carries on to after a restart, and how the laptop says it. The decisions are made now, from what the
        restart found (is_saved asked once); only the moving on waits for N."""
        if self._quit:                                      # Q was confirmed: the end step, the round having ended
            def go(t):
                if self.run is not None:
                    self._close_for_quit(t, self.run)
                self._go_end(t)
            return go, "the end step (Q was confirmed)"
        if paused is not None:
            return (lambda t: self._set_state(t, "paused")), "the pause (P carries on from it)"
        if run is not None and state in ("stopped", "lamps_red", "lamps_wait", "rest"):
            what = {"stopped": "the stop (R, N, Q%s)" % (" or H" if run.u else ""),
                    "lamps_red": "the red lamp (R or N)",
                    "lamps_wait": "the lamps, asked again", "rest": "the rest before the repeat" if run.repeat
                    else "the rest, then the lamps"}[state]
            return (lambda t: self._set_state(t, state)), what
        if run is not None:
            return self._judge_running(run, state)

        def step(t):
            self._enter_step(self.i, t)
            tlx = snap.get("tlx")
            if self.state == "tlx" and tlx and 0 < len(tlx.get("rows") or []) < len(TLX_KEYS):
                self._tlx["rows"], self._tlx["i"] = list(tlx["rows"]), len(tlx["rows"])
            if self.state == "zero_check":
                self._zero = snap.get("zero")               # a zero check already done keeps its result
        return step, "the step again"

    def _judge_running(self, run: Run, state: str):
        """A run whose loop had not finished when the program closed; its loop ended by itself (the build's watchdog)
        and may have saved, as the shell's is_saved says. U had been pressed: it failed, and the experimenter decides,
        as after any U. R had been chosen: the repeat stands, the reason the experimenter's with "program closed" after
        it. The strokes ran to their end and the files are saved: the round is complete (its question if it had none
        yet; then the rest, as normal). Otherwise a failed run, "program closed", run again after a rest. Returns what
        N does, and its words."""
        run.closed = True
        name = run.folder.name
        if run.repeat:                                      # _over keeps a U pressed before the R
            self._log("program_closed", self._now, folder=name, state=state, after="R")
            return (lambda t: self._over(t)), "%s: R had been chosen%s (%s): it runs again after a rest" % (
                name, " after U" if run.u else "", self._reason(run))
        if run.u:
            self._log("program_closed", self._now, folder=name, state=state, after="U")
            return (lambda t: self._over(t)), "%s: U had been pressed, so back to its stop (R, N, Q or H)" % name
        saved = run.saved is not None or self._saved_on_disk(run)
        if state in RUNNING or not saved or run.ended not in ("end", "clean"):
            run.reason_slug, run.repeat = CLOSED
            run.reason_key = ""
            self._log("program_closed", self._now, folder=name, state=state, saved=saved)
            return (lambda t: self._repeat(t)), "%s: its loop had not finished (program closed): it runs again " \
                                                "after a rest, if it has runs left" % name
        if run.saved is None:
            run.saved = {"folder": str(run.folder), "end": "found saved at the restart", "confirmed": None}
        run.closed = False                                  # complete: its loop had saved everything
        self._log("restored_complete", self._now, folder=name, state=state)
        if run.spec.question and run.answer is None:
            def ask(t):
                self._ask = self._new_ask(t, S.QUESTION_START, S.QUESTION_MARKS)
                self._set_state(t, "question")
            return ask, "%s is complete (saved): its 0 to 10 question, then the rest" % name

        def rest(t):
            self._t_rest_end = run.t_over + run.spec.rest_s
            self._set_state(t, "rest")
        return rest, "%s is complete (saved): the rest, then the lamps" % name

    def _saved_on_disk(self, run: Run) -> bool:
        """The shell's is_saved(folder): the round's saved robot files are in its folder. No check given, or one that
        raises: not saved, the safe side (the round runs again)."""
        if self.is_saved is None:
            return False
        try:
            return bool(self.is_saved(run.folder))
        except Exception as e:
            self._log("is_saved_failed", self._now, folder=run.folder.name, error="%s: %s" % (type(e).__name__, e))
            return False

    def _valid_run(self, k) -> int | None:
        """A run's index from session.json, or None when there is none or it names no run (a damaged file)."""
        try:
            k = None if k is None else int(k)
        except (TypeError, ValueError):
            k = -1
        if k is not None and not 0 <= k < len(self.runs):
            self._log("resume_index_ignored", self._now, index=k, runs=len(self.runs))
            return None
        return k

    def _summary(self, now: float) -> dict:
        """What SUMMARY.md holds (store.render_summary), for the session sheet and the journal."""
        planned = []
        for k, s in enumerate(self.steps):
            if s.round is None:
                continue
            runs = [r for r in self.runs if r.extra_nr is None and r.step_i == k]
            if k in self._cut:
                status, result = "cut", "cut (C), cut rank %s" % s.cut_rank
            elif not runs:
                status, result = "not run", "not run" + (" (the session ended early)" if self.ended_early else "")
            elif runs[-1].lost:
                status, result = "lost", "LOST: %d failed runs" % len(runs)
            else:
                status = "failed" if runs[-1].outcome.startswith("failed") else "done"
                result = "%s: %s" % (runs[-1].folder.name, runs[-1].outcome)
            planned.append({"step_nr": s.nr, "round_nr": s.round_nr, "kind": s.round.kind, "setting": s.round.setting,
                            "runs": len(runs), "status": status, "result": result})
        repeats = []
        for r in self.runs:
            if r.repeat:
                later = [x for x in self._runs_of(r) if x.attempt > r.attempt]
                then = ("ran again as " + later[0].folder.name if later else
                        "no run left: the round is lost" if r.lost else
                        NOT_AGAIN if NOT_AGAIN in r.outcome else "not run again yet")
                repeats.append({"folder": r.folder.name, "reason": self._reason(r), "key": r.reason_key, "then": then})
        return {"code": self.code, "kind": self.row.kind, "dry": self.dry, "started": self.started_iso,
                "ended": now_iso(), "minutes": round((now - self.t_start) / 60.0, 1),           # 60 s a minute
                "outcome": "ended early (Q)" if self.ended_early else "complete",
                "order": {"main": self.row.main, "free": self.row.free, "steps": len(self.steps),
                          "weight_block": any(s.round is not None and s.round.weight for s in self.steps)},
                "planned": planned, "build_fp": self.build_fp, "study_fp": self.study_fp, "approval": self._approval,
                "mid_warnings": list(self._mid_log),
                "settings": [(n, getattr(S, n), S.SOURCES.get(n, ("", "?"))[1]) for n in SUMMARY_SETTINGS],
                "controller": dict(S.CONTROLLER), "runs": [r.record() for r in self.runs], "repeats": repeats,
                "cuts": list(self._cuts), "pauses": list(self._pauses), "help_withdrawn": self._withdrawn_at,
                "reds": list(self._reds), "zero": self._zero, "failures": self._failures()}

    def _maybe_summary(self, now: float, force: bool = False) -> None:
        """SUMMARY.md once every run's lamps are in: after Q the last run's lamps come in at the end step. At the
        session's end (N there) it is written anyway, the lamps still out marked pending."""
        if self._summary_done:
            return
        waiting = [r.folder.name for r in self.runs if r.lamps is None]
        if waiting and not force:
            self._log("summary_waits", now, lamps=waiting)
            return
        self._summary_done = self._dirty = True
        self._write_summary(now)

    def _write_summary(self, now: float) -> None:
        """SUMMARY.md, written once. Nothing in it may stop the session's end: a failure is logged."""
        try:
            ok = self.store.write_summary(self._summary(now))
        except Exception as e:                              # the end of a session never crashes on its report
            ok = False
            self._log("summary_failed", now, error="%s: %s" % (type(e).__name__, e))
        self._log("summary", now, written=ok)


__all__ = ["Engine", "Live", "LaptopView", "Run", "SessionExists", "PHASE", "TLX_KEYS", "REASONS", "APPROVE_ASK",
           "lamps_verdict", "count_in_timing", "extra_spec"]
