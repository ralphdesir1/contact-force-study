"""TEST SETUP, our PC: the reading loop in its own process.

Why: the old reader was a thread, and the screen's drawing held Python's lock, so it froze 14.5 ms every 62 ms, blind 23 %
of the time (journal 2026-10-31). Here the socket, the law and the log live in one process and the window in another, so
drawing cannot stop a reading. They share three blocks of memory and two small queues:

    status   a few numbers for the screen, written here, read there; heartbeats both ways
    ring     the last positions, for the paint
    log      every reading, a preallocated array, so nothing is allocated while the robot runs and the garbage collector
             stays off. If this process dies hard, the window can still save what is in the array
    keys     window to loop: key names
    msgs     loop to window: TV lines, beeps, events, trial results

New failures this split brings, and what happens (all checked on the stand-in):
    the window goes silent   with help on, the loop does what U does, after WINDOW_SILENT_S
    the window is gone       the loop saves and shuts the device down by itself, after WINDOW_DEAD_S, or at once if the first
                             process has died
    the loop dies            the window shows a red banner and saves what is in the log. What the robot does then is not
                             known (L1 was dropped on 2026-11-05): only the E-stop stops it
    the loop hangs           the window shows a red banner, and after 30 s it saves what is in the log; Esc then closes it
                             and ends the process (window.py)
    the link fails           a query with no reply marks the socket broken: a late reply must never be read as the next
                             query's. The TV turns red, the loop tries a new connection every second to reach the device.
                             If it gets through, the run ends and the TV stays red: whether a stop on a new connection
                             clears what the first one made is untested
"""
import csv
import gc
import multiprocessing
import os
import random
import re
import signal
import sys
import time

import numpy as np

sys.dont_write_bytecode = True
from controller import LOG_COLUMNS, MUST_TAKE, W_RAMP_S, Controller  # noqa: E402
from setup_scene import HM, scene  # noqa: E402
from steps import make_session  # noqa: E402
from run_controller import FastHapticConnection, parse_vec3  # noqa: E402

STATUS = ["seq", "t", "t0", "x", "y", "z", "rate", "readings", "gaps", "gap_max", "touching", "contact_N", "speed", "p_h",
          "p_r", "s_r", "hold_trusted", "err", "trips", "h_press", "h_stroke", "F_d", "G", "scene_on", "safe", "flagged",
          "sigma", "beat_loop", "beat_window", "ready", "stopped", "finished", "error", "moving_s", "band_on", "in_band",
          "theta", "link_ok", "missed", "unconfirmed", "min_moving", "pending", "W"]
I = {k: i for i, k in enumerate(STATUS)}
RING = 8192                 # positions kept for the paint: 8 s at 1 kHz; the window reads them at 20 Hz
LOG_MINUTES = 15            # GUESS: the longest test takes under 10 minutes
LOG_HZ = 2100               # readings per second to make room for: one query reads about 2100/s (O2, 2026-11-05)
WINDOW_SILENT_S = 0.5       # s, GUESS: the window beats at 20 Hz and draws at about 16 Hz, so this is several frames
WINDOW_DEAD_S = 5.0         # s, GUESS
FIRST_BEAT_S = 30.0         # s, GUESS: the 3D window's first frame takes seconds; after this the window never came up
LOOP_SILENT_S = 0.5         # s, GUESS: the window's banner
LINK_TIMEOUT_S = 1.0        # s, GUESS, while reading only: over the longest reading gap seen, 0.46 s (run 205904)
SLOW_REPLY_S = 5.0          # s, run_controller.py's own timeout, kept for setup, the scene and the shutdown: never timed
RECOVER_EVERY_S = 1.0       # s, GUESS
ESC_WAIT_S = 1.3            # s, GUESS: D3's 1 s ramp and a margin
GAP_FLAG_MS = 5.0           # ms, the freeze line of part 3 (touch_heldout.py)
FREEZE_S, FREEZE_EVERY_S = 0.0145, 0.062    # T1's rhythm: 14.5 ms every 62 ms (journal 2026-10-31), test 7 only
CALIBRATED = (("get position_calibrated", "ROBOT NOT CALIBRATED: initialise it first"),
              ("get force_calibrated", "FORCE SENSOR NOT ZEROED: web page, hands off"))    # run 211332 was lost to this
KEY_EVERY_S = 0.005         # s between looks at the key queue, GUESS: a key need not be faster
PUBLISH_EVERY_S = 0.005     # s between writes of the status, GUESS: the window reads it at 20 Hz
PARENT_EVERY_S = 0.1        # s between looks at the window's process, GUESS: under WINDOW_SILENT_S
RATE_EVERY_S = 1.0          # s over which the rate on the TV is counted, GUESS
LINK_WAS_LOST = "LINK WAS LOST, STOP SENT: E-STOP if it still pushes"
GAP_COL = LOG_COLUMNS.index("gap_ms")
JOINED = "get modelpos;get modelvel;get modelacc;get measforce"     # O2, 2026-11-05: answered in one round trip, 0.4 to 0.5 ms


class Shared:
    """The memory both processes see. Built by the window process before the loop starts."""

    def __init__(self, ctx, minutes=LOG_MINUTES):
        self.rows = int(minutes * 60 * LOG_HZ)
        self.cols = len(LOG_COLUMNS)
        self.status = ctx.RawArray("d", len(STATUS))
        self.ring = ctx.RawArray("d", RING * 4)
        self.log = ctx.RawArray("d", self.rows * self.cols)
        self.n = ctx.RawValue("q", 0)
        self.ring_n = ctx.RawValue("q", 0)

    def views(self):
        return (np.frombuffer(self.status, dtype=float), np.frombuffer(self.ring, dtype=float).reshape(RING, 4),
                np.frombuffer(self.log, dtype=float).reshape(self.rows, self.cols))


class TimedConnection(FastHapticConnection):
    """The robot's socket, with the time of every query logged.

    joined: position, velocity, acceleration and force in one query, as O2 ran it on 2026-11-05 (reply "[..]; [..]; [..];
    [..]", 0.39 to 0.48 ms). A reply that does not parse falls back to the five queries for that reading and is counted.

    A query with no reply marks the socket broken: from then on nothing is asked on it, because a reply that came late
    would be read as the answer to the next query. recover() opens a new one."""

    def __init__(self, joined=False):
        super().__init__()
        self.joined, self.joined_bad, self.broken = joined, 0, False
        self.hook = None               # called between the queries of a reading: test 7's injected freeze

    def patient(self, slow):
        """The socket's timeout: short while reading, so that a pulled cable shows in a second."""
        if self.sock:
            self.sock.settimeout(SLOW_REPLY_S if slow else LINK_TIMEOUT_S)

    def recover(self):
        self.close()
        self.broken = False
        return self.connect()

    def send(self, command):
        if self.broken:
            return None
        reply = super().send(command)
        if reply is None:
            self.broken = True
        return reply

    def _between(self, k):
        if self.hook is not None:
            self.hook(k)

    def read_state(self):
        if self.joined:
            s = self._read_joined()
            if s is not None or self.broken:
                return s
        clock, q = time.perf_counter, []
        t = clock()
        pos = self.send("get modelpos")
        t2 = clock()
        q.append((t2 - t) * 1000.0)
        self._between(0)
        t2 = clock()
        vel = self.send("get modelvel")
        t = clock()
        q.append((t - t2) * 1000.0)
        self._between(1)
        gap_ms = self._wait_after_set()          # modelacc must reflect the last bias (run_controller.py)
        t = clock()
        acc = self.send("get modelacc")
        t2 = clock()
        q.append((t2 - t) * 1000.0)
        self._between(2)
        t2 = clock()
        force = self.send("get measforce")
        t = clock()
        q.append((t - t2) * 1000.0)
        self._between(3)
        t = clock()
        pot = self.send("get pot1dir")           # the sync input (run_controller.py)
        q.append((clock() - t) * 1000.0)
        if pos is None or vel is None or acc is None or force is None:
            return None
        try:
            pot1 = float(pot)
        except (TypeError, ValueError):
            pot1 = float("nan")
        return {"pos": parse_vec3(pos), "vel": parse_vec3(vel), "acc": parse_vec3(acc), "force": parse_vec3(force),
                "pot1": pot1, "set_to_acc_ms": gap_ms, "q_ms": q}

    def _read_joined(self):
        gap_ms = self._wait_after_set()
        t = time.perf_counter()
        reply = self.send(JOINED)
        ms = (time.perf_counter() - t) * 1000.0
        parts = reply.split(";") if reply else []
        if len(parts) != 4 or not all(re.fullmatch(r"\s*\[[^\]]*\]\s*", p) for p in parts):
            self.joined_bad += 1
            return None
        pos, vel, acc, force = (parse_vec3(p.strip()) for p in parts)
        return {"pos": pos, "vel": vel, "acc": acc, "force": force, "pot1": float("nan"), "set_to_acc_ms": gap_ms,
                "q_ms": [ms, 0.0, 0.0, 0.0, 0.0]}


class Freezer:
    """Test 7, `--inject-freeze` only: T1's freezes brought back on the new loop, 14.5 ms every 62 ms. They land between
    two queries of a reading, at a random place, as the old freezes did: a freeze inside a reading mixes moments."""

    def __init__(self, conn, clock=time.perf_counter, seed=0):
        self.conn, self.clock = conn, clock
        self.rng = random.Random(seed)
        self.t_next = clock() + FREEZE_EVERY_S
        self.slot = self.rng.randrange(4)

    def __call__(self, k):
        now = self.clock()
        if now >= self.t_next and k == self.slot:
            self.t_next += FREEZE_EVERY_S
            if self.t_next < now:
                self.t_next = now + FREEZE_EVERY_S
            self.slot = self.rng.randrange(4)
            wait_for(self.conn, self.clock, now + FREEZE_S)


def make_connection(cfg, hand=None):
    if cfg.dry:
        from fake_device import FakeDevice
        from dry_scripts import START, plan_for
        return FakeDevice(hand=hand or plan_for(cfg.mode), start=START)
    return TimedConnection(joined=cfg.joined)


def wait_for(conn, clock, t_end):
    """Busy-wait to a time; in the stand-in, its own clock moves. Windows' sleep has a 1 to 15 ms grain."""
    pause = getattr(getattr(conn, "clock", None), "wait", None)
    if pause is not None:
        left = t_end - clock()
        if left > 0.0:
            pause(left)
        return
    while clock() < t_end:
        pass


def fire_pulse(conn, ctrl, during, width):
    """Test 5: the push `during` for `width` seconds, then back. Two sets and nothing between them, no reads, so that
    the width is as exact as the wire allows. Returns the time between the two set replies in ms. A set lands up to
    0.75 ms after its reply and the device runs at 2048 Hz (0.49 ms), so a planned 1 ms is 0.5 to 2 ms at the tool."""
    base = ctrl.sent.copy()
    ctrl.send_checked(conn, f"set grav force [{during[0]:.3f},{during[1]:.3f},{during[2]:.3f}]")
    t0 = ctrl.clock()
    wait_for(conn, ctrl.clock, t0 + width)
    ctrl.send_checked(conn, f"set grav force [{base[0]:.3f},{base[1]:.3f},{base[2]:.3f}]")
    ms = (ctrl.clock() - t0) * 1000.0
    ctrl.pulse_ms = ms
    return ms


class Watchdog:
    """Is the window alive? `check` returns "ok", "silent" or "dead". Before the first beat it only waits, up to
    FIRST_BEAT_S: the first frame of the 3D window takes seconds."""

    def __init__(self, silent=WINDOW_SILENT_S, dead=WINDOW_DEAD_S, first=FIRST_BEAT_S):
        self.silent, self.dead, self.first = silent, dead, first
        self.last_beat, self.t_beat, self.t_start = 0.0, None, None

    def check(self, beat, t):
        if self.t_start is None:
            self.t_start = t
        if beat == 0.0:
            return "dead" if t - self.t_start >= self.first else "ok"
        if beat != self.last_beat or self.t_beat is None:
            self.last_beat, self.t_beat = beat, t
            return "ok"
        quiet = t - self.t_beat
        if quiet >= self.dead:
            return "dead"
        return "silent" if quiet >= self.silent else "ok"


def set_priority(dry):
    """At the robot: high, not realtime (realtime can starve the network), so the loop does not wait for the laptop.
    In a dry run or a check: idle, because they may share the laptop with a live robot script (they did on 2026-11-05).
    Returns whether the class took. The handle needs its proper type: passed as a plain int it is cut to 32 bits, the
    call fails, and nothing says so (found by the independent review)."""
    try:
        import ctypes
        from ctypes import wintypes
        k = ctypes.WinDLL("kernel32", use_last_error=True)
        k.GetCurrentProcess.restype = wintypes.HANDLE
        k.SetPriorityClass.argtypes = [wintypes.HANDLE, wintypes.DWORD]
        k.SetPriorityClass.restype = wintypes.BOOL
        k.GetPriorityClass.argtypes = [wintypes.HANDLE]
        k.GetPriorityClass.restype = wintypes.DWORD
        want = 0x00000040 if dry else 0x00000080          # IDLE_PRIORITY_CLASS, HIGH_PRIORITY_CLASS
        k.SetPriorityClass(k.GetCurrentProcess(), want)
        if not dry:
            ctypes.WinDLL("winmm").timeBeginPeriod(1)
        return k.GetPriorityClass(k.GetCurrentProcess()) == want
    except Exception as e:                        # another system has neither
        print(f"  could not set the priority: {e!r}")
        return False


def not_calibrated(conn):
    """What is not ready, or "". Only an explicit false stops a run: a reply nobody has seen must not."""
    for query, why in CALIBRATED:
        reply = conn.send(query)
        print(f"  {query} => {reply}")
        if str(reply).strip().lower() == "false":
            return why
    return ""


def keep_awake():
    """A run can go ten minutes with no key, and on battery this laptop sleeps at ten: sleep drops the network, and the
    robot may keep its last push. Held for this process until it ends. Returns whether Windows took it."""
    try:
        import ctypes
        k = ctypes.WinDLL("kernel32")
        k.SetThreadExecutionState.argtypes = [ctypes.c_uint32]
        k.SetThreadExecutionState.restype = ctypes.c_uint32
        return k.SetThreadExecutionState(0x80000000 | 0x00000001 | 0x00000002) != 0   # continuous, system, display
    except Exception as e:                        # another system has none
        print(f"  could not keep the laptop awake: {e!r}")
        return False


def set_up_device(conn, cfg):
    """As stroke_window_test.py: connect, check the state, build the scene, set the friction and read it back.
    Returns (True, a note on the friction) or (False, why not)."""
    if not conn.connect():
        return False, "Connection failed."
    state = conn.send("get state")
    print(f"  device state: {state}")
    if state is None or not any(s in str(state).lower() for s in ("stop", "force")):
        conn.close()
        return False, f"Device state '{state}': initialise it first."
    why = not_calibrated(conn)
    if why:
        conn.close()
        return False, why
    refused = []
    for cmd in scene.SETUP:
        r = conn.send(cmd)
        refused_one = "error" in str(r).lower()
        if r is None or (refused_one and (not cfg.go_on_refused or cmd.startswith(MUST_TAKE))):
            confirmed_shutdown(conn)
            return False, f"Device refused '{cmd}': {r}"
        if refused_one:
            print(f"  refused, gone on: {cmd} => {r}")
            refused.append(cmd)
    r = conn.send(f"set pipe friction {cfg.mu}")
    back = conn.send("get pipe friction")
    blind = getattr(cfg, "blind", False)          # the blind friction test: the value goes to the header only, and no
    if blind:                                     # reply is quoted: a reply may carry the value (independent review)
        print(f"  set pipe friction (hidden, a blind run) => {'answered' if answered(r) else 'refused or no reply'}")
    else:
        print(f"  set pipe friction {cfg.mu} => {r}; get pipe friction => {back}")
    if r is None or "error" in str(r).lower():
        confirmed_shutdown(conn)
        return False, ("Device refused the pipe's friction (blind run: reply not shown)" if blind
                       else f"Device refused 'set pipe friction {cfg.mu}': {r}")
    return True, f"set {cfg.mu}, read back '{back}'" + (f"; refused and gone on: {refused}" if refused else "")


def answered(reply):
    return reply is not None and "error" not in str(reply).lower()


WEIGHT_STEPS = 25       # sends in the shutdown's ramp of the tool weight, GUESS: 40 ms apart over W_RAMP_S


def confirmed_shutdown(conn, weight=0.0):
    """map_orientation.shutdown, and it says whether the device took both. On a broken link it tries one new connection
    first: an Esc during an outage must still reach the device if it can. A tool weight still on (a run that ended by an
    error, Ctrl+C, a stall or the link coming back) goes over W_RAMP_S first: `remove all` would drop it in one step. The
    help goes at once, as it always did."""
    print("\n  --- Safe shutdown ---")
    if getattr(conn, "patient", None):
        conn.patient(True)
    if getattr(conn, "broken", False):
        print(f"  new connection => {conn.recover()}")
    if weight > 0.0:
        t0 = time.perf_counter()
        for i in range(WEIGHT_STEPS + 1):
            conn.send(f"set grav force [0.000,0.000,{-weight * (1.0 - i / WEIGHT_STEPS):.3f}]")
            wait_for(conn, time.perf_counter, t0 + W_RAMP_S * (i + 1) / WEIGHT_STEPS)
        print(f"  tool weight {weight:.1f} N taken off over {W_RAMP_S:.0f} s")
    a = conn.send("remove all")
    print(f"  remove all     => {a}")
    b = conn.send("set state stop")
    print(f"  set state stop => {b}")
    conn.close()
    return answered(a) and answered(b)


def run_loop(cfg, shared, keys, msgs, hand=None):
    """The target of the loop process. Reads, runs the law, logs, until Esc, or the window is gone."""
    got_priority = set_priority(cfg.dry)
    awake = cfg.dry or keep_awake()
    status, ring, log = shared.views()
    window_gone = [False]

    def msg(m):                            # a dead window must not be able to block the loop on a full pipe
        if not window_gone[0]:
            msgs.put(m)

    conn, ctrl, session, n, gaps, gap_max, crash, why, connected = None, None, None, 0, 0, 0.0, None, "", False
    link_lost = False
    meta, all_events = {}, []
    try:
        conn = make_connection(cfg, hand)
        connected, note = set_up_device(conn, cfg)
        if not connected:
            msg(("fatal", note))
            status[I["error"]] = 1.0
            return
        if getattr(conn, "patient", None):
            conn.patient(False)
        ctrl = Controller(cfg)
        status[I["t0"]] = ctrl.t0
        last_text = [None]

        def say(line, note_text=""):
            if (line, note_text) != last_text[0]:
                last_text[0] = (line, note_text)
                msg(("text", line, note_text))

        session = make_session(cfg, ctrl, say)
        msg(("keys", session.key_line()))
        if cfg.dry:
            conn.st.ctrl, conn.st.session, conn.st.press = ctrl, session, keys.put
        if cfg.inject_freeze:
            conn.hook = Freezer(conn, seed=cfg.seed)
        meta = run_meta(cfg, note, got_priority)
        meta["t_start_pc"] = f"{time.time() - (ctrl.clock() - ctrl.t0):.6f}"   # the PC time of time_s 0, so emg/sync_align.py
        #                                                       can line the file up (study/BUILD_PLAN_2026-11-11.md; test 13)
        if not cfg.dry and not got_priority:
            msg(("event", 0.0, "priority", "the loop did not get high priority"))
        meta["kept_awake"] = awake
        dog = Watchdog()
        parent = multiprocessing.parent_process()
        clock = time.perf_counter
        t_keys, t_status, t_rate, t_parent, t_recover, n_rate = clock(), clock(), clock(), clock(), 0.0, 0
        trials_sent = 0
        stopping, t_stop = False, None
        publish(status, ctrl, session, conn, n, gaps, gap_max)
        status[I["ready"]] = 1.0
        gc.collect()
        gc.disable()
        while True:
            now = clock()
            if now - t_keys >= KEY_EVERY_S:
                t_keys = now
                while not keys.empty():
                    key = keys.get()
                    if key == "esc":
                        if not stopping:
                            stopping, why, t_stop = True, "Esc", now
                            ctrl.stop_press(now)     # D3: a run's end ramps the press off in contact
                    else:
                        session.on_key(key, now)
            row = ctrl.one_reading(conn)
            now = clock()
            if row is not None:
                session.after_reading(now)
                if n < shared.rows:
                    log[n] = row
                    n += 1
                    shared.n.value = n
                elif n == shared.rows:
                    n += 1
                    msg(("text", "LOG FULL: press Esc.", ""))
                n_rate += 1
                gap_ms = row[GAP_COL]
                if gap_ms > GAP_FLAG_MS:
                    gaps += 1
                gap_max = max(gap_max, gap_ms)
                i = shared.ring_n.value % RING
                ring[i, 0], ring[i, 1], ring[i, 2], ring[i, 3] = row[0], row[1], row[2], row[3]
                shared.ring_n.value += 1
            if ctrl.events:
                for e in ctrl.events:
                    all_events.append(e)
                    msg(("event",) + e)
                ctrl.events.clear()
            if ctrl.notify:
                for m in ctrl.notify:
                    msg(m)
                ctrl.notify.clear()
            while trials_sent < len(session.results):
                msg(("trial", session.results[trials_sent]))
                trials_sent += 1
            if session.pulse_request is not None:
                during, width = session.pulse_request
                session.pulse_request = None
                session.pulse_done(fire_pulse(conn, ctrl, during, width))
            if now - t_status >= PUBLISH_EVERY_S:
                t_status = now
                publish(status, ctrl, session, conn, n, gaps, gap_max)
                if now - t_rate >= RATE_EVERY_S:
                    status[I["rate"]] = n_rate / (now - t_rate)
                    n_rate, t_rate = 0, now
                state = dog.check(status[I["beat_window"]], now)
                if now - t_parent >= PARENT_EVERY_S:
                    t_parent = now
                    if parent is not None and not parent.is_alive():
                        state = "dead"
                if state != "ok" and (ctrl.h_press or ctrl.h_stroke) and not ctrl.is_safe:
                    session.stop(now, "window silent")
                if state == "dead" and not stopping:
                    window_gone[0] = True
                    stopping, why, t_stop = True, "window gone", now
                    ctrl.stop_press(now)
            if getattr(conn, "broken", False) and now >= t_recover:
                t_recover = now + RECOVER_EVERY_S
                msg(("fatal", "NO LINK TO THE ROBOT: E-STOP"))
                link_lost = True
                if conn.recover():                   # reached again: the end below takes everything off the device
                    why = "link lost and reached again"
                    break
            if stopping and ((not ctrl.h_press and ctrl.W_now <= 0.0) or now - t_stop > ESC_WAIT_S):   # the weight too
                break
    except BaseException as e:             # shown in the window; the device is still shut down below
        crash = repr(e)
        msg(("fatal", f"loop error {crash}"))
        status[I["error"]] = 1.0
    finally:
        gc.enable()
        try:
            signal.signal(signal.SIGINT, signal.SIG_IGN)      # a second Ctrl+C must not stop the saving
        except ValueError:
            pass
        confirmed = False
        try:
            if connected:
                confirmed = confirmed_shutdown(conn, ctrl.W_now if ctrl is not None else 0.0)
        except Exception as e:
            print(f"  shutdown error {e!r}")
        if connected and confirmed and link_lost:
            msg(("fatal", LINK_WAS_LOST))      # stays: a stop on a new connection is unproven, so a calm TV would be a claim
        if connected and not confirmed:
            status[I["unconfirmed"]] = 1.0
            print("\n  THE ROBOT DID NOT CONFIRM THE STOP: E-STOP")
            msg(("fatal", "THE ROBOT DID NOT CONFIRM THE STOP: E-STOP"))
        status[I["stopped"]] = 1.0
        if ctrl is not None:
            meta["u_presses"] = "; ".join(f"{t} {w}" for t, k, w in all_events if k == "safe") or "none"
            meta["flagged"] = ctrl.flagged
            meta["end"] = crash or why
            meta["stop_confirmed"] = confirmed
            meta["readings"] = min(n, shared.rows)
            meta["gaps_over_5_ms"] = gaps
            meta["longest_gap_ms"] = round(gap_max, 2)
            meta["joined_bad"] = getattr(conn, "joined_bad", 0)
            done = min(n, shared.rows)
            out = save_run(cfg, meta, log, done, all_events + list(ctrl.events), session.results if session else [],
                           ctrl.t0)
            msg(("saved", out, loop_report(log, done, gaps, gap_max)))
        status[I["finished"]] = 1.0


def publish(status, ctrl, session, conn, n, gaps, gap_max):
    p = ctrl.pos
    status[I["t"]], status[I["x"]], status[I["y"]], status[I["z"]] = (ctrl.row[0] if ctrl.row else 0.0), p[0], p[1], p[2]
    status[I["readings"]], status[I["gaps"]], status[I["gap_max"]] = n, gaps, gap_max
    status[I["touching"]], status[I["contact_N"]], status[I["speed"]] = float(ctrl.touching), ctrl.fc, ctrl.vt_sp
    status[I["p_h"]], status[I["s_r"]] = ctrl.P_h, float(np.linalg.norm(ctrl.S_r))
    status[I["p_r"]] = ctrl.P_last + ctrl.P_hb * ctrl.gc * ctrl.gw      # what really goes out, after the fence and the guard
    status[I["hold_trusted"]], status[I["err"]], status[I["trips"]] = float(ctrl.hold.trusted), ctrl.err, ctrl.trips
    status[I["h_press"]], status[I["h_stroke"]] = float(ctrl.h_press), float(ctrl.h_stroke)
    status[I["F_d"]], status[I["G"]] = ctrl.F_d, ctrl.G
    status[I["scene_on"]], status[I["safe"]], status[I["flagged"]] = float(ctrl.scene_on), float(ctrl.is_safe), float(ctrl.flagged)
    status[I["sigma"]], status[I["moving_s"]], status[I["min_moving"]] = ctrl.guard.sigma, ctrl.moving_s, session.need_s()
    status[I["band_on"]], status[I["in_band"]], status[I["theta"]] = float(ctrl.band is not None), float(ctrl.in_band), ctrl.theta
    status[I["link_ok"]] = float(ctrl.link_ok and not getattr(conn, "broken", False))
    status[I["missed"]] = ctrl.missed
    status[I["pending"]] = float(ctrl.pending is not None)
    status[I["W"]] = ctrl.W_now
    status[I["beat_loop"]] += 1.0


def loop_report(log, n, gaps, gap_max):
    if n < 2:
        return "no readings"
    dt = np.diff(log[:n, 0])
    return (f"{n} readings, {n / max(float(log[n - 1, 0] - log[0, 0]), 1e-6):.0f}/s; median gap {1000 * np.median(dt):.2f} "
            f"ms; gaps over {GAP_FLAG_MS:.0f} ms: {gaps}; longest {gap_max:.1f} ms")


def run_meta(cfg, pipe_note, got_priority):
    how = "one query for position, velocity, acceleration and force" if cfg.joined else "five queries per reading"
    m = {"experiment": f"build of 2026-11-05, test {cfg.mode} (exploratory; one person who knows the design)",
         "date": time.strftime("%Y-%m-%dT%H:%M:%S"), "pipe_friction": pipe_note,
         "law": "F_r = (g_calm g_wall) (h g_touch g_guess (-P_r n_hat + S_r)); see README and the code's source notes",
         "m_virtual": scene.M, "damper": 0.0, "tool_weight_N": cfg.W, "pipe": f"radius {scene.R} m, stiffness {scene.K} N/m",
         "loop": f"own process; {how}; priority set: {got_priority}"}
    m.update({f"cfg_{k}": v for k, v in cfg.as_dict().items()})
    return m


def out_root(cfg):
    if cfg.out:
        return cfg.out
    if cfg.dry:
        return os.path.join(os.path.dirname(os.path.abspath(__file__)), "dry_runs")
    return os.path.join(HM, "experiments")


def sample_format():
    fmt = []
    for c in LOG_COLUMNS:
        if c == "time_s":
            fmt.append("%.5f")
        elif c.startswith(("pos_", "vel_", "known_", "guess_", "hold_", "c_")) and not c.endswith("_deg"):
            fmt.append("%.6f")
        elif c in ("step_us",):
            fmt.append("%.1f")
        else:
            fmt.append("%.4f")
    return ",".join(fmt)


def save_run(cfg, meta, log, n, events, results, t0=0.0):
    """Writes one folder per run: the small files first, then the array as a .npy, then the usual CSV, so that a crash in
    the slow part keeps the rest. Called by the loop at the end; by the window only if the loop died."""
    out = os.path.join(out_root(cfg), f"build_{cfg.mode}_" + time.strftime("%Y%m%d_%H%M%S") + ("_dryrun" if cfg.dry else ""))
    os.makedirs(out, exist_ok=True)
    with open(os.path.join(out, "keys.csv"), "w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["time_s", "key", "what"])
        w.writerows(events)
    if results:
        with open(os.path.join(out, "trials.csv"), "w", newline="") as fh:
            w = csv.DictWriter(fh, fieldnames=list(results[0]))
            w.writeheader()
            w.writerows(results)
    np.save(os.path.join(out, "samples.npy"), log[:n])
    with open(os.path.join(out, "samples.csv"), "w", newline="") as fh:
        for k, v in meta.items():
            fh.write(f"# {k}: {v}\n")
        fh.write(",".join(LOG_COLUMNS) + "\n")
        np.savetxt(fh, log[:n], fmt=sample_format(), delimiter=",")
    print(f"\n  saved {out} ({n} samples, {len(events)} events)")
    return out


__all__ = ["Shared", "run_loop", "TimedConnection", "Watchdog", "fire_pulse", "save_run", "I", "RING", "Freezer",
           "set_priority", "set_up_device", "make_connection", "JOINED", "LOOP_SILENT_S", "LINK_WAS_LOST", "CALIBRATED"]
