# main.py - PRBS-15 sync generator for Raspberry Pi Pico 2 running MicroPython.
#
# Same parameters as Bas Wingen's STM32 firmware and as emg/arduino/prbs_sync/prbs_sync.ino:
# PRBS-15, taps 14 and 13, seed 0x7ACE. Chip rate CHIP_HZ below (20 chips per second = 50 ms chips since
# 2026-09-15: the HM pot input rises in about 5 ms but decays with a time constant of about 28 ms, so
# 10 ms chips were smeared on the HM side; the Porti7 TRIG does not care either way).
#
# Wiring (3.3 V logic), drawing in emg/docs/sync_wiring.png (design of 2026-09-07, 4N35 optocoupler):
#   GP15 -> LEMO centre (Porti7 TRIG); GND -> LEMO shell. The TRIG input is isolated inside the Porti7.
#   GP14 -> 330 R -> 4N35 pin 1 (LED anode); GND -> 4N35 pin 2 (LED cathode).
#   4N35 pin 5 (collector) -> 470 k -> HM arm socket pin 8 (pot1 positive side); (was 1.1 k / 10 k; 470 k chosen
#   2026-09-16 because the fast full-swing step coupled into the Fx force reading, see lab journal)
#   4N35 pin 4 (emitter) -> HM arm socket pin 7 (pot1 wiper). Nothing else touches the HM socket.
#   If pot1dir does not move with the LED on, swap the 4N35 pin 4 / pin 5 connections.
#   GP14 and GP15 carry the same pattern; two pins so the TRIG input and the LED do not share one
#   GPIO's drive current. Never connect Pico GND or 3V3 to the HM side.
#
# Serial (USB CDC, any baud): one line per chip  "P,<tick>,<level>,<t_us>", header line starts with '#'.
# The hardware timer sets the pace, so there is no cumulative drift; the print happens after the pin
# is already set, so its jitter does not touch the edge timing.
#
# Install: copy the MicroPython UF2 for Pico 2 (RP2350) onto the RP2350 drive once, then copy this file
# to the board as main.py (Thonny, or mpremote cp main.py :main.py). It starts on every power-up.

from machine import Pin, Timer
import time
import sys

PRBS_PIN = 15         # -> Porti7 TRIG (LEMO centre)
OPTO_PIN = 14         # -> 330 R -> 4N35 LED (HM side)
CHIP_HZ = 20          # was 100; HM pot input falls with tau ~28 ms (measured 2026-09-15), 50 ms chips needed
SEED = 0x7ACE

out = Pin(PRBS_PIN, Pin.OUT, value=0)
opto = Pin(OPTO_PIN, Pin.OUT, value=0)
led = Pin("LED", Pin.OUT, value=0)

state = SEED
tick = 0
pending = []          # (tick, level, t_us) produced in the timer callback, printed in the main loop


def prbs_next():
    global state
    b14 = (state >> 14) & 1
    b13 = (state >> 13) & 1
    newbit = b14 ^ b13
    state = ((state << 1) | newbit) & 0x7FFF
    return newbit


def on_timer(t):
    global tick
    level = prbs_next()
    out.value(level)
    opto.value(level)
    led.value(level)
    t_us = time.ticks_us()
    tick += 1
    pending.append((tick, level, t_us))


print("# prbs15 seed=0x7ACE chip_hz=%d pins=GP15(TRIG),GP14(4N35) format=P,tick,level,t_us micropython" % CHIP_HZ)
timer = Timer(-1)
timer.init(freq=CHIP_HZ, mode=Timer.PERIODIC, callback=on_timer)

while True:
    while pending:
        tk, lv, tu = pending.pop(0)
        print("P,%d,%d,%d" % (tk, lv, tu))
    time.sleep_ms(1)
