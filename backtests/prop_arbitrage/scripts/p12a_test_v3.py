"""p12a: tests of the Monte Carlo v3 (funded) before any use.

1. v3 in legacy mode == v2 (start_phase = FUNDED_1), same seed: same payouts, account by account.
2. v3 corrected: one account simulated by hand day by day (Lucid counting) == vectorised v3.
"""
import json
import sys
import time
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from lib import accounts
from lib import config
from lib import evaluate
from lib import grid
from lib import lucid_rules as R
from lib import montecarlo
from lib import montecarlo_v2 as MC2
from lib import montecarlo_v3 as MC3
from lib.policy import Policy

FAILS = []


def check(name, ok):
    if ok:
        print("OK   " + name)
    else:
        print("FAIL " + name)
        FAILS.append(name)


def make_case(account, period, flux):
    acc = accounts.ACCOUNTS[account]
    days = evaluate.load_days(account, "A")
    pool = days[days["period"] == period].reset_index(drop=True)
    book = evaluate.load_book(account, "A")
    case = MC2.CaseV2(acc["symbol"], book, pool["book_row_long"].to_numpy(), pool["side"].to_numpy(), flux)
    return case, len(pool)


def base_policy(account):
    final = json.load(open(config.RESULTS_DIR / "policy_final.json"))
    return Policy.from_dict(final["accounts"][account]["policy"])


def test_legacy(account, flux):
    case, n_pool = make_case(account, "validation", flux)
    pol = base_policy(account)
    n = 5000
    rng = np.random.default_rng(123)
    sampler = montecarlo.IndependentBlockSampler(n_pool, n, 5, rng)
    r2 = MC2.simulate(case, pol, sampler, n, rng, start_phase=MC2.PHASE_FUNDED_1)
    fp = MC3.FundedPolicy(pol.phase1, pol.phase2, legacy=True)
    rng = np.random.default_rng(123)
    sampler = montecarlo.IndependentBlockSampler(n_pool, n, 5, rng)
    start = time.time()
    r3 = MC3.simulate_funded(case, fp, sampler, n, rng)
    took = time.time() - start
    same = np.array_equal(r2["payouts"], r3["payouts"]) and np.allclose(r2["payout_sum"], r3["payout_sum"])
    same = same and np.array_equal(r2["reached_phase2"], r3["reached_p2"])
    check("legacy v3 == v2 %s flux %s (%.1f s for %d accounts)" % (account, flux, took, n), same)


class OneAccountSampler:
    """Replays a fixed sequence of days (for the hand test)."""

    def __init__(self, days):
        self.days = days
        self.i = 0

    def next(self):
        d = self.days[self.i]
        self.i = self.i + 1
        return np.array([d])


def by_hand(case, fp, days, sides):
    """One account, simple loop, Lucid rules written line by line."""
    balance = R.START_BALANCE
    floor = R.initial_floor()
    highest = R.START_BALANCE
    locked = False
    mode = MC3.MODE_P1
    valid = 0
    cycle_start = R.START_BALANCE
    total = 0.0
    count = 0
    for i in range(len(days)):
        if mode == MC3.MODE_DONE:
            break
        long_row = case.pool_long_row[days[i]]
        if mode == MC3.MODE_P2:
            plan = fp.p2
        else:
            plan = fp.p1
        tv, comm = MC3._plan_costs(case, plan)
        st, tt = MC3.funded_brackets(np.array([mode]), np.array([balance]), np.array([floor]),
                                     np.array([tv]), np.array([comm]), np.array([plan.risk]),
                                     np.array([plan.target]), np.array([mode == MC3.MODE_P2 and plan.refill]),
                                     fp.goal_profit, case.with_costs)
        st = int(st[0])
        tt = int(tt[0])
        pnl = 0.0
        if st < 1:
            mode = MC3.MODE_DONE
            break
        if long_row >= 0 and tt >= 1:
            if sides[i] == 1:
                row = long_row
            else:
                row = long_row + 1
            _, ticks, _ = case.book.query(np.array([row]), np.array([st]), np.array([tt]), case.with_costs)
            pnl = float(ticks[0]) * tv - comm
        balance = balance + pnl
        if balance <= floor:
            mode = MC3.MODE_DONE
            break
        if balance > highest:
            highest = balance
        if locked or balance >= R.START_BALANCE + R.LOCK_TRIGGER_PROFIT:
            locked = True
            floor = R.locked_floor()
        else:
            if highest - R.TRAILING_DRAWDOWN > floor:
                floor = highest - R.TRAILING_DRAWDOWN
        if pnl >= R.PHASE2_VALID_DAY_PROFIT:
            valid = valid + 1
        if mode == MC3.MODE_P1 and balance >= R.START_BALANCE + fp.goal_profit:
            mode = MC3.MODE_P2
        amount = R.PAYOUT_SHARE * (balance - R.START_BALANCE)
        if amount > R.PAYOUT_CAP:
            amount = R.PAYOUT_CAP
        ok = valid >= 5 and balance - cycle_start > 0 and amount >= R.PAYOUT_MIN and amount >= fp.min_payout
        if fp.payout_when == MC3.PAYOUT_WHEN_P2_ONLY and mode != MC3.MODE_P2:
            ok = False
        if ok:
            balance = balance - amount
            total = total + amount
            count = count + 1
            locked = True
            floor = R.locked_floor()
            valid = 0
            cycle_start = balance
            if fp.after_payout == MC3.AFTER_PAYOUT_P1 and balance < R.START_BALANCE + fp.goal_profit:
                mode = MC3.MODE_P1
            if count >= R.MAX_PAYOUTS:
                mode = MC3.MODE_DONE
    return count, total


def test_by_hand(account):
    case, n_pool = make_case(account, "validation", "A")
    pol = base_policy(account)
    rng = np.random.default_rng(7)
    variants = [
        MC3.FundedPolicy(pol.phase1, pol.phase2),
        MC3.FundedPolicy(pol.phase1, pol.phase2, after_payout="P1", payout_when="ANY", min_payout=1000),
        MC3.FundedPolicy(pol.phase1, pol.phase2, goal_profit=3100, after_payout="P1", min_payout=2000),
    ]
    bad = 0
    with_payout = 0
    for k in range(300):
        days = rng.integers(0, n_pool, size=R.MAX_FUNDED_DAYS)
        fp = variants[k % 3]
        n_hand, tot_hand = by_hand(case, fp, days, case.pool_side[days])
        r = MC3.simulate_funded(case, fp, OneAccountSampler(days), 1, np.random.default_rng(0))
        if n_hand != int(r["payouts"][0]) or abs(tot_hand - float(r["payout_sum"][0])) > 1e-6:
            bad = bad + 1
        if n_hand > 0:
            with_payout = with_payout + 1
    check("v3 == hand account %s (300 accounts, %d with payout, %d gaps)" % (account, with_payout, bad), bad == 0)


def main():
    test_legacy("NQ_US", "B")
    test_legacy("GC_ASIA", "A")
    test_legacy("NQ_ASIA", "B")
    test_by_hand("NQ_US")
    test_by_hand("GC_US")
    if len(FAILS) > 0:
        print("ECHECS : %d" % len(FAILS))
        sys.exit(1)
    print("All tests pass.")


if __name__ == "__main__":
    main()
