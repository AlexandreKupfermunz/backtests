"""p10: full Monte Carlo (eval -> payouts), 20 000 accounts per case, with the DLL.

Three policies per account:
- old_dll_off : old config, without DLL (reference of the previous report);
- old_dll_on  : old config, with the DLL (what happens if nothing changes);
- new_dll_on  : optimised policy (results/policy_dll.json), with the DLL.

Four pools:
- B_validation : random direction, costs, VALIDATION days (out of sample for the choice) -> main number;
- A_validation : real signal, validation days;
- B_discovery  : random direction, discovery days (where we optimised: biased upwards);
- C_all        : random direction without costs, discovery + validation.
The hold-out is never used.
"""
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
from lib import montecarlo_v2 as MC
from lib.policy import load_optimized
from lib.policy import old_policy

ACCOUNTS = ["NQ_US", "NQ_ASIA", "GC_US", "GC_ASIA", "ES_US"]
N_SIMS = 20000
POOLS = {
    "B_validation": ("B", ["validation"]),
    "A_validation": ("A", ["validation"]),
    "B_discovery": ("B", ["discovery"]),
    "C_all": ("C", ["discovery", "validation"]),
}
OUT = config.RESULTS_DIR / "p10_dll_montecarlo.csv"
OUT_NET = config.RESULTS_DIR / "p10_net_per_eval.npz"


def build_case(account, periods, flux):
    acc = accounts.ACCOUNTS[account]
    days = evaluate.load_days(account, "A")
    pool = days[days["period"].isin(periods)].reset_index(drop=True)
    book = evaluate.load_book(account, "A")
    case = MC.CaseV2(acc["symbol"], book, pool["book_row_long"].to_numpy(), pool["side"].to_numpy(), flux)
    return case, len(pool)


def main():
    optimized = load_optimized()
    rows = []
    nets = {}
    k = 0
    for account in ACCOUNTS:
        for pool_name in POOLS:
            flux, periods = POOLS[pool_name]
            case, n_pool = build_case(account, periods, flux)
            for policy_name in ["old_dll_off", "old_dll_on", "new_dll_on"]:
                start = time.time()
                if policy_name == "old_dll_off":
                    R.DLL_ENABLED = False
                    policy = old_policy(account)
                elif policy_name == "old_dll_on":
                    R.DLL_ENABLED = True
                    policy = old_policy(account)
                else:
                    R.DLL_ENABLED = True
                    policy = optimized[account]
                # same seed for the 3 policies of one case (cleaner comparison)
                seed = grid.RANDOM_SEED + 50000 + 100 * k
                rng = np.random.default_rng(seed)
                sampler = montecarlo.IndependentBlockSampler(n_pool, N_SIMS, 5, rng)
                result = MC.simulate(case, policy, sampler, N_SIMS, rng)
                summary = MC.summarize(result)
                summary.update({"account": account, "pool": pool_name, "policy": policy_name,
                                "pool_days": n_pool, "seed": seed})
                rows.append(summary)
                nets["%s|%s|%s" % (account, pool_name, policy_name)] = R.TRADER_SPLIT * result["payout_sum"] - R.EVAL_PRICE
                print("%-8s %-13s %-12s P(eval)=%.3f P(payout)=%.3f EV=%7.1f ± %5.1f DLL/trade=%.4f (%.0f s)"
                      % (account, pool_name, policy_name, summary["p_pass_eval"], summary["p_at_least_one_payout"],
                         summary["ev_per_eval"], summary["ev_se"], summary["dll_hit_rate_per_trade"],
                         time.time() - start), flush=True)
            k = k + 1
    R.DLL_ENABLED = True
    pd.DataFrame(rows).to_csv(OUT, index=False)
    np.savez_compressed(OUT_NET, **nets)


if __name__ == "__main__":
    main()
