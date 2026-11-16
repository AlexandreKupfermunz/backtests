"""
The multi-target engine (pre_open/multi/engine.py) must give EXACTLY the same result as the old
one-target simulator (pre_open/execution/simulator.py) for every target, on random price paths,
and the breakout finder must match the old one (pre_open/strategy/sessions.py) on random days.
Run: python tests/test_multi_engine.py
"""
import os
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from pre_open.execution.simulator import simulate_trades
from pre_open.multi.engine import simulate_targets, find_breakouts, clock_candle_atr


def random_bars(n, seed):
    rng = np.random.default_rng(seed)
    steps = rng.choice([-1.0, 0.0, 1.0], size=n, p=[0.45, 0.1, 0.45])
    close = 1000.0 + np.cumsum(steps)
    gaps = rng.random(n) < 0.02
    close[gaps] += rng.integers(-6, 7, size=gaps.sum())
    close = np.round(close)
    open_ = np.concatenate([[close[0]], close[:-1]])
    jump = rng.random(n) < 0.05
    open_[jump] = open_[jump] + rng.integers(-3, 4, size=jump.sum())
    high = np.maximum(open_, close) + (rng.random(n) < 0.3)
    low = np.minimum(open_, close) - (rng.random(n) < 0.3)
    return open_, high, low, close


def test_targets_equal_old_engine():
    n = 200_000
    o, h, l, c = random_bars(n, 1)
    rng = np.random.default_rng(2)
    k = 3000
    entry_bar = rng.integers(10, n - 5000, size=k)
    flat_bar = entry_bar + rng.integers(1, 3000, size=k)
    last_bar = flat_bar + rng.integers(0, 3, size=k)
    direction = rng.choice([-1, 1], size=k).astype(np.int64)
    entry_fill = o[entry_bar] + direction * 1.0
    risk = rng.integers(1, 40, size=k).astype(np.float64)
    targets = np.array([1.0, 1.5, 2.0, 2.5, 3.0, 4.0, 5.0, 6.0, 8.0, 10.0])
    new_p, new_b = simulate_targets(o.astype(np.float32), h.astype(np.float32), l.astype(np.float32),
                                    c.astype(np.float32), entry_bar, flat_bar, last_bar, direction, entry_fill,
                                    risk, targets, 1.0)
    for t_i, tp in enumerate(list(targets) + [0.0]):
        old_p, old_b, _ = simulate_trades(o, h, l, c, entry_bar, flat_bar, last_bar, direction, entry_fill,
                                          risk, tp, 0, 0.0, 0.0, 1.0)
        assert np.allclose(new_p[:, t_i], old_p, atol=1e-9), "profit differs for target " + str(tp)
        assert np.array_equal(new_b[:, t_i], old_b), "exit bar differs for target " + str(tp)
    print("multi-target engine == old engine on", k, "random trades x", len(targets) + 1, "targets")


def test_breakouts_equal_old():
    from pre_open.strategy.sessions import find_session_breakouts
    import pandas as pd
    n = 100_000
    o, h, l, c = random_bars(n, 3)
    rng = np.random.default_rng(4)
    ts = np.cumsum(rng.integers(1, 20, size=n)) * 1_000_000_000
    minute = 60 * 1_000_000_000
    k = 200
    i_box = np.sort(rng.choice(np.arange(1000, n - 3000), size=k, replace=False))
    box_start = ts[i_box]
    open_ns = box_start + 30 * minute
    last_sig = open_ns + 120 * minute
    flat = open_ns + 300 * minute
    days = pd.DataFrame({
        "i_box_start": i_box, "i_open": np.searchsorted(ts, open_ns), "i_last_signal": np.searchsorted(ts, last_sig),
        "i_last": np.minimum(np.searchsorted(ts, flat), n - 1), "open_ns": open_ns, "last_signal_ns": last_sig})
    for tf in [1, 2, 5, 15]:
        old = find_session_breakouts(ts, h, l, c, o, days, tf, 1.0)
        new = find_breakouts(ts, o, h, l, c, days["i_box_start"].values, days["i_open"].values,
                             days["i_last_signal"].values, days["i_last"].values, days["open_ns"].values,
                             days["last_signal_ns"].values, tf * minute)
        assert np.array_equal(old["direction"], new[0]), "direction differs, tf " + str(tf)
        assert np.array_equal(old["entry_bar"], new[1]), "entry bar differs, tf " + str(tf)
        assert np.array_equal(old["signal_end_ns"], new[3]), "signal end differs, tf " + str(tf)
    print("breakout finder == old finder on", k, "random days x 4 candle sizes")


def test_atr_simple():
    ts = np.array([0, 30, 61, 90, 125, 179, 181], dtype=np.int64) * 1_000_000_000
    h = np.array([2, 3, 5, 4, 9, 8, 7], dtype=np.float32)
    l = np.array([1, 1, 3, 2, 6, 7, 5], dtype=np.float32)
    c = np.array([2, 2, 4, 3, 8, 7, 6], dtype=np.float32)
    end, atr = clock_candle_atr(ts, h, l, c, 60 * 1_000_000_000, 14)
    # candles: [0,60): H3 L1 C2 ; [60,120): H5 L2 C3 ; [120,180): H9 L6 C7 ; [180,240): H7 L5 C6
    tr = [2.0, max(3.0, 3.0, 0.0), max(3.0, 6.0, 3.0), max(2.0, 0.0, 2.0)]
    expect = [tr[0]]
    for x in tr[1:]:
        expect.append(expect[-1] + (x - expect[-1]) / 14)
    assert np.allclose(atr, expect), (atr, expect)
    assert list(end // 1_000_000_000) == [60, 120, 180, 240]
    print("ATR ok")


if __name__ == "__main__":
    test_targets_equal_old_engine()
    test_breakouts_equal_old()
    test_atr_simple()
