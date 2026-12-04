#!/usr/bin/env python
"""
sync_align.py - align a Porti7 recording and a HapticMaster pot1 recording to the Pico PRBS, offline.

Version 0 (2026-09-15, written against the first three-way recording sync_test_2).

Inputs (all three written on the same laptop):
  --prbs  recordings/<stamp>_<name>_prbs.csv      from prbs_serial_logger.py  (t_pc, t_dev, prbs_tick, prbs_level, ...)
  --emg   recordings/<stamp>_<name>/              from emg_record.py          (recording.csv, chunks.csv, metadata.json)
  --hm    recordings/<stamp>_<name>_hmpot.csv     from hm_pot_record.py       (t_pc, t_perf, pot1dir)
          or a run_controller.py trial CSV (needs the pot1 column and t_start_pc in its header, 2026-09-16)

Method (see DIGITAL_PIPELINE_PLAN.md section 4):
  1. Regenerate the PRBS-15 (seed 0x7ACE, taps 14/13) and check it against the logged (tick, level) pairs.
  2. Rising edges of the pattern on each recorder are matched to rising-edge chips of the PRBS. The
     coarse offset comes from PC timestamps (a scan over +-2 s), the fine alignment from the edges alone.
  3. A straight line  local_time = a + b * chip  is fitted per recorder; the residual (rms, max) is the
     alignment quality, the slope gives the recorder's clock rate relative to the Pico crystal.
  4. Cross-check: the median PC-arrival latency of each recorder relative to the Pico log.

Only rising edges are used: on the HM the input rises in ~5 ms but decays with tau ~16-28 ms.

Output: a JSON next to the HM file (<hm>_sync.json) and a printed summary. Raw files are never touched.
"""
from __future__ import annotations

import argparse
import csv
import json
import os
import sys

import numpy as np

SEED = 0x7ACE


def prbs15(n, seed=SEED):
    out = np.empty(n, dtype=np.int8)
    s = seed
    for i in range(n):
        b14 = (s >> 14) & 1
        b13 = (s >> 13) & 1
        nb = b14 ^ b13
        s = ((s << 1) | nb) & 0x7FFF
        out[i] = nb
    return out


def read_prbs_log(path):
    t_pc, t_dev, tick, level = [], [], [], []
    chip_hz = None
    with open(path) as f:
        r = csv.reader(f)
        hdr = next(r)
        for row in r:
            if not row or row[0].startswith("#"):
                continue
            t_pc.append(float(row[0])); t_dev.append(float(row[1]))
            tick.append(int(row[2])); level.append(int(row[3]))
    return np.array(t_pc), np.array(t_dev), np.array(tick), np.array(level)


def read_emg(folder):
    meta = json.load(open(os.path.join(folder, "metadata.json")))
    fs = float(meta.get("actual_rate_hz") or meta.get("requested_rate_hz"))
    trig_idx = meta.get("trigger_channel_index")
    hdr = open(os.path.join(folder, "recording.csv")).readline().strip().split(",")
    # trigger column: the one whose name starts with ch<trig_idx>_
    col = None
    for i, name in enumerate(hdr):
        if name.startswith(f"ch{trig_idx}_"):
            col = i
    if col is None:
        raise SystemExit(f"trigger column ch{trig_idx}_ not found in recording.csv")
    raw = np.loadtxt(os.path.join(folder, "recording.csv"), delimiter=",", skiprows=1, usecols=[col])
    raw = np.nan_to_num(raw).astype(np.int64)
    # pick the bit with the most transitions (Bas Wingen's method)
    best_bit, best_tr = None, 0
    for bit in range(16):
        b = (raw >> bit) & 1
        tr = int(np.abs(np.diff(b)).sum())
        if tr > best_tr:
            best_bit, best_tr = bit, tr
    bits = ((raw >> best_bit) & 1).astype(np.int8)
    chunks = np.loadtxt(os.path.join(folder, "chunks.csv"), delimiter=",", skiprows=1)
    return meta, fs, hdr[col], best_bit, best_tr, bits, chunks


def read_hm(path):
    """Two HM file types: hm_pot_record.py (t_pc, t_perf, pot1dir) or a run_controller.py trial CSV
    (# key: value header, then columns incl. time_s and pot1; t_start_pc in the header)."""
    t_pc, t_perf, v = [], [], []
    hdr_meta = {}
    with open(path) as f:
        for line in f:
            if line.startswith("#"):
                k, _, val = line[1:].partition(":")
                hdr_meta[k.strip()] = val.strip()
                continue
            cols = line.strip().split(",")
            if cols[0] == "t_pc":                       # hm_pot_record format
                fmt = "probe"; continue
            if cols[0] == "time_s":                     # run_controller format
                fmt = "controller"
                i_t = cols.index("time_s"); i_p = cols.index("pot1")
                t0 = float(hdr_meta["t_start_pc"])
                continue
            if fmt == "probe":
                a, b, c = cols[:3]
                t_pc.append(float(a)); t_perf.append(float(b)); v.append(float(c))
            else:
                ts = float(cols[i_t]); pv = cols[i_p]
                if pv in ("", "nan"):
                    continue
                t_pc.append(t0 + ts); t_perf.append(ts); v.append(float(pv))
    return hdr_meta, np.array(t_pc), np.array(t_perf), np.array(v)


def rising_edges_from_bits(bits):
    """Indices n where bits[n-1] == 0 and bits[n] == 1 (edge placed at n - 0.5)."""
    d = np.diff(bits.astype(np.int8))
    return np.flatnonzero(d == 1) + 1


def rising_edges_analog(t, v, lo, hi):
    """Threshold crossing times (interpolated) at the midpoint, upward."""
    th = 0.5 * (lo + hi)
    above = v > th
    idx = np.flatnonzero((~above[:-1]) & above[1:]) + 1
    # linear interpolation between sample idx-1 and idx
    t0, t1 = t[idx - 1], t[idx]
    v0, v1 = v[idx - 1], v[idx]
    frac = (th - v0) / np.where(v1 - v0 == 0, 1e-9, v1 - v0)
    return t0 + frac * (t1 - t0)


def match_edges(edge_pc, chip_pc, chip_ids, scan=2.0, step=0.005, tol=0.02):
    """Find the PC-time offset that matches the most recorder edges to PRBS rising chips, then return pairs."""
    chip_pc = np.asarray(chip_pc)
    best = (-1, 0.0)
    for off in np.arange(-scan, scan + step, step):
        j = np.searchsorted(chip_pc, edge_pc + off)
        j = np.clip(j, 1, len(chip_pc) - 1)
        d = np.minimum(np.abs(chip_pc[j] - (edge_pc + off)), np.abs(chip_pc[j - 1] - (edge_pc + off)))
        n = int((d < tol).sum())
        if n > best[0]:
            best = (n, off)
    n_best, off = best
    j = np.searchsorted(chip_pc, edge_pc + off)
    j = np.clip(j, 1, len(chip_pc) - 1)
    dj = np.abs(chip_pc[j] - (edge_pc + off)); djm = np.abs(chip_pc[j - 1] - (edge_pc + off))
    pick = np.where(dj < djm, j, j - 1)
    d = np.minimum(dj, djm)
    ok = d < tol
    return off, n_best, chip_ids[pick[ok]], np.flatnonzero(ok)


def robust_line(x, y):
    """Least squares with one pass of 3-sigma rejection. Returns a, b, residuals, mask."""
    x = np.asarray(x, float); y = np.asarray(y, float)
    mask = np.ones(len(x), bool)
    for _ in range(3):
        A = np.vstack([np.ones(mask.sum()), x[mask]]).T
        (a, b), *_ = np.linalg.lstsq(A, y[mask], rcond=None)
        r = y - (a + b * x)
        s = r[mask].std()
        new = np.abs(r) < max(3 * s, 1e-9)
        if new.sum() == mask.sum():
            break
        mask = new
    return a, b, r, mask


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--prbs", required=True)
    ap.add_argument("--emg", required=True, help="folder from emg_record.py")
    ap.add_argument("--hm", required=True, help="hm_pot_record.py CSV")
    ap.add_argument("--chip-hz", type=float, default=None, help="override the chip rate (default: from the PRBS log spacing)")
    args = ap.parse_args()

    # ---- 1. PRBS log and regenerated sequence
    t_pc_p, t_dev_p, tick, level = read_prbs_log(args.prbs)
    chip_hz = args.chip_hz or round(1.0 / np.median(np.diff(t_dev_p)) * 1e6)
    seq = prbs15(int(tick.max()) + 2)
    for shift in (1, 0):
        if np.array_equal(seq[tick - shift], level):
            break
    else:
        raise SystemExit("logged levels do not match the regenerated PRBS-15; wrong seed or taps?")
    # rising-edge chips: chip k is a rising edge if seq[k-1-shift]==0 and seq[k-shift]==1
    lv = seq[tick - shift]
    rise_mask = np.concatenate([[False], (lv[1:] == 1) & (lv[:-1] == 0)])
    rise_tick = tick[rise_mask]
    rise_pc = t_pc_p[rise_mask]
    print(f"PRBS log: {len(tick)} chips, chip rate {chip_hz:.0f}/s, ticks {tick.min()}..{tick.max()}, "
          f"levels match regenerated sequence (shift {shift}), rising-edge chips: {len(rise_tick)}")
    print(f"  PC window {t_pc_p[0]:.3f} .. {t_pc_p[-1]:.3f}")

    # ---- 2. EMG
    meta, fs, trig_name, bit, ntr, bits, chunks = read_emg(args.emg)
    n_emg = len(bits)
    t0_emg = float(meta["start_time_pc"])
    # PC time per sample from the chunk stamps (last sample of each chunk stamped at arrival)
    first_idx, n_s, t_chunk = chunks[:, 0], chunks[:, 1], chunks[:, 2]
    last_idx = first_idx + n_s - 1
    emg_rise = rising_edges_from_bits(bits) - 0.5           # in samples
    emg_rise_pc = np.interp(emg_rise, last_idx, t_chunk)    # coarse PC time
    print(f"EMG: {n_emg} samples at {fs:.1f} Hz, trigger column {trig_name} bit {bit} ({ntr} transitions), "
          f"rising edges {len(emg_rise)}; PC window {t_chunk[0]:.3f} .. {t_chunk[-1]:.3f}")
    off_e, n_e, chips_e, sel_e = match_edges(emg_rise_pc, rise_pc, rise_tick)
    a_e, b_e, r_e, m_e = robust_line(chips_e, emg_rise[sel_e])
    res_e_ms = r_e[m_e] / fs * 1e3
    fs_vs_pico = b_e * chip_hz
    lat_e = np.median(emg_rise_pc[sel_e] - rise_pc[np.searchsorted(rise_tick, chips_e)])
    print(f"  matched {n_e}/{len(emg_rise)} edges at coarse offset {off_e*1e3:+.0f} ms; fit sample = {a_e:.2f} + {b_e:.5f} * chip")
    print(f"  residual rms {res_e_ms.std():.3f} ms, max {np.abs(res_e_ms).max():.3f} ms ({m_e.sum()} edges kept)")
    print(f"  EMG rate vs Pico crystal: {fs_vs_pico:.4f} Hz  (nominal {fs:.1f}, {1e6*(fs_vs_pico/fs-1):+.0f} ppm)")
    print(f"  EMG PC-arrival latency vs Pico log (median): {lat_e*1e3:+.1f} ms")

    # ---- 3. HM
    hmeta, t_pc_h, t_perf_h, v = read_hm(args.hm)
    lo, hi = np.percentile(v, 1), np.percentile(v, 99)
    hm_rise_perf = rising_edges_analog(t_perf_h, v, lo, hi)
    hm_rise_pc = np.interp(hm_rise_perf, t_perf_h, t_pc_h)
    print(f"HM: {len(v)} samples, {len(v)/(t_perf_h[-1]-t_perf_h[0]):.0f} Hz, levels {lo:.3f}/{hi:.3f} rad, rising edges {len(hm_rise_perf)}; "
          f"PC window {t_pc_h[0]:.3f} .. {t_pc_h[-1]:.3f}")
    off_h, n_h, chips_h, sel_h = match_edges(hm_rise_pc, rise_pc, rise_tick)
    a_h, b_h, r_h, m_h = robust_line(chips_h, hm_rise_perf[sel_h])
    res_h_ms = r_h[m_h] * 1e3
    lat_h = np.median(hm_rise_pc[sel_h] - rise_pc[np.searchsorted(rise_tick, chips_h)])
    print(f"  matched {n_h}/{len(hm_rise_perf)} edges at coarse offset {off_h*1e3:+.0f} ms; fit t_perf = {a_h:.4f} + {b_h:.7f} * chip")
    print(f"  residual rms {res_h_ms.std():.3f} ms, max {np.abs(res_h_ms).max():.3f} ms ({m_h.sum()} edges kept)")
    print(f"  chip period seen by the PC clock: {b_h*1e3:.4f} ms (nominal {1e3/chip_hz:.4f}, {1e6*(b_h*chip_hz-1):+.0f} ppm)")
    print(f"  HM PC-arrival latency vs Pico log (median): {lat_h*1e3:+.1f} ms  (edge time is the *read* time, includes the 5 ms rise)")

    # ---- 4. EMG <-> HM relation via the chip axis, checked against PC time
    # HM t_perf -> chip -> EMG sample.  Compare with PC-time based mapping at the overlap centre.
    c_mid = 0.5 * (max(chips_e.min(), chips_h.min()) + min(chips_e.max(), chips_h.max()))
    emg_sample_mid = a_e + b_e * c_mid
    hm_perf_mid = a_h + b_h * c_mid
    emg_pc_mid = np.interp(emg_sample_mid, last_idx, t_chunk)
    hm_pc_mid = np.interp(hm_perf_mid, t_perf_h, t_pc_h)
    print(f"cross-check at chip {c_mid:.0f}: PC time of that instant via EMG chunks {emg_pc_mid:.3f}, via HM stamps {hm_pc_mid:.3f}, "
          f"difference {1e3*(emg_pc_mid-hm_pc_mid):+.1f} ms (= relative USB/driver latency, not an alignment error)")

    out = {
        "prbs_log": os.path.abspath(args.prbs), "emg_folder": os.path.abspath(args.emg), "hm_file": os.path.abspath(args.hm),
        "chip_hz": float(chip_hz), "prbs_seed": SEED, "tick_shift": int(shift),
        "emg": {"fs_nominal": fs, "trigger_column": trig_name, "trigger_bit": int(bit), "edges_total": int(len(emg_rise)),
                "edges_matched": int(n_e), "edges_kept": int(m_e.sum()), "coarse_offset_s": float(off_e),
                "sample_at_chip0": float(a_e), "samples_per_chip": float(b_e), "fs_vs_pico_hz": float(fs_vs_pico),
                "residual_rms_ms": float(res_e_ms.std()), "residual_max_ms": float(np.abs(res_e_ms).max()),
                "pc_latency_median_s": float(lat_e)},
        "hm": {"edges_total": int(len(hm_rise_perf)), "edges_matched": int(n_h), "edges_kept": int(m_h.sum()),
               "coarse_offset_s": float(off_h), "t_perf_at_chip0": float(a_h), "seconds_per_chip": float(b_h),
               "levels": [float(lo), float(hi)], "residual_rms_ms": float(res_h_ms.std()),
               "residual_max_ms": float(np.abs(res_h_ms).max()), "pc_latency_median_s": float(lat_h)},
        "crosscheck": {"chip_mid": float(c_mid), "emg_pc_mid": float(emg_pc_mid), "hm_pc_mid": float(hm_pc_mid),
                       "pc_difference_ms": float(1e3 * (emg_pc_mid - hm_pc_mid))},
    }
    out_path = os.path.splitext(args.hm)[0] + "_sync.json"
    with open(out_path, "w") as f:
        json.dump(out, f, indent=2)
    print(f"written {out_path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
