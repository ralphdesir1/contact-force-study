"""From the rounds of every person to the numbers over the people (plan sections 5 to 7 and 9).

A "person" here is what rounds.process_session() returns. Every function is pure: it takes people and options and
returns numbers; out.py and report.py write them. The order of work is fixed in run_analysis.py (plan 14, step 5).

Options (a dict; every key has a default) select a sensitivity analysis of 9.8:
    rounds      "all" | "second" (9.8 c) | "dose80" (5.8: only help-on rounds with the dose at 80 % or more)
    floor       True | False (9.8 d)
    mvc         "main" | "own_test" | "mean_of_test" (9.8 e)
    select      "count" (4.7) | "all_time" (9.8 l) | "force_window" (9.8 k)
    measure     "mean" | "static_side" (9.8 g) | "bins" (9.8 j)
    p07         None (the switch of settings.py decides) | "as_everyone" (9.8 i)
"""
from __future__ import annotations

import math

import numpy as np

from . import checks, level, muscle, readings as rd, stats
from . import settings as S

NAN = float("nan")
MUSCLES = tuple(S.MUSCLES)
DEFAULTS = {"rounds": "all", "floor": True, "mvc": "main", "select": "count", "measure": "mean", "p07": None}


def opts(**kw):
    o = dict(DEFAULTS)
    o.update(kw)
    return o


# ---- people and rounds --------------------------------------------------------------------------------------------

def code(person):
    return person["session"]["code"]


def half(person):
    return person["session"].get("half")


def rounds_of(person, kind, help_on=None, heavy=None):
    """The rounds of a kind that enter (4.1): no technical failure. help_on: None, True or False. heavy: None, or True
    for the rounds with the tool weight and False for those without (the free job has both, section 8)."""
    out = []
    for facts, arrays in person["rounds"]:
        if facts["kind"] != kind or facts["tech"]["failure"]:
            continue
        if heavy is not None and bool(facts.get("weight_N") and facts["weight_N"] > 0) != heavy:
            continue
        if help_on is None or facts["help"] == help_on:
            out.append((facts, arrays))
    return out


def enters(person):
    """9.9: a person enters with at least one complete main round in each of the four groups, and a known order half."""
    groups = {f.get("group") for f, _a in rounds_of(person, "main")}
    return half(person) in ("off_first", "on_first") and groups >= {1, 2, 3, 4}


def split(people, value):
    """The per-person values of the two order halves: (off-first, on-first). value: a function of a person."""
    a = [value(p) for p in people if half(p) == "off_first"]
    b = [value(p) for p in people if half(p) == "on_first"]
    return a, b


def over_people(people, value):
    """9.2 on a per-person number."""
    return stats.estimate(*split(people, value))


# ---- the maximum and the floor of a person ------------------------------------------------------------------------

def floor_of(person, m, o):
    f = person["levels"]["floor"].get(m)
    return float(f) if (o["floor"] and f is not None) else 0.0


def doubted(person, m):
    """4.5: the maximum is doubted when the envelope of a main or weight round passes 100 % of it."""
    mvc = person["levels"]["mvc"].get(m, {}).get("main")
    if not mvc:
        return False
    for kind in ("main", "weight"):
        for _f, arr in rounds_of(person, kind):
            f = person["levels"]["floor"].get(m)
            own = level.own_part(arr["env_" + m][arr["v_on_pipe"]], float(f) if f is not None else 0.0)
            if own.size and np.isfinite(own).any() and np.nanmax(own) > mvc * S.MVC_DOUBT_PCT / 100.0:
                return True
    return False


def mvc_of(person, m, o):
    """The maximum used for numbers in points, or None when the muscle has none that can be used: no recording, a
    doubted maximum, or P07's deltoid when the same electrode was not clipped back or it is not known (4.5)."""
    mvc = person["levels"]["mvc"].get(m, {}).get(o["mvc"])
    if not mvc:
        return None
    if o["p07"] != "as_everyone":
        if m == "deltoid" and code(person) == S.P07_CODE and S.P07_SAME_ELECTRODE != "yes":
            return None
        if doubted(person, m):
            return None
    return float(mvc)


# ---- one number per round, per person (4.7) -----------------------------------------------------------------------

def selection(facts, arr, o, phase=None):
    """Which envelope values of a round count."""
    sel = np.ones(len(arr["v_phase"]), bool) if o["select"] == "all_time" else arr["v_on_pipe"].copy()
    if o["select"] == "force_window" and not facts["help"]:
        sel &= np.abs(arr["v_N"] - S.F_D) <= S.TOL_N                     # 9.8 k: help-off moments within 1.2 N of 15 N
    if phase is not None:
        sel &= arr["v_phase"] == phase
    return sel


def round_level(facts, arr, m, floor, o, phase=None):
    """The round's number for one muscle, in microvolt: the plain mean of the values that count, each with the floor
    removed (4.4, 4.7). 9.8 g: the level passed 90 % of the time on the sideways strip."""
    if o["measure"] == "static_side":
        phase = S.PHASE_SIDE
    own = level.own_part(arr["env_" + m][selection(facts, arr, o, phase)], floor)
    own = own[np.isfinite(own)]
    if own.size == 0:
        return NAN
    return float(np.percentile(own, S.STATIC_PERCENTILE)) if o["measure"] == "static_side" else float(own.mean())


def keep_round(facts, o):
    if o["rounds"] == "second":
        return facts.get("in_group") == 2
    if o["rounds"] == "dose80":
        return (not facts["help"]) or facts["checks"].get("dose", 0.0) >= S.DOSE_LINE
    return True


def binned_level(person, kind, help_on, m, o):
    """9.8 j: per person and setting the plain mean, over the cells, of each cell's mean of the values a(t) that count,
    with all rounds of the setting taken together. A cell is one bin (5 deg on the up-and-down strip, 5 cm along the
    pipe on the sideways strip) in one stroke direction. Returns {cell: (mean, seconds)}."""
    cells = {}
    floor = floor_of(person, m, o)
    for facts, arr in rounds_of(person, kind, help_on):
        sel = selection(facts, arr, o) & np.isfinite(arr["env_" + m]) & (arr["v_dir"] != 0)
        own = level.own_part(arr["env_" + m], floor)
        ud = arr["v_phase"] == S.PHASE_UPDOWN
        b = np.where(ud, np.floor(arr["v_theta"] / S.BIN_DEG), np.floor(arr["v_y"] / S.BIN_M)).astype(int)
        for ph, bb, dd in set(zip(arr["v_phase"][sel].tolist(), b[sel].tolist(), arr["v_dir"][sel].tolist())):
            mm = sel & (arr["v_phase"] == ph) & (b == bb) & (arr["v_dir"] == dd)
            s, n = cells.get((ph, bb, dd), (0.0, 0))
            cells[(ph, bb, dd)] = (s + float(own[mm].sum()), n + int(mm.sum()))
    return {k: (s / n, n * S.ENV_STEP_S) for k, (s, n) in cells.items() if n}


def person_levels(person, m, o, kind="main", phase=None):
    """(A_off, A_on) of one person and muscle in microvolt: the mean over the person's rounds of each setting; every
    round weighs the same (4.7)."""
    if o["measure"] == "bins":
        off, on = binned_level(person, kind, False, m, o), binned_level(person, kind, True, m, o)
        both = [k for k in off if k in on and off[k][1] >= S.CELL_MIN_S and on[k][1] >= S.CELL_MIN_S]
        if not both:
            return NAN, NAN
        return float(np.mean([off[k][0] for k in both])), float(np.mean([on[k][0] for k in both]))
    floor = floor_of(person, m, o)
    out = []
    for help_on in (False, True):
        vals = [round_level(f, a, m, floor, o, phase) for f, a in rounds_of(person, kind, help_on) if keep_round(f, o)]
        vals = [v for v in vals if np.isfinite(v)]
        out.append(float(np.mean(vals)) if vals else NAN)
    return out[0], out[1]


def numbers(person, m, o, kind="main", phase=None):
    """One person's numbers for one muscle: A_off and A_on (microvolt and %MVC), d = ln(A_on / A_off), x = A_on - A_off
    in points, the ratio."""
    a_off, a_on = person_levels(person, m, o, kind, phase)
    mvc = mvc_of(person, m, o)
    out = {"A_off_uv": a_off, "A_on_uv": a_on, "A_off": NAN, "A_on": NAN, "d": NAN, "x": NAN, "ratio": NAN, "mvc": mvc}
    if np.isfinite(a_off) and np.isfinite(a_on) and a_off > 0 and a_on > 0:
        out["d"] = math.log(a_on / a_off)
        out["ratio"] = a_on / a_off
    if mvc and np.isfinite(a_off) and np.isfinite(a_on):
        out.update(A_off=100 * a_off / mvc, A_on=100 * a_on / mvc, x=100 * (a_on - a_off) / mvc)
    return out


# ---- the uptake and the band (5.5, 6.2) ---------------------------------------------------------------------------

def robot_person(person, kind="main", heavy=None):
    """checks.person_checks for one kind of round (and one tool, for the free job)."""
    on = [f["checks"] for f, _a in rounds_of(person, kind, True, heavy)]
    off = [f["checks"] for f, _a in rounds_of(person, kind, False, heavy)]
    return checks.person_checks(on, off)


def dose_set(people):
    """5.8, the dose: the second set of the three numbers leaves out the help-on rounds under 80 % (every help-off round
    stays). A person who then has no help-on round left in a group is left out of that set and named.
    Returns (the people who stay, the codes left out)."""
    stay, out = [], []
    for p in people:
        groups = {f["group"] for f, _a in rounds_of(p, "main", True)}
        left = {f["group"] for f, _a in rounds_of(p, "main", True) if f["checks"].get("dose", 0.0) >= S.DOSE_LINE}
        (stay if groups == left else out).append(p)
    return stay, [code(p) for p in out]


def uptake_of_the_people(people, kind="main"):
    """5.5: U_i per person and the uptake of the people with its 95 % interval (9.2); from it the band (6.2)."""
    per = {code(p): robot_person(p, kind)["U"] for p in people}
    U = over_people(people, lambda p: per[code(p)])
    band = rd.band(U["lo"], U["hi"]) if np.isfinite(U["lo"]) else (NAN, NAN)
    return {"per_person": per, "U": U, "band": {"low": band[0], "high": band[1]}, "shown": rd.uptake_shown(U),
            "third_or_more": sum(1 for v in per.values() if np.isfinite(v) and v >= S.THIRD)}


# ---- the three numbers and their readings (6.2 to 6.5, 6.8, 6.11) -------------------------------------------------

def three_numbers(people, o=None, kind="main", phase=None, uptake=None, line_share=S.MOVED_SHARE, fixed_line=None,
                  reference=S.REFERENCE, heavy=False):
    """The three muscle numbers over the people with every reading that rests on them.

    people: those who enter. uptake: uptake_of_the_people()'s result (made first, 6.2); None leaves the press reading
    out. fixed_line: a moved line in points for everyone (9.8 f) in place of a fifth of the person's own shoulder level.
    heavy: the weight block's own rounds are passed as `kind`; S_i is then the deltoid level with the heavy tool."""
    o = o or opts()
    per = {m: {code(p): numbers(p, m, o, kind, phase) for p in people} for m in MUSCLES}
    out = {"per_person": per, "muscles": {}}
    for m in MUSCLES:
        d = over_people(people, lambda p: per[m][code(p)]["d"])
        x = over_people(people, lambda p: per[m][code(p)]["x"])
        defined = all(np.isfinite(per[m][code(p)]["d"]) for p in people)          # 9.3: the ratio is printed only then
        out["muscles"][m] = {"ratio": stats.as_ratio(d) if defined else None, "log_ratio": d, "points": x,
                             "ratio_defined": defined, "n_points": x["n1"] + x["n2"], "n_ratio": d["n1"] + d["n2"]}
    # the moved line per person: w_i = x_i - 0.20 S_i, on the people who have an S_i and an x_i for that muscle (6.5)
    S_i = {code(p): per["deltoid"][code(p)]["A_off"] for p in people}
    lines = {}
    for m in ("biceps", "triceps"):
        def line(p, sign):
            x_i, s_i = per[m][code(p)]["x"], S_i[code(p)]
            if not (np.isfinite(x_i) and np.isfinite(s_i)):
                return NAN
            return x_i + sign * (fixed_line if fixed_line is not None else line_share * s_i)
        same = [p for p in people if np.isfinite(line(p, -1))]
        saving = over_people(same, lambda p: -per["deltoid"][code(p)]["x"])["est"]      # in points, on the same people
        x_same = over_people(same, lambda p: per[m][code(p)]["x"])
        lines[m] = {"x": x_same, "minus": over_people(same, lambda p: line(p, -1)),
                    "plus": over_people(same, lambda p: line(p, +1)), "n": len(same),
                    "line": over_people(same, lambda p: (line(p, +1) - line(p, -1)) / 2.0)["est"],      # the mean line itself
                    "largest_rise": x_same["hi"],
                    "largest_rise_share": (x_same["hi"] / saving) if (np.isfinite(saving) and saving > 0 and np.isfinite(x_same["hi"])) else NAN,
                    "left_out": sorted({code(p) for p in people} - {code(p) for p in same})}
    out["lines"] = lines
    R = out["muscles"]["deltoid"]["ratio"]
    fall = rd.deltoid_fall(R) if R else rd.NO_READING
    moved, who = rd.moved(fall, lines["biceps"]["x"], lines["biceps"]["minus"], lines["triceps"]["x"], lines["triceps"]["minus"])
    out["readings"] = {
        "deltoid": fall,
        "biceps": rd.biceps(lines["biceps"]["x"], lines["biceps"]["minus"], lines["biceps"]["plus"]),
        "biceps_addition": None, "triceps": rd.triceps(out["muscles"]["triceps"]["points"]),
        "moved": moved, "moved_muscles": who,
        "reference": rd.reference_size(R, reference) if R else None, "reference_row": rd.reference_row(R, reference) if R else None,
        "c5": rd.c5_sentence(fall, moved), "largest_rise_not_excluded": {m: lines[m]["x"]["hi"] for m in lines},
    }
    if out["readings"]["biceps"] == rd.AS_PREDICTED:
        out["readings"]["biceps_addition"] = rd.biceps_addition(rd.AS_PREDICTED, lines["biceps"]["x"])
    if uptake is not None and R:
        contradicted = rd.press_contradicted(R, uptake["U"])
        out["readings"].update(press=contradicted, press_sentence=rd.press_sentence(contradicted, fall, uptake["U"]))
    return out


# ---- by place and by strip (6.6, 6.7) -----------------------------------------------------------------------------

PREDICTED = {("deltoid", "side"): -1, ("deltoid", "low"): -1, ("deltoid", "middle"): -1, ("deltoid", "top"): 0,
             ("biceps", "side"): -1, ("biceps", "low"): -1, ("biceps", "middle"): +1, ("biceps", "top"): +1,
             ("triceps", "side"): None, ("triceps", "low"): None, ("triceps", "middle"): None, ("triceps", "top"): -1}
# -1 falls, +1 rises, 0 about no change, None idle. Eight cells have a direction (6.7).


def place_levels(person, m, place, o):
    """(off, on) for one place in microvolt: per round the place's value (4.7), then the mean over the rounds that have
    one."""
    floor = floor_of(person, m, o)
    out = []
    for help_on in (False, True):
        vals = []
        for facts, _arr in rounds_of(person, "main", help_on):
            cell = facts["place"].get(m, {}).get(place)
            if cell is None or not keep_round(facts, o):
                continue
            v = muscle.place_value({1: tuple(cell["1"]), -1: tuple(cell["-1"])}, facts["tech"]["fs"], floor)
            if v is not None:
                vals.append(v)
        out.append(float(np.mean(vals)) if vals else NAN)
    return out[0], out[1]


def by_place(people, o=None):
    """6.6: LT_i = ln(R_low,i) - ln(R_top,i) and its reading. 6.7: the twelve cells in points; the two strips against
    each other; the number named on 6 November."""
    o = o or opts()
    lv = {m: {pl: {code(p): place_levels(p, m, pl, o) for p in people} for pl in muscle.PLACES} for m in MUSCLES}

    def log_ratio(p, m, pl):
        off, on = lv[m][pl][code(p)]
        return math.log(on / off) if (np.isfinite(off) and np.isfinite(on) and off > 0 and on > 0) else NAN

    def points(p, m, pl):
        off, on = lv[m][pl][code(p)]
        mvc = mvc_of(p, m, o)
        return 100 * (on - off) / mvc if (mvc and np.isfinite(off) and np.isfinite(on)) else NAN

    LT_i = {code(p): log_ratio(p, "deltoid", "low") - log_ratio(p, "deltoid", "top") for p in people}
    LT = over_people(people, lambda p: LT_i[code(p)])
    cells, right_sign = {}, 0
    for (m, pl), want in PREDICTED.items():
        e = over_people(people, lambda p: points(p, m, pl))
        cells[(m, pl)] = {"points": e, "predicted": want}
        if want in (-1, 1) and np.isfinite(e["est"]) and np.sign(e["est"]) == want:
            right_sign += 1
    strips_i = {code(p): log_ratio(p, "deltoid", "side") - log_ratio(p, "deltoid", "window") for p in people}
    return {
        "LT": LT, "LT_per_person": LT_i, "mechanism": rd.mechanism(LT),
        "LT_points": over_people(people, lambda p: points(p, "deltoid", "low") - points(p, "deltoid", "top")),
        "no_LT": [c for c, v in LT_i.items() if not np.isfinite(v)],
        "cells": cells, "predicted_sign_in": right_sign,
        "strips": over_people(people, lambda p: strips_i[code(p)]), "strips_per_person": strips_i,
        "named_6_november": {"ratio": stats.as_ratio(over_people(people, lambda p: log_ratio(p, "deltoid", "window_sliding"))),
                             "points": over_people(people, lambda p: points(p, "deltoid", "window_sliding"))},
        "levels": lv,
    }


# ---- person by person, and groups of people (6.8, 5.8) ------------------------------------------------------------

def person_by_person(people, three, uptake):
    """6.8: for every person the uptake against the deltoid's saving, with that person's band (both ends from U_i)."""
    rows = []
    for p in people:
        c = code(p)
        u = uptake["per_person"].get(c, NAN)
        b = rd.band(u, u) if np.isfinite(u) else (NAN, NAN)
        r = three["per_person"]["deltoid"][c]["ratio"]
        rows.append({"code": c, "half": half(p), "U": u, "saving": 1 - r if np.isfinite(r) else NAN,
                     "band_low": min(b), "band_high": max(b), "third_or_more": bool(np.isfinite(u) and u >= S.THIRD)})
    return rows


def numbers_for(people, keep, o=None, uptake=None):
    """The three numbers for a group of people (5.8: who met the chain's lines; 6.8: who handed over a third or more).
    Numbers beside the main ones, with no reading. If a half has fewer than two such people, their numbers are listed
    per person without an interval."""
    group = [p for p in people if keep(p)]
    a, b = split(group, lambda p: 1)
    listed = len(a) < 2 or len(b) < 2
    three = three_numbers(group, o) if group else None
    return {"people": [code(p) for p in group], "listed_without_interval": listed, "three": three}


# ---- 9.6 a check that should show nothing -------------------------------------------------------------------------

def nothing_check(people, o=None):
    """9.6: each person's two help-off groups against each other, the later over the earlier, per half and muscle."""
    o = o or opts()
    out = {}
    for h in ("off_first", "on_first"):
        for m in MUSCLES:
            ratios, pts = [], []
            for p in people:
                if half(p) != h:
                    continue
                floor, mvc = floor_of(p, m, o), mvc_of(p, m, o)
                by_group = {}
                for f, a in rounds_of(p, "main", False):
                    by_group.setdefault(f["group"], []).append(round_level(f, a, m, floor, o))
                if len(by_group) != 2:
                    continue
                early, late = (float(np.nanmean(by_group[g])) for g in sorted(by_group))
                if early > 0 and late > 0:
                    ratios.append(math.log(late / early))
                if mvc:
                    pts.append(100 * (late - early) / mvc)
            lr = stats.plain_interval(ratios)
            out[(h, m)] = {"ratio": {**lr, "est": math.exp(lr["est"]) if np.isfinite(lr["est"]) else NAN,
                                     "lo": math.exp(lr["lo"]) if np.isfinite(lr["lo"]) else NAN,
                                     "hi": math.exp(lr["hi"]) if np.isfinite(lr["hi"]) else NAN},
                           "points": stats.plain_interval(pts)}
    return out


# ---- 6.10 stiffening ----------------------------------------------------------------------------------------------

def stiffening(people, o=None):
    """6.10: the shared activation (the smaller of the biceps' and the triceps' activity at each value that counts, in
    %MVC) and the index 2 x mean(shared) / (mean biceps + mean triceps), per person and setting; the difference help on
    minus help off with its interval."""
    o = o or opts()
    per = {}
    for p in people:
        mb, mt = mvc_of(p, "biceps", o), mvc_of(p, "triceps", o)
        row = {}
        for help_on, name in ((False, "off"), (True, "on")):
            shared, index = [], []
            for f, a in rounds_of(p, "main", help_on):
                if not (mb and mt):
                    continue
                sel = selection(f, a, o)
                ab = level.percent_of_maximum(a["env_biceps"][sel], floor_of(p, "biceps", o), mb)
                at = level.percent_of_maximum(a["env_triceps"][sel], floor_of(p, "triceps", o), mt)
                ok = np.isfinite(ab) & np.isfinite(at)
                if not ok.any():
                    continue
                sh = float(np.minimum(ab[ok], at[ok]).mean())
                shared.append(sh)
                den = float(ab[ok].mean() + at[ok].mean())
                index.append(2 * sh / den if den > 0 else NAN)
            row["shared_" + name] = float(np.mean(shared)) if shared else NAN
            row["index_" + name] = float(np.nanmean(index)) if index else NAN
        per[code(p)] = row
    def mean_of(key):
        vals = [row[key] for row in per.values() if np.isfinite(row[key])]
        return float(np.mean(vals)) if vals else NAN

    return {"per_person": per, "means": {k: mean_of(k) for k in ("shared_off", "shared_on", "index_off", "index_on")},
            "shared_diff": over_people(people, lambda p: per[code(p)]["shared_on"] - per[code(p)]["shared_off"]),
            "index_diff": over_people(people, lambda p: per[code(p)]["index_on"] - per[code(p)]["index_off"])}


# ---- the robot's side over the people (5, 5.8) --------------------------------------------------------------------

LINE_NAMES = {"dose": "the dose", "c1_line1": "C1, line 1 (slow or still)", "c1_line2": "C1, line 2 (sliding)",
              "c1_line3": "C1, line 3 (the stray push)", "c4": "C4", "c2": "C2", "c3": "C3"}
WORST = {"dose": ("dose_worst_round", min), "c1_line1": ("c1_line1", min), "c1_line2": ("c1_line2", max),
         "c1_line3": ("c1_line3", min), "c4": ("c4_worst_band", min), "c2": ("push_ratio", max), "c3": ("c3_h", min)}
# the worst person of a line: the lowest share, or the highest ratio; for C4 the lower of its two bands (5.8)


def robot_side(people, kind="main", heavy=None):
    """Section 5 over the people: per line the count who pass, who are not judged, and the worst person; C1's four
    cells; the comparisons that carry an interval (5.3 force keeping, 5.4 push per newton, 5.5 motion kept)."""
    per = {code(p): robot_person(p, kind, heavy) for p in people}
    lines = {}
    for key, name in LINE_NAMES.items():
        judged = {c: r["lines"][key] for c, r in per.items() if r["lines"][key] is not None}
        worst = None
        if key in WORST and judged:
            field, pick = WORST[key]
            val = {c: (per[c][field] if field in per[c] else per[c]["on"].get(field, NAN)) for c in judged}
            val = {c: v for c, v in val.items() if np.isfinite(v)}
            if val:
                wc = pick(val, key=val.get)
                worst = (wc, val[wc])
        lines[key] = {"name": name, "held": sum(1 for v in judged.values() if v), "judged": len(judged),
                      "not_judged": sorted(c for c, r in per.items() if r["lines"][key] is None), "worst": worst}
    cells = {}
    for c, r in per.items():
        cells.setdefault(r["c1_cell"] or "not judged", []).append(c)

    def diff(key):
        return over_people(people, lambda p: per[code(p)]["on"].get(key, NAN) - per[code(p)]["off"].get(key, NAN))

    def log_ratio(field):
        def f(p):
            v = per[code(p)][field]
            return math.log(v) if (np.isfinite(v) and v > 0) else NAN
        return stats.as_ratio(over_people(people, f))

    strips = {}
    for tag in ("_side", "_updown"):                 # 5: C1 and C4 per strip; 5.4: both C2 numbers per strip
        held = {}
        for key in ("c1_line1", "c1_line2", "c1_line3", "c4", "c2"):
            judged = [r["lines" + tag][key] for r in per.values() if r["lines" + tag][key] is not None]
            held[key] = {"held": sum(1 for v in judged if v), "judged": len(judged)}
        strips[tag[1:]] = {"lines": held, "push": log_ratio("push_ratio" + tag), "per_newton": log_ratio("per_newton_ratio" + tag),
                           "per_newton_under_1": sum(1 for r in per.values() if np.isfinite(r["per_newton_ratio" + tag]) and r["per_newton_ratio" + tag] < 1)}
    return {
        "per_person": per, "lines": lines, "c1_cells": cells, "strips": strips,
        "c1_question1": {"yes": sum(1 for r in per.values() if r["c1_accurate"] is True), "judged": sum(1 for r in per.values() if r["c1_accurate"] is not None)},
        "c1_question2": {"yes": sum(1 for r in per.values() if r["c1_reached_hand"] is True), "judged": sum(1 for r in per.values() if r["c1_reached_hand"] is not None)},
        "force_within_diff": diff("force_within"), "force_err_size_diff": diff("force_err_size"),
        "force_mean_diff": diff("force_mean"),
        "per_newton": log_ratio("per_newton_ratio"), "per_newton_under_1": sum(1 for r in per.values() if np.isfinite(r["per_newton_ratio"]) and r["per_newton_ratio"] < 1),
        "push": log_ratio("push_ratio"),
        "motion_diff": {k: diff(k) for k in ("dist_size_side", "dist_size_updown", "stroke_time_side", "stroke_time_updown",
                                              "strokes_side", "strokes_updown", "slide_speed_side", "slide_speed_updown")},
        "met_chain_lines": sorted(c for c, r in per.items() if r["met_chain_lines"] is True),
    }


def contact_force_share(robot):
    """9.8, beside the main numbers: the share of the deltoid's saving that the arm model puts on the difference in mean
    contact force between the settings: kappa x difference / 15 N (3.9 % per newton at kappa = 0.58)."""
    d = robot["force_mean_diff"]
    return {"difference_N": d, "share_of_saving": S.KAPPA * d["est"] / S.F_D if np.isfinite(d["est"]) else NAN}
