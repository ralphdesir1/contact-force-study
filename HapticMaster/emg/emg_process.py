#!/usr/bin/env python
"""
emg_process.py - Porti7 recording -> bipolar EMG -> band-pass -> 500 ms RMS envelope -> %MVC -> trial metrics.

DIGITAL_PIPELINE_PLAN.md section 5. Offline, zero-phase. Raw recordings are only read, never written.

Usage (from HapticMaster/emg):
  .venv\\Scripts\\python.exe emg_process.py --emg recordings\\<stamp>_P00_COMBO4_t1 --mvc derived\\P00_mvc.json ^
        --sync ..\\experiments\\controller_<stamp>\\combo4_QualityGated_sphere_sync.json
  --mvc      JSON from mvc_reference.py. Without it the envelopes are in uV only and the %MVC columns are NaN.
  --sync     JSON from sync_align.py: chip-axis fits plus the HM trial CSV path (--hm overrides the path).
             Without it there is no HM time base: metrics cover the whole recording, contact metrics are absent.
  --muscles  comma-separated keys from emg_config (default: all; muscles whose channels are entirely NaN are skipped).
  --participant / --condition / --trial   override what is parsed from the folder name <stamp>_P00_COMBO4_t1.
  --out      output folder (default derived\\ next to this script); --no-summary skips the emg_summary.csv row.

Pipeline per muscle (emg_config.MUSCLES, pair = proximal minus distal unipolar input):
  1. bipolar difference; NaN samples (open input, overflow sentinel) linearly interpolated, count reported
  2. Butterworth band-pass 20-450 Hz order 4, sosfiltfilt (zero phase); optional 50 Hz notch (off by default)
  3. rectification is implicit in the RMS
  4. RMS in a sliding 500 ms window, one value every 10 ms, stamped at the window centre
  5. normalisation to %MVC
  6. metrics: mean %MVC, 95th percentile, fraction of time above 30 %MVC; over the HM trial window, over its
     contact phase (in_contact from the trial CSV, EMG samples mapped through the chip axis), over the
     non-contact phase, and over the entire EMG recording

Outputs in --out:
  <folder>_emg.csv     envelope at 100 Hz: t_emg_s, hm_time_s, in_contact, <M>_uV, <M>_pct_mvc per muscle
  <folder>_emg.json    metrics, warnings, provenance (files, sync residuals, config snapshot)
  emg_summary.csv      one row per muscle per trial appended (created with a header when missing)
"""
from __future__ import annotations

import argparse
import csv
import json
import os
import re
import sys
from datetime import datetime

import numpy as np
from scipy import signal

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)
import emg_config as cfg  # noqa: E402

DEFAULT_OUT = os.path.join(HERE, "derived")
NAME_RE = re.compile(r"^\d{8}_\d{6}_(P\d+)_([A-Za-z0-9]+)_t(\d+)$")

SUMMARY_COLUMNS = [
    "participant", "condition", "trial", "muscle", "emg_folder", "hm_file", "mvc_uv", "rest_rms_uv",
    "nan_count", "chunk_gaps", "n_env_trial", "contact_fraction",
    "contact_mean_pct", "contact_p95_pct", "contact_frac_above_thresh", "noncontact_mean_pct",
    "trial_mean_pct", "trial_p95_pct", "trial_frac_above_thresh",
    "trial_mean_uv", "contact_mean_uv", "sync_emg_rms_ms", "sync_hm_rms_ms", "processed_at",
]


# ----------------------------------------------------------------------------- reading

def read_recording(folder, channel_indices):
    """(meta, fs, sample_index, {idx: samples in uV}) reading only the requested channel columns."""
    with open(os.path.join(folder, "metadata.json")) as f:
        meta = json.load(f)
    fs = float(meta.get("actual_rate_hz") or meta.get("requested_rate_hz"))
    path = os.path.join(folder, "recording.csv")
    with open(path) as f:
        hdr = f.readline().strip().split(",")
    cols = {}
    for idx in channel_indices:
        matches = [i for i, name in enumerate(hdr) if name.startswith(f"ch{idx}_")]
        if not matches:
            raise KeyError(f"channel ch{idx}_ not found in {path}")
        cols[idx] = matches[0]
    usecols = [0] + [cols[i] for i in channel_indices]
    data = np.loadtxt(path, delimiter=",", skiprows=1, usecols=usecols, ndmin=2)
    sample_index = data[:, 0].astype(np.int64)
    chans = {idx: data[:, k + 1] for k, idx in enumerate(channel_indices)}
    return meta, fs, sample_index, chans


def chunk_gaps(folder):
    """Number of chunk boundaries where samples are missing (recorder drop check); None without chunks.csv."""
    path = os.path.join(folder, "chunks.csv")
    if not os.path.exists(path):
        return None
    ch = np.loadtxt(path, delimiter=",", skiprows=1, ndmin=2)
    if len(ch) < 2:
        return 0
    gaps = np.diff(ch[:, 0]) - ch[:-1, 1]
    return int((gaps != 0).sum())


def read_hm_contact(path):
    """time_s and in_contact (0/1) from a run_controller.py trial CSV ('# key: value' header lines)."""
    hdr_meta, t, c = {}, [], []
    i_t = i_c = None
    with open(path) as f:
        for row in csv.reader(f):
            if not row:
                continue
            if row[0].startswith("#"):
                k, _, v = row[0][1:].partition(":")
                if len(row) > 1:
                    v = v + "," + ",".join(row[1:])
                hdr_meta[k.strip()] = v.strip()
                continue
            if i_t is None:
                i_t = row.index("time_s")
                i_c = row.index("in_contact")
                continue
            t.append(float(row[i_t]))
            c.append(int(float(row[i_c])))
    if not t:
        raise ValueError(f"no data rows in {path}")
    return hdr_meta, np.asarray(t), np.asarray(c, dtype=np.int8)


def load_json_or_dict(x):
    if x is None or isinstance(x, dict):
        return x
    with open(x) as f:
        return json.load(f)


# ----------------------------------------------------------------------------- processing

def interpolate_nan(x):
    """Linear interpolation over NaN samples. Returns (filled copy, NaN count)."""
    x = np.asarray(x, dtype=np.float64).copy()
    bad = ~np.isfinite(x)
    n_bad = int(bad.sum())
    if n_bad == len(x):
        raise ValueError("channel is entirely NaN (open input?)")
    if n_bad:
        good = np.flatnonzero(~bad)
        x[bad] = np.interp(np.flatnonzero(bad), good, x[good])
    return x, n_bad


def bandpass(x, fs, edges=cfg.BANDPASS_HZ, order=cfg.FILTER_ORDER, notch_hz=cfg.NOTCH_HZ):
    """Zero-phase Butterworth band-pass (mean removed first), optional narrow band-stop at notch_hz."""
    sos = signal.butter(order, [edges[0], edges[1]], btype="bandpass", fs=fs, output="sos")
    y = signal.sosfiltfilt(sos, x - np.mean(x))
    if notch_hz:
        sos_n = signal.butter(2, [notch_hz - 1.0, notch_hz + 1.0], btype="bandstop", fs=fs, output="sos")
        y = signal.sosfiltfilt(sos_n, y)
    return y


def rms_envelope(x, fs, window_s=cfg.RMS_WINDOW_S, step_s=cfg.ENVELOPE_STEP_S):
    """Sliding-window RMS. Returns (window-centre positions in samples, RMS values)."""
    n_w = int(round(window_s * fs))
    n_s = max(1, int(round(step_s * fs)))
    if len(x) < n_w:
        raise ValueError(f"recording shorter than one RMS window ({len(x)} < {n_w} samples)")
    cs = np.concatenate([[0.0], np.cumsum(np.asarray(x, dtype=np.float64) ** 2)])
    starts = np.arange(0, len(x) - n_w + 1, n_s)
    rms = np.sqrt(np.maximum(cs[starts + n_w] - cs[starts], 0.0) / n_w)
    centres = starts + n_w / 2.0
    return centres, rms


def process_muscle(chans, fs, key):
    """Steps 1-4 for one muscle. chans maps channel index -> samples (uV)."""
    pos, neg, _ = cfg.MUSCLES[key]
    raw = chans[pos] - chans[neg]
    x, n_nan = interpolate_nan(raw)
    y = bandpass(x, fs)
    n_rest = max(1, int(cfg.REST_SECONDS * fs))
    rest_rms = float(np.sqrt(np.mean(y[:n_rest] ** 2)))
    centres, env = rms_envelope(y, fs)
    return {"key": key, "env_uv": env, "centre_sample": centres, "nan_count": n_nan,
            "rest_rms_uv": rest_rms, "dc_offset_uv": float(np.nanmean(raw))}


def parse_name(folder):
    """<stamp>_P00_COMBO4_t1 -> ('P00', 'COMBO4', 1); (None, None, None) if the name does not match."""
    m = NAME_RE.match(os.path.basename(os.path.normpath(folder)))
    if not m:
        return None, None, None
    return m.group(1), m.group(2), int(m.group(3))


def emg_sample_to_hm_time(sample, sync):
    """EMG sample position -> chip index -> HM time_s, using the two linear fits of sync_align.py."""
    chip = (np.asarray(sample, dtype=np.float64) - sync["emg"]["sample_at_chip0"]) / sync["emg"]["samples_per_chip"]
    return sync["hm"]["t_perf_at_chip0"] + sync["hm"]["seconds_per_chip"] * chip


def stats_pct(values, mask, thresh=cfg.FATIGUE_THRESHOLD_PCT):
    v = values[mask]
    v = v[np.isfinite(v)]
    if v.size == 0:
        return None
    return {"n": int(v.size), "mean_pct": float(v.mean()), "p95_pct": float(np.percentile(v, 95)),
            "max_pct": float(v.max()), "frac_above_thresh": float((v > thresh).mean())}


def stats_uv(values, mask):
    v = values[mask]
    v = v[np.isfinite(v)]
    if v.size == 0:
        return None
    return {"n": int(v.size), "mean_uv": float(v.mean()), "p95_uv": float(np.percentile(v, 95)),
            "max_uv": float(v.max())}


def _fmt(x, nd=1):
    return "   -  " if x is None else f"{x:6.{nd}f}"


# ----------------------------------------------------------------------------- trial

def process_trial(emg_folder, mvc=None, sync=None, hm=None, out_dir=None, muscles=None,
                  participant=None, condition=None, trial=None, append_summary=True, verbose=True):
    """Full pipeline for one recording. Returns the results dict that is also written as <folder>_emg.json."""
    emg_folder = os.path.normpath(emg_folder)
    out_dir = out_dir or DEFAULT_OUT
    os.makedirs(out_dir, exist_ok=True)
    mvc_d = load_json_or_dict(mvc)
    sync_d = load_json_or_dict(sync)
    log = print if verbose else (lambda *a, **k: None)
    warnings = []

    p, c, t = parse_name(emg_folder)
    participant = participant or p or (mvc_d or {}).get("participant") or "?"
    condition = condition or c or "?"
    trial = trial if trial is not None else t

    keys = list(muscles) if muscles else list(cfg.MUSCLES)
    idx = sorted({i for k in keys for i in cfg.MUSCLES[k][:2]})
    meta, fs, sample_index, chans = read_recording(emg_folder, idx)
    n_gaps = chunk_gaps(emg_folder)
    duration_s = len(sample_index) / fs
    log(f"{os.path.basename(emg_folder)}: {len(sample_index)} samples at {fs:.1f} Hz ({duration_s:.1f} s), "
        f"chunk gaps {n_gaps}, participant {participant}, condition {condition}, trial {trial}")
    if n_gaps:
        warnings.append(f"{n_gaps} chunk gaps in chunks.csv (dropped samples)")

    results = {}
    centre_abs = None
    for k in keys:
        try:
            r = process_muscle(chans, fs, k)
        except ValueError as exc:
            if muscles:
                raise
            log(f"  {k}: skipped ({exc})")
            continue
        results[k] = r
        centre_abs = sample_index[0] + r["centre_sample"]
    if not results:
        raise SystemExit("no usable muscle channels in this recording")
    t_env = centre_abs / fs
    n_env = len(t_env)

    # ---- HM time base and contact phase through the chip axis
    hm_time = np.full(n_env, np.nan)
    in_contact = np.full(n_env, np.nan)
    hm_path, hm_meta = None, {}
    trial_window = None
    if sync_d is not None:
        hm_path = hm or sync_d.get("hm_file")
        if not hm_path or not os.path.exists(hm_path):
            raise FileNotFoundError(f"HM trial CSV not found: {hm_path!r} (pass --hm)")
        hm_meta, t_hm, c_hm = read_hm_contact(hm_path)
        hm_time = emg_sample_to_hm_time(centre_abs, sync_d)
        in_win = (hm_time >= t_hm[0]) & (hm_time <= t_hm[-1])
        if in_win.sum() == 0:
            raise SystemExit("EMG recording and HM trial do not overlap on the chip axis; wrong files?")
        j = np.searchsorted(t_hm, hm_time[in_win], side="right") - 1
        in_contact[in_win] = c_hm[np.clip(j, 0, len(t_hm) - 1)]
        trial_window = [float(t_hm[0]), float(t_hm[-1])]
        emg_cov = (in_win.sum() * cfg.ENVELOPE_STEP_S) / (t_hm[-1] - t_hm[0])
        log(f"  HM trial {os.path.basename(hm_path)}: {t_hm[-1]-t_hm[0]:.1f} s, EMG covers {100*emg_cov:.0f} % of it, "
            f"contact fraction {c_hm.mean():.2f} (HM rows)")
        if emg_cov < 0.95:
            warnings.append(f"EMG covers only {100*emg_cov:.0f} % of the HM trial window")
    else:
        in_win = np.ones(n_env, dtype=bool)
    contact = in_win & (in_contact == 1)
    noncontact = in_win & (in_contact == 0)
    contact_fraction = float(contact.sum() / in_win.sum()) if sync_d is not None else None
    all_mask = np.ones(n_env, dtype=bool)

    # ---- normalise and score
    log(f"  {'muscle':6s} {'MVC uV':>7s} {'rest uV':>8s} {'NaN':>5s} | trial mean/p95/>30%   | contact mean/p95/>30%  | noncontact mean")
    for k, r in results.items():
        mvc_uv = None
        if mvc_d and k in mvc_d.get("muscles", {}):
            mvc_uv = float(mvc_d["muscles"][k]["mvc_uv"])
        elif mvc_d is not None:
            warnings.append(f"{k}: no MVC reference in the MVC file")
        pct = r["env_uv"] / mvc_uv * 100.0 if mvc_uv else np.full(n_env, np.nan)
        r["pct"] = pct
        r["mvc_uv"] = mvc_uv
        r["trial"] = stats_pct(pct, in_win)
        r["contact"] = stats_pct(pct, contact) if sync_d is not None else None
        r["noncontact"] = stats_pct(pct, noncontact) if sync_d is not None else None
        r["recording"] = stats_pct(pct, all_mask)
        r["trial_uv"] = stats_uv(r["env_uv"], in_win)
        r["contact_uv"] = stats_uv(r["env_uv"], contact) if sync_d is not None else None
        r["recording_uv"] = stats_uv(r["env_uv"], all_mask)
        if r["rest_rms_uv"] > cfg.REST_FLOOR_WARN_UV:
            warnings.append(f"{k}: resting RMS {r['rest_rms_uv']:.1f} uV in the first second (check the electrode)")
        if r["nan_count"]:
            warnings.append(f"{k}: {r['nan_count']} NaN samples interpolated")
        tr, co, nc = r["trial"], r["contact"], r["noncontact"]
        log(f"  {k:6s} {_fmt(mvc_uv, 0):>7s} {r['rest_rms_uv']:8.1f} {r['nan_count']:5d} | "
            f"{_fmt(tr and tr['mean_pct'])}/{_fmt(tr and tr['p95_pct'])}/{_fmt(tr and tr['frac_above_thresh'], 2)} | "
            f"{_fmt(co and co['mean_pct'])}/{_fmt(co and co['p95_pct'])}/{_fmt(co and co['frac_above_thresh'], 2)} | "
            f"{_fmt(nc and nc['mean_pct'])}   (uV trial mean {r['trial_uv']['mean_uv']:.1f})")
    for w in warnings:
        log(f"  WARNING: {w}")

    # ---- envelope CSV
    base = os.path.basename(emg_folder)
    out_csv = os.path.join(out_dir, base + "_emg.csv")
    cols = [t_env, hm_time, in_contact]
    names = ["t_emg_s", "hm_time_s", "in_contact"]
    fmts = ["%.4f", "%.4f", "%.0f"]
    for k, r in results.items():
        cols += [r["env_uv"], r["pct"]]
        names += [f"{k}_uV", f"{k}_pct_mvc"]
        fmts += ["%.3f", "%.3f"]
    with open(out_csv, "w") as f:
        f.write(",".join(names) + "\n")   # plain CSV, no comment line; provenance is in the JSON next to it
        np.savetxt(f, np.column_stack(cols), delimiter=",", fmt=fmts)

    # ---- JSON
    def strip(r):
        return {kk: vv for kk, vv in r.items() if kk not in ("env_uv", "pct", "centre_sample")}
    out = {
        "emg_folder": os.path.abspath(emg_folder), "hm_file": os.path.abspath(hm_path) if hm_path else None,
        "sync_file": os.path.abspath(sync) if isinstance(sync, str) else None,
        "mvc_file": os.path.abspath(mvc) if isinstance(mvc, str) else None,
        "participant": participant, "condition": condition, "trial": trial,
        "fs_hz": fs, "n_samples": int(len(sample_index)), "duration_s": duration_s, "chunk_gaps": n_gaps,
        "n_env": n_env, "envelope_step_s": cfg.ENVELOPE_STEP_S,
        "sync_emg_residual_rms_ms": (sync_d or {}).get("emg", {}).get("residual_rms_ms"),
        "sync_hm_residual_rms_ms": (sync_d or {}).get("hm", {}).get("residual_rms_ms"),
        "trial_window_hm_s": trial_window, "contact_fraction": contact_fraction,
        "hm_header": hm_meta, "muscles": {k: strip(r) for k, r in results.items()},
        "warnings": warnings, "config": cfg.config_snapshot(),
        "processed_at": datetime.now().isoformat(timespec="seconds"),
        "out_csv": out_csv,
    }
    out_json = os.path.join(out_dir, base + "_emg.json")
    with open(out_json, "w") as f:
        json.dump(out, f, indent=2)
    out["out_json"] = out_json

    # ---- summary rows
    if append_summary:
        path = os.path.join(out_dir, "emg_summary.csv")
        new = not os.path.exists(path)
        with open(path, "a", newline="") as f:
            w = csv.writer(f)
            if new:
                w.writerow(SUMMARY_COLUMNS)
            for k, r in results.items():
                tr, co, nc = r["trial"], r["contact"], r["noncontact"]
                row = {
                    "participant": participant, "condition": condition, "trial": trial, "muscle": k,
                    "emg_folder": base, "hm_file": os.path.basename(hm_path) if hm_path else "",
                    "mvc_uv": r["mvc_uv"], "rest_rms_uv": round(r["rest_rms_uv"], 2), "nan_count": r["nan_count"],
                    "chunk_gaps": n_gaps, "n_env_trial": tr["n"] if tr else 0,
                    "contact_fraction": contact_fraction,
                    "contact_mean_pct": co and co["mean_pct"], "contact_p95_pct": co and co["p95_pct"],
                    "contact_frac_above_thresh": co and co["frac_above_thresh"],
                    "noncontact_mean_pct": nc and nc["mean_pct"],
                    "trial_mean_pct": tr and tr["mean_pct"], "trial_p95_pct": tr and tr["p95_pct"],
                    "trial_frac_above_thresh": tr and tr["frac_above_thresh"],
                    "trial_mean_uv": r["trial_uv"] and r["trial_uv"]["mean_uv"],
                    "contact_mean_uv": r["contact_uv"] and r["contact_uv"]["mean_uv"],
                    "sync_emg_rms_ms": out["sync_emg_residual_rms_ms"], "sync_hm_rms_ms": out["sync_hm_residual_rms_ms"],
                    "processed_at": out["processed_at"],
                }
                w.writerow(["" if row[c] is None else (f"{row[c]:.4f}" if isinstance(row[c], float) else row[c])
                            for c in SUMMARY_COLUMNS])
        out["summary_csv"] = path
    log(f"  written {out_csv}\n  written {out_json}" + (f"\n  row(s) appended to {out['summary_csv']}" if append_summary else ""))
    return out


# ----------------------------------------------------------------------------- CLI

def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--emg", required=True, help="recording folder from emg_record.py")
    ap.add_argument("--mvc", default=None, help="<participant>_mvc.json from mvc_reference.py")
    ap.add_argument("--sync", default=None, help="<trial>_sync.json from sync_align.py")
    ap.add_argument("--hm", default=None, help="HM trial CSV (default: the path stored in the sync JSON)")
    ap.add_argument("--muscles", default="", help="comma-separated muscle keys (default: all in emg_config)")
    ap.add_argument("--participant", default=None)
    ap.add_argument("--condition", default=None)
    ap.add_argument("--trial", type=int, default=None)
    ap.add_argument("--out", default=DEFAULT_OUT, help="output folder")
    ap.add_argument("--no-summary", action="store_true", help="do not append to emg_summary.csv")
    args = ap.parse_args()
    muscles = [m.strip().upper() for m in args.muscles.split(",") if m.strip()] or None
    for m in muscles or []:
        if m not in cfg.MUSCLES:
            raise SystemExit(f"unknown muscle {m}; known: {', '.join(cfg.MUSCLES)}")
    process_trial(args.emg, mvc=args.mvc, sync=args.sync, hm=args.hm, out_dir=args.out, muscles=muscles,
                  participant=args.participant, condition=args.condition, trial=args.trial,
                  append_summary=not args.no_summary)
    return 0


if __name__ == "__main__":
    sys.exit(main())
