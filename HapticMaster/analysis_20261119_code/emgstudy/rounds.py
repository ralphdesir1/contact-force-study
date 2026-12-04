"""From the files of one session to what every later step needs (plan section 4).

process_session() reads each round once (robot's log, muscle recording, sync board's log), lines the two clocks up,
cleans the muscle signal and keeps, per round: the quality facts, the robot's checks, the envelope values of the
strips with what the robot's log says at each of them, and the sums by place. It also makes the session's resting
floors and the maxima. Nothing is split by setting here. The results are kept in the output folder (cache/), so a
later step does not read the raw files again.
"""
from __future__ import annotations

import hashlib
import json
import os

import numpy as np

from . import checks, clean, clock, files, guard, level, muscle, robot, session as sess
from . import settings as S

MUSCLE_KINDS = S.KINDS_ANALYSED + (S.KIND_LEARN, S.KIND_TAUGHT)      # 4.1: the last two only for 6.9
ARRAY_KEYS = ("v_phase", "v_on_pipe", "v_theta", "v_y", "v_dir", "v_N", "v_reached") + tuple("env_" + m for m in S.MUSCLES)


def code_fingerprint():
    """A short hash of the code's own files, so that a kept result of another version of the code is not used."""
    here = os.path.dirname(os.path.abspath(__file__))
    h = hashlib.sha256()
    for name in sorted(os.listdir(here)):
        if name in ("files.py", "clock.py", "clean.py", "level.py", "muscle.py", "robot.py", "checks.py", "settings.py",
                    "rounds.py", "session.py"):
            with open(os.path.join(here, name), "rb") as fh:
                h.update(name.encode() + fh.read())
    return h.hexdigest()[:16]


def phases_of(kind):
    """The free job has no strips: its free part is phase 7 (plan section 8). The feel round runs in phase 7 too
    (walkthrough/FILE_MAP.md); it is not analysed and is read for the quality report only."""
    return (S.PHASE_FREE,) if kind in ("free", "feel") else (S.PHASE_SIDE, S.PHASE_UPDOWN)


def process_round(rnd):
    """One round (an entry of session["rounds"]). Returns (facts: a dict that can be written as JSON, arrays: a dict of
    numpy arrays). A technical failure (4.1) is listed in facts["tech"]["failure"]; the round is then left out later."""
    folder, kind, help_on = rnd["folder"], rnd["kind"], rnd["help"]
    phases = phases_of(kind)
    facts = {"name": rnd["name"], "nr": rnd["nr"], "kind": kind, "help": help_on, "weight_N": rnd["weight_N"],
             "group": rnd.get("group"), "in_group": rnd.get("in_group"), "after_switch": rnd.get("after_switch"),
             "tech": {"failure": []}, "checks": {}, "place": {}, "counts": {}}
    tech = facts["tech"]
    arrays = {}
    # ---- the robot's log
    try:
        tab = files.read_robot(os.path.join(folder, "samples.csv"))
    except (OSError, KeyError, ValueError) as exc:
        tech["failure"].append("the robot's file cannot be read: %s" % exc)
        return facts, arrays
    d = robot.derive(tab)
    t = d["t"]
    in_phase = np.isin(d["phase"], phases)
    dur = float(t[-1] - t[0]) if len(t) > 1 else 0.0
    tech.update({"robot_rows": int(len(t)), "robot_rate": float(len(t) / dur) if dur > 0 else float("nan"),
                 "late": int((d["gap_ms"] > S.W_CAP_S * 1e3).sum()), "not_whole": int((d["read_ok"] < 0.5).sum()),
                 "not_whole_in_strips": int(((d["read_ok"] < 0.5) & in_phase).sum()), "robot_dropped_rows": tab["dropped"],
                 "end": rnd["meta"].get("end", ""), "readings_header": rnd["meta"].get("readings", "")})
    if not tab["meta"].get("end"):
        tech["failure"].append("the robot's file is not complete (no end line in its header)")
    if tech["not_whole_in_strips"]:
        tech["failure"].append("%d samples of the robot's log in the strips are not whole" % tech["not_whole_in_strips"])
    if not in_phase.any():
        tech["failure"].append("the robot's log has no sample in phase %s" % "/".join(str(p) for p in phases))
        return facts, arrays
    facts["checks"] = checks.round_checks(d, help_on, rnd["weight_N"] if np.isfinite(rnd["weight_N"]) else 0.0, phases)
    facts["phase_s"] = {str(p): float(t[d["phase"] == p][-1] - t[d["phase"] == p][0]) for p in phases if (d["phase"] == p).any()}
    # ---- the muscle recording and the clock
    try:
        emg = files.read_emg(os.path.join(folder, "emg"))
        prbs = files.read_prbs(os.path.join(folder, "sync_prbs.csv"))
    except (OSError, KeyError, ValueError) as exc:
        tech["failure"].append("the muscle recording or the sync board's log cannot be read: %s" % exc)
        return facts, arrays
    fs = emg["fs"]
    first = float(emg["sample_index"][0])
    tech.update({"emg_rows": emg["n"], "emg_dropped_rows": emg["dropped"], "fs": fs,
                 "emg_missing": {str(i): int((~np.isfinite(ch)).sum()) for i, ch in emg["ch"].items()}})
    try:
        fit = clock.fit(prbs, emg, t, tab["pot1"], float(rnd["meta"].get("t_start_pc", "nan")))
    except clock.SyncFailure as exc:
        tech["sync"] = {"failed": str(exc)}
        tech["failure"].append("the sync fails: %s" % exc)
        return facts, arrays
    tech["sync"] = fit
    if kind not in MUSCLE_KINDS:
        return facts, arrays
    cleaned = {}
    for m, (pos, neg) in S.MUSCLES.items():
        try:
            cleaned[m] = clean.clean_pair(emg["ch"][pos], emg["ch"][neg], fs)
        except ValueError:                             # every sample of the pair is missing or out of range
            tech["failure"].append("the %s pair has no usable sample in this round" % m)
    if len(cleaned) < len(S.MUSCLES):
        return facts, arrays
    t_emg = clock.emg_sample_to_robot_time(first + np.arange(emg["n"]), fit)
    k = np.clip(robot.last_at_or_before(t, t_emg), 0, len(t) - 1)
    inside = np.isin(d["phase"][k], phases) & (t_emg >= t[0]) & (t_emg <= t[-1])
    tech["disturbed"], tech["tugs"], tech["flat_size"] = {}, {}, {}
    vals = None
    for m, c in cleaned.items():
        tech["disturbed"][m] = c["disturbed"]
        tech["tugs"][m] = list(clean.count_tugs(c["raw"], fs, inside))
        flat, size = muscle.flat_pair(c["v"], first, fit, d) if kind != "free" else (False, float("nan"))
        tech["flat_size"][m] = size
        if flat:
            tech["failure"].append("the %s pair is flat (%.2f microvolt over the strokes)" % (m, size))
        centres, env = clean.envelope(c["v"], fs)
        if vals is None:
            vals = muscle.envelope_values(centres + first, fit, d, phases)
        arrays["env_" + m] = env[vals["index"]].astype(np.float32)
        facts["place"][m] = {p: {str(s): list(v) for s, v in cell.items()}
                             for p, cell in muscle.place_sums(c["v"], first, fit, d).items()}
    arrays.update({"v_phase": vals["phase"].astype(np.int8), "v_on_pipe": vals["on_pipe"], "v_theta": vals["theta"].astype(np.float32),
                   "v_y": vals["y"].astype(np.float32), "v_dir": vals["direction"].astype(np.int8),
                   "v_N": vals["N"].astype(np.float32), "v_reached": vals["reached_out"]})
    count = vals["on_pipe"]
    facts["counts"] = {"values_in_phase": int(len(count)), "values_that_count": int(count.sum()),
                       "reached_out_share": float(vals["reached_out"][count].mean()) if count.any() else float("nan")}
    return facts, arrays


def session_levels(session, recordings_dir):
    """The session's resting floors (4.4) and maxima (4.5), per muscle. Nothing here is split by setting."""
    out = {"floor": {}, "pause_floors": {m: [] for m in S.MUSCLES}, "pause_numbers": [], "mvc": {}, "mvc_attempts": {},
           "mvc_folder": None, "problems": []}
    for number, g in files.gap_folders(session["dir"], session["code"]):
        out["pause_numbers"].append(number)             # every pause keeps its folder's own number, also without a floor
        try:
            emg = files.read_emg(os.path.join(g, "emg"))
        except (OSError, KeyError, ValueError) as exc:
            out["problems"].append("%s cannot be read: %s" % (os.path.basename(g), exc))
            emg = None
        if emg is None or emg["n"] < int(S.FLOOR_WINDOW_S * emg["fs"]):
            for m in S.MUSCLES:
                out["pause_floors"][m].append(None)
            continue
        for m, (p, n) in S.MUSCLES.items():
            try:
                c = clean.clean_pair(emg["ch"][p], emg["ch"][n], emg["fs"])
                out["pause_floors"][m].append(level.pause_floor(c["v"], emg["fs"]))
            except ValueError:
                out["pause_floors"][m].append(None)
    for m in S.MUSCLES:
        out["floor"][m] = level.session_floor(out["pause_floors"][m])
        if out["floor"][m] is None:
            out["problems"].append("no pause gave a resting floor for the %s: its floor is taken as zero" % m)
    mvc_dir = files.find_mvc_folder(recordings_dir, session["code"])
    if mvc_dir is None:
        out["problems"].append("no maximum-effort recording for %s: numbers in points cannot be made" % session["code"])
        for m in S.MUSCLES:
            out["mvc"][m] = {"main": None, "own_test": None, "mean_of_test": None, "from": None}
        return out
    out["mvc_folder"] = os.path.basename(mvc_dir)
    attempts = files.read_csv_rows(os.path.join(mvc_dir, "mvc_attempts.csv"))
    emg = files.read_emg(mvc_dir)
    first = float(emg["sample_index"][0])
    for m, (p, n) in S.MUSCLES.items():
        try:
            c = clean.clean_pair(emg["ch"][p], emg["ch"][n], emg["fs"])
        except ValueError:
            out["problems"].append("the %s pair has no usable sample in the maximum-effort recording" % m)
            out["mvc_attempts"][m] = []
            out["mvc"][m] = {"main": None, "own_test": None, "mean_of_test": None, "from": None}
            continue
        peaks = level.attempt_peaks(c["v"], emg["fs"], first, attempts)
        main, best = level.maximum(peaks)
        out["mvc_attempts"][m] = peaks
        out["mvc"][m] = {"main": main, "own_test": level.maximum_own_test(peaks, m) if main is not None else None,
                         "mean_of_test": level.maximum_mean_of_test(peaks),
                         "from": None if best is None else "test %s, attempt %d" % (best["test"], best["attempt"]),
                         "disturbed_samples": c["disturbed"]}
    return out


CACHE_KEYS = ("facts", "fingerprint", "commit")


def _cache_ok(path, fp, commit):
    """A kept round is used again only when the same code made it, in a run with the same freeze commit (plan 14: the
    commit's hash is in every output file, the kept rounds too)."""
    if not os.path.isfile(path):
        return False
    try:
        with np.load(path, allow_pickle=False) as z:
            return str(z["fingerprint"]) == fp and str(z["commit"]) == commit
    except Exception:                                  # noqa: BLE001  a broken kept file is simply made again
        return False


def process_session(session_dir, recordings_dir, writer, log=print, use_cache=True):
    """Everything of one session. Returns {"session": conduct facts, "levels": floors and maxima, "rounds": [(facts,
    arrays), ...]}. Kept in <out>/cache/<code>/."""
    session = sess.load_session(session_dir)
    guard.refuse_participant_headers(session, writer.blind)
    code, fp = session["code"], code_fingerprint()
    commit = str(writer.stamp.get("freeze commit", ""))
    done = []
    for rnd in session["rounds"]:
        rel = os.path.join("cache", code, rnd["name"] + ".npz")
        path = writer.path(rel)
        if use_cache and _cache_ok(path, fp, commit):
            how = "from the cache"
            with np.load(path, allow_pickle=False) as z:
                facts = json.loads(str(z["facts"]))
                arrays = {k: z[k] for k in z.files if k not in CACHE_KEYS}
        else:
            how = "read"
            facts, arrays = process_round(rnd)
            writer.npz(rel, facts=np.array(json.dumps(facts, default=_plain)), fingerprint=np.array(fp),
                       commit=np.array(commit), **arrays)
        facts["build_fp"], facts["study_fp"] = rnd.get("build_fp", ""), rnd.get("study_fp", "")
        facts["help_as_run"] = rnd.get("help_as_run")
        log("  %s: %s" % (rnd["name"], how if not facts["tech"]["failure"] else failure_words(facts, writer.blind)))
        done.append((facts, arrays))
    rel = os.path.join("cache", code, "levels.npz")
    path = writer.path(rel)
    if use_cache and _cache_ok(path, fp, commit):
        with np.load(path, allow_pickle=False) as z:
            levels = json.loads(str(z["facts"]))
    else:
        levels = session_levels(session, recordings_dir)
        writer.npz(rel, facts=np.array(json.dumps(levels, default=_plain)), fingerprint=np.array(fp), commit=np.array(commit))
    slim = {k: v for k, v in session.items() if k != "rounds"}
    slim["rounds"] = [{k: v for k, v in r.items() if k != "meta"} for r in session["rounds"]]
    return {"session": slim, "levels": levels, "rounds": done}


FREE_BLIND_WORDS = (("sync", "the sync fails"), ("not whole", "samples of the robot's log in the free part are not whole"),
                    ("not complete", "the robot's file is not complete"), ("no usable sample", "a pair has no usable sample"),
                    ("cannot be read", "a file cannot be read"), ("no sample in phase", "the robot's log has no sample of the free part"))


def failure_words(facts, blind):
    """Why a round is left out, in words. In a blind run a free round's reasons are fixed words without any count: a
    count of steps, of rows or of samples shows how long the round ran, and a free round's length is a result (plan 8)."""
    if blind and facts["kind"] == "free":
        words = set()
        for x in facts["tech"]["failure"]:
            words.add(next((fixed for key, fixed in FREE_BLIND_WORDS if key in x), "a technical failure"))
        return "; ".join(sorted(words))
    return "; ".join(facts["tech"]["failure"])


def _plain(o):
    if isinstance(o, np.integer):
        return int(o)
    if isinstance(o, np.floating):
        return float(o)
    if isinstance(o, np.bool_):
        return bool(o)
    if isinstance(o, np.ndarray):
        return o.tolist()
    return str(o)
