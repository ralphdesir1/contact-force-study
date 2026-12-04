"""Plan 4.2 to 4.7 on made-up signals with a known answer: the clock, the cleaning, the guard time, the envelope, the
resting floor, the maximum with a lead fault, the strokes, the values that count and the numbers by place."""
import math
import os

import numpy as np
import pytest

import fake
from emgstudy import clean, clock, files, level, muscle, robot
from emgstudy import settings as S

FS = 2000.0


# ---- 4.3 cleaning -------------------------------------------------------------------------------------------------

def test_guard_time_value_and_definition():
    """T_g: after it the filter's answer to a 200 mV step is under 1 microvolt, on both sides; just inside it is not."""
    from scipy import signal
    tg = clean.guard_time(FS)
    assert tg == pytest.approx(0.2215, abs=0.002)
    n = int(40 * FS)
    x = np.zeros(n); x[n // 2:] = S.GUARD_STEP_UV
    y = np.abs(signal.sosfiltfilt(signal.butter(4, [20, 450], btype="bandpass", fs=FS, output="sos"), x))
    k = int(round(tg * FS))
    assert y[n // 2 + k + 1: n // 2 + 20000].max() < 1.0 and y[n // 2 - 20000: n // 2 - k - 1].max() < 1.0
    assert max(y[n // 2 + k - 4: n // 2 + k + 1].max(), y[n // 2 - k - 1: n // 2 - k + 4].max()) >= 1.0


def test_disturbed_samples_missing_and_out_of_range():
    pos, neg = np.full(1000, 500.0), np.full(1000, 480.0)
    pos[100] = np.nan
    neg[200:205] = 480.0 + 60_000.0            # more than 50 mV from the input's middle value
    pos[300] = 500.0 + 49_000.0                # inside 50 mV: not disturbed
    bad = clean.disturbed_samples(pos, neg)
    assert set(np.flatnonzero(bad)) == {100, 200, 201, 202, 203, 204}


def test_fill_and_mask_around_a_disturbed_sample():
    rng = np.random.default_rng(0)
    n = int(6 * FS)
    sig = 50.0 * fake.band_noise(n, rng)
    pos, neg = 500.0 + sig / 2, 500.0 - sig / 2
    pos[6000:6010] = 190_000.0
    c = clean.clean_pair(pos, neg, FS)
    k = int(math.ceil(clean.guard_time(FS) * FS))
    masked = np.flatnonzero(~np.isfinite(c["v"]))
    assert c["disturbed"] == 10 and masked[0] == 6000 - k and masked[-1] == 6009 + k
    # outside the mask the cleaned signal is the clean one, to under a microvolt (the spike has died away)
    clean_only = clean.bandpass(sig, FS)
    far = np.r_[1000:6000 - k - 1, 6010 + k + 1:n - 1000]
    assert np.max(np.abs(c["v"][far] - clean_only[far])) < 1.0
    # filling alone, without the mask, leaves a spike: that is why the plan masks
    assert np.nanmax(np.abs(clean.bandpass(c["raw"], FS)[6000 - 50:6060] - clean_only[6000 - 50:6060])) > 5.0


def test_widen():
    bad = np.zeros(20, bool); bad[[5, 15]] = True
    assert list(np.flatnonzero(clean.widen(bad, 2))) == [3, 4, 5, 6, 7, 13, 14, 15, 16, 17]
    assert not clean.widen(np.zeros(5, bool), 3).any()


def test_envelope_of_a_sine_and_masked_windows():
    t = np.arange(int(4 * FS)) / FS
    v = 100.0 * np.sqrt(2) * np.sin(2 * np.pi * 100 * t)
    centres, env = clean.envelope(v, FS)
    assert env == pytest.approx(100.0, rel=1e-3)                    # the size of a sine of 141 is 100
    assert centres[0] == 500 and centres[1] - centres[0] == 20      # the window's middle; one value every 10 ms
    v2 = v.copy(); v2[4000] = np.nan
    _c, env2 = clean.envelope(v2, FS)
    bad = np.flatnonzero(~np.isfinite(env2))
    assert len(bad) == 50 and centres[bad[0]] >= 4000 - 500 and centres[bad[-1]] <= 4000 + 500      # every window that holds it


def test_tugs_are_counted():
    rng = np.random.default_rng(1)
    n = int(10 * FS)
    raw = 5.0 * rng.standard_normal(n)
    raw[8000:] += 400.0                         # the offset steps by 400 microvolt
    raw[14000:] -= 200.0                        # a step under the line
    inside = np.zeros(n, bool); inside[7000:9000] = True
    assert clean.count_tugs(raw, FS, inside) == (1, 1)
    assert clean.count_tugs(raw, FS, ~inside) == (1, 0)
    assert clean.count_tugs(5.0 * rng.standard_normal(n), FS) == (0, 0)


# ---- 4.4 the floor, 4.5 the maximum -------------------------------------------------------------------------------

def test_own_part_and_percent():
    env = np.array([5.0, 3.0, 2.0, np.nan])
    own = level.own_part(env, 3.0)
    assert own[0] == pytest.approx(4.0) and own[1] == 0.0 and own[2] == 0.0 and np.isnan(own[3])
    assert level.percent_of_maximum(np.array([5.0]), 3.0, 200.0)[0] == pytest.approx(2.0)
    assert np.isnan(level.percent_of_maximum(np.array([5.0]), 3.0, None)[0])


def test_known_resting_floor_is_found():
    rng = np.random.default_rng(2)
    floors = []
    for _ in range(9):
        v = 2.5 * fake.band_noise(int(6 * FS), rng)
        v[2000:6000] += 30.0 * fake.band_noise(4000, rng)           # the person moves for 2 s: not the floor
        floors.append(level.pause_floor(clean.bandpass(v, FS), FS))
    assert level.session_floor(floors) == pytest.approx(2.5, rel=0.08)      # the lowest 1 s window sits a little under the true size
    assert level.session_floor(floors) < 2.5
    assert level.pause_floor(np.zeros(int(3 * FS)), FS) is None             # a flat input gives no floor
    assert level.session_floor([None, None]) is None


def test_maximum_with_a_lead_fault(tmp_path):
    """4.5: the attempt with a lead fault is not used for that muscle and stays usable for the others; the maximum may
    come from any test."""
    rng = np.random.default_rng(3)
    rows = fake.write_mvc(str(tmp_path / "20260101_090000_T01_MVC"), "T01", rng, fault_attempt=("D", 1))
    emg = files.read_emg(str(tmp_path / "20260101_090000_T01_MVC"))
    attempts = files.read_csv_rows(str(tmp_path / "20260101_090000_T01_MVC" / "mvc_attempts.csv"))
    assert len(attempts) == 12
    out = {}
    for m, (p, q) in S.MUSCLES.items():
        c = clean.clean_pair(emg["ch"][p], emg["ch"][q], emg["fs"])
        out[m] = level.attempt_peaks(c["v"], emg["fs"], float(emg["sample_index"][0]), attempts)
    not_used = [(p["test"], p["attempt"]) for p in out["deltoid"] if not p["used"]]
    assert not_used == [("D", 1)] and all(p["used"] for p in out["triceps"]) and all(p["used"] for p in out["biceps"])
    for m in S.MUSCLES:
        mx, best = level.maximum(out[m])
        # the highest of many noisy 500 ms windows sits a little above the planted size (the plan says so in 4.5)
        assert fake.MVC_UV[m] < mx < 1.15 * fake.MVC_UV[m]
    assert level.maximum(out["deltoid"])[1]["test"] == "A" and level.maximum(out["deltoid"])[1]["attempt"] == 2
    # without the rule the faulty attempt would give a maximum many times too high
    raw = clean.bandpass(clean.fill_line(emg["ch"][0] - emg["ch"][1], clean.disturbed_samples(emg["ch"][0], emg["ch"][1])), FS)
    assert clean.envelope(raw, FS)[1].max() > 1.5 * fake.MVC_UV["deltoid"]
    # 9.8 e: own test only; the mean of the attempts of the test with the highest attempt
    assert level.maximum_own_test(out["biceps"], "biceps") == pytest.approx(level.maximum(out["biceps"])[0])
    assert level.maximum_mean_of_test(out["deltoid"]) == pytest.approx(fake.MVC_UV["deltoid"] * (1 + 0.85 + 0.85) / 3, rel=0.12)
    stopped = [dict(a, answer="stopped") for a in attempts]
    assert level.attempt_peaks(c["v"], emg["fs"], 0.0, stopped) == []


def test_maximum_own_test_keeps_main_when_own_test_is_empty():
    peaks = [{"test": "A", "attempt": 1, "used": True, "peak_uv": 900.0}, {"test": "D", "attempt": 1, "used": False, "peak_uv": None}]
    assert level.maximum_own_test(peaks, "triceps") == 900.0
    assert level.maximum([{"test": "A", "attempt": 1, "used": False, "peak_uv": None}]) == (None, None)


# ---- 4.2 the clock ------------------------------------------------------------------------------------------------

@pytest.fixture(scope="module")
def one_round(tmp_path_factory):
    rng = np.random.default_rng(7)
    folder = str(tmp_path_factory.mktemp("round") / "T01_08_main_off_a1")
    cols, facts = fake.robot_table(False, rng=rng)
    levels = fake.activity_profile(cols, {"deltoid": 100.0, "biceps": 50.0, "triceps": 12.0})
    planted = fake.write_round(folder, cols, levels, fake.header("T01", "T01_08_main_off_a1", "main", False, 0.0), rng,
                               emg_offset=0.731, emg_rate=1.00003)
    return folder, cols, planted


def test_known_clock_offset_and_rate(one_round):
    folder, cols, planted = one_round
    tab = files.read_robot(os.path.join(folder, "samples.csv"))
    emg = files.read_emg(os.path.join(folder, "emg"))
    fit = clock.fit(files.read_prbs(os.path.join(folder, "sync_prbs.csv")), emg, tab["time_s"], tab["pot1"],
                    float(tab["meta"]["t_start_pc"]))
    assert fit["emg"]["matched"] == fit["emg"]["steps"] >= S.SYNC_MIN_EDGES and fit["robot"]["matched"] >= S.SYNC_MIN_EDGES
    assert fit["emg"]["left_rms_ms"] < 0.2                                  # half a sample over root 12 is 0.144 ms
    # a muscle sample i was taken at robot time  -offset + i / (fs x rate); the 8.5 ms of the robot's input is taken off
    i = np.array([0.0, 10_000.0, 30_000.0])
    true_t = -planted["emg_offset"] + i / (FS * planted["emg_rate"])
    assert clock.emg_sample_to_robot_time(i, fit) == pytest.approx(true_t, abs=4e-4)
    # without taking the 8.5 ms off, every muscle sample would sit 8.5 ms too late on the robot's clock
    late = fit["robot"]["a"] + fit["robot"]["b"] * (i - fit["emg"]["a"]) / fit["emg"]["b"]
    assert np.mean(late - true_t) == pytest.approx(S.ROBOT_EDGE_DELAY_S, abs=4e-4)


def test_sync_fails_with_too_few_steps(one_round):
    folder, cols, planted = one_round
    tab = files.read_robot(os.path.join(folder, "samples.csv"))
    emg = files.read_emg(os.path.join(folder, "emg"))
    prbs = files.read_prbs(os.path.join(folder, "sync_prbs.csv"))
    dead = dict(emg, trigger=np.full(emg["n"], 2, dtype=np.int64))          # the trigger never moves
    with pytest.raises(clock.SyncFailure):
        clock.fit(prbs, dead, tab["time_s"], tab["pot1"], float(tab["meta"]["t_start_pc"]))
    wrong = dict(emg, trigger=np.where((np.arange(emg["n"]) // 97) % 2, 6, 2).astype(np.int64))   # steps, but not the pattern
    with pytest.raises(clock.SyncFailure):
        clock.fit(prbs, wrong, tab["time_s"], tab["pot1"], float(tab["meta"]["t_start_pc"]))


def test_pattern_and_steps():
    seq = clock.prbs15(40000)
    assert set(np.unique(seq)) == {0, 1}
    assert np.array_equal(seq[:7000], seq[32767:39767])                    # it repeats after 32767 steps
    bits = np.array([0, 0, 1, 1, 0, 1], np.int8)
    assert list(clock.steps_up_bits(bits)) == [1.5, 4.5]
    t = np.array([0.0, 1.0, 2.0, 3.0]); v = np.array([0.0, 0.0, 1.0, 1.0])
    times, lo, hi = clock.steps_up_analog(t, v)
    assert times == pytest.approx([1.5], abs=0.02)
    assert list(clock.trigger_bit(np.array([2, 6, 2, 6, 6]))) == [0, 1, 0, 1, 1]


# ---- 4.6 the robot's side -----------------------------------------------------------------------------------------

def test_time_weights_capped_at_5_ms():
    w = robot.time_weights(np.array([0.0, 0.001, 0.003, 0.013, 0.014]))
    assert list(w) == pytest.approx([0.001, 0.002, 0.005, 0.001, 0.0])


def test_theta_and_true_quantities(one_round):
    folder, cols, planted = one_round
    d = robot.derive(files.read_robot(os.path.join(folder, "samples.csv")))
    side, ud = d["phase"] == 4, d["phase"] == 5
    assert d["theta"][side] == pytest.approx(-20.0, abs=1e-3)
    assert d["theta"][ud].min() == pytest.approx(-40.0, abs=0.05) and d["theta"][ud].max() == pytest.approx(30.0, abs=0.05)
    on = d["on_pipe"] & (side | ud)
    assert d["a"][on] == pytest.approx(15.0, abs=1e-3)                      # help off: the hand makes the whole press
    assert d["N"][on] == pytest.approx(15.0, abs=0.05)
    moving = on & (d["slide"] > 0.05)
    assert d["push"][moving] == pytest.approx(S.MU * 15.0, abs=0.02) and d["f_par"][moving] == pytest.approx(6.0, abs=0.02)


def test_strokes_and_turning_points(one_round):
    folder, cols, planted = one_round
    d = robot.derive(files.read_robot(os.path.join(folder, "samples.csv")))
    assert len(d["strokes"][4]["dirs"]) == 2 and list(d["strokes"][4]["dirs"]) == [1, -1]      # 4 s: there and back
    assert list(d["strokes"][5]["dirs"]) == [1, -1, 1, -1]                                      # 8 s: four strokes
    assert np.diff(d["strokes"][5]["turns"]) == pytest.approx(2.0, abs=0.03)                    # 2 s each
    for k in np.unique(d["stroke"][d["phase"] == 5]):
        one = d["stroke"] == k
        sign = d["direction"][one][0]
        inner = d["theta"][one][5:-5]                               # away from the turning points themselves
        assert np.all(sign * np.diff(inner) > 0)


def test_turning_points_ignore_small_wiggles():
    t = np.arange(0, 8, 0.002)
    x = -5 - 35 * np.cos(np.pi * t / 2) + 4 * np.sin(2 * np.pi * 3 * t)     # a 4 deg wiggle on the strokes
    turns, dirs = robot.turning_points(t, x, 0.0, 8.0, S.TURN_DEG)
    assert list(dirs) == [1, -1, 1, -1]


def test_weighted_shares_and_percentiles():
    w = np.array([1.0, 1.0, 2.0, 0.0]); x = np.array([1.0, 2.0, 3.0, 100.0]); base = np.ones(4, bool)
    assert robot.wshare(w, x >= 3, base) == pytest.approx(0.5) and robot.wmean(w, x, base) == pytest.approx(2.25)
    assert robot.wrms(w, x, base) == pytest.approx(math.sqrt((1 + 4 + 18) / 4))
    assert robot.wquantile(w, x, base, 0.5) == pytest.approx(2.5, abs=0.26)
    assert math.isnan(robot.wshare(w, x > 0, np.zeros(4, bool)))


# ---- 4.7 the values that count, and the places --------------------------------------------------------------------

def test_values_that_count_and_known_levels(one_round):
    folder, cols, planted = one_round
    tab = files.read_robot(os.path.join(folder, "samples.csv"))
    d = robot.derive(tab)
    emg = files.read_emg(os.path.join(folder, "emg"))
    fit = clock.fit(files.read_prbs(os.path.join(folder, "sync_prbs.csv")), emg, tab["time_s"], tab["pot1"], float(tab["meta"]["t_start_pc"]))
    c = clean.clean_all(emg)
    first = float(emg["sample_index"][0])
    centres, env = clean.envelope(c["deltoid"]["v"], FS)
    vals = muscle.envelope_values(centres + first, fit, d, (4, 5))
    assert len(vals["index"]) == pytest.approx((fake.T_SIDE + fake.T_UPDOWN) * 100, abs=3)      # one value every 10 ms of the strips
    assert vals["on_pipe"].all() and set(np.unique(vals["phase"])) == {4, 5}
    inner = ~vals["reached_out"]
    assert 0.9 < inner.mean() < 0.99                       # only the windows at the two ends of the strips reach outside
    # the mean of the values, with the floor removed, is the planted size of 100 microvolt
    own = level.own_part(env[vals["index"]][inner], fake.FLOOR_UV["deltoid"])
    assert own.mean() == pytest.approx(100.0, rel=0.04)
    flat, size = muscle.flat_pair(c["triceps"]["v"], first, fit, d)
    assert not flat and size == pytest.approx(math.hypot(12.0, 3.0), rel=0.06)
    assert muscle.flat_pair(np.zeros_like(c["triceps"]["v"]), first, fit, d)[0]


def test_place_numbers(one_round):
    folder, cols, planted = one_round
    tab = files.read_robot(os.path.join(folder, "samples.csv"))
    d = robot.derive(tab)
    emg = files.read_emg(os.path.join(folder, "emg"))
    fit = clock.fit(files.read_prbs(os.path.join(folder, "sync_prbs.csv")), emg, tab["time_s"], tab["pot1"], float(tab["meta"]["t_start_pc"]))
    v = clean.clean_all(emg)["biceps"]["v"]
    sums = muscle.place_sums(v, float(emg["sample_index"][0]), fit, d)
    seconds = {p: sum(n for _ss, n in cell.values()) / FS for p, cell in sums.items()}
    assert seconds["side"] == pytest.approx(fake.T_SIDE, abs=0.05)
    assert seconds["low"] == pytest.approx(0.408 * fake.T_UPDOWN, abs=0.1) and seconds["top"] == pytest.approx(0.408 * fake.T_UPDOWN, abs=0.1)
    assert seconds["middle"] == pytest.approx(0.184 * fake.T_UPDOWN, abs=0.1)
    for place in ("side", "low", "middle", "top", "window"):
        assert muscle.place_value(sums[place], FS, fake.FLOOR_UV["biceps"]) == pytest.approx(50.0, rel=0.08)
    # a direction with under 0.5 s is left out; with neither there is no value
    assert muscle.place_value({1: (100.0, 999), -1: (2500.0 * 1000, 1000)}, FS, 0.0) == pytest.approx(50.0)
    assert muscle.place_value({1: (100.0, 999), -1: (100.0, 999)}, FS, 0.0) is None
    assert muscle.place_value({1: (4.0 * 2000, 2000), -1: (16.0 * 2000, 2000)}, FS, 0.0) == pytest.approx(3.0)      # mean of up and down
