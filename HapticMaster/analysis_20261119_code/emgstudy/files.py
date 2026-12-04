"""Readers for the files of one session (walkthrough/FILE_MAP.md). Reading only: no function here opens a file for
writing. A file with a partial last row is read without that row, as the session program's own check does."""
from __future__ import annotations

import csv
import json
import os

import numpy as np

from . import settings as S


# ---- tables -------------------------------------------------------------------------------------------------------

def _num(s):
    s = s.strip()
    if not s:
        return np.nan
    try:
        return float(s)
    except ValueError:
        return np.nan


def load_table(path, skiprows, usecols, n_cols):
    """The chosen columns of a comma-separated table as a float array. Fast path first; a file with an empty field, a
    word in a number column or a cut last row is read line by line (rows with another number of fields are dropped).
    Returns (array, rows dropped)."""
    usecols = list(usecols)
    try:
        return np.loadtxt(path, delimiter=",", skiprows=skiprows, usecols=usecols, ndmin=2, comments=None), 0
    except ValueError:
        pass
    rows, dropped = [], 0
    with open(path, "r", encoding="utf-8", errors="replace", newline="") as fh:
        for i, line in enumerate(fh):
            if i < skiprows:
                continue
            f = line.rstrip("\r\n").split(",")
            if len(f) != n_cols or not line.endswith("\n"):
                dropped += 1
                continue
            rows.append([_num(f[c]) for c in usecols])
    return np.array(rows, dtype=float).reshape(-1, len(usecols)), dropped


# ---- the robot's log ----------------------------------------------------------------------------------------------

def robot_header(path):
    """(the '# name: value' lines as a dict, the column names, the number of lines before the first data row)."""
    meta, n = {}, 0
    with open(path, "r", encoding="utf-8", errors="replace") as fh:
        for line in fh:
            n += 1
            if line.startswith("#"):
                k, _, v = line[1:].partition(":")
                meta[k.strip()] = v.strip()
                continue
            return meta, [c.strip() for c in line.strip().split(",")], n
    return meta, [], n


def round_identity(meta):
    """Kind, help setting and tool weight of a round, from the header of samples.csv, never from a folder name (4.1)."""
    help_txt = meta.get("study_help", "").strip().lower()
    if help_txt not in ("true", "false"):
        raise ValueError("the header's study_help is %r, not True or False" % meta.get("study_help"))
    return {"code": meta.get("study_code", ""), "round": meta.get("study_round", ""),
            "kind": meta.get("study_kind", ""), "help": help_txt == "true",
            "weight_N": float(meta.get("tool_weight_N", "nan")), "attempt": int(meta.get("study_attempt", "0") or 0),
            "repeat_of": meta.get("study_repeat_of", ""), "end": meta.get("end", ""),
            "stop_confirmed": meta.get("stop_confirmed", ""), "u_presses": meta.get("u_presses", ""),
            "build_fp": meta.get("build_fingerprint", ""), "study_fp": meta.get("study_fingerprint", ""),
            "t_start_pc": float(meta.get("t_start_pc", "nan"))}


ROBOT_COLUMNS = (
    "time_s", "pos_x", "pos_y", "pos_z", "vel_x", "vel_y", "vel_z", "force_x", "force_y", "force_z", "holding", "g",
    "f_d", "p_h", "p_r", "stroke_on", "contact_N", "pipe_on", "read_ok", "guess_x", "guess_y", "guess_z", "known_x",
    "known_y", "known_z", "guess_err_deg", "guard", "help_k", "fade", "phase", "gap_ms", "touch_used", "c_err_deg",
    "sigma_s", "guard_fired", "g_wall", "end_ramp", "after_trust", "weight_N", "stroke_x", "stroke_y", "stroke_z", "pot1")


def read_robot(path, want=ROBOT_COLUMNS):
    """The robot's log as {"meta", "columns", "dropped", <column>: array}. A missing column raises KeyError."""
    meta, columns, n_head = robot_header(path)
    missing = [c for c in want if c not in columns]
    if missing:
        raise KeyError("samples.csv has no column %s" % ", ".join(missing))
    idx = [columns.index(c) for c in want]
    arr, dropped = load_table(path, n_head, idx, len(columns))
    out = {"meta": meta, "columns": columns, "dropped": dropped}
    for j, c in enumerate(want):
        out[c] = arr[:, j]
    return out


# ---- the muscle recording -----------------------------------------------------------------------------------------

def read_emg(folder):
    """One muscle recording folder (recording.csv, chunks.csv, metadata.json): the six single inputs in microvolt, the
    trigger channel, the blocks' arrival times."""
    with open(os.path.join(folder, "metadata.json"), "r", encoding="utf-8") as fh:
        meta = json.load(fh)
    fs = float(meta.get("actual_rate_hz") or meta.get("requested_rate_hz"))
    trig = int(meta["trigger_channel_index"])
    rec = os.path.join(folder, "recording.csv")
    with open(rec, "r", encoding="ascii", errors="replace") as fh:
        header = fh.readline().strip().split(",")

    def column(prefix):
        for i, name in enumerate(header):
            if name.startswith(prefix):
                return i
        raise KeyError("recording.csv has no column %s" % prefix)

    inputs = sorted({i for pair in S.MUSCLES.values() for i in pair})
    cols = [column("sample_index")] + [column("ch%d_" % i) for i in inputs] + [column("ch%d_" % trig)]
    arr, dropped = load_table(rec, 1, cols, len(header))
    chunks, dropped_c = load_table(os.path.join(folder, "chunks.csv"), 1, (0, 1, 2), 3)
    return {"fs": fs, "meta": meta, "sample_index": arr[:, 0], "ch": {i: arr[:, 1 + k] for k, i in enumerate(inputs)},
            "trigger": np.nan_to_num(arr[:, -1]).astype(np.int64), "chunks": chunks, "dropped": dropped + dropped_c,
            "n": int(arr.shape[0])}


def read_prbs(path):
    """The sync board's log: (t_pc, t_dev, tick, level). A cut last row is left out."""
    t_pc, t_dev, tick, level = [], [], [], []
    with open(path, "r", errors="replace") as fh:
        next(fh, None)
        for line in fh:
            f = line.strip().split(",")
            if len(f) < 4 or f[0].startswith("#") or not line.endswith("\n"):
                continue
            try:
                a, b, c, d = float(f[0]), float(f[1]), int(f[2]), int(f[3])
            except ValueError:
                continue
            t_pc.append(a); t_dev.append(b); tick.append(c); level.append(d)
    if not tick:
        raise ValueError("sync_prbs.csv has no row that can be read")
    return np.array(t_pc), np.array(t_dev), np.array(tick, dtype=np.int64), np.array(level, dtype=np.int64)


# ---- the session's own files --------------------------------------------------------------------------------------

def read_json(path):
    with open(path, "r", encoding="utf-8") as fh:
        return json.load(fh)


def read_csv_rows(path):
    """A small comma-separated file as a list of dicts (keys from its first line)."""
    with open(path, "r", encoding="utf-8", errors="replace", newline="") as fh:
        return list(csv.DictReader(fh))


def read_log(path):
    """session_log.csv as a list of (time_iso, perf_s, event, fields as a dict)."""
    out = []
    for row in read_csv_rows(path):
        try:
            fields = json.loads(row.get("fields") or "{}")
        except ValueError:
            fields = {"_raw": row.get("fields")}
        try:
            perf = float(row.get("perf_s") or "nan")
        except ValueError:
            perf = float("nan")
        out.append((row.get("time_iso", ""), perf, row.get("event", ""), fields))
    return out


def find_mvc_folder(recordings_dir, code):
    """The one maximum-effort recording of a participant: <date>_<time>_<code>_MVC. None when there is none; an error
    when there are several."""
    if not os.path.isdir(recordings_dir):
        return None
    found = sorted(d for d in os.listdir(recordings_dir)
                   if d.endswith("_%s_MVC" % code) and os.path.isdir(os.path.join(recordings_dir, d)))
    if not found:
        return None
    if len(found) > 1:
        raise ValueError("%s has %d maximum-effort recordings: %s" % (code, len(found), ", ".join(found)))
    return os.path.join(recordings_dir, found[0])


def gap_folders(session_dir, code):
    """Every pause folder of a session but the first (it holds the set-up; plan 4.4), in order, as (the folder's own
    number, its path). "The first" is the first by name, whether or not it holds a recording."""
    names = sorted(d for d in os.listdir(session_dir) if d.startswith("%s_gap_" % code)
                   and os.path.isdir(os.path.join(session_dir, d)))
    out = []
    for d in names[1:]:
        tail = d.rsplit("_", 1)[-1]
        out.append((int(tail) if tail.isdigit() else None, os.path.join(session_dir, d)))
    return out


def read_order_table(path):
    """The study's order table (study/ORDER_TABLE.csv: code, kind, main, free) as {code: row}. {} when it is not there."""
    if not os.path.isfile(path):
        return {}
    return {r.get("code", ""): r for r in read_csv_rows(path)}
