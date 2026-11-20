"""
Step p00: test of the engine on an INVENTED price path, before any real result.

Box 100..110 (ticks). Bars every minute from 09:30 (one bar = o, h, l, c).
Each case checks one rule of the engine by hand.
    run: python p00_engine_sanity.py
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "lib"))

import numpy as np

from engine import NONE, day_trades, find_entry

MIN = 60 * 1_000_000_000
T930 = (9 * 60 + 30) * MIN


def bars(rows):
    t = np.array([T930 + i * MIN for i in range(len(rows))], dtype=np.int64)
    a = np.array(rows, dtype=np.int64)
    return t, a[:, 0].copy(), a[:, 1].copy(), a[:, 2].copy(), a[:, 3].copy()


def check(name, got, want):
    if got == want:
        print("OK   ", name, got)
        return True
    print("FAIL ", name, "got", got, "want", want)
    return False


def main():
    ok = True
    hi = 110
    lo = 100
    W = (10 * 60) * MIN
    X = (11 * 60 + 30) * MIN
    # 1. long stop entry at 111 (+1 slip = 112), target 10 ticks -> 122 needs a high >= 123
    t, o, h, l, c = bars([[105, 108, 104, 107], [108, 112, 108, 112], [112, 118, 111, 118],
                          [118, 123, 117, 122], [122, 124, 121, 123]] + [[123, 124, 122, 123]] * 150)
    tr = day_trades(t, o, h, l, c, hi, lo, 50.0, 50.0, 0, 1, W, X,
                    np.array([0, 5, 0]), np.array([0, 10, 0]), 1)
    ok &= check("stop entry: side, bar, fill", (tr[0, 0], tr[0, 1], tr[0, 2]), (1, 1, 112))
    ok &= check("target 10 ticks reached in bar 3, pnl +10", (tr[0, 4], tr[0, 5], tr[0, 6]), (10, 3, 2))
    # 2. stop and target in the same bar -> stop first ; stop 5 ticks below 112 = 107, fill 107 - 1
    t, o, h, l, c = bars([[105, 108, 104, 107], [108, 112, 108, 112], [112, 125, 100, 110]] + [[110, 111, 109, 110]] * 150)
    tr = day_trades(t, o, h, l, c, hi, lo, 50.0, 50.0, 0, 1, W, X,
                    np.array([0, 5, 0]), np.array([0, 10, 0]), 1)
    ok &= check("same bar stop + target -> stop, pnl -6", (tr[0, 4], tr[0, 6]), (-6, 1))
    # 3. low of the entry bar below the stop -> stopped in the entry bar (worst case)
    t, o, h, l, c = bars([[105, 108, 104, 107], [108, 112, 104, 112]] + [[112, 130, 112, 129]] * 150)
    tr = day_trades(t, o, h, l, c, hi, lo, 50.0, 50.0, 0, 1, W, X,
                    np.array([0, 5, 0]), np.array([0, 10, 0]), 1)
    ok &= check("stop in the entry bar, pnl -6", (tr[0, 4], tr[0, 5], tr[0, 6]), (-6, 1, 1))
    # 4. time exit at 11:30: open of the first bar at 11:30 (bar 120) - slip
    rows = [[105, 108, 104, 107], [108, 112, 108, 112]] + [[113, 114, 112, 113]] * 118 + [[115, 116, 114, 115]] * 30
    t, o, h, l, c = bars(rows)
    tr = day_trades(t, o, h, l, c, hi, lo, 50.0, 50.0, 0, 1, W, X,
                    np.array([0, 50, 0]), np.array([3, 0, 0]), 1)
    ok &= check("time exit at bar 120, fill 115-1, pnl +2", (tr[0, 4], tr[0, 5], tr[0, 6]), (2, 120, 0))
    ok &= check("mae = 108 - 112 = -4 (low of the entry bar)", tr[0, 7], -4)
    # 5. close5 entry: candle 09:30-09:35 closes at 112 > 110 -> entry at the open of bar 5 + slip
    rows = [[105, 106, 104, 105], [105, 108, 104, 108], [108, 111, 107, 111], [111, 112, 110, 111],
            [111, 113, 110, 112], [113, 114, 112, 113]] + [[113, 114, 112, 113]] * 150
    t, o, h, l, c = bars(rows)
    e, raw, sd = find_entry(1, 0, 0, 30, t, o, h, l, c, hi, lo, W)
    ok &= check("close5 entry bar 5, raw 113, long", (e, raw, sd), (5, 113, 1))
    # 6. retest: break at bar 1, limit at 110 filled when a bar low <= 109
    rows = [[105, 108, 104, 107], [108, 113, 108, 113], [113, 115, 112, 114], [114, 114, 109, 110]] + [[110, 111, 109, 110]] * 150
    t, o, h, l, c = bars(rows)
    e, raw, sd = find_entry(2, 0, 0, 30, t, o, h, l, c, hi, lo, W)
    ok &= check("retest fill at 110 on bar 3", (e, raw, sd), (3, 110, 1))
    # 7. reversal: long stopped, then a short break -> second trade short
    rows = [[105, 108, 104, 107], [108, 112, 108, 112], [112, 112, 105, 106], [100, 100, 99, 99],
            [99, 99, 90, 90]] + [[90, 91, 89, 90]] * 150
    t, o, h, l, c = bars(rows)
    tr = day_trades(t, o, h, l, c, hi, lo, 50.0, 50.0, 0, 2, W, X,
                    np.array([0, 5, 0]), np.array([0, 5, 0]), 1)
    ok &= check("two trades", tr.shape[0], 2)
    ok &= check("trade 2 short, entry bar 3, fill 99-1=98", (tr[1, 0], tr[1, 1], tr[1, 2]), (-1, 3, 98))
    ok &= check("trade 2 target 93 reached in bar 4 (low 90 <= 92)", (tr[1, 4], tr[1, 6]), (5, 2))
    # 8. no break before the window end -> no trade
    t, o, h, l, c = bars([[105, 108, 104, 107]] * 150)
    tr = day_trades(t, o, h, l, c, hi, lo, 50.0, 50.0, 0, 1, W, X,
                    np.array([0, 5, 0]), np.array([0, 5, 0]), 1)
    ok &= check("no trade", tr.shape[0], 0)
    # 9. both sides broken in the same bar -> no trade
    t, o, h, l, c = bars([[105, 115, 95, 107]] + [[105, 108, 104, 107]] * 150)
    tr = day_trades(t, o, h, l, c, hi, lo, 50.0, 50.0, 0, 1, W, X,
                    np.array([0, 5, 0]), np.array([0, 5, 0]), 1)
    ok &= check("ambiguous bar, no trade", tr.shape[0], 0)
    # 10. box stop 'other side' for a long at 112: 112 - 99 = 13 ticks
    t, o, h, l, c = bars([[105, 108, 104, 107], [108, 112, 108, 112]] + [[112, 113, 111, 112]] * 150)
    tr = day_trades(t, o, h, l, c, hi, lo, 50.0, 50.0, 0, 1, W, X,
                    np.array([2, 0, 0]), np.array([3, 0, 0]), 1)
    ok &= check("box stop distance 13", tr[0, 3], 13)
    if ok:
        print("ALL OK")
    else:
        print("SOME CHECKS FAILED")
        sys.exit(1)


if __name__ == "__main__":
    main()
