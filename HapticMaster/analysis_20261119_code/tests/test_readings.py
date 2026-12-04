"""Every row of every reading table of the plan (6.2, 6.3, 6.4, 6.5, 6.6, 6.8, 6.11, 7.1, 7.2, 9.8)."""
import itertools

import pytest

from emgstudy import readings as rd


def iv(lo, hi, est=None):
    return {"lo": lo, "hi": hi, "est": (lo + hi) / 2 if est is None else est}


NAN = iv(float("nan"), float("nan"))


# ---- 6.2 the band -------------------------------------------------------------------------------------------------

def test_band_uptake_above_zero():
    lo, hi = rd.band(1 / 3, 1.0)
    assert lo == pytest.approx(0.31 / 3) and hi == pytest.approx(0.67)          # 10 % at a third, 67 % at 1


def test_band_uptake_below_zero_swaps_the_two_numbers():
    lo, hi = rd.band(-0.2, -0.1)
    assert lo == pytest.approx(-0.2 * 0.67) and hi == pytest.approx(-0.1 * 0.31)
    lo, hi = rd.band(-0.2, 0.3)
    assert lo == pytest.approx(-0.134) and hi == pytest.approx(0.201)
    assert rd.band(0.0, 0.0) == (0.0, 0.0)


# ---- 6.3 the deltoid, question 1 ----------------------------------------------------------------------------------

@pytest.mark.parametrize("lo, hi, reading", [
    (0.70, 0.95, rd.FALL), (1.05, 1.30, rd.RISE), (0.90, 1.10, rd.CANNOT), (0.80, 1.00, rd.CANNOT), (1.00, 1.20, rd.CANNOT)])
def test_deltoid_fall(lo, hi, reading):
    assert rd.deltoid_fall(iv(lo, hi)) == reading


def test_deltoid_no_interval():
    assert rd.deltoid_fall(NAN) == rd.NO_READING


# ---- 6.3 the deltoid, question 2 ----------------------------------------------------------------------------------

U_SHOWN, U_NOT = iv(0.30, 0.60), iv(-0.10, 0.50)            # bands: 0.093 to 0.402; -0.067 to 0.335


@pytest.mark.parametrize("R, U, reading", [
    (iv(0.95, 1.10), U_SHOWN, rd.SMALLER),                  # the saving, -10 to 5 %, lies wholly under 9.3 %
    (iv(0.40, 0.55), U_SHOWN, rd.LARGER),                   # the saving, 45 to 60 %, lies wholly above 40.2 %
    (iv(0.70, 0.90), U_SHOWN, rd.NOT_CONTRADICTED),         # 10 to 30 % overlaps the band; an uptake is shown
    (iv(0.70, 0.90), U_NOT, rd.CANNOT),                     # overlaps; no uptake is shown
    (iv(1.10, 1.30), U_NOT, rd.SMALLER),                    # a rise of 10 % or more, under a band that starts at -6.7 %
    (iv(0.30, 0.60), U_NOT, rd.LARGER),
])
def test_press_contradicted(R, U, reading):
    assert rd.press_contradicted(R, U) == reading


def test_press_contradicted_at_the_band_ends():
    U = iv(0.30, 0.60)
    b_lo, b_hi = rd.band(0.30, 0.60)
    eps = 1e-6
    assert rd.press_contradicted(iv(1 - b_hi - 0.2, 1 - b_hi + eps), U) == rd.NOT_CONTRADICTED     # just overlapping at the top
    assert rd.press_contradicted(iv(1 - b_hi - 0.2, 1 - b_hi - eps), U) == rd.LARGER               # just above the band
    assert rd.press_contradicted(iv(1 - b_lo - eps, 1.2), U) == rd.NOT_CONTRADICTED                # just overlapping at the bottom
    assert rd.press_contradicted(iv(1 - b_lo + eps, 1.2), U) == rd.SMALLER                         # just under the band
    assert rd.press_contradicted(NAN, U) == rd.NO_READING


def test_uptake_shown():
    assert rd.uptake_shown(iv(0.01, 0.5)) and not rd.uptake_shown(iv(0.0, 0.5)) and not rd.uptake_shown(iv(-0.1, 0.5))


# ---- 6.4 the reference ---------------------------------------------------------------------------------------------

@pytest.mark.parametrize("lo, est, hi, row", [
    (0.60, 0.70, 0.80, 1),       # all of it at or under 0.80
    (0.65, 0.78, 0.90, 2),       # all under 1, estimate at or under 0.80, upper end above
    (0.65, 0.80, 0.90, 2),       # the estimate exactly on the reference
    (0.78, 0.86, 0.95, 3),       # estimate above 0.80, lower end at or under
    (0.80, 0.88, 0.96, 3),       # the lower end exactly on the reference
    (0.82, 0.90, 0.98, 4),       # all under 1 and all above 0.80
    (0.85, 0.95, 1.05, None),    # no fall is shown: not read
])
def test_reference_rows(lo, est, hi, row):
    R = iv(lo, hi, est)
    assert rd.reference_row(R) == row
    text = rd.reference_size(R)
    if row is None:
        assert text is None
    else:
        want = {1: "at least 20 %", 2: "at or above the reference", 3: "under the reference", 4: "smaller than 20 %"}[row]
        assert want in text


def test_reference_other_line():
    assert rd.reference_row(iv(0.60, 0.80, 0.70), reference=0.70) == 2 and rd.reference_row(iv(0.60, 0.80, 0.70), reference=0.90) == 1


# ---- 6.3 the biceps -----------------------------------------------------------------------------------------------

def shifted(x, by):
    return iv(x["lo"] + by, x["hi"] + by, x["est"] + by)


@pytest.mark.parametrize("x, line, reading", [
    (iv(-0.4, 0.4), 1.0, rd.AS_PREDICTED),          # shown to be smaller than the line, both ways
    (iv(0.2, 0.8), 1.0, rd.AS_PREDICTED),           # a rise is shown, and it is under the line
    (iv(0.5, 2.5), 1.0, rd.ROSE),                   # a rise is shown, best estimate 1.5 >= the line
    (iv(-2.5, -0.5), 1.0, rd.FELL),                 # a fall is shown, best estimate -1.5 <= minus the line
    (iv(-0.5, 2.0), 1.0, rd.CANNOT),                # contains zero and is not inside the line
    (iv(0.2, 1.4), 1.0, rd.CANNOT),                 # a rise is shown, its estimate 0.8 is under the line, the line is not ruled out
    (iv(-1.4, -0.2), 1.0, rd.CANNOT),
])
def test_biceps_rows(x, line, reading):
    assert rd.biceps(x, shifted(x, -line), shifted(x, +line)) == reading


def test_known_load_side_for_the_contradiction_rule():
    """9.8: "seen" against an interval that lies wholly under 1. An interval that contains 1 is on neither side."""
    assert rd.known_load_side(iv(1.2, 1.9)) == "seen" and rd.known_load_side(iv(0.5, 0.9)) == rd.UNDER_ONE
    assert rd.known_load_side(iv(0.9, 1.9)) is None and rd.known_load_side(iv(1.0, 1.9)) is None and rd.known_load_side(NAN) is None
    assert rd.opposite(rd.known_load_side(iv(1.2, 1.9)), rd.known_load_side(iv(0.5, 0.9)))


def test_zero_or_more_exactly_at_zero():
    """6.3 and 7.2: "the mean is zero or more" includes zero itself."""
    x = iv(0.5, 2.5)
    at_line = iv(-1.0, 1.0, 0.0)                       # the mean of x minus the line is exactly zero
    assert rd.biceps(x, at_line, iv(1.0, 3.0)) == rd.ROSE and rd.elbow_rise(x, at_line)
    assert rd.same_saving(x, at_line, iv(1.0, 3.0)) == rd.NOT_AS_PREDICTED
    y = iv(-2.5, -0.5)
    assert rd.biceps(y, iv(-3.0, -1.0), iv(-1.0, 1.0, 0.0)) == rd.FELL
    assert rd.same_saving(y, iv(-3.0, -1.0), iv(-1.0, 1.0, 0.0)) == rd.NOT_AS_PREDICTED


def test_biceps_addition_and_no_interval():
    x = iv(0.2, 0.8)
    assert "a fall of 0.50 points is shown; it is under the line" == rd.biceps_addition(rd.AS_PREDICTED, iv(-0.8, -0.2))
    assert rd.biceps_addition(rd.CANNOT, x) is None
    assert "under the line" in rd.biceps_addition(rd.AS_PREDICTED, x)
    assert rd.biceps_addition(rd.AS_PREDICTED, iv(-0.4, 0.4)) is None
    assert rd.biceps(NAN, NAN, NAN) == rd.NO_READING


def test_triceps_rows():
    assert rd.triceps(iv(0.1, 0.9)) == "a rise is shown"
    assert rd.triceps(iv(-0.1, 0.9)) == "no rise shown" and rd.triceps(iv(-0.9, -0.1)) == "no rise shown"
    assert rd.triceps(NAN) == rd.NO_READING


# ---- 6.5 the moved rule -------------------------------------------------------------------------------------------

QUIET = (iv(-0.3, 0.3), iv(-1.4, -0.8))             # x contains zero; w (x - a fifth of S) wholly under zero
RISEN = (iv(0.5, 2.5), iv(-0.6, 1.4, 0.4))          # x wholly above zero; the mean of w is zero or more
UNSURE = (iv(-0.5, 2.0), iv(-1.6, 0.9))             # x contains zero; w not wholly under zero
SMALL_RISE = (iv(0.2, 0.8), iv(-0.9, -0.3))         # a rise is shown and it is under the line


@pytest.mark.parametrize("deltoid, bi, tri, reading, who", [
    (rd.FALL, RISEN, QUIET, rd.MOVED, ["biceps"]),
    (rd.FALL, QUIET, RISEN, rd.MOVED, ["triceps"]),
    (rd.FALL, RISEN, RISEN, rd.MOVED, ["biceps", "triceps"]),
    (rd.FALL, QUIET, QUIET, rd.NOT_MOVED, []),
    (rd.FALL, SMALL_RISE, QUIET, rd.NOT_MOVED, []),            # the line is ruled out for both
    (rd.FALL, UNSURE, QUIET, rd.CANNOT, []),                   # "not moved" needs both
    (rd.FALL, QUIET, UNSURE, rd.CANNOT, []),
    (rd.CANNOT, RISEN, QUIET, rd.RISE_NO_SAVING, ["biceps"]),
    (rd.RISE, QUIET, RISEN, rd.RISE_NO_SAVING, ["triceps"]),
    (rd.CANNOT, QUIET, QUIET, rd.NO_RISE_NO_SAVING, []),       # two values only when no fall is shown
    (rd.CANNOT, UNSURE, UNSURE, rd.NO_RISE_NO_SAVING, []),
    (rd.RISE, QUIET, QUIET, rd.NO_RISE_NO_SAVING, []),
])
def test_moved_rows(deltoid, bi, tri, reading, who):
    assert rd.moved(deltoid, bi[0], bi[1], tri[0], tri[1]) == (reading, who)


def test_moved_needs_the_estimate_at_the_line():
    x, w_under = iv(0.5, 2.5), iv(-1.1, 0.9, -0.1)             # a rise is shown, its mean of w is just under zero
    assert not rd.elbow_rise(x, w_under) and rd.elbow_rise(x, iv(-1.0, 1.0, 0.0))
    assert rd.moved(rd.FALL, x, w_under, *QUIET)[0] == rd.CANNOT
    assert rd.moved(rd.FALL, NAN, NAN, *QUIET)[0] == rd.NO_READING


# ---- 6.6 the mechanism --------------------------------------------------------------------------------------------

@pytest.mark.parametrize("lo, hi, reading", [(-0.5, -0.1, rd.AS_PREDICTED), (0.1, 0.5, rd.NOT_AS_PREDICTED),
                                             (-0.3, 0.2, rd.CANNOT), (-0.3, 0.0, rd.CANNOT)])
def test_mechanism_rows(lo, hi, reading):
    assert rd.mechanism(iv(lo, hi)) == reading


# ---- 6.8 the saving against the press -----------------------------------------------------------------------------

def test_press_sentence_every_outcome_has_one_sentence():
    seen = set()
    for contradicted, fall in itertools.product((rd.NOT_CONTRADICTED, rd.SMALLER, rd.LARGER, rd.CANNOT), (rd.FALL, rd.CANNOT, rd.RISE)):
        s = rd.press_sentence(contradicted, fall, iv(0.3, 0.6))
        assert s and s != rd.NO_READING
        seen.add((contradicted, fall == rd.FALL, s))
    assert len({s for _c, _f, s in seen}) == 7                       # the table's seven rows (one serves "yes or no")
    assert "between 9 and 40 %" in rd.press_sentence(rd.NOT_CONTRADICTED, rd.FALL, iv(0.3, 0.6))
    assert "not support" in rd.press_sentence(rd.NOT_CONTRADICTED, rd.FALL, iv(0.3, 0.6))
    assert rd.press_sentence(rd.SMALLER, rd.FALL) == rd.press_sentence(rd.SMALLER, rd.CANNOT)
    assert "followed the press less than predicted, or not at all" in rd.press_sentence(rd.SMALLER, rd.FALL)
    assert "no uptake and no fall" in rd.press_sentence(rd.CANNOT, rd.RISE)
    assert "pressed harder" in rd.press_sentence(rd.LARGER, rd.CANNOT)


# ---- 6.11 what the thesis writes ----------------------------------------------------------------------------------

@pytest.mark.parametrize("deltoid, moved, words", [
    (rd.FALL, rd.NOT_MOVED, "no rise of the moved line's size"),
    (rd.FALL, rd.CANNOT, "cannot be told with twelve people"),
    (rd.FALL, rd.MOVED, "the load moved"),
    (rd.CANNOT, rd.NO_RISE_NO_SAVING, "is not shown; the data fit"),
    (rd.RISE, rd.NO_RISE_NO_SAVING, "the shoulder muscle's activity rose"),
    (rd.CANNOT, rd.RISE_NO_SAVING, "a fall in the shoulder muscle is not shown"),
    (rd.RISE, rd.RISE_NO_SAVING, "and in the shoulder muscle"),
])
def test_c5_sentence_rows(deltoid, moved, words):
    assert words in rd.c5_sentence(deltoid, moved)


def test_c5_every_pair_that_can_occur_has_a_sentence():
    for bi, tri in itertools.product((QUIET, RISEN, UNSURE, SMALL_RISE), repeat=2):
        for deltoid in (rd.FALL, rd.CANNOT, rd.RISE):
            m, _who = rd.moved(deltoid, bi[0], bi[1], tri[0], tri[1])
            assert rd.c5_sentence(deltoid, m) != rd.NO_READING
    assert "weighs nothing" in rd.C5_CONDITIONS and rd.C5_CONDITIONS.count(";") == 4      # five conditions


# ---- 7.1, 7.2 the weight block ------------------------------------------------------------------------------------

def test_known_load_rows():
    assert rd.known_load(iv(1.2, 1.9)) == "seen"
    assert rd.known_load(iv(0.9, 1.9)) == "not seen" and rd.known_load(iv(0.5, 0.9)) == "not seen" and rd.known_load(iv(1.0, 1.9)) == "not seen"
    assert rd.known_load_seen("seen", "seen") and not rd.known_load_seen("seen", "not seen")


def test_heavy_fall_rows():
    assert rd.heavy_fall(iv(0.8, 0.95)) == rd.FALL and rd.heavy_fall(iv(1.02, 1.2)) == rd.RISE and rd.heavy_fall(iv(0.9, 1.1)) == rd.CANNOT


@pytest.mark.parametrize("y, line, reading", [
    (iv(-0.4, 0.4), 1.0, rd.AS_PREDICTED),          # the two savings differ by less than the line
    (iv(0.2, 0.8), 1.0, rd.AS_PREDICTED),           # a difference is shown and it is under the line
    (iv(0.5, 2.5), 1.0, rd.NOT_AS_PREDICTED),       # a difference is shown, best estimate at the line or more
    (iv(-2.5, -0.5), 1.0, rd.NOT_AS_PREDICTED),     # the same the other way
    (iv(-0.5, 2.0), 1.0, rd.CANNOT),
    (iv(0.2, 1.4), 1.0, rd.CANNOT),                 # shown, estimate under the line, the line not ruled out: one way only
])
def test_same_saving_rows(y, line, reading):
    assert rd.same_saving(y, shifted(y, -line), shifted(y, +line)) == reading


def test_same_saving_additions():
    assert "under the line" in rd.same_saving_addition(rd.AS_PREDICTED, iv(0.2, 0.8))
    assert rd.same_saving_addition(rd.AS_PREDICTED, iv(-0.4, 0.4)) is None
    assert "at most 2.00 points" in rd.same_saving_addition(rd.CANNOT, iv(-0.5, 2.0))


# ---- 9.8 contradiction --------------------------------------------------------------------------------------------

def test_contradicts():
    main = iv(0.70, 0.90)
    assert rd.contradicts(main, 0.95) and rd.contradicts(main, 0.65) and not rd.contradicts(main, 0.80)
    assert rd.contradicts(main, 0.80, rd.FALL, rd.RISE) and rd.contradicts(main, 0.80, rd.MOVED, rd.NOT_MOVED)
    assert not rd.contradicts(main, 0.80, rd.FALL, rd.CANNOT)        # to or from "cannot tell" is not a contradiction
    assert not rd.contradicts(main, 0.80, rd.NOT_MOVED, rd.CANNOT)


@pytest.mark.parametrize("a, b", [(rd.FALL, rd.RISE), (rd.MOVED, rd.NOT_MOVED), (rd.ROSE, rd.FELL), (rd.AS_PREDICTED, rd.NOT_AS_PREDICTED),
                                  (rd.AS_PREDICTED, rd.ROSE), (rd.AS_PREDICTED, rd.FELL), ("seen", rd.UNDER_ONE),
                                  (rd.SMALLER, rd.LARGER)])
def test_the_opposite_pairs_of_9_8(a, b):
    assert rd.opposite(a, b) and rd.opposite(b, a) and rd.contradicts(None, None, a, b)


@pytest.mark.parametrize("a, b", [(rd.FALL, rd.CANNOT), (rd.CANNOT, rd.RISE), (rd.MOVED, rd.CANNOT), (rd.AS_PREDICTED, rd.CANNOT),
                                  (rd.ROSE, rd.CANNOT), (rd.FALL, rd.FALL), ("a rise is shown", "no rise shown"), (rd.FALL, None),
                                  ("seen", "not seen"), (rd.SMALLER, rd.NOT_CONTRADICTED), (rd.LARGER, rd.CANNOT),
                                  (rd.RISE_NO_SAVING, rd.NO_RISE_NO_SAVING)])
def test_not_opposite(a, b):
    assert not rd.opposite(a, b) and not rd.contradicts(None, None, a, b)
