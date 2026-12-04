"""The sync board's PRBS-15, and its level at a wall-clock time (the stand-in's copy of what the board sends).
The sequence is the same as emg/sync_align.py::prbs15 (taps 14 and 13, seed 0x7ACE). No numpy: both Pythons import it."""
from __future__ import annotations

import math

SEED = 0x7ACE        # the sync board's seed (emg/sync_align.py)
CHIP_HZ = 100        # chips a second (emg/sync_align.py, the board's firmware)
PERIOD = 32767       # 2**15 - 1: the sequence repeats after this many chips

_CACHE = {}


def prbs15(n: int, seed: int = SEED) -> list:
    out = []
    s = seed
    for _ in range(n):
        nb = ((s >> 14) & 1) ^ ((s >> 13) & 1)
        s = ((s << 1) | nb) & 0x7FFF
        out.append(nb)
    return out


def level_at(t_wall: float, epoch: float) -> int:
    """Chip k = floor((t - epoch) * CHIP_HZ); the level is the sequence at k mod 32767."""
    if None not in _CACHE:
        _CACHE[None] = prbs15(PERIOD)
    k = int(math.floor((t_wall - epoch) * CHIP_HZ))
    return _CACHE[None][k % PERIOD]
