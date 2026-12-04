"""The lamps after each round (PLAN section 8, Ralph's rule of 11 November evening).

A lamp goes red only when something broke, because red means REDO on the experimenter's laptop. Everything else is recorded
in the round folder's lamps.json and lights nothing; Ralph reads it in post-processing.

    robot  red: samples.csv, samples.npy or keys.csv missing or unreadable; the loop died (the header's end is not Esc); the
                stop was not confirmed (the header's stop_confirmed is not True); the loop stopped the help itself, not
                U (a "safe" event whose words are not U, in the header's u_presses or keys.csv: the build's watchdog);
                the readings filled the log's room (the header's readings and log_rows: the build dropped every later
                one); a stroke phase the program sent the loop (keys.csv) is in no sample (the final review's I1, I2)
           recorded: readings a second, gaps over settings.LAMP gap_over_ms, the round's length (the first sample of phase
                3 to the first of phase 6, from the per-sample phase column), the share of readings with link_ok not 1,
                every safe stop (U's too)
    emg    red: emg/recording.csv, chunks.csv or metadata.json missing or unreadable; a pair (AD, BB, TB) flat in the
                stroke phases (RMS under emg_alive_uv, or a NaN share over emg_nan_share; the helper's own status test)
           recorded: samples against the time at the rate, NaN share and RMS per pair
    sync   red: a recorder (the robot's pot1, the EMG trigger, the Pico log) shows fewer than sync_min_edges rising edges,
                or fewer than that many of its edges match the Pico log
           recorded: the fit's residuals (rms and max, ms) and the edge counts
    help   (help-on rounds only) red: the robot's press p_r never above help_on_n while touching
           recorded: the share of the contact time the robot pressed, and the contact share (also under "post")

Any file error is a red lamp with its reason, never a crash. A recording that a killed helper left with a partial last row
is read without that row and says so. sync_align's functions are used read only; its main() is not called. With the EMG
helper gone (--helper-gone: it stopped, or never started) the EMG and sync lamps say so in their reasons (M9).

lamps.json is made new: one there already (the lamps run again after a restart) stays as it is, and the next free name
(lamps_2.json, ...) takes the result, which says which (the final review's M2).

    python lamps.py FOLDER --help-round 0|1 --planned 60 [--stand-in] [--helper-gone WHY]      prints one JSON line

Runs on both Pythons (the EMG venv's 3.12 at the lab, 3.14 in the tests); numpy only."""
from __future__ import annotations

import argparse
import csv
import io
import itertools
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
EMG_DIR = os.path.join(os.path.dirname(HERE), "emg")
for _p in (EMG_DIR, HERE):                       # study first, emg after (read only)
    if _p not in sys.path:
        sys.path.insert(0, _p)

import numpy as np  # noqa: E402

import emg_config  # noqa: E402  (emg/: MUSCLES, the pairs of channels)
import settings  # noqa: E402
import sync_align  # noqa: E402  (emg/, read only)

L = settings.LAMP


class SyncError(ValueError):
    """sync_fit's reason; .partial holds whatever was measured before it."""

    def __init__(self, why, partial=None):
        super().__init__(why)
        self.partial = partial or {}


def _why(exc) -> str:
    text = ("missing entry " + str(exc)) if isinstance(exc, KeyError) else (str(exc).strip() or type(exc).__name__)
    return text if len(text) < 300 else text[:300] + "..."


def _py(x):
    """JSON-ready: numpy numbers and arrays to plain Python."""
    if isinstance(x, dict):
        return {str(k): _py(v) for k, v in x.items()}
    if isinstance(x, (list, tuple)):
        return [_py(v) for v in x]
    if isinstance(x, (np.bool_,)):
        return bool(x)
    if isinstance(x, np.integer):
        return int(x)
    if isinstance(x, np.floating):
        v = float(x)
        return v if np.isfinite(v) else None
    if isinstance(x, float) and not np.isfinite(x):
        return None
    return x


# ---- reading files, tolerant ---------------------------------------------------------------------------------------

def _loadtxt_tolerant(path, usecols=None):
    """(array, partial_last_row_dropped). A file that does not end in a newline lost the end of its last row (a killed
    writer): that row is dropped. The header line is skipped."""
    with open(path, "rb") as fh:
        raw = fh.read()
    partial = False
    if raw and not raw.endswith(b"\n"):
        cut = raw.rfind(b"\n")
        raw = raw[:cut + 1] if cut >= 0 else b""
        partial = True
    text = raw.decode("ascii", errors="replace")
    if text.count("\n") < 2:
        return np.empty((0, len(usecols) if usecols else 0)), partial
    try:
        arr = np.loadtxt(io.StringIO(text), delimiter=",", skiprows=1, usecols=usecols, ndmin=2)
    except Exception as exc:                                    # noqa: BLE001
        raise ValueError("%s cannot be read as numbers: %s" % (os.path.basename(path), _why(exc)))
    return arr, partial


def _keys_rows(path):
    """keys.csv's rows as (time_s, key, what), as the build wrote them; [] when it cannot be read."""
    try:
        with open(path, "r", newline="", encoding="utf-8", errors="replace") as fh:
            rows = csv.reader(fh)
            next(rows, None)
            return [r[:3] for r in rows if len(r) >= 3]
    except OSError:
        return []


def _stops(meta, keys):
    """Every "safe" event of the round's loop, U's and its own (its watchdog's "window silent"), [(t, words)] sorted and
    each once: from the header's u_presses ("t words; t words", or "none") and from keys.csv, since the build leaves a
    stop made in its very last reading out of u_presses (its keys.csv has every event)."""
    found = set()
    text = str(meta.get("u_presses") or "none").strip()
    if text != "none":
        for part in text.split("; "):
            t, _, words = part.strip().partition(" ")
            try:
                found.add((float(t), words.strip()))
            except ValueError:
                continue
    for t, key, words in keys:
        if key == "safe":
            try:
                found.add((float(t), words.strip()))
            except ValueError:
                continue
    return sorted(found)


def _sent_phases(keys):
    """The stroke phases the program sent the loop (keys.csv's phase:<n>:<name> keys): {n: (time_s, name)}, each n once,
    the first time it was sent."""
    out = {}
    for t, key, _ in keys:
        m = re.match(r"phase:(\d+):(\w*)$", key)
        if m and int(m.group(1)) in L["stroke_phases"] and int(m.group(1)) not in out:
            out[int(m.group(1))] = (t, m.group(2))
    return out


def _robot_header(path):
    """(the '# key: value' lines as a dict, the column names)."""
    meta = {}
    with open(path, "r", encoding="utf-8", errors="replace") as fh:
        for line in fh:
            if line.startswith("#"):
                k, _, v = line[1:].partition(":")
                meta[k.strip()] = v.strip()
                continue
            return meta, [c.strip() for c in line.strip().split(",")]
    return meta, []


def _read_prbs(path):
    """The Pico log: sync_align's reader; a log with a partial last row is read without it."""
    try:
        return sync_align.read_prbs_log(path)
    except Exception:                                           # noqa: BLE001
        pass
    t_pc, t_dev, tick, level = [], [], [], []
    with open(path, "r", errors="replace") as fh:
        next(fh, None)
        for line in fh:
            f = line.strip().split(",")
            if not f or f[0].startswith("#") or len(f) < 4 or not line.endswith("\n"):
                continue
            try:
                a, b, c, d = float(f[0]), float(f[1]), int(f[2]), int(f[3])
            except ValueError:
                continue
            t_pc.append(a); t_dev.append(b); tick.append(c); level.append(d)
    if not tick:
        raise ValueError("no rows that can be read")
    return np.array(t_pc), np.array(t_dev), np.array(tick), np.array(level)


def load_emg(emg):
    """The EMG segment's files (the folder that holds recording.csv, chunks.csv and metadata.json), tolerant. Raises
    ValueError with the reason (a missing file is named)."""
    if not os.path.isdir(emg):
        raise ValueError("emg/ is missing")
    for name in ("recording.csv", "chunks.csv", "metadata.json"):
        if not os.path.isfile(os.path.join(emg, name)):
            raise ValueError("emg/%s is missing" % name)
    try:
        with open(os.path.join(emg, "metadata.json"), "r", encoding="utf-8") as fh:
            meta = json.load(fh)
        fs = float(meta.get("actual_rate_hz") or meta.get("requested_rate_hz"))
        trig_idx = int(meta["trigger_channel_index"])
        start = float(meta["start_time_pc"])
    except Exception as exc:                                    # noqa: BLE001
        raise ValueError("emg/metadata.json cannot be read (%s)" % _why(exc))
    with open(os.path.join(emg, "recording.csv"), "r", encoding="ascii", errors="replace") as fh:
        header = fh.readline().strip().split(",")

    def column(prefix):
        for i, name in enumerate(header):
            if name.startswith(prefix):
                return i
        raise ValueError("emg/recording.csv has no column %s" % prefix)

    cols = {"idx": column("sample_index"), "trig": column("ch%d_" % trig_idx)}
    for key, (pos, neg, _) in emg_config.MUSCLES.items():
        cols[key + "+"], cols[key + "-"] = column("ch%d_" % pos), column("ch%d_" % neg)
    order = sorted(set(cols.values()))
    arr, partial = _loadtxt_tolerant(os.path.join(emg, "recording.csv"), usecols=order)
    pick = {k: arr[:, order.index(c)] for k, c in cols.items()}
    chunks, chunks_partial = _loadtxt_tolerant(os.path.join(emg, "chunks.csv"), usecols=(0, 1, 2))
    return {"meta": meta, "fs": fs, "start": start, "cols": pick, "n": int(arr.shape[0]), "chunks": chunks,
            "partial": bool(partial or chunks_partial), "trigger_name": header[cols["trig"]]}


# ---- sync ----------------------------------------------------------------------------------------------------------

def _match(edge_pc, x, scale, rise_pc, rise_tick):
    """Edges of one recorder against the Pico log's rising chips. edge_pc: the edges' PC times; x: the same edges in the
    recorder's own clock (EMG samples, or robot seconds); scale: x units a second.
    1. sync_align.match_edges in two passes. Its one pass takes the first offset (5 ms steps, 20 ms window) that matches the
       most edges, which on clean edges sits 20 ms off the middle of the plateau and pairs some edges with the next chip.
       Here the first pass uses a narrow window and a fine step, then the edges are shifted by the median distance to
       their chips and matched again with sync_align's window.
    2. A line x = a + b * chip is fitted to those pairs (sync_align.robust_line), as sync_align does.
    3. Each edge is given the chip the line puts it nearest to, and counts as matched only when it lies within match_tol_s
       of the line. sync_align's 20 ms window against chips about 40 ms apart lets almost any edge match something, so a
       recorder on the wrong signal would pass; against the clock line it does not, because the line comes from the
       Pico's crystal and the recorder's clock, not from the PC's timing (September tests: residuals 0.14 to 0.5 ms).
    Returns (n matched, chips, indices of the matched edges)."""
    _off, n1, chips, sel = sync_align.match_edges(edge_pc, rise_pc, rise_tick, tol=L["match_coarse_tol_s"],
                                                  step=L["match_coarse_step_s"])
    if len(sel) < 3:
        return int(n1), chips, sel
    shift = float(np.median(rise_pc[np.searchsorted(rise_tick, chips)] - edge_pc[sel]))
    _off2, _n2, chips2, sel2 = sync_align.match_edges(edge_pc + shift, rise_pc, rise_tick, scan=0.0)
    if len(sel2) < 3:
        return int(_n2), chips2, sel2
    a, b, _r, _m = sync_align.robust_line(chips2, x[sel2])
    if not np.isfinite(b) or b == 0:
        return 0, chips2[:0], sel2[:0]
    j = np.clip(np.searchsorted(rise_tick, (x - a) / b), 1, len(rise_tick) - 1)
    pick = np.where(np.abs(x - (a + b * rise_tick[j])) < np.abs(x - (a + b * rise_tick[j - 1])), j, j - 1)
    d = np.abs(x - (a + b * rise_tick[pick])) / scale
    ok = d < L["match_tol_s"]
    return int(ok.sum()), rise_tick[pick[ok]], np.flatnonzero(ok)


def _too_few(matched, total):
    """Too few edges match the Pico log: under sync_min_edges, or under sync_min_match_share of the recorder's edges."""
    return matched < L["sync_min_edges"] or matched < L["sync_min_match_share"] * total


def _match_report(name, matched, total):
    return ("too few edges of %s match the Pico log: %d of %d within %g ms (at least %d and %g of them are needed)"
            % (name, matched, total, L["match_tol_s"] * 1e3, L["sync_min_edges"], L["sync_min_match_share"]))


def _edges_report(name, n):
    return "%s shows only %d rising edges (at least %d are needed)" % (name, n, L["sync_min_edges"])


def _sync_core(prbs_csv, rec, rec_err, hm_csv):
    """(what was measured, the problems). Each recorder is measured on its own, so a failure of one keeps the others'
    counts."""
    out = {"pico": {}, "emg": {}, "hm": {}}
    problems = []
    need = L["sync_min_edges"]
    # the Pico log: the chips the other two are matched to
    rise_tick = rise_pc = None
    try:
        t_pc_p, _t_dev, tick, level = _read_prbs(prbs_csv)
        seq = sync_align.prbs15(int(tick.max()) + 2)
        for shift in (1, 0):
            if np.array_equal(seq[tick - shift], level):
                break
        else:
            raise ValueError("its levels do not match the regenerated PRBS-15")
        lv = seq[tick - shift]
        mask = np.concatenate([[False], (lv[1:] == 1) & (lv[:-1] == 0) & (np.diff(tick) == 1)])
        rise_tick, rise_pc = tick[mask], t_pc_p[mask]
        out["pico"] = {"chips": int(len(tick)), "edges": int(len(rise_tick))}
        if len(rise_tick) < need:
            problems.append(_edges_report("the Pico log", len(rise_tick)))
            rise_tick = rise_pc = None
    except Exception as exc:                                    # noqa: BLE001
        problems.append("the Pico log (sync_prbs.csv) cannot be used: " + _why(exc))
    # the EMG trigger
    if rec is None:
        problems.append("the EMG trigger cannot be read: " + str(rec_err))
    else:
        try:
            raw = np.nan_to_num(rec["cols"]["trig"]).astype(np.int64)
            best_bit, best_tr = None, 0
            for bit in range(16):
                b = (raw >> bit) & 1
                tr = int(np.abs(np.diff(b)).sum()) if len(b) > 1 else 0
                if tr > best_tr:
                    best_bit, best_tr = bit, tr
            bits = ((raw >> best_bit) & 1).astype(np.int8) if best_bit is not None else np.zeros(len(raw), np.int8)
            rise = sync_align.rising_edges_from_bits(bits) - 0.5
            out["emg"] = {"edges_total": int(len(rise)), "edges_matched": 0}
            if len(rise) < need:
                problems.append(_edges_report("the EMG trigger", len(rise)))
            elif rise_tick is not None:
                ch = rec["chunks"]
                last_idx = ch[:, 0] + ch[:, 1] - 1
                rise_pc_emg = np.interp(rise, last_idx, ch[:, 2])
                n_best, chips, sel = _match(rise_pc_emg, rise, rec["fs"], rise_pc, rise_tick)
                out["emg"]["edges_matched"] = int(n_best)
                if _too_few(n_best, len(rise)) or len(sel) < 3:
                    problems.append(_match_report("the EMG trigger", n_best, len(rise)))
                else:
                    _a, _b, r, m = sync_align.robust_line(chips, rise[sel])
                    res = r[m] / rec["fs"] * 1e3
                    out["emg"].update(edges_kept=int(m.sum()), residual_rms_ms=float(np.sqrt(np.mean(res ** 2))),
                                      residual_max_ms=float(np.abs(res).max()))
        except Exception as exc:                                # noqa: BLE001
            problems.append("the EMG trigger cannot be matched: " + _why(exc))
    # the robot's pot1
    try:
        _meta, t_pc_h, t_perf_h, v = sync_align.read_hm(hm_csv)
        if len(v) < 3:
            raise ValueError("pot1 has %d readings" % len(v))
        lo, hi = np.percentile(v, 1), np.percentile(v, 99)
        rise_perf = sync_align.rising_edges_analog(t_perf_h, v, lo, hi)
        out["hm"] = {"edges_total": int(len(rise_perf)), "edges_matched": 0, "levels": [float(lo), float(hi)]}
        if len(rise_perf) < need:
            problems.append(_edges_report("the robot's pot1", len(rise_perf)))
        elif rise_tick is not None:
            rise_pc_h = np.interp(rise_perf, t_perf_h, t_pc_h)
            n_best, chips, sel = _match(rise_pc_h, rise_perf, 1.0, rise_pc, rise_tick)
            out["hm"]["edges_matched"] = int(n_best)
            if _too_few(n_best, len(rise_perf)) or len(sel) < 3:
                problems.append(_match_report("the robot's pot1", n_best, len(rise_perf)))
            else:
                _a, _b, r, m = sync_align.robust_line(chips, rise_perf[sel])
                res = r[m] * 1e3
                out["hm"].update(edges_kept=int(m.sum()), residual_rms_ms=float(np.sqrt(np.mean(res ** 2))),
                                 residual_max_ms=float(np.abs(res).max()))
    except Exception as exc:                                    # noqa: BLE001
        problems.append("the robot's pot1 cannot be read or matched: " + _why(exc))
    return out, problems


def sync_fit(prbs_csv: str, emg_folder: str, hm_csv: str) -> dict:
    """sync_align's steps 1 to 3 as a function: the PRBS log, the EMG trigger and the robot's pot1 each matched to the Pico
    chips and fitted with a line. Returns {"pico": {...}, "emg": {...}, "hm": {...}} with edges_total, edges_matched,
    residual_rms_ms and residual_max_ms. Raises SyncError (a ValueError) with the reason, and what was measured in .partial.
    emg_folder is the folder that holds recording.csv (the round's emg/)."""
    try:
        rec = load_emg(emg_folder)
        err = None
    except Exception as exc:                                    # noqa: BLE001
        rec, err = None, _why(exc)
    out, problems = _sync_core(prbs_csv, rec, err, hm_csv)
    if problems:
        raise SyncError("; ".join(problems), out)
    return out


# ---- the lamps -----------------------------------------------------------------------------------------------------

def _robot(folder, help_round, planned_s):
    """(robot lamp, help lamp or None, post, context for the EMG window)."""
    robot = {"ok": True, "why": ""}
    problems = []
    csv_path = os.path.join(folder, "samples.csv")
    npy_path = os.path.join(folder, "samples.npy")
    for name in ("samples.csv", "samples.npy", "keys.csv"):
        if not os.path.isfile(os.path.join(folder, name)):
            problems.append(name + " is missing")
    post = {"contact_share": None, "help_share": None}
    ctx = {"t_start_pc": None, "window": None}
    started = None
    help_info = {"ok": True, "why": ""}
    data = None
    meta = {}
    keys = _keys_rows(os.path.join(folder, "keys.csv"))
    if os.path.isfile(csv_path):
        try:
            meta, cols = _robot_header(csv_path)
            if meta.get("end", "") != "Esc":
                problems.append("the loop did not end by Esc (the header's end is %r)" % meta.get("end", "missing"))
            if meta.get("stop_confirmed", "") != "True":
                problems.append("the stop was not confirmed (the header's stop_confirmed is %r)"
                                % meta.get("stop_confirmed", "missing"))
            robot["end"], robot["stop_confirmed"] = meta.get("end"), meta.get("stop_confirmed")
            stops = _stops(meta, keys)                          # U's and the loop's own: every one recorded
            robot["stops"] = [[t, w] for t, w in stops]
            own = [(t, w) for t, w in stops if w != "U"]
            if own:
                problems.append("the robot loop stopped the help itself, not U: %s" % ", ".join(
                    "at %s s (%s)" % (t, w) for t, w in own))
            try:
                n_read, room = int(float(meta["readings"])), int(float(meta["log_rows"]))
                robot["log_rows"] = room
                if n_read >= room:
                    problems.append("the log was full: %d readings, all of its room; the readings after them were not "
                                    "recorded" % n_read)
            except (KeyError, ValueError):
                pass
            try:
                ctx["t_start_pc"] = float(meta["t_start_pc"])
            except (KeyError, ValueError):
                pass
            if os.path.isfile(npy_path):
                a = np.load(npy_path, allow_pickle=False)
                if a.ndim != 2 or a.shape[1] != len(cols):
                    raise ValueError("samples.npy has shape %s but samples.csv names %d columns" % (a.shape, len(cols)))
                data = {c: a[:, i] for i, c in enumerate(cols)}
                if a.shape[0] < 2:
                    raise ValueError("samples.npy has %d rows" % a.shape[0])
        except Exception as exc:                                # noqa: BLE001
            problems.append("the robot files cannot be read: " + _why(exc))
            data = None
    elif os.path.isfile(npy_path):
        try:
            np.load(npy_path, allow_pickle=False)
        except Exception as exc:                                # noqa: BLE001
            problems.append("samples.npy cannot be read: " + _why(exc))
    if data is not None:
        try:
            for need in ("time_s", "phase", "gap_ms", "link_ok"):
                if need not in data:
                    raise ValueError("the samples have no %s column" % need)
            t = data["time_s"]
            n = len(t)
            span = float(t[-1] - t[0])
            robot["readings"] = int(n)
            robot["readings_per_s"] = float(n - 1) / span if span > 0 else None
            gap = data["gap_ms"]
            over = gap > L["gap_over_ms"]
            robot["gaps_over_5_ms"] = int(over.sum())
            robot["gap_over_ms"] = L["gap_over_ms"]
            robot["longest_gap_ms"] = float(np.nanmax(gap))
            robot["link_bad_share"] = float(np.mean(data["link_ok"] != 1.0))
            ph = data["phase"]
            held = set(int(p) for p in np.unique(ph[np.isfinite(ph)]))
            missing = [(n, t, name) for n, (t, name) in sorted(_sent_phases(keys).items()) if n not in held]
            if missing:                                         # sent to the loop, in no sample: the file is incomplete
                problems.append("the robot file is incomplete: %s sent to the loop, in no sample" % ", ".join(
                    "phase %d (%s) at %s s" % (n, name, t) for n, t, name in missing))
            i3 = np.flatnonzero(ph == L["phase_from"])
            robot["round_s"] = None
            robot["planned_s"] = planned_s
            sl = slice(0, n)
            if len(i3):
                i_a = int(i3[0])
                i6 = np.flatnonzero(ph[i_a:] == L["phase_to"])
                if len(i6):
                    i_b = i_a + int(i6[0])
                    robot["round_s"] = float(t[i_b] - t[i_a])
                else:
                    i_b = n
                    robot["why_note"] = "no sample of phase %d: the round's length is not known" % L["phase_to"]
                sl = slice(i_a, i_b)
                if ctx["t_start_pc"] is not None:
                    ctx["window"] = (ctx["t_start_pc"] + float(t[i_a]), ctx["t_start_pc"] + float(t[min(i_b, n - 1)]))
            else:
                robot["why_note"] = "no sample of phase %d: the round's length is not known" % L["phase_from"]
            if "p_r" in data and "touch_used" in data:
                touching = data["touch_used"] > 0.5
                pressing = touching & (data["p_r"] > L["help_on_n"])
                started = bool(pressing.any())
                tw, pw = touching[sl], pressing[sl]
                post["contact_share"] = float(tw.mean()) if len(tw) else None
                post["help_share"] = float(pw.sum() / tw.sum()) if tw.sum() > 0 else None
            elif help_round:
                help_info = {"ok": False, "why": "the samples have no p_r or touch_used column: the help cannot be checked"}
        except Exception as exc:                                # noqa: BLE001
            problems.append("the robot data cannot be read: " + _why(exc))
    if problems:
        robot["ok"], robot["why"] = False, "; ".join(problems)
    help_lamp = None
    if help_round:
        if data is None:
            help_lamp = {"ok": False, "why": "the robot data cannot be read: the help cannot be checked"}
        elif started is None:
            help_lamp = help_info
        else:
            help_lamp = {"ok": started, "why": "" if started else
                         "help did not start (the robot never pressed above %g N while touching)" % L["help_on_n"]}
        help_lamp["help_share"], help_lamp["contact_share"] = post["help_share"], post["contact_share"]
        help_lamp["help_on_n"] = L["help_on_n"]
    return robot, help_lamp, post, ctx


def _emg(rec, rec_err, window):
    if rec is None:
        return {"ok": False, "why": str(rec_err)}
    out = {"ok": True, "why": "", "rate_hz": rec["fs"], "samples": rec["n"],
           "partial_last_row_dropped": rec["partial"], "pairs": {}, "rms_uv": {}, "nan_share": {}}
    ch = rec["chunks"]
    if len(ch):
        span = float(ch[-1, 2] - rec["start"])
        out["span_s"] = span
        out["samples_vs_time"] = float(rec["n"] / (span * rec["fs"] + 1.0)) if span > 0 else None
    else:
        out["samples_vs_time"] = None
    t = rec["start"] + rec["cols"]["idx"] / rec["fs"]
    if window is not None:
        sel = (t >= window[0]) & (t < window[1])
        out["window"] = "the stroke phases"
    else:
        sel = np.ones(len(t), bool)
        out["window"] = "the whole segment (the robot's t_start_pc or phases are unknown)"
    out["window_samples"] = int(sel.sum())
    if window is not None and not sel.any():
        out["ok"] = False
        out["why"] = ("empty window: the EMG segment (%.3f to %.3f) holds no sample of the stroke phases (%.3f to %.3f); "
                      "the pairs cannot be judged" % (t[0] if len(t) else float("nan"), t[-1] if len(t) else float("nan"),
                                                      window[0], window[1]))
        return out
    flat = []
    for key in emg_config.MUSCLES:
        pos, neg = rec["cols"][key + "+"][sel], rec["cols"][key + "-"][sel]
        if len(pos) == 0:
            rms, nan_share = 0.0, 1.0
        else:
            nan_share = float(np.mean(np.isnan(pos) | np.isnan(neg)))
            diff = (pos - neg)[~(np.isnan(pos) | np.isnan(neg))]
            rms = float(np.sqrt(np.mean(diff ** 2))) if len(diff) else 0.0
        alive = bool(rms >= L["emg_alive_uv"] and nan_share <= L["emg_nan_share"])
        out["pairs"][key] = {"rms_uv": rms, "nan_share": nan_share, "alive": alive}
        out["rms_uv"][key], out["nan_share"][key] = rms, nan_share
        if not alive:
            flat.append("%s flat in the stroke phases (RMS %.3g uV, NaN share %.3g)" % (key, rms, nan_share))
    if flat:
        out["ok"], out["why"] = False, "; ".join(flat)
    return out


def check_round(folder: str, help_round: bool, planned_s: float, stand_in: bool = False, helper_gone: str = "") -> dict:
    """Check one round's folder. Writes lamps.json into it (a new file: lamps_2.json, ... when one is there) and returns
    the same dict: {"robot": {"ok", "why", ...}, "emg": {...}, "sync": {...}, "help": {...} or None, "post":
    {"contact_share", "help_share"}, "all_ok": bool, "lamps_json": the file's name}. stand_in is only recorded (the
    thresholds are the same on the stand-in). helper_gone: why the EMG helper was gone, said in the EMG and sync lamps'
    reasons when they are red."""
    result = {"folder": folder, "help_round": bool(help_round), "planned_s": planned_s, "stand_in": bool(stand_in),
              "thresholds": dict(L), "helper_gone": str(helper_gone or "")}
    try:
        robot, help_lamp, post, ctx = _robot(folder, help_round, planned_s)
    except Exception as exc:                                    # noqa: BLE001
        robot, help_lamp, post, ctx = ({"ok": False, "why": "the robot lamp failed: " + _why(exc)},
                                       {"ok": False, "why": "not checked"} if help_round else None,
                                       {"contact_share": None, "help_share": None}, {"window": None})
    try:
        rec, rec_err = load_emg(os.path.join(folder, "emg")), None
    except Exception as exc:                                    # noqa: BLE001
        rec, rec_err = None, _why(exc)
    try:
        emg = _emg(rec, rec_err, ctx.get("window"))
    except Exception as exc:                                    # noqa: BLE001
        emg = {"ok": False, "why": "the EMG lamp failed: " + _why(exc)}
    try:
        fit, problems = _sync_core(os.path.join(folder, "sync_prbs.csv"), rec, rec_err, os.path.join(folder, "samples.csv"))
        sync = dict(fit, ok=not problems, why="; ".join(problems))
    except Exception as exc:                                    # noqa: BLE001
        sync = {"ok": False, "why": "the sync lamp failed: " + _why(exc)}
    if helper_gone:                                             # the final review's M9: why there is no EMG or sync
        for lamp in (emg, sync):
            if not lamp.get("ok"):
                lamp["why"] = "the EMG helper was gone (%s): %s" % (helper_gone, lamp.get("why") or "")
    result.update(robot=robot, emg=emg, sync=sync, help=help_lamp, post=post)
    result["all_ok"] = bool(robot.get("ok") and emg.get("ok") and sync.get("ok") and (help_lamp is None or help_lamp.get("ok")))
    study = False
    try:
        study = bool(_robot_header(os.path.join(folder, "samples.csv"))[0].get("study_code"))
    except Exception:                                           # noqa: BLE001
        pass
    result["lamps_json_written"] = False
    if not study:
        result["lamps_json_why"] = "not written: not a study round folder (the samples.csv header has no study_code)"
    result = _py(result)
    if study:
        try:
            fh, name = _open_new(folder, "lamps.json")
            with fh:
                result["lamps_json_written"], result["lamps_json"] = True, name
                json.dump(result, fh, indent=1)
        except OSError as exc:
            result["lamps_json_written"] = False
            result["lamps_json_why"] = _why(exc)
    return result


def _open_new(folder, name):
    """(the file opened new, its name): name, else name_2, name_3, ... ("x": a file there is never written over)."""
    from store import numbered
    for k in itertools.count(1):
        try:
            return open(os.path.join(folder, numbered(name, k)), "x", encoding="utf-8"), numbered(name, k)
        except FileExistsError:
            continue


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("folder")
    ap.add_argument("--help-round", type=int, choices=(0, 1), default=0)
    ap.add_argument("--planned", type=float, default=0.0)
    ap.add_argument("--stand-in", action="store_true")
    ap.add_argument("--helper-gone", default="", help="why the EMG helper was gone (the program says it)")
    args = ap.parse_args(argv)
    result = check_round(args.folder, bool(args.help_round), args.planned, args.stand_in, args.helper_gone)
    print(json.dumps(result))
    return 0


if __name__ == "__main__":
    sys.exit(main())
