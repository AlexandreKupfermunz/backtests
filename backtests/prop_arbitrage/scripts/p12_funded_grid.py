"""p12: grid of FUNDED policies with the corrected day counting (montecarlo_v3).

Usage: python3 scripts/p12_funded_grid.py <ACCOUNT> <n_funded> <POOL>
(one pool per call; p12b_select.py gathers the files results/p12/<ACCOUNT>_<POOL>.csv)

Questions:
- after a payout, stay in P2 (micros) or go back to P1 (minis, aim for the goal)?
- ask for the payout only in P2, or as soon as Lucid says eligible?
- from which amount should we ask for the payout?
- which goal to move from P1 to P2?
- which P2 (micros 300/300, micros 500/500, minis refill)?

The eval does not change (policy_final.json): P(eval) is computed once per pool with v2.
EV per eval = 0.9 * P(eval) * E[payouts | funded] - 88.90.
Same seed for all the variants of one pool (paired comparisons). No hold-out.
"""
import json
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from lib import accounts
from lib import config
from lib import evaluate
from lib import grid
from lib import lucid_rules as R
from lib import montecarlo
from lib import montecarlo_v2 as MC2
from lib import montecarlo_v3 as MC3
from lib.policy import PhasePlan
from lib.policy import Policy

POOLS = {"B_discovery": ("B", "discovery"), "B_validation": ("B", "validation"),
         "A_validation": ("A", "validation")}
N_EVAL = 100000
GOALS = [3100.0, 4100.0, 5100.0, 6100.0]
AFTER = ["P2", "P1"]
WHEN = ["P2_ONLY", "ANY"]
MIN_PAYOUT = [500.0, 1000.0, 1500.0, 2000.0]


def p2_options(base):
    p1 = base.phase1
    out = {}
    out["micro300"] = PhasePlan("micro", base.phase2.count, 300.0, 300.0)
    out["micro500"] = PhasePlan("micro", base.phase2.count, 500.0, 500.0)
    out["mini_refill"] = PhasePlan("mini", p1.count, 1100.0, 300.0, True)
    return out


def variants(base):
    out = []
    p2s = p2_options(base)
    for p2_name in p2s:
        for goal in GOALS:
            for after in AFTER:
                for when in WHEN:
                    for mp in MIN_PAYOUT:
                        name = "%s|goal%d|after%s|%s|min%d" % (p2_name, goal, after, when, mp)
                        fp = MC3.FundedPolicy(base.phase1, p2s[p2_name], goal, after, when, mp)
                        out.append((name, p2_name, goal, after, when, mp, fp))
    return out


def main():
    account = sys.argv[1]
    n_funded = 50000
    if len(sys.argv) > 2:
        n_funded = int(sys.argv[2])
    only_pool = None
    if len(sys.argv) > 3:
        only_pool = sys.argv[3]
    final = json.load(open(config.RESULTS_DIR / "policy_final.json"))
    base = Policy.from_dict(final["accounts"][account]["policy"])
    acc = accounts.ACCOUNTS[account]
    days = evaluate.load_days(account, "A")
    book = evaluate.load_book(account, "A")
    rows = []
    k = 0
    for pool_name in POOLS:
        if only_pool is not None and pool_name != only_pool:
            k = k + 1
            continue
        flux, period = POOLS[pool_name]
        pool = days[days["period"] == period].reset_index(drop=True)
        case = MC2.CaseV2(acc["symbol"], book, pool["book_row_long"].to_numpy(), pool["side"].to_numpy(), flux)
        seed = grid.RANDOM_SEED + 120000 + 1000 * accounts.ALL_ACCOUNTS.index(account) + 10 * k
        k = k + 1

        # P(eval): eval only, frozen policy
        rng = np.random.default_rng(seed)
        sampler = montecarlo.IndependentBlockSampler(len(pool), N_EVAL, 5, rng)
        ev = MC2.simulate(case, base, sampler, N_EVAL, rng, stop_at_phase=MC2.PHASE_FUNDED_1)
        p_pass = float(ev["passed"].mean())

        # paired reference: old counting (legacy) and current corrected policy
        ref = {}
        all_runs = [("legacy_current", "micro300", 5100.0, "P2", "P2_ONLY", 500.0,
                     MC3.FundedPolicy(base.phase1, base.phase2, legacy=True))]
        all_runs = all_runs + variants(base)
        start = time.time()
        base_trader = None
        for name, p2_name, goal, after, when, mp, fp in all_runs:
            rng = np.random.default_rng(seed + 1)
            sampler = montecarlo.IndependentBlockSampler(len(pool), n_funded, 5, rng)
            res = MC3.simulate_funded(case, fp, sampler, n_funded, rng)
            trader = R.TRADER_SPLIT * res["payout_sum"]
            current_name = "micro300|goal5100|afterP2|P2_ONLY|min500"
            if name == current_name:
                base_trader = trader.copy()
                ref["current"] = trader
            if name == "legacy_current":
                ref["legacy"] = trader
            s = MC3.summarize_funded(res)
            s.update({"account": account, "pool": pool_name, "variant": name, "p2": p2_name,
                      "goal": goal, "after": after, "when": when, "min_payout": mp,
                      "legacy": fp.legacy, "p_pass_eval": p_pass})
            s["ev_per_eval"] = p_pass * s["funded_payout"] - R.EVAL_PRICE
            rows.append((s, trader))
        # paired differences vs current corrected policy
        out_rows = []
        for s, trader in rows:
            if s["pool"] != pool_name:
                continue
            diff = trader - base_trader
            s["diff_vs_current"] = p_pass * float(diff.mean())
            s["diff_se"] = p_pass * float(diff.std(ddof=1) / np.sqrt(len(diff)))
        print("%s %s P(eval)=%.4f  %d variants in %.0f s" % (account, pool_name, p_pass, len(all_runs),
                                                             time.time() - start), flush=True)
    table = pd.DataFrame([s for s, _ in rows])
    if only_pool is None:
        name = "%s_all.csv" % account
    else:
        name = "%s_%s.csv" % (account, only_pool)
    table.to_csv(config.RESULTS_DIR / "p12" / name, index=False)


if __name__ == "__main__":
    main()
