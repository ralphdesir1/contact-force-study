"""Plan section 5 and Annex A on made-up robot logs with a known answer: the dose, C1, C4, C2, C3, stability, and how
one person is judged."""
import math

import numpy as np
import pytest

from emgstudy import checks
from emgstudy import settings as S

DT = 0.001


def log(seconds=10.0, help_on=True):
    """A made-up robot log after robot.derive(): on the up-and-down strip, on the pipe, the help fully on, 15 N of
    contact, the guess 1 deg off, sliding at 10 cm/s, the hand pressing 6 N, the robot 9 N."""
    n = int(round(seconds / DT))
    one, zero = np.ones(n), np.zeros(n)
    d = {"t": np.arange(n) * DT, "w": np.full(n, DT), "phase": np.full(n, 5), "theta": zero - 10.0, "y": zero + S.PIPE_MIDDLE_Y,
         "on_pipe": np.ones(n, bool), "contact_N": one * 15, "N": one * 15, "speed": one * 0.10, "slide": one * 0.10,
         "a": one * 6.0, "push": one * 5.0, "f_par": one * 5.0, "e": one * 1.0, "c_err": one * 1.0, "P_out": one * 9.0,
         "p_h": one * 6.0, "p_r": one * 9.0, "f_d": one * 15.0, "v_theta": one * 0.10, "H": np.ones(n, bool),
         "whole": np.ones(n, bool), "v_y": zero.copy(), "n_z": zero, "stray_along": zero, "stroke_help": one, "holding": one.copy(),
         "after_trust": one.copy(), "guard": zero.copy(), "touch_used": one.copy(), "g": one.copy(), "help_k": one.copy(),
         "end_ramp": one.copy(), "g_wall": one.copy(), "stroke_on": one.copy(), "fade": one.copy(), "sigma_s": one * 0.3,
         "guard_fired": zero.copy(), "gap_ms": one, "read_ok": one.copy(), "weight_N": zero, "direction": np.ones(n, int),
         "stroke": np.zeros(n, int), "strokes": {5: {"turns": np.array([0.0, 2.0, 4.0, 6.0, 8.0, seconds]), "dirs": np.array([1, -1, 1, -1, 1])}}}
    d["w"][-1] = 0.0
    if not help_on:
        d["g"][:] = 0; d["holding"][:] = 0; d["H"][:] = False; d["P_out"][:] = 0; d["p_r"][:] = 0; d["stroke_on"][:] = 0
        d["a"][:] = 15.0; d["p_h"][:] = 15.0; d["push"][:] = 6.0; d["f_par"][:] = 6.0
    return d


def sl(a, b):
    return slice(int(round(a / DT)), int(round(b / DT)))


BASE = lambda d: np.ones(len(d["t"]), bool)


# ---- 5.1 the dose -------------------------------------------------------------------------------------------------

def test_dose_one_contact_costs_045_s():
    """Physics of the law: 150 ms of motion before trust, then 0.3 s of ramp. One contact in a 10 s round: 95.5 %."""
    d = log()
    d["help_k"][sl(0, 0.15)] = 0.0
    d["help_k"][sl(0.15, 0.45)] = np.linspace(0.0, 0.999, 300, endpoint=False) * 0.99 + 0.001
    d["H"][sl(0, 0.45)] = False
    r = checks.dose(d, True, BASE(d))
    assert r["dose"] == pytest.approx(0.955, abs=2e-4)
    assert r["dose_waiting"] == pytest.approx(0.015, abs=2e-4) and r["dose_ramping"] == pytest.approx(0.030, abs=2e-4)
    assert r["dose_cut"] == 0 and r["landings"] == 1 and r["cuts"] == 0
    assert sum(r["dose_" + k] for k in ("full", "cut", "stopped", "fenced", "ramping", "waiting", "not_seen")) == pytest.approx(1.0)


def test_dose_cut_fence_stop_and_second_landing():
    d = log()
    d["guard"][sl(2.0, 2.5)] = 1; d["help_k"][sl(2.0, 2.5)] = 0; d["H"][sl(2.0, 2.5)] = False          # a cut of 0.5 s
    d["g_wall"][sl(4.0, 4.2)] = 0.5; d["H"][sl(4.0, 4.2)] = False                                      # at a wall
    d["end_ramp"][sl(9.0, 10.0)] = 0.5; d["H"][sl(9.0, 10.0)] = False                                  # stopped
    d["on_pipe"][sl(6.0, 6.3)] = False; d["touch_used"][sl(6.0, 6.3)] = 0; d["H"][sl(6.0, 6.3)] = False  # off the pipe
    r = checks.dose(d, True, BASE(d))
    on_pipe = 10.0 - 0.3
    assert r["dose_cut"] == pytest.approx(0.5 / on_pipe, abs=3e-4) and r["dose_fenced"] == pytest.approx(0.2 / on_pipe, abs=3e-4)
    assert r["dose_stopped"] == pytest.approx(1.0 / on_pipe, abs=3e-4)
    assert r["dose"] == pytest.approx((on_pipe - 1.7) / on_pipe, abs=3e-4)
    assert r["landings"] == 2 and r["cuts"] == 1 and r["time_under_cut_s"] == pytest.approx(0.5, abs=2e-3)
    assert r["on_pipe_share"] == pytest.approx(0.97, abs=3e-4)


def test_dose_with_the_help_off_leaves_the_switch_out():
    d = log(help_on=False)
    assert checks.dose(d, False, BASE(d))["dose"] == pytest.approx(1.0)      # "would the help have been on"
    assert checks.dose(d, True, BASE(d))["dose"] == 0.0                      # scored as a help-on round it is never full


def test_a_cut_needs_trust_before_it():
    d = log()
    d["guard"][sl(2.0, 2.5)] = 1
    d["help_k"][sl(1.9, 2.5)] = 0             # no trust in the sample before the flag rises: nothing is cut
    assert checks.dose(d, True, BASE(d))["cuts"] == 0


# ---- 5.2 C1 -------------------------------------------------------------------------------------------------------

def c1_log():
    d = log()
    d["speed"][sl(0, 2.0)] = 0.02             # 2 s slow or still
    d["e"][sl(0, 1.8)] = 3.0
    d["e"][sl(1.8, 2.0)] = 6.0                # 0.2 s over 4.6 deg while slow: line 1 = 0.90
    d["e"][sl(2.0, 10.0)] = 1.2               # sliding
    d["c_err"][:] = 1.0
    d["P_out"][:] = 15.0
    d["guard"][sl(5.0, 5.5)] = 1              # a cut of 0.5 s while sliding
    return d


def test_c1_three_lines():
    d = c1_log()
    r = checks.guess(d, True, BASE(d))
    assert r["c1_line1"] == pytest.approx(0.90, abs=1e-3)
    assert r["c1_line2"] == pytest.approx(0.2, abs=1e-6)
    # the stray push 15 N x sin(6 deg) = 1.57 N passes 1.2 N for 0.2 s; the cut is a miss too: 1 - 0.7 / 10
    assert 15.0 * math.sin(math.radians(6.0)) > S.TOL_N > 15.0 * math.sin(math.radians(3.0))
    assert r["c1_line3"] == pytest.approx(0.93, abs=1e-3)
    assert r["c1_miss_cut"] == pytest.approx(0.05, abs=1e-3) and r["c1_miss_slow"] == pytest.approx(0.02, abs=1e-3)
    assert r["c1_miss_slide"] == 0.0
    assert r["c1_err_mid_slide"] == pytest.approx(1.2) and r["c1_err_mid_slow"] == pytest.approx(3.0, abs=0.01)
    assert r["c1_within_slide"] == pytest.approx(1.0) and r["c1_mean_P_out"] == pytest.approx(15.0)


def test_c1_stray_push_depends_on_the_robots_press():
    """The same 6 deg at 5 N of robot press is 0.52 N: under the line. The plan says so in 5.2."""
    d = c1_log()
    d["P_out"][:] = 5.0
    r = checks.guess(d, True, BASE(d))
    assert r["c1_line3"] == pytest.approx(0.95, abs=1e-3) and r["c1_miss_slow"] == 0.0


def test_c1_bands_under_1_s_give_no_result_and_set_A():
    d = c1_log()
    d["speed"][:] = 0.10
    d["speed"][sl(0, 0.9)] = 0.02             # only 0.9 s slow
    r = checks.guess(d, True, BASE(d))
    assert math.isnan(r["c1_line1"]) and math.isfinite(r["c1_line2"])
    d["after_trust"][:] = 0                   # no trust on this contact: no sample in the lines' set
    r = checks.guess(d, True, BASE(d))
    assert math.isnan(r["c1_line1"]) and math.isnan(r["c1_line2"]) and math.isnan(r["c1_line3"])


def test_c1_stops_are_counted_once_each():
    d = c1_log()
    d["speed"][sl(0, 0.5)] = 0.005; d["speed"][sl(1.7, 1.95)] = 0.005        # two stops; the second one passes 4.6 deg
    r = checks.guess(d, True, BASE(d))
    assert (r["c1_stops"], r["c1_stops_over"]) == (2, 1)


def test_c1_with_the_help_off_uses_contact_in_place_of_the_press():
    d = log(help_on=False)
    d["speed"][sl(0, 2.0)] = 0.02
    r = checks.guess(d, False, BASE(d))
    assert r["c1_line1"] == pytest.approx(1.0) and math.isnan(checks.guess(d, True, BASE(d))["c1_line1"])


# ---- 5.3 C4 -------------------------------------------------------------------------------------------------------

def c4_log():
    d = log()
    d["speed"][sl(0, 2.0)] = 0.01             # 2 s still (under 2 cm/s), 8 s sliding
    d["N"][sl(0, 0.4)] = 17.0                 # still: 0.4 s outside 1.2 N -> 0.80
    d["p_h"][sl(0, 0.4)] = -4.0               # ... while the hand pulls past 3 N
    d["N"][sl(3.0, 3.4)] = 13.0               # sliding: 0.4 s outside -> 0.95
    d["e"][sl(3.0, 3.4)] = 8.0                # ... while the guess is 8 deg off
    return d


def test_c4_two_bands_and_the_causes():
    d = c4_log()
    r = checks.contact(d, True, BASE(d))
    assert r["c4_still"] == pytest.approx(0.80, abs=1e-3) and r["c4_slide"] == pytest.approx(0.95, abs=1e-3)
    assert r["c4_miss_pull"] == pytest.approx(0.04, abs=1e-3) and r["c4_miss_guess"] == pytest.approx(0.04, abs=1e-3)
    assert r["c4_miss_curve"] == 0 and r["c4_miss_other"] == 0
    assert r["force_within"] == pytest.approx(0.92, abs=1e-3)
    assert r["force_err_size"] == pytest.approx(math.sqrt(0.08 * 4.0), abs=1e-3) and r["force_mean"] == pytest.approx(15.0, abs=1e-3)


def test_c4_only_while_the_robot_fills():
    d = c4_log()
    d["p_h"][sl(3.0, 3.4)] = 16.0             # the hand presses above 15 N there: the person sets the force
    r = checks.contact(d, True, BASE(d))
    assert r["c4_slide"] == pytest.approx(1.0) and r["c4_held_all"] == pytest.approx(0.92, abs=1e-3)
    assert "c4_slide" not in checks.contact(log(help_on=False), False, BASE(d))


def test_c4_the_curve_is_named_as_a_cause():
    d = log()
    d["v_theta"][sl(3.0, 3.4)] = 0.30         # the tool's own mass going round the bend: 3 kg x 0.09 / 0.2 = 1.35 N
    d["N"][sl(3.0, 3.4)] = 15.0 - 1.35
    r = checks.contact(d, True, BASE(d))
    assert r["c4_miss_curve"] == pytest.approx(0.04, abs=1e-3) and r["c4_miss_other"] == 0


def test_c4_screen_window_uses_the_force_without_the_damper():
    d = log()
    d["contact_N"][sl(0, 1.0)] = 11.0         # the screen's force leaves 12 to 18 N for 1 s; N (with the damper) does not
    r = checks.contact(d, True, BASE(d))
    assert r["force_window"] == pytest.approx(0.90, abs=1e-3) and r["force_within"] == pytest.approx(1.0)


# ---- 5.4 C2 -------------------------------------------------------------------------------------------------------

def test_c2_push_and_push_per_newton():
    on, off = log(), log(help_on=False)
    r_on, r_off = checks.stroke(on, True, BASE(on)), checks.stroke(off, False, BASE(off))
    assert r_off["c2_push"] == pytest.approx(6.0) and r_on["c2_push"] == pytest.approx(5.0)
    assert r_off["c2_per_newton"] == pytest.approx(0.40) and r_on["c2_per_newton"] == pytest.approx(1 / 3)
    assert r_off["c2_m"] == pytest.approx(0.40) and r_on["c2_m"] == pytest.approx(1 / 3)
    p = checks.person_checks([dict(r_on, dose=1.0)], [r_off])
    assert p["push_ratio"] == pytest.approx(5 / 6) and p["lines"]["c2"] is True and p["per_newton_ratio"] == pytest.approx(5 / 6)


def test_c2_per_newton_is_size_over_size():
    """With friction alone the number is 0.40 however the contact force varies (PLAN_GAPS 7)."""
    d = log(help_on=False)
    rng = np.random.default_rng(0)
    d["N"] = np.clip(rng.normal(15, 4, len(d["t"])), 0, None)
    d["N"][sl(0, 0.5)] = 0.0                  # even with moments of no contact force under the damper
    d["push"] = 0.4 * d["N"]
    assert checks.stroke(d, False, BASE(d))["c2_per_newton"] == pytest.approx(0.40)


def test_c2_m_weighs_the_two_directions_the_same():
    d = log(help_on=False)
    d["direction"][sl(0, 2.0)] = -1           # 2 s one way with a push of 4 N, 8 s the other way with 6 N
    d["f_par"][sl(0, 2.0)] = 4.0
    assert checks.stroke(d, False, BASE(d))["c2_m"] == pytest.approx((4 / 15 + 6 / 15) / 2)


# ---- 5.5 C3 -------------------------------------------------------------------------------------------------------

def test_c3_share_of_held_time_and_the_last_word():
    d = log()
    d["P_out"][sl(0, 4.0)] = 3.0              # the robot presses under 5 N for 4 of 10 s
    d["p_h"][sl(0, 1.0)] = 16.0; d["p_r"][sl(0, 1.0)] = 0.0     # the hand above 15 N for 1 s
    d["p_h"][sl(9.0, 9.5)] = -4.0; d["a"][sl(9.0, 9.5)] = -4.0  # a pull past 3 N for 0.5 s
    r = checks.who_presses(d, True, BASE(d))
    assert r["c3_h"] == pytest.approx(0.6, abs=1e-3) and r["c3_override"] == pytest.approx(0.1, abs=1e-3)
    assert r["c3_override_p_r_zero"] == pytest.approx(1.0) and r["c3_pull"] == pytest.approx(0.05, abs=1e-3)
    assert r["c3_press_below_zero"] == pytest.approx(0.05, abs=1e-3)
    assert r["hand_press"] == pytest.approx((9.5 * 6.0 - 0.5 * 4.0) / 10.0, abs=5e-3)


def test_uptake_signed_and_with_a_tool_weight():
    assert checks.uptake(6.0, 15.0) == pytest.approx(0.6)
    assert checks.uptake(18.0, 15.0) == pytest.approx(-0.2)           # a hand that presses harder with the help on
    assert checks.uptake(-1.5, 15.0) == pytest.approx(1.1)            # the arm hangs on the handle: above 1
    assert math.isnan(checks.uptake(6.0, 0.0))
    d = log()
    d["n_z"][:] = 0.5
    d["a"][:] = -6.25                         # the hand carries the tool: a + W n_z = -6.25 + 12.25 = 6
    assert checks.who_presses(d, True, BASE(d), weight_N=S.W_TOOL)["hand_press"] == pytest.approx(6.0)
    assert checks.who_presses(d, True, BASE(d), weight_N=S.W_TOOL)["hand_press_bare"] == pytest.approx(-6.25)


# ---- 5.6 stability, 5.5 motion ------------------------------------------------------------------------------------

def test_stability_guard_rule():
    d = log()
    d["sigma_s"][sl(1.0, 2.4)] = 2.0          # 1.4 s above 1.5 N: the rule does not fire
    r = checks.stability(d, BASE(d))
    assert not r["shake_would_fire"] and r["shake_share"] == pytest.approx(0.14, abs=1e-3)
    d["sigma_s"][sl(5.0, 6.6)] = 2.0          # 1.6 s without a break: it fires
    r = checks.stability(d, BASE(d))
    assert r["shake_would_fire"] and r["shake_longest_s"] == pytest.approx(1.6, abs=2e-3)


def test_motion_kept():
    d = log()
    d["y"][sl(0, 1.0)] = S.PIPE_MIDDLE_Y + 0.06       # 6 cm from the middle line for 1 s: 4 cm outside the strip
    r = checks.motion(d, BASE(d))
    assert r["off_strip_updown"] == pytest.approx(0.1, abs=1e-3) and r["dist_size_updown"] == pytest.approx(0.06 * math.sqrt(0.1), abs=1e-4)
    assert r["strokes_updown"] == 5 and r["stroke_time_updown"] == pytest.approx(2.0)
    assert r["strokes_side"] == 0


def test_free_job_motion():
    d = log()
    d["phase"][:] = 7
    n = len(d["t"])
    d["theta"] = np.linspace(-30.0, 29.9, n)          # the tool goes once around the pipe, 60 deg, at one place along it
    d["y"][:] = S.PIPE_MIDDLE_Y + 0.01
    d["v_y"] = np.zeros(n)
    r = checks.free_motion(d, np.ones(n, bool))
    assert r["free_along_share"] == pytest.approx(0.0) and r["free_slide_speed"] == pytest.approx(0.10)
    assert r["free_covered"] == pytest.approx(12 / 84)                    # twelve of the patch's 14 x 6 cells
    d["v_y"] = np.full(n, 0.10)                       # as much along the pipe as around it
    assert checks.free_motion(d, np.ones(n, bool))["free_along_share"] == pytest.approx(0.5)
    assert "free_covered" in checks.round_checks(d, True, phases=(7,)) and "free_covered" not in checks.round_checks(log(), True)


# ---- one round, one person ----------------------------------------------------------------------------------------

def test_round_checks_runs_and_gives_numbers_per_strip():
    d = log()
    d["phase"][sl(0, 3.0)] = 4
    d["strokes"][4] = {"turns": np.array([0.0, 2.0, 3.0]), "dirs": np.array([1, -1])}
    r = checks.round_checks(d, True)
    assert r["dose"] == pytest.approx(1.0) and r["time_strips_s"] == pytest.approx(10.0, abs=2e-3)
    assert "c1_line3_side" in r and "c4_slide_updown" in r and "c2_per_newton_side" in r
    d["read_ok"][:] = 0; d["whole"][:] = False         # no whole reading: nothing to score
    assert math.isnan(checks.round_checks(d, True)["dose"])


def rnd(**kw):
    base = {"dose": 0.99, "c1_line1": 0.97, "c1_line2": 0.1, "c1_line3": 0.99, "c4_slide": 0.95, "c4_still": 0.93,
            "c2_push": 5.0, "c2_per_newton": 0.33, "c3_h": 0.8, "hand_press": 6.0, "hand_press_plus": 6.0}
    base.update(kw)
    return base


OFF = [rnd(c2_push=6.0, c2_per_newton=0.40, hand_press=15.0, hand_press_plus=15.0)] * 4


def test_person_passes_every_line():
    p = checks.person_checks([rnd()] * 4, OFF)
    assert all(v is True for v in p["lines"].values()) and p["met_chain_lines"] is True
    assert p["c1_cell"] == "the guess held" and p["U"] == pytest.approx(0.6)


def test_the_dose_is_judged_in_each_round_the_rest_on_the_mean():
    p = checks.person_checks([rnd(), rnd(), rnd(), rnd(dose=0.75)], OFF)
    assert p["lines"]["dose"] is False and p["dose_worst_round"] == 0.75 and p["on"]["dose"] == pytest.approx(0.93)
    p = checks.person_checks([rnd(c3_h=0.9), rnd(c3_h=0.9), rnd(c3_h=0.3), rnd(c3_h=0.3)], OFF)
    assert p["lines"]["c3"] is True                    # the mean of four rounds is 0.6
    assert p["met_chain_lines"] is True


@pytest.mark.parametrize("l1, l2, l3, accurate, reached, words", [
    (0.97, 0.1, 0.99, True, False, "the guess held"),
    (0.90, 0.1, 0.99, False, False, "its error stayed under what a person feels"),
    (0.97, 0.9, 0.99, False, False, "its error stayed under what a person feels"),
    (0.97, 0.1, 0.90, True, True, "its error still reached the hand"),
    (0.90, 0.1, 0.90, False, True, "the guess was off and its error reached the hand"),
])
def test_c1_four_cells(l1, l2, l3, accurate, reached, words):
    p = checks.person_checks([rnd(c1_line1=l1, c1_line2=l2, c1_line3=l3)] * 4, OFF)
    assert (p["c1_accurate"], p["c1_reached_hand"]) == (accurate, reached) and words in p["c1_cell"]


def test_c1_not_judged():
    nan = float("nan")
    assert checks.c1_question1(nan, 0.9) is False              # a missed line settles "no"
    assert checks.c1_question1(nan, 0.1) is None               # one line held, the other not judged: not judged
    assert checks.c1_question1(0.97, nan) is None and checks.c1_question1(0.5, nan) is False
    assert checks.c1_question2(nan) is None
    p = checks.person_checks([rnd(c1_line1=nan)] * 4, OFF)
    assert p["c1_cell"] is None and p["lines"]["c1_line1"] is None      # in no cell; named by the caller
    assert p["met_chain_lines"] is True                                 # the chain's lines use the second question only


def test_a_band_without_a_result_in_one_round_uses_the_others():
    nan = float("nan")
    p = checks.person_checks([rnd(c4_still=nan), rnd(c4_still=0.95), rnd(c4_still=0.95), rnd(c4_still=nan)], OFF)
    assert p["on"]["c4_still"] == pytest.approx(0.95) and p["lines"]["c4"] is True
    p = checks.person_checks([rnd(c4_still=nan)] * 4, OFF)
    assert p["lines"]["c4"] is None and p["met_chain_lines"] is None
    p = checks.person_checks([rnd(c4_still=nan, c4_slide=0.5)] * 4, OFF)
    assert p["lines"]["c4"] is False


def test_c2_and_c3_lines_at_their_edges():
    assert checks.person_checks([rnd(c2_push=6.0 * 0.87)] * 4, OFF)["lines"]["c2"] is True
    assert checks.person_checks([rnd(c2_push=6.0 * 0.88)] * 4, OFF)["lines"]["c2"] is False
    assert checks.person_checks([rnd(c3_h=0.5)] * 4, OFF)["lines"]["c3"] is True
    assert checks.person_checks([rnd(c3_h=0.49)] * 4, OFF)["lines"]["c3"] is False
    assert checks.person_checks([rnd(c4_slide=0.90, c4_still=0.90)] * 4, OFF)["lines"]["c4"] is True
