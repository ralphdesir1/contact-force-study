"""The sensitivity analyses a to m (plan 9.8). The main analysis decides every reading; nothing here changes one.
Each analysis gives the three numbers again, its own readings by the same rules, and whether it contradicts the main
analysis: its estimate lies outside the main 95 % interval, or its reading is the opposite one."""
from __future__ import annotations

import math

import numpy as np

from . import readings as rd, stats, study
from . import settings as S
from .study import MUSCLES, NAN, code, rounds_of

LETTERS = {
    "a": "P05 to P12 alone", "b": "without P04, the left-handed participant", "c": "only the second round of each group",
    "d": "resting floor not removed", "e1": "the maximum from the muscle's own test only",
    "e2": "the maximum as the mean of the attempts of the test with the highest attempt",
    "f": "the reference at 10 and 30 %; the moved line at a fixed 1, 2 and 3 points",
    "g": "the static level on the sideways strip", "h": "a model on single rounds",
    "i": "as everyone: P07, and anyone else whose maximum is left out of the numbers in points",
    "j": "every bin and each stroke direction the same weight in both settings",
    "k": "the help-off moments limited to a contact force within 1.2 N of 15 N",
    "l": "all time in the two strips, on the pipe or not", "m": "without the bell curve",
}


def compare(main, other):
    """One sensitivity analysis against the main one, per muscle and for the moved reading (9.8)."""
    out = {}
    for m in MUSCLES:
        mm, om = main["muscles"][m], other["muscles"][m]
        row = {"ratio": om["ratio"], "points": om["points"]}
        if m == "deltoid":
            row["reading"] = other["readings"]["deltoid"]
            row["contradicts"] = bool(mm["ratio"] and om["ratio"] and rd.contradicts(
                mm["ratio"], om["ratio"]["est"], main["readings"]["deltoid"], other["readings"]["deltoid"]))
        else:
            row["reading"] = other["readings"][m]
            row["contradicts"] = rd.contradicts(mm["points"], om["points"]["est"], main["readings"][m], other["readings"][m])
        out[m] = row
    out["moved"] = {"reading": other["readings"]["moved"],
                    "contradicts": rd.contradicts(None, None, main["readings"]["moved"], other["readings"]["moved"])}
    return out


def model_h(people, m, o=None):
    """9.8 h, "Model h, in full": on the log of each main round's mean activity. Fixed terms: the setting; the group
    (1 to 4, each with its own level); the round within the group (first or second); first round after a switch. Per
    person: an own level and an own help effect, independent. Restricted maximum likelihood."""
    o = o or study.opts()
    y, who, X, slope = [], [], [], []
    for p in people:
        floor = study.floor_of(p, m, o)
        for f, a in rounds_of(p, "main"):
            lv = study.round_level(f, a, m, floor, o)
            if not (np.isfinite(lv) and lv > 0):
                continue
            on = 1.0 if f["help"] else 0.0
            y.append(math.log(lv)); who.append(code(p)); slope.append(on)
            X.append([1.0, on, float(f["group"] == 2), float(f["group"] == 3), float(f["group"] == 4),
                      float((f.get("in_group") or 1) >= 2), float(bool(f.get("after_switch")))])
    names = ["level", "help", "group2", "group3", "group4", "second_round", "after_switch"]
    if len(set(who)) < 3 or len(y) <= len(names) + 2:
        return None
    X = np.array(X)
    keep = [j for j in range(X.shape[1]) if j == 0 or np.ptp(X[:, j]) > 0]         # a term that never varies is left out
    try:
        fit = stats.mixed_model(np.array(y), who, X[:, keep], np.array(slope), [names[j] for j in keep])
    except np.linalg.LinAlgError:
        return None
    b, se, t = fit["beta"].get("help", NAN), fit["se"].get("help", NAN), fit["t"]
    fit["ratio"] = {"est": math.exp(b), "lo": math.exp(b - t * se), "hi": math.exp(b + t * se)}
    return fit


def all_of_them(people, main, uptake):
    """Every sensitivity analysis. people: those who enter; main: study.three_numbers of the main analysis; uptake: the
    uptake made first. Returns {letter: {"what": ..., "result": ...}}."""
    out = {}

    def run(letter, group=None, **kw):
        group = people if group is None else group
        three = study.three_numbers(group, study.opts(**kw), uptake=uptake)
        out[letter] = {"what": LETTERS[letter], "people": len(group), "compare": compare(main, three)}

    group_a = [p for p in people if code(p) not in S.QUICK_LOOK]
    run("a", group_a)
    places_a = study.by_place(group_a)
    out["a"]["low_against_top"] = {"LT": places_a["LT"], "reading": places_a["mechanism"]}
    run("b", [p for p in people if code(p) not in S.LEFT_HANDED])
    run("c", rounds="second")
    run("d", floor=False)
    run("e1", mvc="own_test")
    run("e2", mvc="mean_of_test")
    # f: the two judgement numbers
    R = main["muscles"]["deltoid"]["ratio"]
    f = {"reference": {str(ref): (rd.reference_size(R, ref) if R else None) for ref in S.REFERENCE_BESIDE}, "moved_line": {}}
    for pts in S.MOVED_FIXED_POINTS:
        three = study.three_numbers(people, study.opts(), uptake=uptake, fixed_line=pts)
        f["moved_line"][str(pts)] = {"biceps": three["readings"]["biceps"], "moved": three["readings"]["moved"],
                                     "contradicts": rd.contradicts(None, None, main["readings"]["moved"], three["readings"]["moved"]),
                                     "biceps_contradicts": rd.contradicts(None, None, main["readings"]["biceps"], three["readings"]["biceps"])}
    out["f"] = {"what": LETTERS["f"], "result": f}
    run("g", measure="static_side")
    h_res = {}
    for m in MUSCLES:
        fit = model_h(people, m)
        if fit is not None:
            main_ratio = main["muscles"][m]["ratio"]
            fit["contradicts"] = bool(main_ratio and rd.contradicts(main_ratio, fit["ratio"]["est"]))
        h_res[m] = fit
    out["h"] = {"what": LETTERS["h"], "result": h_res}
    left_out = sorted("%s %s" % (code(p), m) for p in people for m in MUSCLES
                      if p["levels"]["mvc"].get(m, {}).get("main") and study.mvc_of(p, m, study.opts()) is None)
    if left_out:                                      # P07's deltoid, or a doubted maximum (4.5): "as everyone"
        run("i", p07="as_everyone")
        out["i"]["left_out_in_the_main_analysis"] = left_out
    else:
        out["i"] = {"what": LETTERS["i"], "result": "not needed: no maximum is left out of the numbers in points"}
    run("j", measure="bins")
    run("k", select="force_window")
    run("l", select="all_time")
    m_res = {}
    for m in MUSCLES:
        per = main["per_person"][m]
        d = stats.rank_estimate(*study.split(people, lambda p: per[code(p)]["d"]))
        x = stats.rank_estimate(*study.split(people, lambda p: per[code(p)]["x"]))
        ratio = {**d, "est": math.exp(d["est"]) if np.isfinite(d["est"]) else NAN,
                 "lo": math.exp(d["lo"]) if np.isfinite(d["lo"]) else NAN, "hi": math.exp(d["hi"]) if np.isfinite(d["hi"]) else NAN}
        mm = main["muscles"][m]
        if not mm["ratio_defined"]:
            ratio = None                              # 9.3: "not defined", as in the main analysis
        m_res[m] = {"ratio": ratio, "points": x,
                    "contradicts": bool(rd.contradicts(mm["ratio"], ratio["est"])) if (m == "deltoid" and mm["ratio"] and ratio)
                    else rd.contradicts(mm["points"], x["est"])}
    out["m"] = {"what": LETTERS["m"], "result": m_res}
    return out
