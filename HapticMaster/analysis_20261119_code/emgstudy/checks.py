"""Part A: did the controller do its job with people (plan section 5; recipes of Annex A; section 5 holds where the
two differ). Everything here is scored from the robot's own log, one round at a time; person_checks() then makes one
number per person and judges the lines.

Shared rules (5, "What all checks share"; Annex A 5.0):
- rows: the strip phases, the pipe switched on, the reading whole; "on the pipe" is contact_N at 2 N or more;
- every sample weighs its time w; a share is the sum of w where a condition holds over the sum of w of the set;
- a band with under 1 s of time in a round gives no result for that round (NaN here).
"""
from __future__ import annotations

import numpy as np

from . import robot
from . import settings as S
from .robot import wmean, wquantile, wrms, wshare

NAN = float("nan")


def _time(w, m):
    return float(w[m].sum())


def _share_or_nan(w, cond, base):
    """A share, or NaN when the set has under 1 s of time."""
    return wshare(w, cond, base) if _time(w, base) >= S.BAND_MIN_S else NAN


# ---- 5.1 the dose -------------------------------------------------------------------------------------------------

def dose(d, help_on, base):
    """5.1. Per round: the share of the time on the pipe in each state. Each sample takes the first state that fits:
    full, cut, stopped, fenced, ramping, waiting, not seen. With the help off the same states are made with the press's
    switch ramp g left out ("would the help have been on"). Also the landings and the cuts."""
    w = d["w"]
    P = base & d["on_pipe"]
    touch, guard = d["touch_used"] >= 0.5, d["guard"] >= 0.5
    ramps_full = (d["help_k"] >= S.FULL) & (d["end_ramp"] >= S.FULL) & (d["g_wall"] >= S.FULL)
    full = d["H"] if help_on else (touch & ramps_full)
    stopped = (d["end_ramp"] < S.FULL) | ((d["g"] < S.FULL) if help_on else False)
    left = P.copy()
    out = {}
    for name, cond in (("full", full), ("cut", guard), ("stopped", stopped), ("fenced", d["g_wall"] < S.FULL),
                       ("ramping", touch & (d["help_k"] > 0)), ("waiting", touch), ("not_seen", ~touch)):
        m = left & cond
        out["dose_" + name] = wshare(w, m, P)
        left &= ~m
    out["dose"] = out["dose_full"]
    # a landing: the contact force rises through the 2 N line inside the strips; the contact that stands at the start of
    # the first strip is the round's first (5.1)
    rows = np.flatnonzero(base)
    on = d["on_pipe"][rows]
    out["landings"] = int((on[1:] & ~on[:-1]).sum() + (1 if len(on) and on[0] else 0))
    # a cut: the referee's flag rises and the trust ramp was above 0 in the sample before (Annex A 5.1)
    g, k = guard, d["help_k"]
    rise = np.flatnonzero(g[1:] & ~g[:-1] & (k[:-1] > 0)) + 1
    out["cuts"] = int(base[rise].sum())
    out["time_under_cut_s"] = _time(w, P & guard)
    out["on_pipe_share"] = wshare(w, d["on_pipe"], base)
    out["time_on_pipe_s"] = _time(w, P)
    return out


# ---- 5.2 C1, the guess --------------------------------------------------------------------------------------------

def guess(d, help_on, base, tag=""):
    """5.2. The lines' own samples (set A): the press held and trust reached on this contact (help off: the controller
    sees contact and trust has been reached). Line 1, slow or still (under 5 cm/s): the share of time within 4.6 deg.
    Line 2, sliding: the middle error minus the plain guess's middle error. Line 3: the share of time with the stray push
    P_out sin e at most 1.2 N and no cut. Beside: the plain error, the share within 4.6 deg, the stops, the missed time
    of line 3 in three parts."""
    w = d["w"]
    held = (d["holding"] >= 0.5) if help_on else (d["touch_used"] >= 0.5)
    A = base & held & (d["after_trust"] >= 0.5)
    slow, fast = A & (d["speed"] < S.C1_SLOW), A & (d["speed"] >= S.C1_SLOW)
    e, guard = d["e"], d["guard"] >= 0.5
    stray = d["P_out"] * np.sin(np.radians(e))
    over = (stray > S.TOL_N) & ~guard
    out = {
        "c1_line1": _share_or_nan(w, e <= S.TOL_DEG, slow),
        "c1_line2": (wquantile(w, e, fast, 0.5) - wquantile(w, d["c_err"], fast, 0.5)) if _time(w, fast) >= S.BAND_MIN_S else NAN,
        "c1_line3": _share_or_nan(w, ~over & ~guard, A),
        "c1_mean_P_out": wmean(w, d["P_out"], A),
        "c1_time_A_s": _time(w, A),
        # beside, with no line: the plain error and the share within 4.6 deg, sliding and slow
        "c1_err_mid_slow": wquantile(w, e, slow, 0.5), "c1_err_p95_slow": wquantile(w, e, slow, 0.95),
        "c1_err_mid_slide": wquantile(w, e, fast, 0.5), "c1_err_p95_slide": wquantile(w, e, fast, 0.95),
        "c1_within_slide": _share_or_nan(w, e <= S.TOL_DEG, fast),
        "c1_within5_slide": _share_or_nan(w, e <= S.C1_LINE_C_DEG, fast),
        "c1_line1_under_1cm": _share_or_nan(w, e <= S.TOL_DEG, slow & (d["speed"] < S.C1_STOP)),
        "c1_line1_1_to_5cm": _share_or_nan(w, e <= S.TOL_DEG, slow & (d["speed"] >= S.C1_STOP)),
        # the missed time of line 3 in three parts (5.2, the third cell)
        "c1_miss_cut": wshare(w, guard, A), "c1_miss_slide": wshare(w, over & (d["speed"] >= S.C1_SLOW), A),
        "c1_miss_slow": wshare(w, over & (d["speed"] < S.C1_SLOW), A),
        # the letter of the lab's check: shares of samples, not of time
        "c1_line1_samples": float(np.mean(e[slow] <= S.TOL_DEG)) if slow.any() else NAN,
        # the lab scorer's second set, here "on the pipe" in place of its open face (PLAN_GAPS 24)
        "c1_line1_on_pipe": _share_or_nan(w, e <= S.TOL_DEG, slow & d["on_pipe"]),
    }
    # per stop: each run of samples under 1 cm/s inside A is one event; it is "over" when the error passes 4.6 deg in it
    still = A & (d["speed"] < S.C1_STOP)
    idx = np.flatnonzero(still)
    n_stops = n_over = 0
    if len(idx):
        breaks = np.flatnonzero(np.diff(idx) > 1)
        for a, b in zip(np.concatenate([[idx[0]], idx[breaks + 1]]), np.concatenate([idx[breaks], [idx[-1]]])):
            n_stops += 1
            n_over += int(e[a:b + 1].max() > S.TOL_DEG)
    out["c1_stops"], out["c1_stops_over"] = n_stops, n_over
    return {k + tag: v for k, v in out.items()}


# ---- 5.3 C4, the contact force ------------------------------------------------------------------------------------

def contact(d, help_on, base, tag=""):
    """5.3. "While the robot fills": on the pipe, the help fully on, the hand pressing at most 15 N (the controller's own
    reading p_h). Two bands, sliding (2 cm/s or more) and still; per band the share of time with |N - 15 N| at most
    1.2 N. Beside: all held time, all time on the pipe, the error's mean and size, other bands, the causes of a miss."""
    w, N = d["w"], d["N"]
    P = base & d["on_pipe"]
    err = N - S.F_D
    within = np.abs(err) <= S.TOL_N
    out = {
        # what the job got, in both settings (5.3 "the comparison that answers the clause", 5.7)
        "force_within": wshare(w, within, P), "force_err_size": wrms(w, err, P), "force_mean": wmean(w, N, P),
        "force_err_mean": wmean(w, err, P),
        "force_window": wshare(w, (d["contact_N"] >= S.WINDOW_N[0]) & (d["contact_N"] <= S.WINDOW_N[1]), P),
        "force_within_1p5": wshare(w, np.abs(err) <= S.C4_BESIDE_N[0], P),
        "force_within_0p5": wshare(w, np.abs(err) <= S.C4_BESIDE_N[1], P),
        "force_within_no_damper": wshare(w, np.abs(d["contact_N"] - S.F_D) <= S.TOL_N, P),
    }
    if help_on:
        F = P & d["H"] & (d["p_h"] <= d["f_d"])
        slide, still = F & (d["speed"] >= S.C4_SLIDING), F & (d["speed"] < S.C4_SLIDING)
        held = P & (d["holding"] >= 0.5)
        miss = F & ~within
        pull = miss & (d["p_h"] < S.C4_PULL_N)
        curve = miss & ~pull & (np.abs(err + S.M_VIRTUAL * d["v_theta"] ** 2 / S.PIPE_RADIUS) <= S.TOL_N)
        bad_guess = miss & ~pull & ~curve & (d["e"] > S.TOL_DEG)
        out.update({
            "c4_slide": _share_or_nan(w, within, slide), "c4_still": _share_or_nan(w, within, still),
            "c4_fill_time_s": _time(w, F), "c4_held_all": wshare(w, within, held),
            "c4_miss_pull": wshare(w, pull, F), "c4_miss_curve": wshare(w, curve, F),
            "c4_miss_guess": wshare(w, bad_guess, F), "c4_miss_other": wshare(w, miss & ~pull & ~curve & ~bad_guess, F),
        })
    return {k + tag: v for k, v in out.items()}


# ---- 5.4 C2, the stroke push --------------------------------------------------------------------------------------

def stroke(d, help_on, base, tag=""):
    """5.4. Per round, over the samples on the pipe: q, the size of the hand's force along the surface (the line is on
    it); the push per newton of contact, a quotient of two sizes: size(push) / size(contact force), the contact force
    with the damper term. Beside (Annex A): m, the mean push along the motion over the mean contact force where the
    stroke help is full, the two stroke directions weighing the same."""
    w = d["w"]
    P = base & d["on_pipe"]
    size_N = wrms(w, d["N"], P)
    out = {"c2_push": wrms(w, d["push"], P),
           "c2_per_newton": (wrms(w, d["push"], P) / size_N) if size_N and size_N > 0 else NAN,
           "c2_stray_along": wmean(w, d["stray_along"], P),
           "c2_time_at_cap": wshare(w, d["stroke_help"] >= S.C2_CAP_N - 1e-6, P)}
    fullhelp = P & (d["slide"] >= S.C2_FULL_SPEED)
    if help_on:
        fullhelp &= d["H"] & (d["stroke_on"] >= 0.5) & (d["fade"] >= S.FULL)
    ms = []
    for sign in (1, -1):
        m = fullhelp & (d["direction"] == sign)
        den = float((w[m] * d["N"][m]).sum())
        if den > 0:
            ms.append(float((w[m] * d["f_par"][m]).sum()) / den)
    out["c2_m"] = float(np.mean(ms)) if ms else NAN
    return {k + tag: v for k, v in out.items()}


# ---- 5.5 C3, who presses ------------------------------------------------------------------------------------------

def who_presses(d, help_on, base, weight_N=0.0, tag=""):
    """5.5. Over the held time on the pipe: h, the share with the robot's press at 5 N or more; the override (the hand
    above 15 N); pulls past 3 N; the hand's press below zero. Over all time on the pipe: the hand's mean press along the
    true direction with its sign, which makes the uptake; with a tool weight the press of hand and weight together,
    a + W n_z (7.2)."""
    w = d["w"]
    P = base & d["on_pipe"]
    held = P & (d["holding"] >= 0.5)
    press = d["a"] + weight_N * d["n_z"]
    out = {"hand_press": wmean(w, press, P), "hand_press_plus": wmean(w, np.maximum(press, 0.0), P),
           "hand_press_bare": wmean(w, d["a"], P)}
    if help_on:
        den = float((w[P] * d["N"][P]).sum())
        out.update({
            "c3_h": wshare(w, d["P_out"] >= S.C3_PRESS_N, held), "c3_held_s": _time(w, held),
            "c3_robot_share": float((w[P] * d["P_out"][P]).sum() / den) if den > 0 else NAN,
            "c3_override": wshare(w, d["p_h"] > S.F_D, held),
            "c3_override_p_r_zero": wshare(w, (d["p_h"] > S.F_D) & (d["p_r"] <= 1e-6), held & (d["p_h"] > S.F_D)),
            "c3_pull": wshare(w, d["p_h"] < S.C4_PULL_N, held),
            "c3_press_below_zero": wshare(w, d["a"] < 0, held), "c3_p_h_below_zero": wshare(w, d["p_h"] < 0, held),
        })
    return {k + tag: v for k, v in out.items()}


def motion(d, base):
    """5.5, the motion kept, and 5.7: per strip the distance from the strip's middle line (its size and 95th percentile),
    the time more than 3 cm outside the strip, the strokes made, the stroke time, the speed along the surface."""
    w = d["w"]
    out = {}
    for ph, name in ((S.PHASE_SIDE, "side"), (S.PHASE_UPDOWN, "updown")):
        m = base & (d["phase"] == ph) & d["on_pipe"]
        if ph == S.PHASE_SIDE:
            dist = S.PIPE_RADIUS * np.abs(np.radians(d["theta"] - S.STRIP_SIDE["theta_deg"]))
            half = S.PIPE_RADIUS * np.radians(S.STRIP_SIDE["half_width_deg"])
        else:
            dist = np.abs(d["y"] - S.PIPE_MIDDLE_Y)
            half = S.STRIP_UPDOWN["half_width_m"]
        out["dist_size_" + name] = wrms(w, dist, m)
        out["dist_p95_" + name] = wquantile(w, dist, m, 0.95)
        out["off_strip_" + name] = wshare(w, dist - half > S.OFF_STRIP_M, m)
        out["slide_speed_" + name] = wmean(w, d["slide"], m)
        st = d["strokes"].get(ph)
        if st is not None:
            out["strokes_" + name] = int(len(st["dirs"]))
            inner = np.diff(st["turns"])[1:-1]                   # whole strokes: between two turning points
            out["stroke_time_" + name] = float(np.median(inner)) if len(inner) else NAN
        else:
            out["strokes_" + name], out["stroke_time_" + name] = 0, NAN
    return out


def free_motion(d, base):
    """Section 8, "does the person still steer freely": in the free part, on the pipe: the mean speed along the surface;
    the share of the motion that runs along the pipe (the rest runs around it); the part of the patch covered, as the
    share of its 5 deg by 5 cm cells the tool was in. Description only."""
    w = d["w"]
    P = base & d["on_pipe"]
    along, around = float((w[P] * np.abs(d["v_y"][P])).sum()), float((w[P] * np.abs(d["v_theta"][P])).sum())
    th = np.floor((d["theta"][P] - S.PATCH["theta_from"]) / S.BIN_DEG).astype(int)
    yy = np.floor((d["y"][P] - S.PIPE_MIDDLE_Y - S.PATCH["y_from"]) / S.BIN_M).astype(int)
    n_th = int(round((S.PATCH["theta_to"] - S.PATCH["theta_from"]) / S.BIN_DEG))
    n_y = int(round((S.PATCH["y_to"] - S.PATCH["y_from"]) / S.BIN_M))
    inside = (th >= 0) & (th < n_th) & (yy >= 0) & (yy < n_y)
    cells = len(set(zip(th[inside].tolist(), yy[inside].tolist())))
    return {"free_slide_speed": wmean(w, d["slide"], P), "free_along_share": along / (along + around) if along + around > 0 else NAN,
            "free_covered": cells / float(n_th * n_y)}


# ---- 5.6 stability ------------------------------------------------------------------------------------------------

def stability(d, base):
    """5.6. The share of time on the pipe with the shake signal above 1.5 N, and whether the guard's rule (above 1.5 N
    for 1.5 s without a break) would have fired inside the strips. The logged flag guard_fired is given beside."""
    w = d["w"]
    P = base & d["on_pipe"]
    above = base & (d["sigma_s"] > S.SHAKE_N)
    longest, run = 0.0, 0.0
    for i in np.flatnonzero(base):
        run = run + w[i] if above[i] else 0.0
        longest = max(longest, run)
    return {"shake_share": wshare(w, d["sigma_s"] > S.SHAKE_N, P), "shake_longest_s": float(longest),
            "shake_would_fire": bool(longest >= S.SHAKE_S), "guard_fired_logged": bool((d["guard_fired"][base] >= 0.5).any())}


# ---- one round ----------------------------------------------------------------------------------------------------

def round_checks(d, help_on, weight_N=0.0, phases=(S.PHASE_SIDE, S.PHASE_UPDOWN)):
    """Every number of section 5 for one round, as a flat dict. Numbers per strip carry "_side" or "_updown"."""
    base = robot.strip_rows(d, phases)
    out = {"time_strips_s": _time(d["w"], base)}
    out.update(dose(d, help_on, base))
    out.update(guess(d, help_on, base))
    out.update(contact(d, help_on, base))
    out.update(stroke(d, help_on, base))
    out.update(who_presses(d, help_on, base, weight_N))
    out.update(motion(d, base))
    out.update(stability(d, base))
    if tuple(phases) == (S.PHASE_FREE,):
        out.update(free_motion(d, base))
    if set(phases) == {S.PHASE_SIDE, S.PHASE_UPDOWN}:
        for ph, tag in ((S.PHASE_SIDE, "_side"), (S.PHASE_UPDOWN, "_updown")):
            b = base & (d["phase"] == ph)
            out.update(guess(d, help_on, b, tag))
            out.update(contact(d, help_on, b, tag))
            out.update(stroke(d, help_on, b, tag))
        ms = [out[k] for k in ("c2_m_side", "c2_m_updown") if np.isfinite(out.get(k, NAN))]
        if ms:
            out["c2_m"] = float(np.mean(ms))
    return out


# ---- one person ---------------------------------------------------------------------------------------------------

def mean_of_rounds(rounds, key):
    """A person's number: the mean over the rounds that have one; NaN ("not judged") when none has (5)."""
    vals = [r[key] for r in rounds if key in r and r[key] is not None and np.isfinite(r[key])]
    return float(np.mean(vals)) if vals else NAN


def uptake(press_on, press_off):
    """5.5: U = 1 - (the hand's mean press with the help on) / (the hand's mean press with the help off)."""
    if not (np.isfinite(press_on) and np.isfinite(press_off)) or press_off == 0:
        return NAN
    return 1.0 - press_on / press_off


def c1_question1(line1, line2):
    """5.2, question 1, "is the guess accurate": lines 1 and 2 both hold. A missed line settles "no"; one line held with
    the other not judged gives "not judged" (None)."""
    held1 = None if not np.isfinite(line1) else bool(line1 >= S.C1_SHARE)
    held2 = None if not np.isfinite(line2) else bool(line2 <= S.C1_SLIDE_WORSE_DEG)
    if held1 is False or held2 is False:
        return False
    if held1 is None or held2 is None:
        return None
    return True


def c1_question2(line3):
    """5.2, question 2, "did its error reach the hand": yes when line 3 is missed. None when not judged."""
    if not np.isfinite(line3):
        return None
    return bool(line3 < S.C1_SHARE)


C1_CELLS = {(True, False): "the guess held",
            (False, False): "the guess was off, and at the press the robot gave, its error stayed under what a person feels",
            (True, True): "the guess passed its recorded check, and its error still reached the hand",
            (False, True): "the guess was off and its error reached the hand"}


def c1_cell(accurate, reached):
    """5.2: the cell of one person, or None when a question is not judged (the person is then in no cell and is named)."""
    if accurate is None or reached is None:
        return None
    return C1_CELLS[(accurate, reached)]


def person_checks(rounds_on, rounds_off):
    """One person's numbers and judgements from the round dicts of one kind of round (the main rounds; the same recipe
    serves the first-try pair, the weight block and the free job, printed apart).

    A person passes a line when the mean of the person's rounds meets it. The dose is the exception: its line is judged
    in each help-on round (5.1). None means "not judged"."""
    keys = sorted({k for r in rounds_on + rounds_off for k in r})
    out = {"on": {k: mean_of_rounds(rounds_on, k) for k in keys}, "off": {k: mean_of_rounds(rounds_off, k) for k in keys}}
    on, off = out["on"], out["off"]
    doses = [r["dose"] for r in rounds_on if np.isfinite(r.get("dose", NAN))]
    q1, q2 = c1_question1(on.get("c1_line1", NAN), on.get("c1_line2", NAN)), c1_question2(on.get("c1_line3", NAN))

    def judged(value, test):
        return None if not np.isfinite(value) else bool(test(value))

    def c4_of(tag=""):
        """5.3: both bands at 0.90 or more. A missed band settles "no"; one band held with the other not judged gives
        "not judged" (None)."""
        slide, still = on.get("c4_slide" + tag, NAN), on.get("c4_still" + tag, NAN)
        if (np.isfinite(slide) and slide < S.C4_SHARE) or (np.isfinite(still) and still < S.C4_SHARE):
            return False
        if not (np.isfinite(slide) and np.isfinite(still)):
            return None
        return True

    def ratio(key):
        a, b = on.get(key, NAN), off.get(key, NAN)
        return a / b if (np.isfinite(a) and np.isfinite(b) and b != 0) else NAN

    c4 = c4_of()
    push_ratio = ratio("c2_push")
    out["U"] = uptake(on.get("hand_press", NAN), off.get("hand_press", NAN))
    out["U_plus"] = uptake(on.get("hand_press_plus", NAN), off.get("hand_press_plus", NAN))
    out["push_ratio"] = push_ratio
    out["per_newton_ratio"] = ratio("c2_per_newton")
    out["c4_worst_band"] = float(np.nanmin([on.get("c4_slide", NAN), on.get("c4_still", NAN)])) if (
        np.isfinite(on.get("c4_slide", NAN)) or np.isfinite(on.get("c4_still", NAN))) else NAN
    for tag in ("_side", "_updown"):                 # 5: C1 and C4 are also given per strip; 5.4: both C2 numbers too
        out["push_ratio" + tag] = ratio("c2_push" + tag)
        out["per_newton_ratio" + tag] = ratio("c2_per_newton" + tag)
        out["lines" + tag] = {
            "c1_line1": judged(on.get("c1_line1" + tag, NAN), lambda v: v >= S.C1_SHARE),
            "c1_line2": judged(on.get("c1_line2" + tag, NAN), lambda v: v <= S.C1_SLIDE_WORSE_DEG),
            "c1_line3": judged(on.get("c1_line3" + tag, NAN), lambda v: v >= S.C1_SHARE),
            "c4": c4_of(tag),
            "c2": judged(out["push_ratio" + tag], lambda v: v <= S.C2_LINE)}
    out["lines"] = {
        "dose": (None if not doses else bool(min(doses) >= S.DOSE_LINE)),
        "c1_line1": judged(on.get("c1_line1", NAN), lambda v: v >= S.C1_SHARE),
        "c1_line2": judged(on.get("c1_line2", NAN), lambda v: v <= S.C1_SLIDE_WORSE_DEG),
        "c1_line3": judged(on.get("c1_line3", NAN), lambda v: v >= S.C1_SHARE),
        "c4": c4,
        "c2": judged(push_ratio, lambda v: v <= S.C2_LINE),
        "c3": judged(on.get("c3_h", NAN), lambda v: v >= S.C3_SHARE),
    }
    out["c1_accurate"], out["c1_reached_hand"], out["c1_cell"] = q1, q2, c1_cell(q1, q2)
    out["dose_worst_round"] = float(min(doses)) if doses else NAN
    # 5.8: the people who met the chain's lines: the dose, C1's second question, C4, C2, C3
    chain = [out["lines"]["dose"], (None if q2 is None else not q2), c4, out["lines"]["c2"], out["lines"]["c3"]]
    out["met_chain_lines"] = None if any(c is None for c in chain) else all(chain)
    return out
