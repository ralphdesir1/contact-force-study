"""Every number of the analysis plan, each with the section it comes from.

No other file of the code holds a number of the plan (what the other files do hold: 0.5 to read a 0-or-1 column of the
robot's log as yes or no, half a sample, and the numbers of formulas). Plan:
HapticMaster/analysis_20261115_plan/ANALYSIS_PLAN.md. Annex A: plan_parts/ROBOT_CHECKS.md. Where section 5 and Annex A
differ, section 5 holds (plan, section 5).
"""
from __future__ import annotations

# ---- 13.1: the facts answered by Ralph on 19 November. Final, and frozen with the code: the real run passes no
# switch (14, step 1).
P07_SAME_ELECTRODE = "unknown"      # FINAL (13.1, 4.5): lead 1 got a new wire and, Ralph thinks, a new electrode; "new"
#                                     and "not known" are treated the same. "no" or "unknown": P07's deltoid is left out
#                                     of every number in points and of the moved line; "as everyone" is 9.8 i.
#                                     ("yes" would let P07 enter as everyone; that branch stays coded and is reached in
#                                     tests only.)
P07_CODE = "P07"
# 4.8, 13.1: motor noise was not checked (the lab was no longer available). The data are taken as they are; it is named
# once as a limit of the triceps numbers (report.MOTOR_NOISE_LIMIT). No number, no label and no switch hangs on it.
# 9.9: the rule for an electrode replaced between rounds is not coded: none was replaced in any session (13.1).

# ---- 4.3 cleaning the muscle signal -------------------------------------------------------------------------------
MUSCLES = {"deltoid": (0, 1), "biceps": (2, 3), "triceps": (4, 5)}     # one electrode minus the other
BAND_HZ = (20.0, 450.0)             # band-pass, Butterworth
FILTER_ORDER = 4                    # run forwards and backwards (emg_process.bandpass)
DISTURBED_UV = 50_000.0             # 50 mV from the input's middle value over the recording
GUARD_STEP_UV = 200_000.0           # T_g: the filter's answer to a step of 200 mV ...
GUARD_LEVEL_UV = 1.0                # ... is still 1 microvolt or more
TUG_UV = 300.0                      # an electrode tug: the offset steps by more than 300 microvolt ...
TUG_S = 0.1                         # ... within 100 ms
TUG_LOWPASS_HZ = 5.0                # the health check's recipe (4.3): the pair low-passed at 5 Hz, ...
TUG_HOP_S = 0.01                    # ... its change over 100 ms looked at every 10 ms, ...
TUG_JOIN_S = 0.5                    # ... moments under 0.5 s apart are one tug

# ---- 4.4 envelope and resting floor; 4.5 maximum ------------------------------------------------------------------
ENV_WINDOW_S = 0.5
ENV_STEP_S = 0.01
FLOOR_WINDOW_S = 1.0
FLAT_UV = 1.0                       # a size under 1 microvolt is a flat input (4.1, 4.4)
MVC_OWN_TESTS = {"deltoid": ("A", "C"), "biceps": ("B",), "triceps": ("D",)}      # 9.8 e
MVC_DOUBT_PCT = 100.0               # 4.5: the envelope of a main or weight round passes 100 % of the maximum

# ---- 4.2 one clock ------------------------------------------------------------------------------------------------
ROBOT_EDGE_DELAY_S = 0.0085         # taken off the robot's side
SYNC_MIN_EDGES = 20
SYNC_MIN_SHARE = 0.5
MATCH_TOL_S = 0.005                 # a step counts as matched within 5 ms of the fitted line
MATCH_COARSE_TOL_S = 0.005          # study/settings.py LAMP, the first pass of the match
MATCH_COARSE_STEP_S = 0.001
MATCH_SCAN_S = 2.0                  # emg/sync_align.py: the rough times are slid by up to 2 s ...
MATCH_SCAN_STEP_S = 0.005           # ... in steps of 5 ms
MATCH_WINDOW_S = 0.02               # emg/sync_align.py: its 20 ms window, used in the second pass
PRBS_SEED = 0x7ACE

# ---- 4.6 the robot's side -----------------------------------------------------------------------------------------
W_CAP_S = 0.005                     # time weight: the time to the next sample, at most 5 ms
PIPE_AXIS_X = -0.124                # m; theta = atan2(pos_z, pos_x + 0.124)
PIPE_RADIUS = 0.20                  # m
PIPE_MIDDLE_Y = -0.035              # m; Annex A 5.5: the up-and-down strip's middle line is pos_y = -0.035
ON_PIPE_N = 2.0                     # contact_N at 2 N or more
PHASE_SIDE, PHASE_UPDOWN, PHASE_FREE = 4, 5, 7
TURN_DEG = 20.0                     # a turning point stands out by more than 20 deg (phase 5) ...
TURN_M = 0.05                       # ... or 5 cm (phase 4)
TURN_GRID_S = 0.01                  # looked for on a 10 ms grid inside the phase

# ---- 4.7 one number per round; 6.6, 6.7 the places ----------------------------------------------------------------
CELL_MIN_S = 0.5                    # a direction with under 0.5 s of signal in a cell is left out
PLACE_LOW_DEG = -15.0               # low: below -15 deg
PLACE_TOP_DEG = 5.0                 # top: above +5 deg
WINDOW_DEG = (-35.0, -5.0)          # 6.7: the two strips against each other; the number named on 6 November
SLIDING_6NOV = 0.02                 # 6.7: "while sliding" = a true speed along the surface of 2 cm/s or more

# ---- section 5 and Annex A: the device and the law ----------------------------------------------------------------
K_S = 15000.0                       # N/m, the rendered pipe's spring
C_S = 212.0                         # Ns/m, its damper
M_VIRTUAL = 3.0                     # kg
MU = 0.4                            # the pipe's friction
GAIN = 0.2                          # the stroke help's gain G
F_D = 15.0                          # N, the job's force
FELT = 0.08                         # the smallest felt change of force
TOL_N = FELT * F_D                  # 1.2 N
TOL_DEG = 4.6                       # deg: asin(0.08) = 4.59, written and scored as 4.6 (the lab scorer's LIMIT_DEG)
FULL = 0.999                        # Annex A 5.0: a ramp counts as full at 0.999 or more
BAND_MIN_S = 1.0                    # a band with under 1 s of time in a round gives no result

DOSE_LINE = 0.80                    # 5.1
C1_SLOW = 0.05                      # m/s, 5.2: slow or still is under 5 cm/s of the full speed
C1_STOP = 0.01                      # m/s, Annex A 5.2: a stop is a run under 1 cm/s
C1_SHARE = 0.95                     # lines 1 and 3
C1_SLIDE_WORSE_DEG = 0.5            # line 2
C1_LINE_C_DEG = 5.0                 # Annex A 5.2, line c, printed beside
C4_SHARE = 0.90                     # 5.3
C4_SLIDING = 0.02                   # m/s, sliding and still are split at 2 cm/s of the full speed
C4_PULL_N = -3.0                    # a pull past 3 N
C4_BESIDE_N = (1.5, 0.5)            # Annex A 5.3: the shares within 1.5 N and 0.5 N, printed beside
C2_LINE = 0.87                      # 5.4
C2_FULL_SPEED = 0.04                # m/s, Annex A 5.4: the stroke help is full from 4 cm/s
C2_CAP_N = 5.0                      # the stroke help's cap
C3_PRESS_N = 5.0                    # 5.5
C3_SHARE = 0.5
THIRD = 1.0 / 3.0                   # 5.5, 6.8: handed over a third of the press or more
SHAKE_N = 1.5                       # 5.6
SHAKE_S = 1.5
WINDOW_N = (12.0, 18.0)             # 5.7: the screen's force window
OFF_STRIP_M = 0.03                  # Annex A 5.5: more than 3 cm outside the strip
STRIP_SIDE = {"theta_deg": -20.0, "half_width_deg": 4.0}            # study/settings.py STRIP_SIDE
STRIP_UPDOWN = {"half_width_m": 0.02}                               # study/settings.py STRIP_UPDOWN
STROKES_ASKED = {PHASE_SIDE: 9, PHASE_UPDOWN: 18}
STROKE_S = 2.0

# ---- section 6 ----------------------------------------------------------------------------------------------------
BAND_LOW = 0.31                     # 6.2: the smallest kappa with the largest untouched share, 0.44 x 0.70
BAND_HIGH = 0.67                    # 6.2: the largest kappa with nothing untouched
KAPPA = 0.58                        # 6.1: the average body, used for the contact-force share (9.8)
REFERENCE = 0.80                    # 6.4: the reference line for the size, a ratio of 0.80
MOVED_SHARE = 0.20                  # 6.5: a fifth of the person's own shoulder level

# ---- section 7, 8 -------------------------------------------------------------------------------------------------
W_TOOL = 24.5                       # N
FREE_CLEAN = 0.90                   # a free round ends when 90 % of the patch is clean ...
FREE_LIMIT_S = 100.0                # ... or after 100 s
PATCH_CLEAN_SCALE = 1.0             # the screen log's patch_clean runs from 0 to 1 (checked on the pilot, section 8)
PATCH = {"theta_from": -35.0, "theta_to": 35.0, "y_from": -0.15, "y_to": 0.15}     # study/settings.py PATCH; y from the pipe's middle

# ---- section 9 ----------------------------------------------------------------------------------------------------
QUICK_LOOK = ("P01", "P02", "P03", "P04")       # 9.8 a: looked at in a quick look that was discarded
LEFT_HANDED = ("P04",)                          # 9.8 b
REFERENCE_BESIDE = (0.90, 0.70)                 # 9.8 f: the reference at 10 and 30 %
MOVED_FIXED_POINTS = (1.0, 2.0, 3.0)            # 9.8 f
STATIC_PERCENTILE = 10.0                        # 9.8 g: the level passed 90 % of the time
BIN_DEG = 5.0                                   # 9.8 j
BIN_M = 0.05
CONFIDENCE = 0.95

KINDS_ANALYSED = ("main", "weight", "first", "free")      # 4.1
KIND_LEARN, KIND_TAUGHT = "learn", "teach"                # their two uses are in 6.9
