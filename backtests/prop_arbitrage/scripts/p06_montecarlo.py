"""p06: Lucid Monte Carlo, 20 000 accounts per case, block bootstrap of 5 days.

Stream A = the strategy as it is (validation); B = random direction, costs kept;
C = random direction, no costs. First a test: the vectorised version must give
exactly the same result as a simple account by account version.
"""
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from lib import cases
from lib import config
from lib import contracts
from lib import grid
from lib import lucid_rules as R
from lib import montecarlo

N_SIMS = 20000
OUT = config.RESULTS_DIR / "p06_montecarlo.csv"


class FixedSampler:
    def __init__(self, matrix):
        self.matrix = matrix
        self.step = 0

    def next(self):
        row = self.matrix[self.step]
        self.step = self.step + 1
        return row


def scalar_account(case, day_list):
    """One account, day by day, with the functions of lib/lucid_rules (reference)."""
    symbol = case.symbol
    balance = R.START_BALANCE
    floor = R.initial_floor()
    highest = R.START_BALANCE
    locked = False
    best = 0.0
    phase = "eval"
    payouts = 0
    total = 0.0
    valid = 0
    cycle_start = 0.0
    eval_days = 0
    funded_days = 0
    for day in day_list:
        if phase == "eval":
            kind = "mini"
            count = case.sizes["eval"]
        elif phase == "p1":
            kind = "mini"
            count = case.sizes["phase1"]
        else:
            kind = "micro"
            count = case.sizes["phase2"]
        tv = contracts.tick_value(symbol, kind) * count
        comm = contracts.commission_round_trip(symbol, kind, count)
        room = balance - floor - R.RISK_BUFFER
        if phase == "eval":
            budget = R.risk_budget(balance, floor, R.RISK_CAP)
            stop = int(np.floor((budget - comm) / tv)) - 1
            missing = R.START_BALANCE + R.EVAL_TARGET_PROFIT - balance
            if missing >= R.EVAL_DAILY_TARGET_CAP:
                target = int(np.floor((R.EVAL_DAILY_TARGET_CAP + comm) / tv))
            else:
                target = int(np.ceil((missing + comm) / tv))
        elif phase == "p1":
            stop = int(np.floor((room - comm) / tv)) - 1
            target = int(np.ceil((R.START_BALANCE + R.FUNDED_PHASE1_TARGET_PROFIT - balance + comm) / tv))
        else:
            stop = min(int(np.floor(R.PHASE2_STOP / tv)), int(np.floor((room - comm) / tv)) - 1)
            target = int(np.floor(R.PHASE2_TARGET / tv))
        if phase == "eval":
            eval_days += 1
        else:
            funded_days += 1
        if stop < 1:
            break
        pnl = 0.0
        row = case.pool_long_row[day]
        if row >= 0:
            if case.pool_side[day] == -1:
                row = row + 1
            _, ticks, _ = case.book.query(np.array([row]), stop, target, True)
            pnl = float(ticks[0]) * tv - comm
        balance = balance + pnl
        if balance <= floor:
            break
        floor, highest, locked = R.update_floor_end_of_day(floor, highest, balance, locked)
        if phase == "eval":
            if pnl > best:
                best = pnl
            if R.eval_passed(balance, best):
                phase = "p1"
                balance = R.START_BALANCE
                floor = R.initial_floor()
                highest = R.START_BALANCE
                locked = False
            elif eval_days >= R.MAX_EVAL_DAYS:
                break
            continue
        was_p2 = phase == "p2"
        if was_p2 and pnl >= R.PHASE2_VALID_DAY_PROFIT:
            valid += 1
        if phase == "p1" and balance >= R.START_BALANCE + R.FUNDED_PHASE1_TARGET_PROFIT:
            phase = "p2"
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


def consistency_test(selection):
    case, pool = cases.build_case("NQ_US", "A", "A", selection)
    rng = np.random.default_rng(7)
    n = 300
    steps = R.MAX_EVAL_DAYS + R.MAX_FUNDED_DAYS
    matrix = rng.integers(0, len(pool), size=(steps, n))
    res = montecarlo.simulate(case, FixedSampler(matrix), n, rng)
    bad = 0
    for k in range(n):
        payouts, total = scalar_account(case, matrix[:, k])
        if payouts != res["payouts"][k] or abs(total - res["payout_sum"][k]) > 1e-6:
            bad = bad + 1
    print("test vectorised == simple on %d accounts: %d difference(s)" % (n, bad), flush=True)
    if bad > 0:
        sys.exit(1)


def main():
    selection = cases.load_selection()
    consistency_test(selection)
    done = set()
    rows = []
    if OUT.exists():
        old = pd.read_csv(OUT)
        rows = old.to_dict("records")
        for r in rows:
            done.add((r["account"], r["strategy"], r["flux"]))
    for account in ["NQ_US", "NQ_ASIA", "GC_US", "CL_US", "GC_ASIA"]:
        for strategy in ["A", "B"]:
            for flux in ["A", "B", "C"]:
                if (account, strategy, flux) in done:
                    continue
                start = time.time()
                case, pool = cases.build_case(account, strategy, flux, selection)
                seed = grid.RANDOM_SEED + 1000 * len(rows)
                rng = np.random.default_rng(seed)
                sampler = montecarlo.IndependentBlockSampler(len(pool), N_SIMS, 5, rng)
                res = montecarlo.simulate(case, sampler, N_SIMS, rng)
                summary = montecarlo.summarize(res)
                summary.update({"account": account, "strategy": strategy, "flux": flux,
                                "pool_days": len(pool), "seed": seed})
                rows.append(summary)
                pd.DataFrame(rows).to_csv(OUT, index=False)
                print("%s %s %s : P(eval)=%.3f P(payout)=%.3f EV=%.1f ± %.1f (%.0f s)"
                      % (account, strategy, flux, summary["p_pass_eval"], summary["p_at_least_one_payout"],
                         summary["ev_per_eval"], summary["ev_se"], time.time() - start), flush=True)


if __name__ == "__main__":
    main()
