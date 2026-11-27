"""p09a: tests of the Monte Carlo v2 (before any optimisation).

1. vectorised brackets() == scalar bracket_one() on 50 000 random states.
2. The DLL does cap the loss: stop + slippage + commissions <= DLL - buffer.
3. vectorised simulate() == one account simulated day by day with bracket_one,
   on 300 accounts and a random policy.
"""
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from lib import accounts
from lib import evaluate
from lib import lucid_rules as R
from lib import montecarlo_v2 as MC
from lib.policy import PhasePlan
from lib.policy import Policy

FAILS = []


def check(name, ok):
    if ok:
        print("OK   " + name)
    else:
        print("FAIL " + name)
        FAILS.append(name)


def test_brackets():
    rng = np.random.default_rng(1)
    n = 50000
    phase = rng.integers(0, 3, size=n)
    balance = 48000.0 + rng.random(n) * 8000.0
    floor = np.minimum(balance - rng.random(n) * 2100.0, 50100.0)
    tick_value = rng.choice([5.0, 10.0, 20.0, 0.5, 1.0, 2.0], size=n)
    commission = rng.choice([0.0, 3.5, 4.6, 7.0, 14.0], size=n)
    risk = rng.choice([300.0, 800.0, 1100.0, 2000.0, 1.0e9], size=n)
    target = rng.choice([200.0, 600.0, 1200.0, 5100.0, 1.0e9], size=n)
    s_vec, t_vec = MC.brackets(phase, balance, floor, tick_value, commission, risk, target, True)
    bad = 0
    over = 0
    for i in range(n):
        plan = PhasePlan("mini", 1, risk[i], target[i])
        s, t = MC.bracket_one(int(phase[i]), plan, balance[i], floor[i], tick_value[i], commission[i], True)
        if s != s_vec[i] or t != t_vec[i]:
            bad = bad + 1
        if s >= 1:
            loss = (s + 1) * tick_value[i] + commission[i]
            if loss > R.dll_risk_cap() + 1e-9:
                over = over + 1
    check("brackets vectorised == scalar (%d differences)" % bad, bad == 0)
    check("max loss <= DLL - buffer (%d breaches)" % over, over == 0)


class FixedSampler:
    def __init__(self, matrix):
        self.matrix = matrix
        self.step = 0

    def next(self):
        row = self.matrix[self.step]
        self.step = self.step + 1
        return row


def scalar_account(case, policy, day_list):
    balance = R.START_BALANCE
    floor = R.initial_floor()
    highest = R.START_BALANCE
    locked = False
    best = 0.0
    phase = MC.PHASE_EVAL
    payouts = 0
    total = 0.0
    valid = 0
    cycle_start = 0.0
    eval_days = 0
    funded_days = 0
    for day in day_list:
        if phase == MC.PHASE_EVAL:
            plan = policy.eval
        elif phase == MC.PHASE_FUNDED_1:
            plan = policy.phase1
        else:
            plan = policy.phase2
        tv, comm = case.costs(plan)
        stop, target = MC.bracket_one(phase, plan, balance, floor, tv, comm, True)
        if phase == MC.PHASE_EVAL:
            eval_days += 1
        else:
            funded_days += 1
        if stop < 1:
            break
        pnl = 0.0
        row = case.pool_long_row[day]
        if row >= 0 and target >= 1:
            if case.pool_side[day] == -1:
                row = row + 1
            _, ticks, _ = case.book.query(np.array([row]), stop, target, True)
            pnl = float(ticks[0]) * tv - comm
        balance = balance + pnl
        if balance <= floor:
            break
        floor, highest, locked = R.update_floor_end_of_day(floor, highest, balance, locked)
        if phase == MC.PHASE_EVAL:
            if pnl > best:
                best = pnl
            if R.eval_passed(balance, best):
                phase = MC.PHASE_FUNDED_1
                balance = R.START_BALANCE
                floor = R.initial_floor()
                highest = R.START_BALANCE
                locked = False
            elif eval_days >= R.MAX_EVAL_DAYS:
                break
            continue
        was_p2 = phase == MC.PHASE_FUNDED_2
        if was_p2 and pnl >= R.PHASE2_VALID_DAY_PROFIT:
            valid += 1
        if phase == MC.PHASE_FUNDED_1 and balance >= R.START_BALANCE + R.FUNDED_PHASE1_TARGET_PROFIT:
            phase = MC.PHASE_FUNDED_2
            valid = 0
            cycle_start = balance
        if was_p2 and valid >= R.PHASE2_MIN_VALID_DAYS and balance - cycle_start > 0:
            amount = R.payout_amount(balance)
            if amount > 0:
                balance -= amount
                total += amount
                payouts += 1
                locked = True
                floor = R.locked_floor()
                valid = 0
                cycle_start = balance
                if payouts >= R.MAX_PAYOUTS:
                    break
        if funded_days >= R.MAX_FUNDED_DAYS:
            break
    return payouts, total


def test_simulate():
    account = "NQ_US"
    acc = accounts.ACCOUNTS[account]
    days = evaluate.load_days(account, "A")
    pool = days[days["period"] == "discovery"].reset_index(drop=True)
    book = evaluate.load_book(account, "A")
    case = MC.CaseV2(acc["symbol"], book, pool["book_row_long"].to_numpy(), pool["side"].to_numpy(), "A")
    policy = Policy(PhasePlan("mini", 2, 900.0, 700.0), PhasePlan("mini", 1, 1100.0, 1500.0),
                    PhasePlan("micro", 4, 300.0, 300.0))
    rng = np.random.default_rng(7)
    n = 300
    steps = R.MAX_EVAL_DAYS + R.MAX_FUNDED_DAYS
    matrix = rng.integers(0, len(pool), size=(steps, n))
    res = MC.simulate(case, policy, FixedSampler(matrix), n, rng)
    bad = 0
    for k in range(n):
        payouts, total = scalar_account(case, policy, matrix[:, k])
        if payouts != res["payouts"][k] or abs(total - res["payout_sum"][k]) > 1e-6:
            bad = bad + 1
    check("vectorised simulate == simple account (%d differences out of %d)" % (bad, n), bad == 0)
    check("at least one payout in the test (%d)" % int((res["payouts"] > 0).sum()), (res["payouts"] > 0).sum() > 0)


def main():
    test_brackets()
    test_simulate()
    if len(FAILS) > 0:
        sys.exit(1)
    print("all tests pass")


if __name__ == "__main__":
    main()
