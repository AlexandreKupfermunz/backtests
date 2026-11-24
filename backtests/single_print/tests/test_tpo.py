"""
Test of the TPO profile on a hand-made case.

    letter 0 (A) : 100 -> 110
    letter 1 (B) : 108 -> 130   (fast move up)
    letter 2 (C) : 128 -> 135
    letter 3 (D) : 126 -> 134

Rows touched only once:
    100-107 : only A  -> bottom tail
    111-125 : only B  -> bullish SINGLE PRINT, size 14 ticks
    135     : only C  -> top tail, 0 tick (too small)
"""
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from lib.tpo import single_prints_of_session   # noqa: E402


def bars_between(a, b, bracket):
    """Range bars of 4 ticks from a to b."""
    lo, hi, o, c, br = [], [], [], [], []
    x = a
    step = 1
    if b < a:
        step = -1
    while x != b:
        y = x + 4 * step
        if (step > 0 and y > b) or (step < 0 and y < b):
            y = b
        lo.append(min(x, y))
        hi.append(max(x, y))
        o.append(x)
        c.append(y)
        br.append(bracket)
        x = y
    return lo, hi, o, c, br


def build():
    parts = [
        bars_between(100, 110, 0), bars_between(110, 108, 0),
        bars_between(108, 130, 1),
        bars_between(130, 135, 2), bars_between(135, 128, 2),
        bars_between(128, 134, 3), bars_between(134, 126, 3),
    ]
    lo, hi, o, c, br = [], [], [], [], []
    for p in parts:
        lo += p[0]
        hi += p[1]
        o += p[2]
        c += p[3]
        br += p[4]
    n = len(lo)
    vol = np.full(n, 10.0)
    delta = np.zeros(n)
    return (np.array(lo), np.array(hi), np.array(o), np.array(c), vol, delta, np.array(br))


def main():
    lo, hi, o, c, vol, delta, br = build()
    sps = single_prints_of_session(lo, hi, o, c, vol, delta, br, 1, 4, False)
    assert len(sps) == 1, sps
    sp = sps[0]
    assert sp["zone_lo"] == 111 and sp["zone_hi"] == 125, sp
    assert sp["direction"] == 1
    assert sp["MID"] == 118
    print("without tails: OK", sp["zone_lo"], sp["zone_hi"], "POC", sp["POC"])

    sps = single_prints_of_session(lo, hi, o, c, vol, delta, br, 1, 4, True)
    zones = sorted((s["zone_lo"], s["zone_hi"], s["is_tail"]) for s in sps)
    assert zones == [(100, 107, True), (111, 125, False)], zones
    print("with tails: OK", zones)


if __name__ == "__main__":
    main()
