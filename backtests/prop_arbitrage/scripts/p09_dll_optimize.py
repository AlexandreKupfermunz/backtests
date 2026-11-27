"""p09: optimisation of the eval / phase 1 / phase 2 brackets with the 1 200 $ DLL.

Method (no hold-out data):
1. Optimisation pool = DISCOVERY days, stream B (random direction, costs kept).
   No edge was found: we optimise the shape of the bracket against the volatility,
   not a signal.
2. The three steps are independent (the account starts from zero at each step):
   - eval    : maximise P(pass the eval);
   - phase 1 : maximise P(reach +5 100 $);
   - phase 2 : maximise the mean payout (start at 55 100 $, locked floor).
   EV per eval ~ P(eval) x P(phase 1) x 0.9 x mean phase 2 payout - price.
3. Same seed for all the configs of one account (common random numbers).
4. The 3 best configs of each step are computed again with more accounts,
   then the best one is kept.
5. CL is excluded: all its sessions (June to November 2026) are in the hold-out period.

Usage: python3 scripts/p09_dll_optimize.py NQ_US
Writes results/p09/<account>_eval.csv, _phase1.csv, _phase2.csv and <account>_best.json.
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
from lib import montecarlo_v2 as MC
from lib.policy import PhasePlan
from lib.policy import Policy
from lib.policy import old_policy

OUT_DIR = config.RESULTS_DIR / "p09"
N_GRID = 4000
N_TOP = 20000
TOP_K = 3
BLOCK = 5

EVAL_SIZES = [1, 2, 3, 4]
EVAL_RISKS = [400.0, 600.0, 800.0, 1000.0, 1100.0]
EVAL_TARGETS = [400.0, 600.0, 800.0, 1000.0, 1200.0, 1500.0]

P1_SIZES = [1, 2, 3, 4]
P1_RISKS = [500.0, 700.0, 900.0, 1100.0]
P1_TARGETS = [500.0, 800.0, 1100.0, 1500.0, 2000.0, 3000.0, 5100.0]

P2_SIZES = [2, 4, 6, 10, 20]
P2_RISKS = [200.0, 300.0, 400.0, 600.0]
P2_TARGETS = [200.0, 300.0, 400.0, 600.0]


def build_case(account, periods, flux):
    acc = accounts.ACCOUNTS[account]
    days = evaluate.load_days(account, "A")
    pool = days[days["period"].isin(periods)].reset_index(drop=True)
    book = evaluate.load_book(account, "A")
    case = MC.CaseV2(acc["symbol"], book, pool["book_row_long"].to_numpy(),
                     pool["side"].to_numpy(), flux)
    return case, len(pool)


def run(case, n_pool, policy, n_sims, seed, start_phase, stop_at_phase, max_steps):
    rng = np.random.default_rng(seed)
    sampler = montecarlo.IndependentBlockSampler(n_pool, n_sims, BLOCK, rng)
    return MC.simulate(case, policy, sampler, n_sims, rng, start_phase=start_phase,
                       stop_at_phase=stop_at_phase, max_steps=max_steps)


def score_stage(stage, result):
    if stage == "eval":
        return float(result["passed"].mean())
    if stage == "phase1":
        return float(result["reached_phase2"].mean())
    return float(result["payout_sum"].mean())


def stage_settings(stage):
    if stage == "eval":
        return MC.PHASE_EVAL, MC.PHASE_FUNDED_1, R.MAX_EVAL_DAYS
    if stage == "phase1":
        return MC.PHASE_FUNDED_1, MC.PHASE_FUNDED_2, R.MAX_FUNDED_DAYS
    return MC.PHASE_FUNDED_2, None, R.MAX_FUNDED_DAYS


def stage_policy(stage, plan, base):
    if stage == "eval":
        return Policy(plan, base.phase1, base.phase2)
    if stage == "phase1":
        return Policy(base.eval, plan, base.phase2)
    return Policy(base.eval, base.phase1, plan)


def stage_grid(stage):
    plans = []
    if stage == "eval":
        for count in EVAL_SIZES:
            for risk in EVAL_RISKS:
                for target in EVAL_TARGETS:
                    plans.append(PhasePlan("mini", count, risk, target))
    elif stage == "phase1":
        for count in P1_SIZES:
            for risk in P1_RISKS:
                for target in P1_TARGETS:
                    plans.append(PhasePlan("mini", count, risk, target))
    else:
        for count in P2_SIZES:
            for risk in P2_RISKS:
                for target in P2_TARGETS:
                    if target < R.PHASE2_VALID_DAY_PROFIT:
                        continue
                    plans.append(PhasePlan("micro", count, risk, target))
    return plans


def optimize_stage(account, stage, case, n_pool, base, seed):
    start_phase, stop_at_phase, max_steps = stage_settings(stage)
    rows = []
    for plan in stage_grid(stage):
        policy = stage_policy(stage, plan, base)
        result = run(case, n_pool, policy, N_GRID, seed, start_phase, stop_at_phase, max_steps)
        rows.append({"kind": plan.kind, "count": plan.count, "risk": plan.risk, "target": plan.target,
                     "score": score_stage(stage, result),
                     "dll_hits": int(result["dll_hits"].sum()), "trades": int(result["trades"].sum())})
    table = pd.DataFrame(rows).sort_values("score", ascending=False).reset_index(drop=True)

    # the best configs with more accounts (different seed)
    top_scores = []
    for k in range(TOP_K):
        r = table.iloc[k]
        plan = PhasePlan(r["kind"], r["count"], r["risk"], r["target"])
        policy = stage_policy(stage, plan, base)
        result = run(case, n_pool, policy, N_TOP, seed + 1, start_phase, stop_at_phase, max_steps)
        top_scores.append(score_stage(stage, result))
    table["score_top"] = np.nan
    for k in range(TOP_K):
        table.loc[k, "score_top"] = top_scores[k]
    table.to_csv(OUT_DIR / ("%s_%s.csv" % (account, stage)), index=False)

    best_k = int(np.argmax(top_scores))
    r = table.iloc[best_k]
    best = PhasePlan(r["kind"], r["count"], r["risk"], r["target"])

    # old config (same step) for comparison, with the DLL applied
    old = old_policy(account)
    old_result = run(case, n_pool, old, N_TOP, seed + 1, start_phase, stop_at_phase, max_steps)
    return best, top_scores[best_k], score_stage(stage, old_result), table


def main():
    account = sys.argv[1]
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    seed = grid.RANDOM_SEED + 9000 + accounts.ACCOUNTS[account]["number"]
    case, n_pool = build_case(account, ["discovery"], "B")
    base = old_policy(account)
    report = {"account": account, "pool": "discovery", "flux": "B", "n_pool_days": n_pool,
              "dll_enabled": R.DLL_ENABLED, "daily_loss_limit": R.DAILY_LOSS_LIMIT,
              "dll_buffer": R.DLL_BUFFER, "stages": {}}
    chosen = {}
    for stage in ["eval", "phase1", "phase2"]:
        start = time.time()
        best, score, old_score, table = optimize_stage(account, stage, case, n_pool, base, seed)
        chosen[stage] = best
        report["stages"][stage] = {"best": best.to_dict(), "score": score, "old_policy_score": old_score,
                                   "n_configs": len(table)}
        print("%s %s : %s -> %.4f (old config with DLL: %.4f) %.0f s"
              % (account, stage, best, score, old_score, time.time() - start), flush=True)
    policy = Policy(chosen["eval"], chosen["phase1"], chosen["phase2"])
    report["policy"] = policy.to_dict()
    with open(OUT_DIR / ("%s_best.json" % account), "w") as handle:
        json.dump(report, handle, indent=1)


if __name__ == "__main__":
    main()
