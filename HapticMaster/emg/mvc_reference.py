#!/usr/bin/env python
"""
mvc_reference.py - per-muscle MVC reference from the MVC recordings.

Protocol (FINAL_EXPERIMENT_PROTOCOL.md, MVC normalization): 3 x 3 s maximum voluntary contractions per muscle
against a fixed resistance, 60 s rest between attempts of one muscle, reference = the maximum 500 ms RMS
window across the attempts. Same pipeline steps 1-4 as emg_process.py, so trial envelopes are comparable.

Usage (from HapticMaster/emg):
  .venv\\Scripts\\python.exe mvc_reference.py --session recordings\\<stamp>_P07_MVC
      the study's way (session protocol, section 3): one recording for the whole MVC, made by mvc_guide.py, with its
      mvc_attempts.csv
  .venv\\Scripts\\python.exe mvc_reference.py --participant P00
      finds recordings\\<stamp>_P00_MVC_<MUSCLE>_<n> for every muscle key in emg_config
  .venv\\Scripts\\python.exe mvc_reference.py --participant P00 --attempt AD=recordings\\<folder_1> ^
        --attempt AD=recordings\\<folder_2>
      explicit attempt folders (repeatable), for recordings that do not follow the naming; can be mixed with
      the automatic search

Output: derived\\<participant>_mvc.json and a printed table. The resting RMS of the first second of every
attempt is printed too, so a bad electrode (high noise floor) is caught before the trials start.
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

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)
import emg_config as cfg   # noqa: E402
import emg_process as ep   # noqa: E402

DEFAULT_RECORDINGS = os.path.join(HERE, "recordings")
MVC_RE = re.compile(r"^\d{8}_\d{6}_(P\d+)_MVC_([A-Za-z]+)_(\d+)$")


def mvc_attempt(folder, muscle):
    """Steps 1-4 on one attempt recording; returns the maximum 500 ms RMS window and the resting floor."""
    pos, neg, _ = cfg.MUSCLES[muscle]
    meta, fs, sample_index, chans = ep.read_recording(folder, [pos, neg])
    r = ep.process_muscle(chans, fs, muscle)
    i = int(np.argmax(r["env_uv"]))
    return {
        "folder": os.path.abspath(folder), "muscle": muscle, "fs_hz": fs,
        "duration_s": float(len(sample_index) / fs),
        "max_rms_uv": float(r["env_uv"][i]),
        "max_at_s": float((sample_index[0] + r["centre_sample"][i]) / fs),
        "rest_rms_uv": float(r["rest_rms_uv"]), "nan_count": int(r["nan_count"]),
        "dc_offset_uv": float(r["dc_offset_uv"]), "chunk_gaps": ep.chunk_gaps(folder),
    }


def find_attempts(recordings_root, participant):
    """{muscle: [folders]} for recordings named <stamp>_<participant>_MVC_<MUSCLE>_<n>."""
    found = {}
    if not os.path.isdir(recordings_root):
        return found
    for name in sorted(os.listdir(recordings_root)):
        m = MVC_RE.match(name)
        if not m or m.group(1) != participant:
            continue
        muscle = m.group(2).upper()
        if muscle not in cfg.MUSCLES:
            print(f"  note: {name} names a muscle not in emg_config, ignored")
            continue
        found.setdefault(muscle, []).append(os.path.join(recordings_root, name))
    return found


def build_reference(attempts_by_muscle, participant, out_dir=None, verbose=True):
    """Max over attempts per muscle; writes <out_dir>/<participant>_mvc.json and returns the dict."""
    out_dir = out_dir or ep.DEFAULT_OUT
    os.makedirs(out_dir, exist_ok=True)
    log = print if verbose else (lambda *a, **k: None)
    muscles, all_warnings = {}, []
    log(f"MVC reference for {participant}")
    log(f"  {'muscle':6s} {'attempt':>7s} {'max 500ms RMS uV':>17s} {'at s':>6s} {'rest uV':>8s} {'NaN':>5s}  folder")
    for muscle, folders in attempts_by_muscle.items():
        if muscle not in cfg.MUSCLES:
            raise KeyError(f"unknown muscle {muscle}; known: {', '.join(cfg.MUSCLES)}")
        atts = []
        for n, folder in enumerate(folders, 1):
            a = mvc_attempt(folder, muscle)
            atts.append(a)
            log(f"  {muscle:6s} {n:7d} {a['max_rms_uv']:17.1f} {a['max_at_s']:6.1f} {a['rest_rms_uv']:8.1f} {a['nan_count']:5d}  "
                f"{os.path.basename(folder)}")
        best = max(atts, key=lambda a: a["max_rms_uv"])
        warnings = []
        if len(atts) < cfg.MVC_ATTEMPTS_EXPECTED:
            warnings.append(f"{muscle}: {len(atts)} attempt(s), protocol expects {cfg.MVC_ATTEMPTS_EXPECTED}")
        rest_max = max(a["rest_rms_uv"] for a in atts)
        if rest_max > cfg.REST_FLOOR_WARN_UV:
            warnings.append(f"{muscle}: resting RMS up to {rest_max:.1f} uV (check the electrode)")
        peaks = [a["max_rms_uv"] for a in atts]
        if len(peaks) > 1 and max(peaks) / max(min(peaks), 1e-9) > 1.5:
            warnings.append(f"{muscle}: attempts differ by more than 1.5x ({min(peaks):.0f}-{max(peaks):.0f} uV), inconsistent effort?")
        if best["max_rms_uv"] < 3.0 * best["rest_rms_uv"]:
            warnings.append(f"{muscle}: best window only {best['max_rms_uv']/max(best['rest_rms_uv'],1e-9):.1f}x the resting floor, no clear contraction")
        for a in atts:
            if a["nan_count"]:
                warnings.append(f"{muscle}: {a['nan_count']} NaN samples in {os.path.basename(a['folder'])}")
            if a["chunk_gaps"]:
                warnings.append(f"{muscle}: {a['chunk_gaps']} chunk gaps in {os.path.basename(a['folder'])}")
        muscles[muscle] = {
            "name": cfg.MUSCLES[muscle][2], "channels": list(cfg.MUSCLES[muscle][:2]),
            "mvc_uv": best["max_rms_uv"], "from_attempt": best["folder"], "max_at_s": best["max_at_s"],
            "n_attempts": len(atts), "attempt_peaks_uv": peaks,
            "rest_rms_uv_min": min(a["rest_rms_uv"] for a in atts), "rest_rms_uv_max": rest_max,
            "attempts": atts, "warnings": warnings,
        }
        log(f"  {muscle:6s} -> MVC {best['max_rms_uv']:.1f} uV from {os.path.basename(best['folder'])}")
        all_warnings += warnings
    for w in all_warnings:
        log(f"  WARNING: {w}")
    out = {
        "participant": participant, "created": datetime.now().isoformat(timespec="seconds"),
        "rms_window_s": cfg.RMS_WINDOW_S, "config": cfg.config_snapshot(),
        "muscles": muscles, "warnings": all_warnings,
    }
    out_json = os.path.join(out_dir, f"{participant}_mvc.json")
    with open(out_json, "w") as f:
        json.dump(out, f, indent=2)
    out["out_json"] = out_json
    log(f"  written {out_json}")
    return out


def reference_from_session(folder, out_dir=None, verbose=True):
    """One recording for the whole MVC, with a line per attempt in mvc_attempts.csv (mvc_guide.py). For each muscle: the
    highest 500 ms RMS window inside any attempt, whichever test it came from, as Schwartz et al. 2017 take the maximum over
    all tests. Stopped attempts do not count. Writes <out_dir>/<participant>_mvc.json in the form emg_process.py reads."""
    out_dir = out_dir or ep.DEFAULT_OUT
    os.makedirs(out_dir, exist_ok=True)
    log = print if verbose else (lambda *a, **k: None)
    with open(os.path.join(folder, "mvc_attempts.csv"), newline="") as f:
        rows = [r for r in csv.DictReader(f) if r["answer"] != "stopped"]
    if not rows:
        raise SystemExit(f"no finished attempts in {folder}")
    participant = rows[0]["participant"]
    channels = sorted({i for m in cfg.MUSCLES.values() for i in m[:2]})
    meta, fs, sample_index, chans = ep.read_recording(folder, channels)
    gaps = ep.chunk_gaps(folder)
    muscles, all_warnings = {}, []
    log(f"MVC reference for {participant}, from one recording: {os.path.basename(os.path.normpath(folder))}")
    log(f"  {'muscle':6s} {'MVC uV':>8s}  {'from':>4s}  {'rest uV':>8s}  every attempt")
    for muscle in cfg.MUSCLES:
        r = ep.process_muscle(chans, fs, muscle)
        centres = r["centre_sample"] + sample_index[0]
        attempts = []
        for a in rows:
            inside = (centres >= int(a["start_sample"])) & (centres <= int(a["end_sample"]))
            if inside.any():
                attempts.append({"test": a["test"], "attempt": int(a["attempt"]), "answer": a["answer"],
                                 "for_this_muscle": a["muscle"] == muscle, "peak_uv": float(r["env_uv"][inside].max())})
        best = max(attempts, key=lambda a: a["peak_uv"])
        own = [a["peak_uv"] for a in attempts if a["for_this_muscle"]]
        warnings = []
        if r["rest_rms_uv"] > cfg.REST_FLOOR_WARN_UV:
            warnings.append(f"{muscle}: resting RMS {r['rest_rms_uv']:.1f} uV (check the electrode)")
        if own and max(own) / max(min(own), 1e-9) > 1.5:
            warnings.append(f"{muscle}: attempts differ by more than 1.5x ({min(own):.0f}-{max(own):.0f} uV), inconsistent effort?")
        if best["peak_uv"] < 3.0 * r["rest_rms_uv"]:
            warnings.append(f"{muscle}: best window only {best['peak_uv'] / max(r['rest_rms_uv'], 1e-9):.1f}x the resting floor, no clear contraction")
        if not best["for_this_muscle"]:
            warnings.append(f"{muscle}: the highest window came from test {best['test']}, another muscle's test")
        if r["nan_count"]:
            warnings.append(f"{muscle}: {r['nan_count']} NaN samples")
        if gaps:
            warnings.append(f"{muscle}: {gaps} chunk gaps")
        muscles[muscle] = {
            "name": cfg.MUSCLES[muscle][2], "channels": list(cfg.MUSCLES[muscle][:2]), "mvc_uv": best["peak_uv"],
            "from_test": best["test"], "from_attempt": best["attempt"], "n_attempts": len(own),
            "rest_rms_uv": r["rest_rms_uv"], "attempts": attempts, "warnings": warnings,
        }
        log(f"  {muscle:6s} {best['peak_uv']:8.1f}  {best['test']}{best['attempt']:>3d}  {r['rest_rms_uv']:8.1f}  "
            + " ".join(f"{a['test']}{a['attempt']}:{a['peak_uv']:.0f}" for a in attempts))
        all_warnings += warnings
    for w in all_warnings:
        log(f"  WARNING: {w}")
    out = {"participant": participant, "created": datetime.now().isoformat(timespec="seconds"), "folder": os.path.abspath(folder),
           "rms_window_s": cfg.RMS_WINDOW_S, "config": cfg.config_snapshot(), "muscles": muscles, "warnings": all_warnings}
    out_json = os.path.join(out_dir, f"{participant}_mvc.json")
    with open(out_json, "w") as f:
        json.dump(out, f, indent=2)
    out["out_json"] = out_json
    log(f"  written {out_json}")
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--session", metavar="FOLDER", help="one recording of the whole MVC, made by mvc_guide.py; nothing else is needed")
    ap.add_argument("--participant", help="participant code, e.g. P00")
    ap.add_argument("--recordings", default=DEFAULT_RECORDINGS, help="folder searched for <stamp>_<P>_MVC_<MUSCLE>_<n>")
    ap.add_argument("--attempt", action="append", default=[], metavar="MUSCLE=FOLDER",
                    help="explicit attempt folder (repeatable)")
    ap.add_argument("--out", default=ep.DEFAULT_OUT, help="output folder")
    args = ap.parse_args()
    if args.session:
        reference_from_session(args.session, out_dir=args.out)
        return 0
    if not args.participant:
        ap.error("give --session FOLDER, or --participant")
    attempts = find_attempts(args.recordings, args.participant)
    for item in args.attempt:
        muscle, _, folder = item.partition("=")
        muscle = muscle.strip().upper()
        if not folder or muscle not in cfg.MUSCLES:
            raise SystemExit(f"--attempt expects MUSCLE=FOLDER with MUSCLE in {', '.join(cfg.MUSCLES)}: {item!r}")
        attempts.setdefault(muscle, []).append(folder)
    if not attempts:
        raise SystemExit(f"no MVC recordings for {args.participant} in {args.recordings} and no --attempt given")
    missing = [m for m in cfg.MUSCLES if m not in attempts]
    if missing:
        print(f"  note: no attempts for {', '.join(missing)}")
    build_reference(attempts, args.participant, out_dir=args.out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
