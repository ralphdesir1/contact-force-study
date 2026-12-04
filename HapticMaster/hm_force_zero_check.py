"""hm_force_zero_check.py - how far off zero is the force sensor right now? Step S2 of the session protocol.

Double-click protocol/tools/force_zero_check.bat, hands off the handle. It only reads (get commands), it moves nothing.
The web page that zeroes the sensor shows no number; this does. Run it with no other robot program open.
"""
import math
import sys
import time

GOOD_N = 0.10       # N, GUESS: 0.02 to 0.03 N right after a zero (journal 2026-09-24 and 2026-11-02), 0.23 N before one
READS = 400         # readings to average, about half a second


def mean_force(conn, parse, reads=READS):
    rows = []
    for _ in range(reads):
        text = conn.send("get measforce")
        if text is None:
            raise ConnectionError("no reply from the robot")
        rows.append(parse(text))
        time.sleep(0.001)
    return [sum(r[i] for r in rows) / len(rows) for i in range(3)]


def report(state, calibrated, force):
    """The lines to print, and whether all is well."""
    size = math.sqrt(sum(f * f for f in force))
    lines = [f"Robot state: {state}"]
    ok = True
    if "force" in str(state).lower():
        lines.append("  Another program may still be connected to the robot. Close it, then run this again.")
        ok = False
    if str(calibrated).strip().lower() != "true":
        lines.append("  NOT ZEROED: web page http://10.30.203.58, HapticMASTER, State tab, calibrate_force_sensor, start.")
        ok = False
    lines.append(f"Hands-off force: {size:.3f} N   (x {force[0]:+.3f}, y {force[1]:+.3f}, z {force[2]:+.3f})")
    if size <= GOOD_N:
        lines.append(f"OK: under {GOOD_N} N. Write {size:.3f} on the session sheet.")
    else:
        lines.append(f"TOO HIGH: over {GOOD_N} N. Hands really off? Then zero it again on the web page and run this again.")
        ok = False
    return lines, ok


def main():
    from run_controller import FastHapticConnection, parse_vec3
    conn = FastHapticConnection()
    if not conn.connect():
        print("No connection to the robot. Check the cable and that the robot is on, then run this again.")
        return 1
    try:
        print("Hands off the handle. Reading ...")
        state, calibrated = conn.send("get state"), conn.send("get force_calibrated")
        lines, ok = report(state, calibrated, mean_force(conn, parse_vec3))
    finally:
        conn.close()
    print("\n".join(lines))
    return 0 if ok else 2


if __name__ == "__main__":
    sys.exit(main())
