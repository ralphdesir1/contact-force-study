"""The supporting parts: the weight block (plan section 7), the free job (8), before and after teaching (6.9), felt
effort (6.10), and what the screen's log adds to "was the same job done" (5.7).

The files read here beyond the rounds' own recordings (screen.csv, answer.csv, the workload files) hold results. They
are closed until the freeze for the participants; this code reads them only as part of a run.
"""
from __future__ import annotations

import math
import os

import numpy as np

from . import files, level, readings as rd, stats, study
from . import settings as S
from .study import MUSCLES, NAN, code, numbers, over_people, rounds_of

PATCH_CLEAN_SCALE = S.PATCH_CLEAN_SCALE


# ---- section 7: the weight block ----------------------------------------------------------------------------------

def weight_block(people, o=None, uptake_main=None):
    """7.1: heavy against light with the help off (z_i = ln(A_off,heavy / A_off,light)) and "seen". 7.2: prediction 1
    (the deltoid falls with the heavy tool), prediction 2 (the same saving in points: y_i), prediction 3 (the moved rule
    with S_heavy,i), the uptake of both blocks, the saving in percent."""
    o = o or study.opts()
    people = [p for p in people if rounds_of(p, "weight", True) and rounds_of(p, "weight", False)]
    light = {m: {code(p): numbers(p, m, o, "main") for p in people} for m in MUSCLES}
    heavy = {m: {code(p): numbers(p, m, o, "weight") for p in people} for m in MUSCLES}
    out = {"people": [code(p) for p in people], "light": light, "heavy": heavy, "known_load": {}}

    def z(p, m):
        a, b = heavy[m][code(p)]["A_off_uv"], light[m][code(p)]["A_off_uv"]
        return math.log(a / b) if (np.isfinite(a) and np.isfinite(b) and a > 0 and b > 0) else NAN

    for m in MUSCLES:
        ratio = stats.as_ratio(over_people(people, lambda p: z(p, m)))
        out["known_load"][m] = {"ratio": ratio, "points": over_people(people, lambda p: heavy[m][code(p)]["A_off"] - light[m][code(p)]["A_off"]),
                                # 7.1 reads the deltoid and the biceps; for the triceps no rise is predicted and no reading is defined
                                "reading": rd.known_load(ratio) if m in ("deltoid", "biceps") else None}
    out["seen"] = rd.known_load_seen(out["known_load"]["deltoid"]["reading"], out["known_load"]["biceps"]["reading"])
    block = study.three_numbers(people, o, kind="weight")          # predictions 1 and 3: the block's own rounds
    out["block"] = block
    R = block["muscles"]["deltoid"]["ratio"]
    out["prediction1"] = {"reading": rd.heavy_fall(R) if R else rd.NO_READING,
                          "largest_saving_not_excluded": (1 - R["lo"]) if R else NAN}
    # prediction 3 is read by the moved rule only, with S_heavy,i and with prediction 1 as the deltoid's condition. When
    # prediction 1 does not read "a fall is shown" the rule has its two values only, and the two elbow changes are
    # printed with their intervals beside 0.20 S_heavy,i (7.2)
    out["prediction3"] = {"reading": block["readings"]["moved"], "muscles": block["readings"]["moved_muscles"],
                          "elbow": {m: {"x": block["lines"][m]["x"], "line": block["lines"][m]["line"], "n": block["lines"][m]["n"]}
                                    for m in ("biceps", "triceps")}}

    def y(p, sign=0):
        h, l = heavy["deltoid"][code(p)], light["deltoid"][code(p)]
        v = (h["A_off"] - h["A_on"]) - (l["A_off"] - l["A_on"])
        return v + sign * S.MOVED_SHARE * l["A_off"]

    same = [p for p in people if np.isfinite(y(p, -1))]
    ys, ym, yp = (over_people(same, lambda p, s=s: y(p, s)) for s in (0, -1, 1))
    reading = rd.same_saving(ys, ym, yp)
    out["prediction2"] = {"y": ys, "reading": reading, "addition": rd.same_saving_addition(reading, ys) if reading != rd.NO_READING else None,
                          "n": len(same), "per_person": {code(p): y(p) for p in same}}
    out["percent_factor"] = {code(p): (light["deltoid"][code(p)]["A_off_uv"] / heavy["deltoid"][code(p)]["A_off_uv"])
                             if heavy["deltoid"][code(p)]["A_off_uv"] else NAN for p in people}
    out["uptake_heavy"] = study.uptake_of_the_people(people, "weight")
    out["uptake_light"] = uptake_main
    out["robot"] = study.robot_side(people, "weight")               # 7.3: C4 and C2 in the block's own rounds, printed apart
    return out


# ---- section 8: the free job --------------------------------------------------------------------------------------

def _last_patch_clean(round_dir):
    """The patch's clean share in the last row of the round's screen log, as a share from 0 to 1."""
    path = os.path.join(round_dir, "screen.csv")
    if not os.path.isfile(path):
        return NAN
    rows = files.read_csv_rows(path)
    for row in reversed(rows):
        try:
            v = float(row.get("patch_clean", ""))
        except ValueError:
            continue
        if v > PATCH_CLEAN_SCALE + 1e-9:
            raise ValueError("patch_clean passes %g in %s: the column does not run from 0 to %g" % (PATCH_CLEAN_SCALE, path, PATCH_CLEAN_SCALE))
        return v / PATCH_CLEAN_SCALE
    return NAN


def _tlx_mean(session_dir, name):
    """The plain mean of the six workload scales of one file."""
    path = os.path.join(session_dir, name)
    if not os.path.isfile(path):
        return NAN
    marks = []
    for row in files.read_csv_rows(path):
        try:
            marks.append(float(row["mark"]))
        except (KeyError, ValueError):
            pass
    return float(np.mean(marks)) if marks else NAN


def free_round(person, facts, arr, o):
    """One free round: the effort to finish E per muscle and its twin on the middle value (8), the time, the share
    cleaned, whether it reached 90 %."""
    sdir = person["session"]["dir"]
    clean_share = _last_patch_clean(os.path.join(sdir, facts["name"]))
    pct = 100.0 * clean_share
    row = {"name": facts["name"], "help": facts["help"], "heavy": bool(facts["weight_N"] and facts["weight_N"] > 0),
           "time_s": facts.get("phase_s", {}).get(str(S.PHASE_FREE), NAN), "cleaned_pct": pct,
           "reached": bool(np.isfinite(clean_share) and clean_share >= S.FREE_CLEAN - 1e-9),
           "hand_press": facts["checks"].get("hand_press", NAN),
           "tlx": _tlx_mean(sdir, "%s_tlx_free_round%d.csv" % (code(person), facts["nr"]))}
    sel = arr["v_on_pipe"]
    for m in MUSCLES:
        a = level.percent_of_maximum(arr["env_" + m][sel], study.floor_of(person, m, o), study.mvc_of(person, m, o))
        a = a[np.isfinite(a)]
        ok = a.size and np.isfinite(pct) and pct > 0
        row["E_" + m] = float(a.sum() * S.ENV_STEP_S / pct) if ok else NAN
        row["E_mid_" + m] = float(np.median(a) * a.size * S.ENV_STEP_S / pct) if ok else NAN
        # the same on the level in microvolt, floor removed: for a person whose maximum is not used (4.5) the
        # comparison of count 1 is made on this, so that person counts too (section 8)
        own = level.own_part(arr["env_" + m][sel], study.floor_of(person, m, o))
        own = own[np.isfinite(own)]
        row["E_uv_" + m] = float(own.sum() * S.ENV_STEP_S / pct) if (own.size and np.isfinite(pct) and pct > 0) else NAN
    return row


def lower_effort(on, off, m="deltoid"):
    """Section 8, count 1: a lower effort to finish with the help on. Made on E; for a person whose maximum is not used
    (E is then not defined) on the level in microvolt, floor removed. None when neither can be made."""
    for key in ("E_" + m, "E_uv_" + m):
        if np.isfinite(on[key]) and np.isfinite(off[key]):
            return bool(on[key] < off[key])
    return None


def free_job(people, o=None):
    """Section 8: every person, help off beside help on, for each tool; and the four fixed counts per tool."""
    o = o or study.opts()
    per, counts = {}, {}
    for tool in ("light", "heavy"):
        counts[tool] = {"lower_effort": 0, "finished_sooner": 0, "third_or_more": 0, "lower_workload": 0, "people": 0}
    for p in people:
        rows = [free_round(p, f, a, o) for f, a in rounds_of(p, "free")]
        per[code(p)] = rows
        for tool in ("light", "heavy"):
            off = [r for r in rows if r["heavy"] == (tool == "heavy") and not r["help"]]
            on = [r for r in rows if r["heavy"] == (tool == "heavy") and r["help"]]
            if len(off) != 1 or len(on) != 1:
                continue
            off, on, c = off[0], on[0], counts[tool]
            c["people"] += 1
            c["lower_effort"] += bool(lower_effort(on, off))
            # 8, count 2: the help-on round reached 90 % clean, and either in less time than the help-off round or while
            # the help-off round ran out of time. If the help-on round ran out of time, it does not count.
            c["finished_sooner"] += bool(on["reached"] and ((not off["reached"]) or on["time_s"] < off["time_s"]))
            u = study.checks.uptake(on["hand_press"], off["hand_press"])
            on["uptake"] = u
            c["third_or_more"] += bool(np.isfinite(u) and u >= S.THIRD)
            c["lower_workload"] += bool(np.isfinite(on["tlx"]) and np.isfinite(off["tlx"]) and on["tlx"] < off["tlx"])
    return {"per_person": per, "counts": counts}


# ---- 6.9 before and after teaching --------------------------------------------------------------------------------

def teaching(people, o=None):
    """6.9. The first try (help off, then help on, before anyone explains): per person the uptake and the three muscles.
    How much is practice: the levels of rounds 2, 3 and 4 (learn, learn, the first try's help-off round). What teaching
    did: the uptake in the first-try help-on round, each taught round and each main help-on round, against the mean of
    the person's main help-off rounds; the first-try round also against its own help-off partner."""
    o = o or study.opts()
    out = {"per_person": {}, "practice_mean": {}}
    practice = {m: [] for m in MUSCLES}
    for p in people:
        c = code(p)
        main_off = [f["checks"]["hand_press"] for f, _a in rounds_of(p, "main", False)]
        ref = float(np.mean(main_off)) if main_off else NAN
        first_off, first_on = rounds_of(p, "first", False), rounds_of(p, "first", True)
        row = {"first": {m: numbers(p, m, o, "first") for m in MUSCLES}, "uptake_line": []}
        if first_on:
            hp = first_on[-1][0]["checks"]["hand_press"]
            row["U_first_against_main_off"] = study.checks.uptake(hp, ref)
            row["U_first_against_partner"] = study.checks.uptake(hp, first_off[-1][0]["checks"]["hand_press"]) if first_off else NAN
            row["uptake_line"].append(("first try", first_on[-1][0]["nr"], row["U_first_against_main_off"]))
        for kind, label in ((S.KIND_TAUGHT, "taught"), ("main", "main")):
            for f, _a in rounds_of(p, kind, True):
                row["uptake_line"].append((label, f["nr"], study.checks.uptake(f["checks"]["hand_press"], ref)))
        trend = {}
        for m in MUSCLES:
            floor, mvc = study.floor_of(p, m, o), study.mvc_of(p, m, o)
            seq = [study.round_level(f, a, m, floor, o) for f, a in rounds_of(p, S.KIND_LEARN) + first_off]
            trend[m] = [100 * v / mvc if mvc else NAN for v in seq]
            if len(seq) == 3:
                practice[m].append(trend[m])
        row["practice"] = trend
        out["per_person"][c] = row
    for m in MUSCLES:
        out["practice_mean"][m] = np.nanmean(np.array(practice[m], float), axis=0).tolist() if practice[m] else [NAN] * 3
    return out


# ---- 6.10 felt effort; 5.7 the screen's part of "the same job" ----------------------------------------------------

def _answer(round_dir):
    path = os.path.join(round_dir, "answer.csv")
    if not os.path.isfile(path):
        return NAN
    rows = files.read_csv_rows(path)
    try:
        return float(rows[-1]["value"])
    except (IndexError, KeyError, ValueError):
        return NAN


def felt_effort(people):
    """6.10: the 0 to 10 answer after each main and weight round and the mean of the six workload scales after each main
    group, per person and setting. A table, without a test."""
    out = {}
    for p in people:
        sdir, row = p["session"]["dir"], {}
        for kind in ("main", "weight"):
            for help_on, name in ((False, "off"), (True, "on")):
                vals = [_answer(os.path.join(sdir, f["name"])) for f, _a in rounds_of(p, kind, help_on)]
                vals = [v for v in vals if np.isfinite(v)]
                row["answer_%s_%s" % (kind, name)] = float(np.mean(vals)) if vals else NAN
        groups = {}
        for f, _a in rounds_of(p, "main"):
            groups[f["group"]] = f["help"]
        for help_on, name in ((False, "off"), (True, "on")):
            vals = [_tlx_mean(sdir, "%s_tlx_group%d.csv" % (code(p), g)) for g, h in groups.items() if h == help_on]
            vals = [v for v in vals if np.isfinite(v)]
            row["workload_" + name] = float(np.mean(vals)) if vals else NAN
        out[code(p)] = row
    return out


def screen_job(people):
    """5.7, from the screen's log: per person and setting the time under each warning in a main round and the paint left
    at the round's end (the mean over the rounds)."""
    out = {}
    for p in people:
        sdir, row = p["session"]["dir"], {}
        for help_on, name in ((False, "off"), (True, "on")):
            warn, paint = {}, []
            n_rounds = 0
            for f, _a in rounds_of(p, "main", help_on):
                path = os.path.join(sdir, f["name"], "screen.csv")
                if not os.path.isfile(path):
                    continue
                rows = files.read_csv_rows(path)
                n_rounds += 1
                for a, b in zip(rows[:-1], rows[1:]):
                    text = (a.get("warning") or "").strip()
                    try:
                        dt = float(b["time_s"]) - float(a["time_s"])
                    except (KeyError, ValueError):
                        continue
                    if text and dt > 0:
                        warn[text] = warn.get(text, 0.0) + dt
                try:
                    paint.append(np.mean([float(rows[-1]["paint1_left"]), float(rows[-1]["paint2_left"])]))
                except (IndexError, KeyError, ValueError):
                    pass
            row["warning_s_" + name] = {k: v / n_rounds for k, v in warn.items()} if n_rounds else {}
            row["paint_left_" + name] = float(np.mean(paint)) if paint else NAN
        out[code(p)] = row
    return out
