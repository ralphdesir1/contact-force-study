"""The reading rules of the plan: every table that turns numbers into words is one small function here.

An interval is a dict with "est", "lo" and "hi" (stats.estimate). Every line is tested on the numbers before
rounding (6.3). A reading with an interval that could not be made (NaN) is "no reading".

| Plan  | Function                                   |
| 6.2   | band                                       |
| 6.3   | deltoid_fall, press_contradicted, biceps, triceps |
| 6.4   | reference_size                             |
| 6.5   | elbow_rise, moved                          |
| 6.6   | mechanism                                  |
| 6.8   | uptake_shown, press_sentence               |
| 6.11  | c5_sentence                                |
| 7.1   | known_load, known_load_seen                |
| 7.2   | heavy_fall, same_saving                    |
| 9.8   | contradicts                                |
"""
from __future__ import annotations

import math

from . import settings as S

NO_READING = "no reading"
FALL, RISE, CANNOT = "a fall is shown", "a rise is shown", "cannot tell"
SMALLER, LARGER, NOT_CONTRADICTED = "smaller than the press predicts", "larger than the press predicts", "not contradicted"
AS_PREDICTED, NOT_AS_PREDICTED = "as predicted", "not as predicted"
ROSE, FELL = "not as predicted: it rose", "not as predicted: it fell"
MOVED, NOT_MOVED = "moved", "not moved"
RISE_NO_SAVING, NO_RISE_NO_SAVING = "a rise without a saving", "no rise without a saving"


def _ok(*intervals):
    return all(i is not None and math.isfinite(i["lo"]) and math.isfinite(i["hi"]) for i in intervals)


# ---- 6.2 the predicted band ---------------------------------------------------------------------------------------

def band(U_low, U_high):
    """6.2: the band for the deltoid's saving, from the two ends of the uptake's interval.

        low end  = U_low  x 0.31 when U_low  is zero or more;  U_low  x 0.67 when it is below zero
        high end = U_high x 0.67 when U_high is zero or more;  U_high x 0.31 when it is below zero
    """
    low = U_low * (S.BAND_LOW if U_low >= 0 else S.BAND_HIGH)
    high = U_high * (S.BAND_HIGH if U_high >= 0 else S.BAND_LOW)
    return low, high


def uptake_shown(U):
    """6.8: "an uptake is shown" when the whole interval of the twelve's uptake is above zero."""
    return _ok(U) and U["lo"] > 0


# ---- 6.3 front deltoid --------------------------------------------------------------------------------------------

def deltoid_fall(R):
    """6.3, question 1, on the interval of the ratio R (help on over help off)."""
    if not _ok(R):
        return NO_READING
    if R["hi"] < 1:
        return FALL
    if R["lo"] > 1:
        return RISE
    return CANNOT


def press_contradicted(R, U):
    """6.3, question 2. The interval of the saving (1 - R) against the predicted band made from the uptake's interval U.
    smaller: the saving's interval lies wholly under the band. larger: wholly above. Otherwise the two overlap:
    "not contradicted" when an uptake is shown, "cannot tell" when not."""
    if not _ok(R, U):
        return NO_READING
    save_lo, save_hi = 1 - R["hi"], 1 - R["lo"]
    b_lo, b_hi = band(U["lo"], U["hi"])
    if save_hi < b_lo:
        return SMALLER
    if save_lo > b_hi:
        return LARGER
    return NOT_CONTRADICTED if uptake_shown(U) else CANNOT


# ---- 6.4 the reference line for the size --------------------------------------------------------------------------

def reference_size(R, reference=S.REFERENCE):
    """6.4: read only when a fall is shown. Returns the row's sentence, or None when no fall is shown."""
    if deltoid_fall(R) != FALL:
        return None
    pct = lambda r: 100 * (1 - r)
    if R["hi"] <= reference:
        return "a saving of at least %.0f %%" % pct(reference)
    if R["est"] <= reference:                              # and the upper end is above the reference
        return "a saving; best estimate %.0f %%, at or above the reference; the data also fit %.0f %%" % (pct(R["est"]), pct(R["hi"]))
    if R["lo"] <= reference:                               # the estimate is above the reference
        return "a saving; best estimate %.0f %%, under the reference; the data also fit %.0f %%" % (pct(R["est"]), pct(R["lo"]))
    return "a saving, smaller than %.0f %%: between %.0f and %.0f %%" % (pct(reference), pct(R["hi"]), pct(R["lo"]))


def reference_row(R, reference=S.REFERENCE):
    """The number of the row of 6.4's table (1 to 4), or None when no fall is shown."""
    if deltoid_fall(R) != FALL:
        return None
    if R["hi"] <= reference:
        return 1
    if R["est"] <= reference:
        return 2
    if R["lo"] <= reference:
        return 3
    return 4


# ---- 6.3 biceps and triceps ---------------------------------------------------------------------------------------

def biceps(x, x_minus_line, x_plus_line):
    """6.3. x: the interval of the mean of x_i (the change in points); x_minus_line: of the mean of (x_i - 0.20 S_i);
    x_plus_line: of the mean of (x_i + 0.20 S_i); all three on the same people."""
    if not _ok(x, x_minus_line, x_plus_line):
        return NO_READING
    if x_minus_line["hi"] < 0 and x_plus_line["lo"] > 0:
        return AS_PREDICTED
    if x["lo"] > 0 and x_minus_line["est"] >= 0:
        return ROSE
    if x["hi"] < 0 and x_plus_line["est"] <= 0:
        return FELL
    return CANNOT


def biceps_addition(reading, x):
    """6.3: with "as predicted" and the whole interval of the mean of x_i on one side of zero the thesis adds: "a rise
    (or a fall) of [x] points is shown; it is under the line"."""
    if reading == AS_PREDICTED and x["lo"] > 0:
        return "a rise of %.2f points is shown; it is under the line" % x["est"]
    if reading == AS_PREDICTED and x["hi"] < 0:
        return "a fall of %.2f points is shown; it is under the line" % abs(x["est"])
    return None


def triceps(x):
    """6.3: description. "a rise is shown" when the whole interval of the mean of x_i (points) is above zero."""
    if not _ok(x):
        return NO_READING
    return "a rise is shown" if x["lo"] > 0 else "no rise shown"


# ---- 6.5 the moved rule -------------------------------------------------------------------------------------------

def elbow_rise(x, w):
    """6.5: the two conditions for one elbow muscle: the whole interval of the mean of x_i is above zero, and the mean of
    w_i = x_i - 0.20 S_i is zero or more."""
    return _ok(x, w) and x["lo"] > 0 and w["est"] >= 0


def moved(deltoid_reading, biceps_x, biceps_w, triceps_x, triceps_w):
    """6.5. deltoid_reading: 6.3's first question (or 7.2's prediction 1 in the weight block). Returns (the reading, the
    muscles that rose). When no fall of the deltoid is shown the reading has two values only."""
    if not _ok(biceps_x, biceps_w, triceps_x, triceps_w) or deltoid_reading == NO_READING:
        return NO_READING, []
    rose = [name for name, x, w in (("biceps", biceps_x, biceps_w), ("triceps", triceps_x, triceps_w)) if elbow_rise(x, w)]
    if deltoid_reading == FALL:
        if rose:
            return MOVED, rose
        if biceps_w["hi"] < 0 and triceps_w["hi"] < 0:
            return NOT_MOVED, []
        return CANNOT, []
    return (RISE_NO_SAVING, rose) if rose else (NO_RISE_NO_SAVING, [])


# ---- 6.6 the mechanism reading ------------------------------------------------------------------------------------

def mechanism(LT):
    """6.6, on the interval of the mean of LT_i = ln(R_low,i) - ln(R_top,i)."""
    if not _ok(LT):
        return NO_READING
    if LT["hi"] < 0:
        return AS_PREDICTED
    if LT["lo"] > 0:
        return NOT_AS_PREDICTED
    return CANNOT


# ---- 6.8 the saving against the press -----------------------------------------------------------------------------

PRESS_SENTENCES = {
    (NOT_CONTRADICTED, True): "the saving does not contradict what the handed-over press predicts: the data do not tell it from a saving between {b_lo:.0f} and {b_hi:.0f} %. That is not support for the press as its cause",
    (NOT_CONTRADICTED, False): "no fall is shown; the uptake that was measured predicts a saving between {b_lo:.0f} and {b_hi:.0f} %, which the data do not exclude",
    (SMALLER, True): "the muscles followed the press less than predicted, or not at all. Posture, grip and stiffening cannot be told apart here",
    (SMALLER, False): "the muscles followed the press less than predicted, or not at all. Posture, grip and stiffening cannot be told apart here",
    (LARGER, True): "part of the saving is not the press's: expectation, or relief from the force task",
    (LARGER, False): "no fall is shown; the hand pressed harder with the help on (an uptake below zero), and the shoulder muscle rose less than that predicts",
    (CANNOT, True): "a fall is shown and no uptake is shown: the data do not show that the saving comes from the press",
    (CANNOT, False): "no uptake and no fall are shown: the data do not show that the help was taken",
}


def press_sentence(contradicted, fall_reading, U=None):
    """6.8: every outcome of 6.3's two questions has exactly one sentence."""
    if contradicted == NO_READING or fall_reading == NO_READING:
        return NO_READING
    text = PRESS_SENTENCES[(contradicted, fall_reading == FALL)]
    if U is not None and _ok(U):
        b_lo, b_hi = band(U["lo"], U["hi"])
        return text.format(b_lo=100 * b_lo, b_hi=100 * b_hi)
    return text


# ---- 6.11 what the thesis writes for C5 ---------------------------------------------------------------------------

C5_SENTENCES = {
    (FALL, NOT_MOVED): "the shoulder muscle's activity was [x] % lower ([interval]), and no rise of the moved line's size was found in the biceps or the triceps",
    (FALL, CANNOT): "the shoulder muscle's activity was [x] % lower ([interval]); whether part of the load moved cannot be told with twelve people: a rise of up to [y] points fits the data",
    (FALL, MOVED): "the shoulder muscle's activity fell and the [muscle]'s rose by [y] points: by the rule fixed beforehand, the load moved",
    (CANNOT, NO_RISE_NO_SAVING): "a lower activity of the shoulder muscle is not shown; the data fit from [a] % less to [b] % more",
    (RISE, NO_RISE_NO_SAVING): "the shoulder muscle's activity rose",
    (CANNOT, RISE_NO_SAVING): "with the help on, activity rose in the [muscle]; a fall in the shoulder muscle is not shown (the data fit from [a] % less to [b] % more)",
    (RISE, RISE_NO_SAVING): "with the help on, activity rose in the [muscle] and in the shoulder muscle",
}
C5_CONDITIONS = ("against the same device without help; with a tool that weighs nothing, as on a balancer; with people "
                 "told the setting and taught to let go; on a rendered pipe; with the referee on")


def c5_sentence(deltoid_reading, moved_reading):
    """6.11: the sentence for each pair of the deltoid's reading and the moved reading. "Reduced" belongs to the first
    two rows only."""
    return C5_SENTENCES.get((deltoid_reading, moved_reading), NO_READING)


# ---- 7.1 a load of known size -------------------------------------------------------------------------------------

def known_load(R_heavy_over_light):
    """7.1, per muscle: "seen" when the whole interval of the ratio heavy over light is above 1."""
    if not _ok(R_heavy_over_light):
        return NO_READING
    return "seen" if R_heavy_over_light["lo"] > 1 else "not seen"


def known_load_seen(deltoid_reading, biceps_reading):
    """7.1: "seen", without a muscle, means: seen in the deltoid and in the biceps."""
    return deltoid_reading == "seen" and biceps_reading == "seen"


# ---- 7.2 the help with the heavy tool -----------------------------------------------------------------------------

def heavy_fall(R):
    """7.2, prediction 1: as 6.3's first question; no 20 % line is used in this block."""
    return deltoid_fall(R)


def same_saving(y, y_minus_line, y_plus_line):
    """7.2, prediction 2. y: the interval of the mean of y_i (the saving in points, heavy minus light); y_minus_line: of
    the mean of (y_i - 0.20 S_i); y_plus_line: of the mean of (y_i + 0.20 S_i)."""
    if not _ok(y, y_minus_line, y_plus_line):
        return NO_READING
    if y_minus_line["hi"] < 0 and y_plus_line["lo"] > 0:
        return AS_PREDICTED
    if (y["lo"] > 0 and y_minus_line["est"] >= 0) or (y["hi"] < 0 and y_plus_line["est"] <= 0):
        return NOT_AS_PREDICTED
    return CANNOT


def same_saving_addition(reading, y):
    if reading == AS_PREDICTED and (y["lo"] > 0 or y["hi"] < 0):
        return "a difference of %.2f points is shown; it is under the line" % y["est"]
    if reading == CANNOT:
        return "the two savings differ by at most %.2f points" % max(abs(y["lo"]), abs(y["hi"]))
    return None


# ---- 9.8 a sensitivity analysis against the main one --------------------------------------------------------------

UNDER_ONE = "the interval lies wholly under 1"
OPPOSITES = ({FALL, RISE}, {MOVED, NOT_MOVED}, {ROSE, FELL}, {SMALLER, LARGER}, {"seen", UNDER_ONE})


def known_load_side(R_heavy_over_light):
    """For 9.8 only: which side of 1 a heavy-over-light interval lies on. "seen" (wholly above 1), "the interval lies
    wholly under 1", or None when it contains 1. The reading of 7.1 itself has two values (known_load)."""
    if not _ok(R_heavy_over_light):
        return None
    if R_heavy_over_light["lo"] > 1:
        return "seen"
    if R_heavy_over_light["hi"] < 1:
        return UNDER_ONE
    return None


def opposite(a, b):
    """9.8: the opposite readings: a fall against a rise; moved against not moved; "it rose" against "it fell"; "as
    predicted" against "not as predicted" (also in its forms "not as predicted: it rose" and "it fell"); "seen" against
    an interval that lies wholly under 1; "smaller than the press predicts" against "larger than the press predicts".
    A change to or from "cannot tell" is not one of them."""
    if a is None or b is None:
        return False
    if {a, b} in OPPOSITES:
        return True
    return (a == AS_PREDICTED and str(b).startswith(NOT_AS_PREDICTED)) or (b == AS_PREDICTED and str(a).startswith(NOT_AS_PREDICTED))


def contradicts(main_interval, sens_estimate, main_reading=None, sens_reading=None):
    """9.8: a sensitivity analysis contradicts the main one when its estimate lies outside the main 95 % interval, or
    when its own reading by the same rule is the opposite one. A change to or from "cannot tell" is not a
    contradiction."""
    outside = (_ok(main_interval) and sens_estimate is not None and math.isfinite(sens_estimate)
               and not (main_interval["lo"] <= sens_estimate <= main_interval["hi"]))
    return bool(outside or opposite(main_reading, sens_reading))
