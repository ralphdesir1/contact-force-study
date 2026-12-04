"""Every number of the study software, with its source and status. No other study file holds an unexplained number.

Sources: STUDY_NOW = analysis_20261106_design/STUDY_NOW_2026-11-10.md, EDGE_CASES = EDGE_CASES_2026-11-10.md in the same
folder, PLAN = study/PLAN_2026-11-11.md (section 11 lists the numbers), protocol = protocol/SESSION_PROTOCOL.md.
Plain Python so the 3.12 helper at the lab can import it too (no 3.14-only syntax).
"""
from __future__ import annotations

from dataclasses import dataclass

# The words a status may take. DECIDED: Ralph decided it. settled: settled in DECISIONS.md or the protocol. agreed: agreed
# in STUDY_NOW. default: the first value, to be revised by the rehearsals. proposed: suggested, waiting for Ralph.
# GUESS: nobody measured it. as run: the value the build's window already runs with.
STATUSES = ("DECIDED", "settled", "agreed", "default", "proposed", "GUESS", "as run")

# ---- the beat and the round ---------------------------------------------------------------------------------------
TEMPO_PER_MIN = 30           # ticks a minute; becomes the median natural pace of the rehearsal people (STUDY_NOW call 5)
COUNT_IN = 3                 # ticks before the first stroke
SPLIT = (1, 2)               # strokes sideways : strokes up and down (9 and 18 in a 60 s round)
ROUND_S = 60.0               # s, one round
ROUNDS_PER_GROUP = 2         # main rounds in each of the four groups
FEEL_S = 60.0                # s, the feel round's time with no beat after its count-in (protocol 5.0): 66 s in all
WEIGHT_WARMUP_S = 30.0       # s, the one warm-up round before the weight block
REST_S = 15.0                # s of rest after a main round inside its group, and after a free-job round without the weight
REST_LEARN_S = 10.0          # s of rest after a round of the learning part: the feel round, learn, first try, teaching
REST_WEIGHT_S = 30.0         # s of rest after a round with the tool weight: the warm-up, the weight block, the free job's
REST_NONE_S = 0.0            # s after a group's last round (the TLX that follows is the rest) and after the last round

# The tones of the beat (Task 4): frequency in Hz and length in ms. The spin lead is how long before a tick the beat
# stops sleeping and spins; the fade is the ramp at both ends of a tone so it does not click.
BEAT_TONES = {"count": (1320.0, 60.0), "tick": (880.0, 40.0), "end": (440.0, 300.0)}
BEAT_SPIN_LEAD_S = 0.020     # s, sleep until this long before a tick, then spin (2 ms ran 6 to 12 ms late: Windows sleeps in ~15 ms steps)
BEAT_WAV = {"rate_hz": 22050, "fade_ms": 5.0, "amplitude": 0.6}   # sample rate, ramp, share of full scale

# ---- the force window and the warnings ----------------------------------------------------------------------------
F_LO = 12.0                  # N, below this "Press harder" (STUDY_NOW call 2)
F_HI = 18.0                  # N, above this "Press lighter"
WARN_DELAY_S = 0.5           # s outside the window before a warning shows
WARN_SHOW_S = 0.5            # s a warning stays at least, once shown, so that it can be read
F_OFF_PIPE = 2.0             # N, under this the tool is off the pipe, not just light
OFF_PIPE_MSG_S = 5.0         # s off the pipe before "Put the tool back on the strip"
OFF_STRIP_M = 0.03           # m away from the strip ...
OFF_STRIP_S = 1.0            # ... for this long before "Back to the strip"
USE_PROPOSED_MESSAGES = True  # the two EDGE_CASES messages are shown; Ralph can turn them off

# ---- paint and the strips -----------------------------------------------------------------------------------------
PAINT_SHARE = 0.12           # share of the paint one pass removes in the window
STRIP_SIDE = {"theta_deg": -20.0, "half_width_deg": 4.0, "y_from": -0.15, "y_to": 0.15}
STRIP_UPDOWN = {"y": 0.0, "half_width_m": 0.02, "theta_from": -40.0, "theta_to": 30.0}
PATCH = {"theta_from": -35.0, "theta_to": 35.0, "y_from": -0.15, "y_to": 0.15}     # y in m from the pipe's middle
PAINT_GRID = {"cell_deg": 2.0, "cell_m": 0.01, "brush_deg": 4.0, "brush_m": 0.02}   # cell sizes and the brush's reach
FREE_CLEAN_AT = 0.90         # share clean at which the free job ends
FREE_MAX_S = 100.0           # s, the free job ends here at the latest
FREE_SPOT_S = 0.6            # s in the window to clean one spot of the patch

# ---- the TV screen (tv.py): sizes are shares of the figure's height or width, so one layout serves every screen ------
TV_FONT = {"big": 0.062, "words": 0.042, "warning": 0.060, "number": 0.045, "timer": 0.034, "title": 0.070,
           "scale": 0.036, "hint": 0.032, "message": 0.060, "digit": 0.034}          # share of the height, text height in px
TV_SLOT = {"left_x": 0.03, "left_w": 0.46, "big_top": 0.95, "words_top": 0.76, "words_floor": 0.44, "warn_top": 0.40,
           "number_top": 0.21, "timer_text_y": 0.075, "bar_y": 0.03, "bar_h": 0.030, "bar_x": 0.03, "bar_w": 0.94,
           "text_floor": 0.12, "pipe_box": (0.50, 0.08, 0.50, 0.80), "pipe_margin": 0.04, "line_space": 1.25}   # shares; the pipe box is the build's axes
TV_LOOK = {"background": "#1e2329", "paint": (0.98, 0.80, 0.25), "steel": (0.79, 0.83, 0.87),
           "pipe": (0.77, 0.28, 0.18), "pipe_share": 1.0, "ink": "#f2f4f6", "words": "#FAC775",
           "warning_ink": "#1e2329", "warning_pad": 0.35, "shine_gain": 0.16, "shine_deg": 26.0, "shine_width_deg": 10.0,
           "edge_share": 0.55, "edge_px": 0.004, "ball": "#e3e8ed", "ball_shine_share": 0.30, "ball_shine_off": 0.007,
           "ball_shadow": 0.35, "ball_shadow_off": 0.008,
           "soft": "#c9d1d9", "warning": "#c9d1d9", "warning_harder": "#4EA1FF", "warning_lighter": "#F28C28",
           "bar_back": "#39424c", "bar_fill": "#7FE7C4", "end_mark": "#f2f4f6",
           "light_base": 0.55, "light_gain": 0.45, "light_rate": 1.2, "inactive_share": 0.45, "mark_over": 1.5,
           "mark_px": 0.008, "ball_px": 0.034, "ball_edge_px": 0.003, "gap_px": 0.004, "dash": (4.0, 3.0),
           "marker": "#FAC775", "scale_px": 0.006}   # colours as strings; sizes as shares of the height

TV_ASK = {"wide": 0.90, "title_top": 0.92, "text_top": 0.76, "scale_y": 0.50, "scale_x0": 0.12, "scale_x1": 0.88,
          "tick_half": 0.022, "marker_half": 0.018, "digit_top": 0.44, "end_top": 0.37, "end_w": 0.34, "hint_top": 0.22,
          "message_y": 0.55}   # the 0 to 10 and TLX screens and the centred messages, shares of the figure
TV_VIEW = {"elev": 12.0, "azim": -90.0, "zoom": 1.45, "pad_y": 0.12, "pad_y_far": 0.02, "pad_z": 0.02,
           "ref_inches": (12.8, 6.12)}   # the build's 3D view (window.py); the figure size only sets the hidden axes' pixels

# ---- weight, runs and the participant's keys ----------------------------------------------------------------------
W_BLOCK = 24.5               # N, the tool weight of the weight block
WEIGHT_CLEARED = True        # lab test 10 ran at the robot on 12 November; Ralph switched it on that day
MAX_RUNS = 3                 # runs of one round in all, every run counts
LIFT_CLEAR_M = 0.02          # m the tool must be off the pipe before a round ends
LIFT_TIMEOUT_S = 10.0        # s to wait for the lift before the experimenter is asked
FINISHED_GRACE_S = 2.0       # s the round's "saved" message may come after its loop's finished flag
BEAT_LEAD_S = 0.6            # s, the beat process starts this long before the first tick
QUESTION_MARKS = 11          # the 0 to 10 question: 11 marks, 0 to 10
QUESTION_START = 5           # the 0 to 10 marker starts in the middle
TLX_MARKS = 21               # each TLX scale: 21 marks
TLX_START = 10               # the 21-mark TLX marker starts in the middle
KEY_GUARD_S = 1.0            # s, a second Space or Enter inside this is ignored
ARROW_GUARD_S = 0.15         # s, arrow key repeat guard
BEHIND_OFFER_S = 120.0       # s behind the plan before a cut is offered
LOG_MINUTES = 3.0            # minutes of loop log room per round
MIN_FREE_GB = 15.0           # GB free on the disk at the start
FRAME_MS = 50                # ms between TV frames
REPLACE_TRIES = 5            # tries of a file's replace (session.json, round.pid) that Windows refuses for a moment ...
REPLACE_PAUSE_S = 0.01       # ... s apart: at most 40 ms in all, inside one FRAME_MS tick

# ---- the study's controller (the build's law, unchanged) ----------------------------------------------------------
CONTROLLER = {"normal": "hold", "referee": True, "G": 0.2, "F_d": 15.0, "mu": 0.4, "window": 30, "press": "fill",
              "gate_acts": False, "guard_acts": False, "joined": False, "fence": True}

# ---- the lamps (they flag only what broke; everything else goes to lamps.json) -------------------------------------
LAMP = {"emg_alive_uv": 1.0, "emg_nan_share": 0.01, "sync_min_edges": 20, "help_on_n": 1.0,
        "gap_over_ms": 5.0, "phase_from": 3, "phase_to": 6, "match_coarse_tol_s": 0.005, "match_coarse_step_s": 0.001,
        "match_tol_s": 0.005, "sync_min_match_share": 0.5, "stroke_phases": (3, 4, 5, 7)}

# ---- the short run on the stand-in only: 3 count-in + 1 + 2 strokes ------------------------------------------------
QUICK = {"length_s": 12.0, "rest_s": 1.0, "free_max_s": 15.0, "warmup_s": 12.0}

# ---- the stand-in (stand_in.py): no robot; numbers of the made-up sync input and the scripted person only -----------
STAND_IN_POT1 = 0.5          # the stand-in's sync input while the sync signal is high; 0 while low
STAND_IN_HAND = {"press_off_n": 15.0, "press_on_n": 3.0, "dip_n": 10.0, "dip_s": 1.0, "dip_after_s": 0.5,
                 "clear_m": 0.03, "slide_mps": 0.2}

# ---- the EMG and sync helper (emg_sync_helper.py) -----------------------------------------------------------------
HELPER = {"rate_hz": 2000, "poll_s": 0.005, "status_window_s": 1.0, "port": "COM3", "baud": 921600,
          "serial_timeout_s": 0.002, "stand_in_trigger_base": 2.0, "stand_in_burst_period_s": 6.0,
          "stand_in_burst_len_s": 1.5, "stand_in_burst_gain": 4.0, "start_folder": "helper_start",
          "flush_s": 1.0, "read_bytes": 4096, "tries": 5, "retry_s": 1.0, "t_dev_step_us": 10000, "drain_max": 50,
          "fallback_tries": 20}

# ---- approvals (call 1) -------------------------------------------------------------------------------------------
FINGERPRINT_HEX = 16         # hex characters of the sha256 kept as a fingerprint

# ---- the shell (session.py) and the laptop panel (laptop.py) ------------------------------------------------------
LOOP_HUNG_S = 30.0           # s without a beat from a loop that is up and not stopping: LOOP HUNG, then saved and ended
NO_REPLY_RED = 100           # readings with no reply before the red "NO LINK TO THE ROBOT" line
FOCUS_EVERY_S = 0.5          # s between looks at the keyboard focus
HELPER_ASK_S = 1.0           # s between the shell's status questions to the EMG and sync helper (the laptop's dots)
HELPER_REPLY_S = 5.0         # s the shell waits for the helper's "released" or "reopened" around the signal check
HELPER_SILENT_S = 5.0        # s without an answer to the status question before the laptop's red "THE EMG HELPER DOES
#                              NOT ANSWER" and empty dots (asked every HELPER_ASK_S; not while it has let the Porti7 go)
HELPER_OPEN_S = 30.0         # s the same, at the helper's start: it answers nothing until it has opened the Porti7
SIGNAL_CHECK_MAX_S = 300.0   # s the signal check's window may stay open before the laptop asks to close it
PROCESS_END_S = 10.0         # s a round process may stay alive after its loop has finished before the shell ends it
TCP_TABLE_TRIES = 3          # reads of Windows' TCP table before a real round (another program on the robot?)
PATH_CHARS = 1024            # characters room for a program's path, to name the other program on the laptop
QUIT_WAIT_S = 30.0           # s at the session's end for the lamps still running and the helper to close
TV_DPI = 100                 # dots per inch of the TV's figure (matplotlib's default, as the build's window ran it)
TV_ON_LAPTOP = {"x": 0.52, "y": 0.04, "w": 0.46, "h_per_w": 0.5625}  # no TV found: the TV window on the laptop,
#                                                         shares of its screen; 16:9 like the TV (9 / 16 = 0.5625)
LAPTOP = {"x": 0.01, "y": 0.02, "w": 0.48, "h": 0.90, "wrap": 0.95, "say_wrap": 0.85, "red": 15, "step": 14,
          "say": 15, "text": 12, "small": 10, "pad": 6,   # the laptop panel: shares of the screen; the text's wrap as a
          "min_scale": 0.55, "scale_step": 0.05, "min_font": 7, "fit_wait_ms": 120}
#     share of the panel's width (the words to say leave room for the DRAFT tag); fonts in points; padding in pixels;
#     when the rows are taller than the window, every font shrinks in steps of scale_step down to min_scale (never
#     below min_font points), once the window has been still for fit_wait_ms (home practice 12 Nov: a long step ran off
#     the bottom of the window)
TK_KEY_MODIFIERS = {"ctrl": 1 << 2, "alt": 1 << 17}   # Tk's event.state bits on Windows: a key pressed with either is
#                                                       not passed on (Ctrl+C is not C)
# the stand-in's scripted keyboard (stand_in.KeyboardDriver) and fault script (stand_in.FaultScript)
DRIVER = {"rest_s": 0.5, "mark_m": 0.03, "n_after_s": 0.5, "answer_s": 2.0, "first_key_s": 0.3, "arrow_every_s": 0.2,
          "enter_gap_s": 0.2, "n_again_s": 5.0, "end_wait_s": 60.0, "ctl_after_s": 0.4, "behind_margin_s": 10.0,
          "kill_exit": 3}
# Set by tests/conftest.py (controller ruling of 11 November, after a test started the real program): while it is set,
# the session program, a round's process and the EMG helper refuse at once anything but the stand-in, and no window
# opens. Spawned processes and subprocesses inherit it.
TEST_GUARD_ENV = "HM_STUDY_TESTS"

# ---- minutes per step kind: 45.0 for one code with the weight block (two rounds per group, four free-job rounds, a TLX
#      after each free-job round) ---------------------------------------------------------------------------------------
MINUTES = {"sit": 4.0, "round_feel": 1.5, "round_practice": 1.25, "round_main": 1.5, "round_warmup": 1.0,
           "round_free": 2.0, "tlx": 0.5, "break": 0.25}

SOURCES = {
    "TEMPO_PER_MIN": ("STUDY_NOW call 5", "default"),
    "COUNT_IN": ("STUDY_NOW", "agreed"),
    "SPLIT": ("STUDY_NOW: 9 sideways, 18 up and down", "default"),
    "ROUND_S": ("STUDY_NOW call 3; PILOT1 (12 November): 60 s rounds gave a steady EMG level, within a group 0.3 to 0.6 "
                "%MVC apart at the front of the shoulder (protocol/PILOT1_NOTES_2026-11-12.md, item 12)", "default"),
    "ROUNDS_PER_GROUP": ("Ralph, 12 November, after the pilot: two rounds per group in place of three (STUDY_NOW's "
                         "three). The pilot's check: with each group's third round left out, help off minus on at the "
                         "front of the shoulder was 2.6 against 2.7 %MVC, and 3.3 against 3.5 on the design's main window "
                         "(up and down, theta -35 to -5 deg); protocol/PILOT1_NOTES_2026-11-12.md, item 12", "DECIDED"),
    "FEEL_S": ("protocol 5.0, \"the count-in, then 60 s with no beat\"; Ralph, 12 November: 60 s after the count-in, "
               "not from the first tick as the other rounds", "DECIDED"),
    "WEIGHT_WARMUP_S": ("DECISIONS, STUDY_NOW", "default"),
    "REST_S": ("Ralph, 12 November, after the pilot: 15 s inside a group ('15 seconds is good'); STUDY_NOW had 30 s after "
               "every round. Also after a free-job round without the weight (protocol/PILOT1_NOTES_2026-11-12.md, item 7)",
               "DECIDED"),
    "REST_LEARN_S": ("Ralph, 12 November, after the pilot: the learning part 'could be just 10 seconds', its rounds carry no "
                     "weight", "DECIDED"),
    "REST_WEIGHT_S": ("Ralph, 12 November, after the pilot: 'when there is weight of the 2.5kg, then 30 seconds is nice "
                      "rest' (the biceps worked at 17 to 23 %MVC in the pilot's weight rounds)", "DECIDED"),
    "REST_NONE_S": ("Ralph, 12 November, after the pilot: no rest right before the TLX ('answering the TLX already is "
                    "some rest'); mine, the same after the session's last round, where the end chat follows. Since 13 "
                    "November a TLX follows every free-job round too, so those have no rest either", "DECIDED"),
    "BEAT_TONES": ("BUILD_PLAN Task 4: count 1320 Hz 60 ms, tick 880 Hz 40 ms, end 440 Hz 300 ms", "GUESS"),
    "BEAT_SPIN_LEAD_S": ("BUILD_PLAN Task 4 said 2 ms; measured 6 to 12 ms late on this laptop (sleep steps ~15 ms), so 20 ms", "as run"),
    "BEAT_WAV": ("mine: 22050 Hz mono 16 bit, 5 ms ramps, 60 % of full scale", "GUESS"),
    "F_LO": ("STUDY_NOW call 2", "default"),
    "F_HI": ("STUDY_NOW call 2", "default"),
    "WARN_DELAY_S": ("STUDY_NOW call 2", "default"),
    "WARN_SHOW_S": ("Ralph, 12 November, after the second run at the robot: a warning went again so fast that it could not be "
                    "read; 'extend with 0.5 seconds or something like that, or even less'. Mine: as a least time on the screen, so a "
                    "warning that was up longer goes at once, as before", "default"),
    "F_OFF_PIPE": ("mine (PLAN section 11)", "GUESS"),
    "OFF_PIPE_MSG_S": ("EDGE_CASES", "proposed"),
    "OFF_STRIP_M": ("EDGE_CASES", "proposed"),
    "OFF_STRIP_S": ("EDGE_CASES", "proposed"),
    "USE_PROPOSED_MESSAGES": ("EDGE_CASES: the two proposed messages", "proposed"),
    "PAINT_SHARE": ("mine, from STUDY_NOW call 4", "GUESS"),
    "STRIP_SIDE": ("STUDY_NOW: theta -20 deg, 30 cm; the 4 deg half width (8 deg around, 2.8 cm) is mine", "GUESS"),
    "STRIP_UPDOWN": ("STUDY_NOW: middle, theta -40 to +30 deg; the 2 cm half width (4 cm along) is mine", "GUESS"),
    "PATCH": ("STUDY_NOW: theta -35 to +35 deg, 30 cm wide", "default"),
    "PAINT_GRID": ("mine: a cell is 2 deg x 1 cm, the brush reaches 4 deg and 2 cm from the tool's point", "GUESS"),
    "FREE_CLEAN_AT": ("STUDY_NOW", "default"),
    "FREE_MAX_S": ("STUDY_NOW", "default"),
    "FREE_SPOT_S": ("paint spike version 3 (0.2 + 0.4 s)", "GUESS"),
    "W_BLOCK": ("DECISIONS, STUDY_NOW", "settled"),
    "WEIGHT_CLEARED": ("lab test 10 ran at the robot on 12 November (experiments/build_weight_20261112_115346: carried "
                       "15 N, relaxed the law's contact); Ralph switched the weight block on the same day", "DECIDED"),
    "MAX_RUNS": ("STUDY_NOW (2 repeats); PLAN call 3", "proposed"),
    "LIFT_CLEAR_M": ("mine", "GUESS"),
    "LIFT_TIMEOUT_S": ("mine", "GUESS"),
    "FINISHED_GRACE_S": ("mine: the loop puts 'saved' on its queue just before it sets finished, and the queue's feeder "
                         "thread can deliver it later; a finished loop with no 'saved' after this saved nothing", "GUESS"),
    "BEAT_LEAD_S": ("mine", "GUESS"),
    "QUESTION_MARKS": ("protocol 6.6: a row of 0 to 10 (Ralph, 10 November, O37)", "settled"),
    "QUESTION_START": ("mine: the middle of 0 to 10", "GUESS"),
    "TLX_MARKS": ("protocol 6.7: NASA-TLX, a scale with 21 marks", "settled"),
    "TLX_START": ("mine: the middle of 21 marks", "GUESS"),
    "KEY_GUARD_S": ("the build's rule: a held key fires once", "as run"),
    "ARROW_GUARD_S": ("mine", "GUESS"),
    "BEHIND_OFFER_S": ("mine", "GUESS"),
    "LOG_MINUTES": ("mine: the longest round is about 2 minutes", "GUESS"),
    "MIN_FREE_GB": ("mine: two sessions and margin", "GUESS"),
    "TV_FONT": ("mine; the build's window.py ran 28, 24 and 20 pt on a 612 px high window (0.064, 0.054, 0.045 of its height)", "GUESS"),
    "TV_SLOT": ("mine; the pipe box is the build's axes [0.50, 0.08, 0.50, 0.80] (window.py, measured on the TV on 5 November)", "GUESS"),
    "TV_LOOK": ("window.py and paint_pipe_spike.py: background, steel, shading 0.55 + 0.45 cos(1.2 theta), ball, dashed gap line; "
                "the 45 % of the strip not in use is STUDY_NOW; the rest is mine. Ralph, 12 November, after the first robot "
                "run (the pipe, steel at 45 %, looked grey and sad beside the lab tests' window): the pipe's body is the "
                "lab tests' primer red at full brightness (pipe, pipe_share), and the paint to sand off is yellow, so that "
                "it shows on the red and sands to steel; the yellow is mine, proposed. Looks only, the same day, from the lab "
                "tests' window (Ralph: 'just cosmetics', 'more 3D'): the words bold in its amber (words), the warning dark "
                "on an amber box so it still stands apart (warning_ink, warning_pad in font sizes), a band of shine on the "
                "pipe (shine_gain added at shine_deg, shine_width_deg wide), darker rims at the pipe's two ends "
                "(edge_share of the body's colour, edge_px of the height), and the ball as a sphere (its colour, a small "
                "shine, and a shadow on the pipe only while the tool is off it: on the real TV a shadow under a touching ball "
                "made it look lifted, Ralph; shares of its size and of the height). All mine. Ralph, 12 November, after "
                "the pilot: colour on the two press warnings so they can be told apart from the corner of the eye ('blue "
                "and orange'): 'Press harder' on a blue box (warning_harder), 'Press lighter' on an orange box "
                "(warning_lighter), cold for too light and hot for too hard (mine); the two strip warnings on a light grey "
                "box (warning), so that orange means one thing only (mine)", "proposed"),
    "TV_ASK": ("mine: the question screens use the whole width, the scale in the middle, the end words under its ends", "GUESS"),
    "TV_VIEW": ("window.py run_window: view_init(elev=12, azim=-90), set_box_aspect(..., zoom=1.45), limits padded by 0.12, 0.02, 0.02; "
                "FIG_SIZE (12.8, 6.12) in, measured on the TV on 5 November", "as run"),
    "FRAME_MS": ("the build's window.py", "as run"),
    "REPLACE_TRIES": ("mine: Windows refuses os.replace while another program (the virus scanner, the search indexer, an "
                      "editor) has the target open, for a moment; the end-to-end check of 12 November saw it once on "
                      "session.json (WinError 5), and the next save a moment later went through", "GUESS"),
    "REPLACE_PAUSE_S": ("mine: four pauses of 10 ms, at most 40 ms in all, inside one FRAME_MS tick", "GUESS"),
    "CONTROLLER": ("DECISIONS.md and STUDY_NOW (window 30: DECISIONS 2026-11-11)", "DECIDED"),
    "LAMP": ("PLAN section 8 and Ralph's rule of 11 November (evening): a lamp is red only when something broke. "
             "emg_alive_uv 1.0 and emg_nan_share 0.01: the helper's status check (a pair under 1 uV RMS, or more than 1 % NaN, "
             "is flat), mine; sync_min_edges 20: fewer rising edges than that cannot be matched, mine; "
             "help_on_n 1.0 N: the robot's press that counts as the help having started, mine; "
             "gap_over_ms 5.0: the build's gap counter (gaps_over_5_ms in the header); "
             "phase_from 3 and phase_to 6: the stroke phases of round_session.PHASES, count-in to ending; "
             "match_coarse_tol_s 0.005 and match_coarse_step_s 0.001: the first pass of the edge match, narrower than "
             "sync_align's 0.02 and 0.005 so the offset lands in the middle of the plateau (mine); "
             "match_tol_s 0.005: an edge counts as matched only when it lies within this of the recorder's clock line "
             "against the chips (sync_align's 0.02 window against the PC's timing matched almost any edge; the September "
             "sync tests' residuals are 0.14 to 0.5 ms; coordinator review 11 November, my choice of the second option); "
             "sync_min_match_share 0.5: at least this share of a recorder's edges must match "
             "(September tests: 1.0; a recorder on the wrong signal matches about 0.1 to 0.3; mine); "
             "stroke_phases 3, 4, 5, 7: round_session.PHASES' count-in, the two strips and the free movement (the free "
             "job, the feel round); one the "
             "program sent the loop (keys.csv) and no sample holds means the robot file is incomplete (final review "
             "I2, 12 November)", "GUESS"),
    "QUICK": ("mine: 3 count-in + 1 + 2 strokes, stand-in only", "proposed"),
    "STAND_IN_POT1": ("BUILD_PLAN Task 3; stand-in only: any two levels serve sync_align's midpoint (the robot reads "
                      "about 0.015 rad low and 2.4 rad high, emg/micropython/blink.py)", "default"),
    "STAND_IN_HAND": ("BUILD_PLAN Task 3: 15 N help off, 3 N help on, the dip 10 N for 1 s, 3 cm clear; mine: the dip "
                      "0.5 s into a strip, the slide between the strips at 0.2 m/s", "GUESS"),
    "HELPER": ("emg_live.py (2000 Hz, Dig base 2.0), prbs_serial_logger.py (baud 921600, timeout 0.002 s, COM3 from the lab "
               "notes); mine: 5 ms poll, the last 1 s for status, a stand-in burst of 1.5 s every 6 s at 4 times the rest "
               "level, the first folder before any segment command; "
               "flush every 1 s (a kill loses at most that), drain at most 50 pumps at a cut, 20 fallback folder names; read size, "
               "tries and retry delay as emg_live.py and prbs_serial_logger.py use them; t_dev step 10000 us = one chip at 100 a "
               "second (the stand-in Pico)", "GUESS"),
    "FINGERPRINT_HEX": ("BUILD_PLAN Task 3: the first 16 hex of the sha256", "default"),
    "LOOP_HUNG_S": ("the build's window.py LOOP_HUNG_S: over the slowest stop on a dead link, 21 s", "as run"),
    "NO_REPLY_RED": ("the build's window.py NO_REPLY_RED: under 0.1 s at 1 kHz", "as run"),
    "FOCUS_EVERY_S": ("the build's window.py FOCUS_EVERY_S", "as run"),
    "HELPER_ASK_S": ("BUILD_PLAN Task 10: the helper's status asked once a second", "default"),
    "HELPER_REPLY_S": ("mine: the helper answers a command within one 5 ms poll and a drain; 5 s is far past that", "GUESS"),
    "HELPER_SILENT_S": ("mine: a helper that runs answers the status question within one 5 ms poll (HELPER poll_s), so "
                        "five questions without an answer is not a slow reply (review of Task 10, finding 2: 'a few "
                        "seconds')", "GUESS"),
    "HELPER_OPEN_S": ("mine: the helper reads no command before it has opened the Porti7 (emg_sync_helper.RealEmg: found "
                      "in up to 5 tries 1 s apart, then opened in up to 5 more, HELPER tries and retry_s) and the sync "
                      "board: about 10 s at most, plus the TMSi software's loading", "GUESS"),
    "SIGNAL_CHECK_MAX_S": ("mine: emg/signal_check.py measures 5 s at rest and 3 s per muscle with the words between, a "
                           "minute or two; a lead fixed on the way takes longer; past 5 minutes its window is likely "
                           "forgotten, and no EMG is recorded while it holds the Porti7 (review of Task 10, finding 3)",
                           "GUESS"),
    "PROCESS_END_S": ("mine: a round's process ends milliseconds after its loop sets finished; one still alive after 10 s "
                      "is stuck in its exit and has already shut the device down and saved", "GUESS"),
    "TCP_TABLE_TRIES": ("mine (final review I3, 12 November): the TCP table can grow between the call that sizes its "
                        "buffer and the one that reads it; three reads give it room, and a table that still cannot be "
                        "read lets the round start, logged (the check never stops the experiment by itself)", "GUESS"),
    "PATH_CHARS": ("mine: Windows' long paths fit; only the program's file name is shown on the laptop", "GUESS"),
    "QUIT_WAIT_S": ("mine: the lamps of one round take a few seconds; the helper closes in under one", "GUESS"),
    "TV_DPI": ("matplotlib's default dpi, which the build's window.py ran its FIG_SIZE at", "as run"),
    "TV_ON_LAPTOP": ("mine: with no TV the TV window sits on the right of the laptop's screen, 16:9 like the TV "
                     "(tv_panel.py's LAPTOP_WINDOW is 960 x 540)", "GUESS"),
    "LAPTOP": ("mine: the laptop panel on the left of the laptop's screen; fonts in points", "GUESS"),
    "TK_KEY_MODIFIERS": ("Tk's event.state on Windows as matplotlib's Tk backend reads it (_backend_tk.FigureCanvasTk."
                         "_mpl_modifiers, matplotlib 3.10: ctrl 1 << 2, alt 1 << 17). The build's window took its keys "
                         "through it, and its KEYMAP holds no 'ctrl+' or 'alt+' name, so it passed no key pressed with "
                         "Ctrl or Alt either. Tk on Windows sets Num Lock as Mod1 (1 << 3), which does not count here: "
                         "the keypad's digits need it", "as run"),
    "DRIVER": ("BUILD_PLAN Task 10: Space after 0.5 s resting on the start mark, answers within 2 s, N after 0.5 s; "
               "mine: on the mark within 3 cm on the surface (the stand-in hand lands on it exactly), "
               "the first answer key after 0.3 s, arrows 0.2 s apart (over ARROW_GUARD_S), Enter 0.2 s after the "
               "last arrow, N again every 5 s while a step waits, N at the end step once the lamps are in or after "
               "60 s, the experimenter's digit or Y 0.4 s after his R, Q or H, the clock set 10 s past the cut offer, "
               "exit code 3 for the scripted kill; stand-in only", "GUESS"),
    "MINUTES": ("STUDY_NOW: 4, 2.5, 2.5, 2.5, 21, 7 and 4 minutes, 43.5 in all; round_feel 1.5: the protocol's Timeline "
                "(\"plus the feel round of 5.0 (about 1.5)\"; its 60 s and 30 s of rest), 45.0 in all. 12 November, after "
                "the pilot: two rounds per group (8 main rounds, not 12) and four free-job rounds (not 2) make it 43.0; "
                "13 November, a TLX after each free-job round (4 x 0.5) makes it 45.0. "
                "The pilot ran 63.4 minutes at the robot: these minutes leave out the words steps, the chats and the "
                "zero check, so the clock runs behind the plan", "default"),
}


@dataclass(frozen=True)
class RoundTiming:
    """Times in s from the first count-in tick."""
    period_s: float
    n_count: int
    n1: int              # strokes of the first strip (sideways)
    n2: int              # strokes of the second strip (up and down)
    length_s: float
    t_strokes_s: float   # the first stroke tick
    t_switch_s: float    # the first tick of the second strip


def round_timing(length_s: float, tempo_per_min: float = TEMPO_PER_MIN, count_in: int = COUNT_IN,
                 split: tuple = SPLIT) -> RoundTiming:
    """Beats = length / period; strokes = beats - count-in; the first strip gets split[0] of every sum(split) strokes.
    A partial beat or a partial stroke count is refused: the rounds must end on a tick."""
    period = 60.0 / tempo_per_min
    beats = length_s / period
    if abs(beats - round(beats)) > 1e-9:
        raise ValueError("a %g s round holds %g beats at %g a minute: not whole" % (length_s, beats, tempo_per_min))
    beats = int(round(beats))
    strokes = beats - count_in
    if strokes < 1 or (strokes * split[0]) % sum(split) != 0:
        raise ValueError("%d strokes do not split %d:%d into whole strokes" % (strokes, split[0], split[1]))
    n1 = strokes * split[0] // sum(split)
    return RoundTiming(period_s=period, n_count=count_in, n1=n1, n2=strokes - n1, length_s=float(length_s),
                       t_strokes_s=count_in * period, t_switch_s=(count_in + n1) * period)


def rest_after(kind: str, weight: bool) -> float:
    """The rest after a round (Ralph, 12 November, after the pilot): REST_WEIGHT_S with the tool weight, REST_LEARN_S in
    the learning part, REST_S otherwise (a main round inside its group, a free-job round without the weight).
    order.build_steps gives a group's last round and the session's last round REST_NONE_S."""
    if weight:
        return REST_WEIGHT_S
    if kind in ("feel", "learn", "first", "teach"):
        return REST_LEARN_S
    return REST_S
