"""Made-up sessions in the real file format, with planted answers. No study data is used or read here.

One fake round: a robot log (the columns the analysis reads), a muscle recording on its own clock, the sync board's
log. The planted facts are returned beside the files so that a test can ask the analysis for them back.
Short rounds (4 s sideways, 8 s up and down) keep a whole made-up study small.
"""
from __future__ import annotations

import json
import os

import numpy as np
from scipy import signal

from emgstudy import clock, files
from emgstudy import settings as S

FS = 2000.0
T_SIDE, T_UPDOWN = 4.0, 8.0
STILL_S = 1.2            # in a made-up session the tool rests this long at the low end before the up-and-down strokes
MVC_UV = {"deltoid": 2000.0, "biceps": 1500.0, "triceps": 1200.0}
FLOOR_UV = {"deltoid": 2.0, "biceps": 2.5, "triceps": 3.0}
ROBOT_DELAY = 0.0085


def band_noise(n, rng):
    """Unit-size noise inside the muscle band."""
    x = rng.standard_normal(n + 400)
    sos = signal.butter(4, [40.0, 300.0], btype="bandpass", fs=FS, output="sos")
    y = signal.sosfiltfilt(sos, x)[200:-200]
    return y / np.sqrt(np.mean(y ** 2))


def robot_table(help_on, kind="main", weight=0.0, uptake=0.5, rate=500.0, rng=None, n_off=15.0, err_slide=1.0,
                err_stop=1.0, landings=1, free_s=8.0, still_s=0.0):
    """The robot's log of one round as {column: array}, and the planted facts."""
    rng = rng or np.random.default_rng(0)
    if kind in ("free", "feel"):                         # the feel round runs in phase 7 too (FILE_MAP)
        plan = [(2, 1.0), (3, 1.0), (7, free_s), (6, 1.0)]
    else:
        plan = [(2, 1.0), (3, 1.0), (4, T_SIDE), (5, still_s + T_UPDOWN), (6, 1.0)]     # still_s: the tool rests first
    total = sum(s for _p, s in plan)
    dt = rng.uniform(0.8, 1.2, int(total * rate * 1.3)) / rate
    t = np.cumsum(dt)
    t = t[t < total]
    n = len(t)
    phase = np.zeros(n, int)
    t0 = 0.0
    theta = np.full(n, -20.0)
    y = np.full(n, S.PIPE_MIDDLE_Y - 0.15)
    for ph, s in plan:
        m = (t >= t0) & (t < t0 + s)
        phase[m] = ph
        tt = t[m] - t0
        if ph == 4:
            y[m] = S.PIPE_MIDDLE_Y - 0.15 * np.cos(np.pi * tt / S.STROKE_S)
        elif ph in (5, 7):
            y[m] = S.PIPE_MIDDLE_Y
            theta[m] = -5.0 - 35.0 * np.cos(np.pi * np.maximum(tt - (still_s if ph == 5 else 0.0), 0.0) / S.STROKE_S)
        elif ph == 6:
            y[m] = S.PIPE_MIDDLE_Y
            theta[m] = theta[np.flatnonzero(m)[0] - 1] if np.flatnonzero(m)[0] > 0 else -20.0
        t0 += s
    if kind not in ("free", "feel"):
        first5 = np.flatnonzero(phase == 5)
        y[phase == 3] = S.PIPE_MIDDLE_Y - 0.15
        y[first5] = S.PIPE_MIDDLE_Y                      # the slide to the second strip is taken as instant
    th = np.radians(theta)
    nvec = np.column_stack([np.cos(th), np.zeros(n), np.sin(th)])
    pos = S.PIPE_RADIUS * nvec + np.array([S.PIPE_AXIS_X, 0.0, 0.0])
    pos[:, 1] = y
    vel = np.column_stack([np.gradient(pos[:, i], t) for i in range(3)])
    vel[np.abs(vel) > 1.0] = 0.0                         # the instant slide between the strips is no real speed
    speed = np.linalg.norm(vel, axis=1)
    t_hat = np.where(speed[:, None] > 1e-9, vel / np.maximum(speed, 1e-9)[:, None], 0.0)
    strips = np.isin(phase, (4, 5, 7))
    contact = np.where(phase >= 2, 15.0 if help_on else n_off, 0.0)
    # extra landings: the tool leaves the pipe for 0.1 s
    for k in range(1, landings):
        at = t[strips][0] + k * (t[strips][-1] - t[strips][0]) / landings
        contact[(t >= at) & (t < at + 0.1)] = 0.0
    on = contact >= S.ON_PIPE_N
    fade = np.clip((speed - 0.02) / 0.02, 0.0, 1.0)
    full_help = help_on & strips & on
    a = np.where(help_on, 15.0 * (1.0 - uptake), contact) - weight * nvec[:, 2]      # the hand's press, true direction
    a = np.where(on, a, 0.0)
    push = S.MU * contact / np.where(full_help, 1.0 + S.GAIN * fade, 1.0)             # along the motion
    force = -a[:, None] * nvec + push[:, None] * t_hat
    p_r = np.where(full_help, 15.0 - (a + weight * nvec[:, 2]), 0.0)
    err = np.where(speed < S.C1_SLOW, err_stop, err_slide)
    c, s_ = np.cos(np.radians(err)), np.sin(np.radians(err))
    guess = c[:, None] * nvec + s_[:, None] * t_hat
    guess /= np.linalg.norm(guess, axis=1)[:, None]
    ramp = np.ones(n)
    m6 = phase == 6
    if m6.any():
        ramp[m6] = np.clip(1.0 - (t[m6] - t[m6][0]) / 1.0, 0.0, 1.0)
    cols = {
        "time_s": t, "pos_x": pos[:, 0], "pos_y": pos[:, 1], "pos_z": pos[:, 2], "vel_x": vel[:, 0], "vel_y": vel[:, 1],
        "vel_z": vel[:, 2], "force_x": force[:, 0], "force_y": force[:, 1], "force_z": force[:, 2],
        "holding": (help_on & on).astype(float), "g": np.full(n, 1.0 if help_on else 0.0), "f_d": np.full(n, 15.0),
        "p_h": a + weight * nvec[:, 2], "p_r": p_r, "stroke_on": np.full(n, 1.0 if help_on else 0.0),
        "contact_N": contact, "pipe_on": (phase >= 2).astype(float), "read_ok": np.ones(n),
        "guess_x": guess[:, 0], "guess_y": guess[:, 1], "guess_z": guess[:, 2],
        "known_x": nvec[:, 0], "known_y": nvec[:, 1], "known_z": nvec[:, 2], "guess_err_deg": err,
        "guard": np.zeros(n), "help_k": on.astype(float), "fade": fade, "phase": phase.astype(float),
        "gap_ms": np.concatenate([[1.0], np.diff(t) * 1e3]), "touch_used": on.astype(float), "c_err_deg": err + 0.1,
        "sigma_s": np.full(n, 0.3), "guard_fired": np.zeros(n), "g_wall": np.ones(n), "end_ramp": ramp,
        "after_trust": on.astype(float), "weight_N": np.full(n, weight),
        "stroke_x": np.zeros(n), "stroke_y": np.zeros(n), "stroke_z": np.zeros(n), "pot1": np.zeros(n),
    }
    sh = np.where(full_help, S.GAIN * fade * push, 0.0)[:, None] * t_hat
    cols["stroke_x"], cols["stroke_y"], cols["stroke_z"] = sh[:, 0], sh[:, 1], sh[:, 2]
    facts = {"uptake": uptake, "n_off": n_off, "landings": landings, "total_s": total, "phase": phase, "theta": theta}
    return cols, facts


def activity_profile(cols, levels, low_factor=1.0, top_factor=1.0):
    """The planted size of the muscle's own signal (microvolt) at every robot sample: the level, times a factor low on
    the pipe and at the top of the up-and-down strip. Outside the strips a tenth of the level."""
    phase, theta = cols["phase"], np.degrees(np.arctan2(cols["pos_z"], cols["pos_x"] - S.PIPE_AXIS_X))
    f = np.where(np.isin(phase, (4, 5, 7)), 1.0, 0.1)
    ud = phase == 5
    f = np.where(ud & (theta < S.PLACE_LOW_DEG), f * low_factor, f)
    f = np.where(ud & (theta > S.PLACE_TOP_DEG), f * top_factor, f)
    return {m: lv * f for m, lv in levels.items()}


def write_round(folder, cols, levels_at_sample, meta, rng, wall0=1_800_000_000.0, emg_offset=0.731, emg_rate=1.00002,
                fault=None, common_uv=40.0, edit_cols=None, edit_rec=None):
    """Writes samples.csv, emg/recording.csv, emg/chunks.csv, emg/metadata.json and sync_prbs.csv of one round.
    The muscle recording starts emg_offset seconds before the robot's time zero and its clock runs emg_rate fast.
    edit_cols(cols): changes the robot's columns after its sync input is made (a hole, a sample not whole);
    edit_rec(rec): changes the muscle recording's table before it is written (columns 2 to 7 are the six inputs)."""
    os.makedirs(os.path.join(folder, "emg"), exist_ok=True)
    t = cols["time_s"]
    # the board: chips at 20 a second on the wall clock
    n_chip = int((t[-1] + 2 * emg_offset + 1.0) * 20) + 4
    tick0 = 1000 + int(rng.integers(0, 500))
    ticks = tick0 + np.arange(n_chip)
    seq = clock.prbs15(int(ticks.max()) + 2)
    level = seq[ticks - 1]
    chip_wall = wall0 - emg_offset - 0.2 + 0.05 * np.arange(n_chip)
    board = lambda tw: level[np.clip(np.floor((tw - chip_wall[0]) / 0.05).astype(int), 0, n_chip - 1)]
    # the robot's sync input: the board's level, read 8.5 ms late through a short ramp
    cols = dict(cols)
    frac = np.clip((wall0 + t - ROBOT_DELAY - chip_wall[0]) / 0.05, 0, n_chip - 1)
    k = np.floor(frac).astype(int)
    into = (frac - k) * 0.05                               # seconds since the chip began (as the robot sees it, delayed)
    prev = level[np.clip(k - 1, 0, n_chip - 1)]
    mix = np.clip(into / 0.001 + 0.5, 0.0, 1.0)            # a 1 ms ramp centred on the delayed step
    cols["pot1"] = 0.015 + 0.465 * (prev + (level[k] - prev) * mix)
    if edit_cols:
        edit_cols(cols)
    names = list(files.ROBOT_COLUMNS)
    head = "".join("# %s: %s\n" % kv for kv in meta.items())
    table = np.column_stack([cols[c] for c in names])
    with open(os.path.join(folder, "samples.csv"), "w", encoding="utf-8", newline="\n") as fh:
        fh.write(head + ",".join(names) + "\n")
        np.savetxt(fh, table, fmt="%.6g", delimiter=",")
    # the muscle recording
    n_emg = int((t[-1] + 2 * emg_offset) * FS)
    i = np.arange(n_emg)
    wall_e = wall0 - emg_offset + i / (FS * emg_rate)
    t_rob = wall_e - wall0                                 # the robot's time of each muscle sample (true)
    rec = np.zeros((n_emg, 9))
    rec[:, 0] = i
    rec[:, 1] = i / FS
    common = common_uv * np.sin(2 * np.pi * 50.0 * i / FS) + 500.0
    for j, (m, (p, q)) in enumerate(S.MUSCLES.items()):
        size = np.interp(t_rob, t, levels_at_sample[m], left=levels_at_sample[m][0] * 0 + 0.0, right=0.0)
        sig = size * band_noise(n_emg, rng) + FLOOR_UV[m] * band_noise(n_emg, rng)
        rec[:, 2 + p] = common + sig / 2
        rec[:, 2 + q] = common - sig / 2
    if fault:                                              # a lead that comes off: one input far out of range
        a, b, ch = fault
        rec[a:b, 2 + ch] = np.nan if (b - a) % 2 else 90_000.0
    rec[:, 8] = 2 + 4 * board(wall_e)
    if edit_rec:
        edit_rec(rec)
    hdr = "sample_index,time_s,ch0_ExG,ch1_ExG,ch2_ExG,ch3_ExG,ch4_ExG,ch5_ExG,ch36_Dig"
    with open(os.path.join(folder, "emg", "recording.csv"), "w", encoding="ascii", newline="\n") as fh:
        fh.write(hdr + "\n")
        np.savetxt(fh, rec, fmt=["%d", "%.4f"] + ["%.3f"] * 6 + ["%d"], delimiter=",")
    starts = np.arange(0, n_emg, 62)
    counts = np.minimum(62, n_emg - starts)
    arrive = wall_e[starts + counts - 1] + 0.004 + rng.uniform(0, 0.002, len(starts))
    with open(os.path.join(folder, "emg", "chunks.csv"), "w", encoding="ascii", newline="\n") as fh:
        fh.write("first_sample_index,n_samples,t_pc\n")
        np.savetxt(fh, np.column_stack([starts, counts, arrive]), fmt=["%d", "%d", "%.6f"], delimiter=",")
    with open(os.path.join(folder, "emg", "metadata.json"), "w", encoding="utf-8") as fh:
        json.dump({"actual_rate_hz": FS, "requested_rate_hz": 2000, "trigger_channel_index": 36,
                   "start_time_pc": float(wall_e[0]), "n_samples": int(n_emg)}, fh)
    with open(os.path.join(folder, "sync_prbs.csv"), "w", encoding="ascii", newline="\n") as fh:
        fh.write("t_pc,t_dev,prbs_tick,prbs_level,in_mark,keys_mask\n")
        np.savetxt(fh, np.column_stack([chip_wall + rng.uniform(0.001, 0.003, n_chip), (chip_wall - chip_wall[0]) * 1e6,
                                        ticks, level, np.zeros(n_chip), np.zeros(n_chip)]),
                   fmt=["%.6f", "%.0f", "%d", "%d", "%d", "%d"], delimiter=",")
    return {"emg_offset": emg_offset, "emg_rate": emg_rate, "wall0": wall0}


def header(code, name, kind, help_on, weight, attempt=1, wall0=1_800_000_000.0):
    return {"experiment": "made-up study session", "t_start_pc": "%.6f" % wall0, "study_code": code, "study_round": name,
            "study_kind": kind, "study_help": str(bool(help_on)), "study_attempt": attempt, "study_repeat_of": "",
            "build_fingerprint": "fake", "study_fingerprint": "fake", "tool_weight_N": weight, "u_presses": "none",
            "end": "Esc", "stop_confirmed": "True", "readings": 0}


def write_resting(folder, seconds, rng, floor=None):
    """A pause folder: the muscle recording at rest (the floor only) and the board's log. floor: {muscle: microvolt}."""
    os.makedirs(os.path.join(folder, "emg"), exist_ok=True)
    n = int(seconds * FS)
    rec = np.zeros((n, 9))
    rec[:, 0] = np.arange(n)
    rec[:, 1] = rec[:, 0] / FS
    for m, (p, q) in S.MUSCLES.items():
        sig = (floor or FLOOR_UV)[m] * band_noise(n, rng)
        rec[:, 2 + p], rec[:, 2 + q] = 500.0 + sig / 2, 500.0 - sig / 2
    rec[:, 8] = 2
    with open(os.path.join(folder, "emg", "recording.csv"), "w", encoding="ascii", newline="\n") as fh:
        fh.write("sample_index,time_s,ch0_ExG,ch1_ExG,ch2_ExG,ch3_ExG,ch4_ExG,ch5_ExG,ch36_Dig\n")
        np.savetxt(fh, rec, fmt=["%d", "%.4f"] + ["%.3f"] * 6 + ["%d"], delimiter=",")
    with open(os.path.join(folder, "emg", "chunks.csv"), "w", encoding="ascii", newline="\n") as fh:
        fh.write("first_sample_index,n_samples,t_pc\n0,%d,1800000000.0\n" % n)
    with open(os.path.join(folder, "emg", "metadata.json"), "w", encoding="utf-8") as fh:
        json.dump({"actual_rate_hz": FS, "trigger_channel_index": 36, "start_time_pc": 1.8e9, "n_samples": n}, fh)


def write_mvc(folder, code, rng, fault_attempt=("D", 1), mvc=MVC_UV):
    """The maximum-effort recording: four tests (A and C for the deltoid, B biceps, D triceps), three attempts each of
    3 s with 2 s of rest between. The test's own muscle reaches its maximum in attempt 2; other muscles a third of
    theirs. In the fault attempt the deltoid's lead comes off for 0.3 s and one input goes far out of range."""
    os.makedirs(folder, exist_ok=True)
    tests = (("A", "deltoid"), ("B", "biceps"), ("C", "deltoid"), ("D", "triceps"))
    seg, rest = int(3 * FS), int(2 * FS)
    n = rest + 12 * (seg + rest)
    size = {m: np.zeros(n) for m in S.MUSCLES}
    rows, at = [], rest
    fault = None
    for test, own in tests:
        for attempt in (1, 2, 3):
            for m in S.MUSCLES:
                top = mvc[m] * ((1.0 if attempt == 2 else 0.85) if m == own else 0.33)
                if test == "C" and m == "deltoid":
                    top *= 0.7                              # the deltoid's highest value comes from test A
                size[m][at:at + seg] = top
            rows.append({"participant": code, "test": test, "muscle": own, "attempt": attempt, "extra": 0,
                         "start_sample": at, "end_sample": at + seg, "t_go": 0.0, "t_relax": 0.0, "answer": "yes",
                         "AD_peak_uv": 0, "BB_peak_uv": 0, "TB_peak_uv": 0})
            if (test, attempt) == tuple(fault_attempt):
                fault = (at + seg // 2, at + seg // 2 + int(0.3 * FS), 0)
            at += seg + rest
    rec = np.zeros((n, 9))
    rec[:, 0] = np.arange(n)
    rec[:, 1] = rec[:, 0] / FS
    for m, (p, q) in S.MUSCLES.items():
        sig = size[m] * band_noise(n, rng) + FLOOR_UV[m] * band_noise(n, rng)
        rec[:, 2 + p], rec[:, 2 + q] = 500.0 + sig / 2, 500.0 - sig / 2
    if fault:
        rec[fault[0]:fault[1], 2 + fault[2]] = 180_000.0   # the deltoid's first input, far out of range
        ramp = np.linspace(0.0, 180_000.0, 22)[1:-1]       # the samples beside the hole are off too (plan 4.3): some of
        rec[fault[0] - 20:fault[0], 2 + fault[2]] += ramp  # them stay under the 50 mV line, so filling alone leaves a step
        rec[fault[1]:fault[1] + 20, 2 + fault[2]] += ramp[::-1]
    rec[:, 8] = 2
    with open(os.path.join(folder, "recording.csv"), "w", encoding="ascii", newline="\n") as fh:
        fh.write("sample_index,time_s,ch0_ExG,ch1_ExG,ch2_ExG,ch3_ExG,ch4_ExG,ch5_ExG,ch36_Dig\n")
        np.savetxt(fh, rec, fmt=["%d", "%.4f"] + ["%.3f"] * 6 + ["%d"], delimiter=",")
    with open(os.path.join(folder, "chunks.csv"), "w", encoding="ascii", newline="\n") as fh:
        fh.write("first_sample_index,n_samples,t_pc\n0,%d,1800000000.0\n" % n)
    with open(os.path.join(folder, "metadata.json"), "w", encoding="utf-8") as fh:
        json.dump({"actual_rate_hz": FS, "trigger_channel_index": 36, "start_time_pc": 1.8e9, "n_samples": n}, fh)
    with open(os.path.join(folder, "mvc_attempts.csv"), "w", encoding="utf-8", newline="\n") as fh:
        fh.write(",".join(rows[0].keys()) + "\n")
        for r in rows:
            fh.write(",".join(str(v) for v in r.values()) + "\n")
    return rows


def session_plan(order="ABBA", free="off-on"):
    """The 24 rounds of one session: (kind, help on, tool weight)."""
    ab = {"A": False, "B": True}
    main = [(ab[c], k) for c in order for k in (1, 2)]
    plan = [("feel", False, 0.0), ("learn", False, 0.0), ("learn", False, 0.0), ("first", False, 0.0), ("first", True, 0.0),
            ("teach", True, 0.0), ("teach", True, 0.0)]
    plan += [("main", h, 0.0) for h, _k in main]
    plan += [("weight_warmup", False, S.W_TOOL)] + [("weight", ab[c], S.W_TOOL) for c in order]
    fo = (False, True) if free == "off-on" else (True, False)
    plan += [("free", fo[0], S.W_TOOL), ("free", fo[1], S.W_TOOL), ("free", fo[0], 0.0), ("free", fo[1], 0.0)]
    return plan


def write_session(root, recordings, code, order="ABBA", seed=0, saving=0.25, uptake=0.6, low_factor=0.7, top_factor=1.0,
                  person_level=1.0, biceps_rise=0.0, heavy_factor=2.0, drift=0.02, free_times=(8.0, 6.0, 7.0, 5.0)):
    """One made-up session: session.json, the 24 round folders, 25 pause folders, the maximum-effort recording.

    Planted: with the help on the deltoid's own signal is (1 - saving) of its help-off size, times low_factor low on
    the pipe and top_factor at the top; the biceps is (1 + biceps_rise); with the heavy tool every level is
    heavy_factor times; each main group adds `drift` of the level (the place in the session). The hand gives up
    `uptake` of the press. Returns the planted facts."""
    rng = np.random.default_rng(seed)
    sdir = os.path.join(root, code)
    os.makedirs(sdir, exist_ok=True)
    base = {"deltoid": 100.0 * person_level, "biceps": 50.0 * person_level, "triceps": 12.0 * person_level}
    runs, names = [], []
    write_resting(os.path.join(sdir, "%s_gap_001" % code), 3.0, rng)
    free_i, main_i = 0, 0
    for nr, (kind, help_on, weight) in enumerate(session_plan(order), start=1):
        part = {"weight_warmup": "weight"}.get(kind, kind)
        name = "%s_%02d_%s_%s_a1" % (code, nr, part, "on" if help_on else "off")
        folder = os.path.join(sdir, name)
        free_s = free_times[free_i] if kind == "free" else 8.0
        free_i += kind == "free"
        cols, _f = robot_table(help_on, kind=kind, weight=weight, uptake=uptake, rng=rng, free_s=free_s, still_s=STILL_S)
        lv = dict(base)
        if kind == "main":
            lv = {m: v * (1.0 + drift * (main_i // 2)) for m, v in lv.items()}
            main_i += 1
        if weight:
            lv = {m: v * heavy_factor for m, v in lv.items()}
        lf = tf = 1.0
        if help_on:
            lv["deltoid"] *= (1.0 - saving) if not weight else (1.0 - saving / heavy_factor)
            lv["biceps"] *= 1.0 + biceps_rise
            lf, tf = low_factor, top_factor
        write_round(folder, cols, activity_profile(cols, lv, lf, tf), header(code, name, kind, help_on, weight), rng,
                    emg_offset=0.5 + 0.4 * rng.random(), emg_rate=1.0 + 4e-5 * rng.random())
        clean_share = 0.9 if (kind == "free" and free_s < 8.0) else 0.6
        with open(os.path.join(folder, "screen.csv"), "w", encoding="utf-8", newline="\n") as fh:
            fh.write("time_s,perf_s,state,phase,screen,big,words,warning,timer,number,strips,active,paint1_left,paint2_left,"
                     "patch_clean,question,marker,message\n")
            fh.write("0.0,0.0,run,2,round,,,,,,,,1.0,1.0,0.0,,,\n")
            fh.write("3.0,3.0,run,4,round,,,%s,,,,,0.5,1.0,0.3,,,\n" % ("" if help_on else "Press harder"))
            fh.write("4.0,4.0,run,4,round,,,,,,,,0.3,0.6,%.3f,,,\n" % clean_share)
        if kind in ("main", "weight"):
            with open(os.path.join(folder, "answer.csv"), "w", encoding="utf-8", newline="\n") as fh:
                fh.write("value,start,asked_s,answered_s,keys\n%d,5,0,1,\n" % (3 if help_on else 5))
        runs.append({"round_nr": nr, "kind": kind, "base_kind": kind, "analysed": kind in S.KINDS_ANALYSED,
                     "setting": "on" if help_on else "off", "help": help_on, "attempt": 1, "extra_nr": None,
                     "repeat_of": "", "folder": name, "fault": "", "fatal": "", "safe_stop": "", "lost": False,
                     "skipped": "", "repeat": "", "u": False, "shake": False, "log_full": False})
        names.append(name)
        write_resting(os.path.join(sdir, "%s_gap_%03d" % (code, nr + 1)), 3.0, rng)
    for g, letter in enumerate(order, start=1):
        with open(os.path.join(sdir, "%s_tlx_group%d.csv" % (code, g)), "w", encoding="utf-8", newline="\n") as fh:
            fh.write("group,scale,title,mark,start,n_marks,perf_asked,perf_answered,keys\n")
            for sc in range(6):
                fh.write("%d,s%d,t,%d,10,21,0,1,\n" % (g, sc, 6 if letter == "B" else 10))
    for nr in (21, 22, 23, 24):
        with open(os.path.join(sdir, "%s_tlx_free_round%d.csv" % (code, nr)), "w", encoding="utf-8", newline="\n") as fh:
            fh.write("group,scale,title,mark,start,n_marks,perf_asked,perf_answered,keys\n")
            on = session_plan(order)[nr - 1][1]
            for sc in range(6):
                fh.write("%d,s%d,t,%d,10,21,0,1,\n" % (nr, sc, 5 if on else 9))
    with open(os.path.join(sdir, "session.json"), "w", encoding="utf-8") as fh:
        json.dump({"version": 3, "code": code, "kind": "study", "main": order, "free": "off-on", "runs": runs,
                   "help_withdrawn": False, "pauses": [], "cuts": [], "zero": {"ok": True, "text": "made up"},
                   "approval": {"level": "ok", "text": "made up"}, "build_fp": "fake", "study_fp": "fake",
                   "started_iso": "2026-01-01T10:00:00"}, fh)
    with open(os.path.join(sdir, "session_log.csv"), "w", encoding="utf-8", newline="\n") as fh:
        fh.write("time_iso,perf_s,event,fields\n")
        fh.write('2026-01-01T10:00:00.000,0.0,session_start,"{""code"": ""%s"", ""main"": ""%s""}"\n' % (code, order))
        fh.write('2026-01-01T11:00:00.000,3600.0,session_end,"{""outcome"": ""complete""}"\n')
    write_mvc(os.path.join(recordings, "20260101_090000_%s_MVC" % code), code, rng)
    return {"code": code, "order": order, "saving": saving, "uptake": uptake, "low_factor": low_factor,
            "top_factor": top_factor, "base": base, "names": names, "heavy_factor": heavy_factor}
