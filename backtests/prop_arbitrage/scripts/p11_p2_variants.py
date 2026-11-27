"""p11: after the first payout, should we use micros 300/300 or aim directly for +5 100 $?

Compares the current phase 2 (micros, 300 / 300) with "refill" variants: target =
what is missing to get back to 55 100 $ (at least 300 $), with minis.
Everything else is the same (results/policy_final.json). 20 000 accounts, same seed
for all the variants of one case. No hold-out.
"""
import json
import sys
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
from lib import montecarlo_v2 as MC
from lib.policy import PhasePlan
from lib.policy import Policy

ACCOUNTS = ["NQ_US", "NQ_ASIA", "GC_US", "GC_ASIA"]
POOLS = {"B_validation": ("B", ["validation"]), "B_discovery": ("B", ["discovery"]),
         "A_validation": ("A", ["validation"])}
N_SIMS = 20000
OUT = config.RESULTS_DIR / "p11_p2_variants.csv"


def variants(base):
    p1 = base.phase1
    out = {}
    out["micro_300_300"] = base
    out["mini_refill_1100"] = Policy(base.eval, p1, PhasePlan("mini", p1.count, 1100.0, 300.0, True))
    out["mini_refill_600"] = Policy(base.eval, p1, PhasePlan("mini", p1.count, 600.0, 300.0, True))
    out["micro_refill_300"] = Policy(base.eval, p1, PhasePlan("micro", base.phase2.count, 300.0, 300.0, True))
    return out


def main():
    final = json.load(open(config.RESULTS_DIR / "policy_final.json"))
    rows = []
    k = 0
    for account in ACCOUNTS:
        base = Policy.from_dict(final["accounts"][account]["policy"])
        acc = accounts.ACCOUNTS[account]
        days = evaluate.load_days(account, "A")
        book = evaluate.load_book(account, "A")
        for pool_name in POOLS:
            flux, periods = POOLS[pool_name]
            pool = days[days["period"].isin(periods)].reset_index(drop=True)
            case = MC.CaseV2(acc["symbol"], book, pool["book_row_long"].to_numpy(), pool["side"].to_numpy(), flux)
            seed = grid.RANDOM_SEED + 70000 + 100 * k
            k = k + 1
            for name, policy in variants(base).items():
                rng = np.random.default_rng(seed)
                sampler = montecarlo.IndependentBlockSampler(len(pool), N_SIMS, 5, rng)
                res = MC.simulate(case, policy, sampler, N_SIMS, rng)
                s = MC.summarize(res)
                reached = res["reached_phase2"]
                s["mean_payouts_if_p2"] = float(res["payouts"][reached].mean())
                s["mean_trader_payout_if_p2"] = float(R.TRADER_SPLIT * res["payout_sum"][reached].mean())
                s.update({"account": account, "pool": pool_name, "variant": name})
                rows.append(s)
                print("%-8s %-13s %-17s EV=%6.1f ±%4.1f  P(payout)=%.3f  payouts if P2=%.2f  $ if P2=%6.0f"
                      % (account, pool_name, name, s["ev_per_eval"], s["ev_se"], s["p_at_least_one_payout"],
                         s["mean_payouts_if_p2"], s["mean_trader_payout_if_p2"]), flush=True)
    pd.DataFrame(rows).to_csv(OUT, index=False)


if __name__ == "__main__":
    main()
