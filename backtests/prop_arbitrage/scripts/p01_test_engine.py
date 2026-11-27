"""p01: tests of the bracket engine and of the signals on made-up prices.

No real data is read here. Run: python3 scripts/p01_test_engine.py
"""
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from lib import bracket
from lib import signals
from lib import lucid_rules

FAILURES = []


def check(name, got, expected):
    if got == expected:
        print("OK   %s" % name)
    else:
        print("FAIL %s : obtenu %s, attendu %s" % (name, got, expected))
        FAILURES.append(name)


def run_fast(o, h, l, c, side, stop, target, with_costs=True):
    trade = bracket.build_trade(o, h, l, c, side)
    book = bracket.TradeBook([trade])
    outcome, pnl, bar = book.query(np.array([0]), stop, target, with_costs)
    return bracket.OUTCOME_NAMES[int(outcome[0])], int(pnl[0]), int(bar[0])


def both(name, o, h, l, c, side, stop, target, expected):
    """Compares the fast version, the slow version and the expected result."""
    fast = run_fast(o, h, l, c, side, stop, target)
    slow = bracket.simulate_slow(np.array(o), np.array(h), np.array(l), np.array(c), side, stop, target)
    check(name + " (rapide)", fast, expected)
    check(name + " (lent)", slow, expected)


def test_bracket():
    # Buy, open 100 -> entry 101. Stop 10 ticks (91), target 10 ticks (111).
    o = [100, 101, 99, 95]
    h = [101, 103, 100, 96]
    l = [100, 98, 90, 94]
    c = [101, 99, 95, 95]
    both("buy: stop first", o, h, l, c, 1, 10, 10, ("stop", -11, 2))

    o = [100, 102, 105, 110]
    h = [101, 104, 108, 112]
    l = [100, 101, 104, 109]
    c = [101, 104, 107, 111]
    both("buy: target first", o, h, l, c, 1, 10, 10, ("target", 10, 3))

    o = [100, 101, 101]
    h = [101, 102, 115]
    l = [100, 99, 85]
    c = [101, 100, 100]
    both("buy: stop and target in the same bar = stop", o, h, l, c, 1, 10, 10, ("stop", -11, 2))

    o = [100, 101, 102, 103]
    h = [101, 104, 105, 104]
    l = [99, 100, 100, 101]
    c = [101, 103, 103, 102]
    both("buy: forced cut", o, h, l, c, 1, 10, 10, ("cut", 0, -1))

    o = [100, 101]
    h = [120, 101]
    l = [100, 100]
    c = [110, 100]
    both("buy: target in the entry bar ignored", o, h, l, c, 1, 10, 10, ("cut", -2, -1))

    o = [100, 101]
    h = [101, 120]
    l = [80, 100]
    c = [95, 110]
    both("buy: stop in the entry bar", o, h, l, c, 1, 10, 10, ("stop", -11, 0))

    o = [100, 101, 80]
    h = [101, 102, 82]
    l = [100, 99, 79]
    c = [101, 100, 81]
    both("buy: gap below the stop -> filled at the open", o, h, l, c, 1, 10, 10, ("stop", -22, 2))

    o = [100, 99, 95, 90]
    h = [100, 100, 96, 91]
    l = [99, 95, 89, 88]
    c = [99, 96, 90, 89]
    both("sell: target first", o, h, l, c, -1, 10, 10, ("target", 10, 2))

    o = [100, 101, 105]
    h = [100, 104, 111]
    l = [99, 100, 104]
    c = [99, 103, 110]
    both("sell: stop first", o, h, l, c, -1, 10, 10, ("stop", -11, 2))

    # no costs: entry at exactly 100, exit without slippage
    o = [100, 101, 99, 95]
    h = [101, 103, 100, 96]
    l = [100, 98, 90, 94]
    c = [101, 99, 95, 95]
    check("no costs: exact stop", run_fast(o, h, l, c, 1, 10, 10, with_costs=False), ("stop", -10, 2))
    o = [100, 101, 102, 103]
    h = [101, 104, 105, 104]
    l = [99, 100, 100, 101]
    c = [101, 103, 103, 102]
    check("no costs: cut", run_fast(o, h, l, c, 1, 10, 10, with_costs=False), ("cut", 2, -1))

    # random comparison fast/slow on 3 000 made-up paths
    rng = np.random.default_rng(1)
    mismatches = 0
    for k in range(3000):
        n = int(rng.integers(1, 60))
        steps = rng.integers(-3, 4, size=n)
        mid = 1000 + np.cumsum(steps)
        o = mid + rng.integers(-1, 2, size=n)
        h = np.maximum(o, mid) + rng.integers(0, 4, size=n)
        l = np.minimum(o, mid) - rng.integers(0, 4, size=n)
        c = np.clip(mid, l, h)
        side = int(rng.choice([-1, 1]))
        stop = int(rng.integers(1, 20))
        target = int(rng.integers(1, 20))
        fast = run_fast(o, h, l, c, side, stop, target)
        slow = bracket.simulate_slow(o, h, l, c, side, stop, target)
        if fast != slow:
            mismatches = mismatches + 1
    check("3 000 random paths: fast == slow", mismatches, 0)


def test_signals():
    open_sec = 10_000
    cut_sec = open_sec + 6 * 3600
    # box before the open: 100-110, then prices that stay inside
    ts = np.arange(open_sec - 1800, open_sec + 3 * 3600)
    price = np.full(len(ts), 105)
    price[ts < open_sec] = np.where(np.arange((ts < open_sec).sum()) % 2 == 0, 100, 110)
    res = signals.find_signal(ts, price, price, price, price, open_sec, cut_sec, "A")
    check("A: no breakout -> no trade", (res["side"], res["reason"]), (0, "no_breakout"))

    # breakout: a candle that closes at 111 between open+10 and open+15
    p2 = price.copy()
    p2[(ts >= open_sec + 600) & (ts < open_sec + 900)] = 111
    p2[ts >= open_sec + 900] = 112
    res = signals.find_signal(ts, p2, p2, p2, p2, open_sec, cut_sec, "A")
    check("A: buy on a close above the box", res["side"], 1)
    check("A: entry at the open of the next candle", res["entry_sec"], open_sec + 900)

    # wick above but close inside: no signal
    p3 = price.copy()
    highs = p3.copy()
    highs[(ts >= open_sec + 600) & (ts < open_sec + 650)] = 130
    res = signals.find_signal(ts, p3, highs, p3, p3, open_sec, cut_sec, "A")
    check("A: wick without close -> no trade", res["side"], 0)

    # B: range = first 15 minutes. Breakout down after that.
    p4 = np.full(len(ts), 105)
    first15 = (ts >= open_sec) & (ts < open_sec + 900)
    p4[first15] = np.where(np.arange(first15.sum()) % 2 == 0, 102, 108)
    p4[(ts >= open_sec + 1200) & (ts < open_sec + 1500)] = 101
    res = signals.find_signal(ts, p4, p4, p4, p4, open_sec, cut_sec, "B")
    check("B: sell on a close below the range", (res["side"], res["entry_sec"]), (-1, open_sec + 1500))

    # breakout after the 2 h limit: no trade
    p5 = price.copy()
    p5[ts >= open_sec + 2 * 3600 + 60] = 120
    res = signals.find_signal(ts, p5, p5, p5, p5, open_sec, cut_sec, "A")
    check("A: breakout after open + 2 h -> no trade", res["side"], 0)


def test_lucid():
    floor, high, locked = lucid_rules.update_floor_end_of_day(48_000, 50_000, 51_000, False)
    check("floor follows the highest close", (floor, locked), (49_000, False))
    floor, high, locked = lucid_rules.update_floor_end_of_day(floor, high, 50_500, False)
    check("floor never goes down", floor, 49_000)
    floor, high, locked = lucid_rules.update_floor_end_of_day(floor, high, 52_100, False)
    check("lock at +100 once close >= +2 100", (floor, locked), (50_100, True))
    floor, high, locked = lucid_rules.update_floor_end_of_day(floor, high, 54_000, True)
    check("locked floor stays at 50 100", floor, 50_100)
    check("risque max 2 000", lucid_rules.risk_budget(50_000, 48_000, 2_000), 1_950)
    check("eval target capped", lucid_rules.eval_target(50_500), 1_200)
    check("eval target = what is missing", lucid_rules.eval_target(52_400), 600)
    check("consistance OK", lucid_rules.eval_passed(53_000, 1_200), True)
    check("consistance KO", lucid_rules.eval_passed(53_000, 1_300), False)
    check("payout capped", lucid_rules.payout_amount(55_100), 2_000)
    check("payout below the minimum", lucid_rules.payout_amount(50_900), 0.0)


def main():
    test_bracket()
    test_signals()
    test_lucid()
    print("")
    if len(FAILURES) == 0:
        print("ALL TESTS PASS")
    else:
        print("%d FAILURE(S): %s" % (len(FAILURES), FAILURES))
        sys.exit(1)


if __name__ == "__main__":
    main()
