"""
emg_config.py - the one place for the electrode map and the EMG processing constants.

Printed into every derived file so the pair-to-muscle map is never ambiguous
(DIGITAL_PIPELINE_PLAN.md section 5). Fixed 2026-09-16 after the forearm self-test.

Porti7 unipolar inputs 1..16 are channel indices 0..15 in recording.csv (columns ch<idx>_<name>).
A muscle is the difference of two unipolar inputs (proximal minus distal); single unipolar channels
carry about 100 uV of common-mode noise from the amplifier's average reference and are never used alone.
"""

# muscle key: (positive channel index, negative channel index, full name)
# 2026-11-06 (Ralph): the study's three muscles, no fourth, on the leads as plugged in at the lab (inputs 1 to 6; the lead
# in input 7 comes out). Until now: ECR 0-1, AD 2-3, BB 4-5, UT 6-7; the September self-tests ran on that map and their
# derived files carry it in their snapshot.
MUSCLES = {
    "AD": (0, 1, "anterior deltoid"),               # Porti7 inputs 1, 2
    "BB": (2, 3, "biceps brachii"),                 # inputs 3, 4
    "TB": (4, 5, "triceps brachii, lateral head"),  # inputs 5, 6
}
GROUND = "green lead in the GND socket, electrode on the ulnar styloid"

# processing (offline, zero-phase)
BANDPASS_HZ = (20.0, 450.0)     # Butterworth band-pass edges
FILTER_ORDER = 4                # sosfiltfilt doubles the effective order
NOTCH_HZ = None                 # 50.0 enables a mains notch; OFF: self-test 2026-09-16 showed no 50 Hz line
RMS_WINDOW_S = 0.5              # protocol: MVC reference = maximum 500 ms RMS window; trials use the same window
ENVELOPE_STEP_S = 0.01          # envelope evaluated every 10 ms (100 Hz)
FATIGUE_THRESHOLD_PCT = 30.0    # Jonsson 1982 sustained-load threshold used in the protocol
MVC_ATTEMPTS_EXPECTED = 3       # 3 x 3 s per muscle, 60 s rest between attempts of one muscle
REST_SECONDS = 1.0              # resting RMS taken from the first second of each recording (electrode check)
REST_FLOOR_WARN_UV = 30.0       # resting RMS above this = check the electrode (self-tests: 12-25 uV, NuPrep only)


def config_snapshot():
    """Everything above as a plain dict, for the metadata of the derived files."""
    return {
        "muscles": {k: {"pos_ch": v[0], "neg_ch": v[1], "name": v[2]} for k, v in MUSCLES.items()},
        "ground": GROUND,
        "bandpass_hz": list(BANDPASS_HZ), "filter_order": FILTER_ORDER, "notch_hz": NOTCH_HZ,
        "rms_window_s": RMS_WINDOW_S, "envelope_step_s": ENVELOPE_STEP_S,
        "fatigue_threshold_pct": FATIGUE_THRESHOLD_PCT, "mvc_attempts_expected": MVC_ATTEMPTS_EXPECTED,
        "rest_seconds": REST_SECONDS, "rest_floor_warn_uv": REST_FLOOR_WARN_UV,
    }
