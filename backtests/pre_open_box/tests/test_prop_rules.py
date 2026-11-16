"""
Small checks of the Bulenox account rules (pre_open/analysis/prop_rules.py).
Run:  python tests/test_prop_rules.py
One trade per day in the New York slot, 1 contract = $2 per point.
"""
import os
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from pre_open.analysis.prop_rules import bulenox_eval, bulenox_master, zigzag


def make(days_paths, days_final):
    """days_paths: list of paths in points (per contract); days_final: final $ per contract."""
    n = len(days_paths)
    contracts = np.zeros((n, 2), dtype=np.int64)
    pnl = np.zeros((n, 2))
    low = np.zeros((n, 2))
    poff = np.zeros((n, 2), dtype=np.int64)
    plen = np.zeros((n, 2), dtype=np.int64)
    flat = []
    for d, (p, f) in enumerate(zip(days_paths, days_final)):
        contracts[d, 1] = 1
        pnl[d, 1] = f
        low[d, 1] = min(min(p) * 2.0, f)
        poff[d, 1] = len(flat)
        plen[d, 1] = len(p)
        flat += list(p)
    return contracts, pnl, low, poff, plen, np.array(flat, dtype=np.float64)


def test_option1_open_profit_raises_the_floor():
    # day 1: open profit +1500 points ($3,000) then back to 0, closes at +100 points.
    # Option 1: peak 53,000 -> floor 50,500 -> equity 50,000 breaches. Option 2 (EOD) survives.
    c, p, lo, off, ln, path = make([[0, 1500, 0, 100]], [200.0])
    days = np.array([0], dtype=np.int64)
    r1, _, _ = bulenox_eval(1, c, p, lo, off, ln, path, days, 0)
    r2, _, _ = bulenox_eval(2, c, p, lo, off, ln, path, days, 0)
    assert r1 == -1 and r2 == 0


def test_option2_passes_at_target():
    c, p, lo, off, ln, path = make([[0, -200, 800, 760], [0, 800, 760]], [1520.0, 1520.0])
    r2, t, used = bulenox_eval(2, c, p, lo, off, ln, path, np.array([0, 1], dtype=np.int64), 0)
    assert r2 == 1 and t == 2


def test_daily_loss_limit_stops_the_day_not_the_account():
    c, p, lo, off, ln, path = make([[0, -700, -650]], [-1300.0])
    r2, _, _ = bulenox_eval(2, c, p, lo, off, ln, path, np.array([0], dtype=np.int64), 0)
    assert r2 == 0


def test_master_payout_needs_10_days_and_consistency():
    # 12 days of +$400: after 10 days the period P&L is $4,000, best day 10% -> payout = min(1,500, 54,000 - 52,600)
    paths = [[0, 200, 200]] * 12
    c, p, lo, off, ln, path = make(paths, [400.0] * 12)
    paid, n_pay, breached, first = bulenox_master(2, c, p, lo, off, ln, path, np.arange(12, dtype=np.int64), 0, 0.0)
    assert n_pay == 1 and paid == 1400.0 and first == 10 and breached == 0


def test_master_consistency_blocks_one_big_day():
    # one +$3,000 day and nine +$50 days: best day 87% of the period -> no payout
    finals = [3000.0] + [50.0] * 9
    paths = [[0, 1500, 1500]] + [[0, 25, 25]] * 9
    c, p, lo, off, ln, path = make(paths, finals)
    paid, n_pay, breached, first = bulenox_master(2, c, p, lo, off, ln, path, np.arange(10, dtype=np.int64), 0, 0.0)
    assert n_pay == 0


def test_zigzag_keeps_extremes():
    high = np.array([101.0, 105.0, 104.0, 99.0, 103.0])
    low = np.array([100.0, 101.0, 100.0, 95.0, 102.0])
    off = np.zeros(1, dtype=np.int64)
    ln = np.zeros(1, dtype=np.int64)
    buf = np.zeros(64)
    zigzag(high, low, np.array([0]), np.array([4]), np.array([1]), np.array([100.0]), np.array([2.5]), 1.0, off, ln, buf)
    pts = buf[:ln[0]]
    assert pts.max() == 5.0 and pts.min() == -5.0 and pts[-1] == 2.5


if __name__ == "__main__":
    n = 0
    for name, fn in list(globals().items()):
        if name.startswith("test_") and callable(fn):
            fn()
            n += 1
    print(str(n) + " tests passed")
