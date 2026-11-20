"""
The full pre-registered grid (results/preregistration.json).

signals (48) = 3 entry types x 2 trades per day x 8 (entry window, exit time) pairs
stops   (10) = 3 fixed + 4 ATR + 3 box
targets (12) = 3 fixed + 3 ATR + 5 R of the box + none
filters  (5) = all days, small box, large box, with the night, against the night
=> 48 x 10 x 12 x 5 = 28 800 configs per cell (asset x contract size), 4 cells.
"""
import numpy as np

from days import EXIT_TIMES, WINDOW_ENDS
from markets import FIXED_STOP_TICKS, FIXED_TARGET_TICKS

MIN_NS = 60 * 1_000_000_000

ENTRY_NAMES = ["stop", "close5", "retest"]
WIN_EXIT_PAIRS = [(0, 0), (0, 1), (0, 2), (1, 0), (1, 1), (1, 2), (2, 1), (2, 2)]
FILTERS = ["all", "small box", "big box", "with the night", "against the night"]


def hhmm(m):
    h = m // 60
    mm = m % 60
    return "%02d:%02d" % (h, mm)


def signals():
    rows = []
    labels = []
    for e in range(3):
        for nt in [1, 2]:
            for wi, xi in WIN_EXIT_PAIRS:
                rows.append([e, nt, wi, xi])
                labels.append("%s | %d trade(s) | entry before %s | exit %s" % (
                    ENTRY_NAMES[e], nt, hhmm(WINDOW_ENDS[wi]), hhmm(EXIT_TIMES[xi])))
    return np.array(rows, dtype=np.int64), labels


def stops(asset):
    rows = []
    labels = []
    fams = []
    for k in FIXED_STOP_TICKS[asset]:
        rows.append([0, k, 0])
        labels.append("SL %d ticks" % k)
        fams.append("fixe")
    for n_idx, n in [(0, 5), (1, 20)]:
        for m in [10, 20]:
            rows.append([1, n_idx, m])
            labels.append("SL %.1f x ATR%d" % (m / 100.0, n))
            fams.append("atr%d" % n)
    rows.append([2, 0, 0])
    labels.append("SL other side of the box")
    fams.append("box")
    rows.append([3, 0, 0])
    labels.append("SL middle of the box")
    fams.append("box")
    rows.append([4, 0, 0])
    labels.append("SL back in the box")
    fams.append("box")
    return np.array(rows, dtype=np.int64), labels, fams


def targets(asset):
    rows = []
    labels = []
    fams = []
    for k in FIXED_TARGET_TICKS[asset]:
        rows.append([0, k, 0])
        labels.append("TP %d ticks" % k)
        fams.append("fixe")
    for m in [10, 20, 40]:
        rows.append([1, 0, m])
        labels.append("TP %.1f x ATR20" % (m / 100.0))
        fams.append("atr")
    for m in [50, 100, 200, 300, 400]:
        rows.append([2, 0, m])
        labels.append("TP %.1f R (box)" % (m / 100.0))
        fams.append("R")
    rows.append([3, 0, 0])
    labels.append("TP none (time)")
    fams.append("none")
    return np.array(rows, dtype=np.int64), labels, fams


def times_ns():
    win = np.array([m * MIN_NS for m in WINDOW_ENDS], dtype=np.int64)
    ex = np.array([m * MIN_NS for m in EXIT_TIMES], dtype=np.int64)
    return win, ex
