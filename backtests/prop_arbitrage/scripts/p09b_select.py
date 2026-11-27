"""p09b: final choice of the DLL policy, from the p09 grids (discovery only).

The best configs vary a lot from one account to another, and the gap between them
is often of the same size as the Monte Carlo noise. To limit overfitting:
1. we choose ONE common rule (risk, target) per step: the one with the best
   mean score over the 5 accounts (NQ US, NQ China, GC US, GC Asia, ES);
2. only the size (number of contracts) stays specific to each account: the best
   size for this common rule.
Writes results/policy_dll.json.
"""
import json
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from lib import config
from lib import lucid_rules as R
from lib.policy import PhasePlan
from lib.policy import Policy

ACCOUNTS = ["NQ_US", "NQ_ASIA", "GC_US", "GC_ASIA", "ES_US"]
STAGES = ["eval", "phase1", "phase2"]
P09 = config.RESULTS_DIR / "p09"


def common_rule(stage):
    parts = []
    for account in ACCOUNTS:
        table = pd.read_csv(P09 / ("%s_%s.csv" % (account, stage)))
        best_size = table.groupby(["risk", "target"])["score"].max().rename(account)
        parts.append(best_size)
    both = pd.concat(parts, axis=1)
    both["mean"] = both[ACCOUNTS].mean(axis=1)
    both = both.sort_values("mean", ascending=False)
    risk, target = both.index[0]
    return float(risk), float(target), both


def main():
    rules = {}
    out = {"method": "common rule (risk, target) per step + size per account, discovery, stream B",
           "dll_enabled": R.DLL_ENABLED, "daily_loss_limit": R.DAILY_LOSS_LIMIT,
           "dll_buffer": R.DLL_BUFFER, "rules": {}, "accounts": {}}
    for stage in STAGES:
        risk, target, both = common_rule(stage)
        rules[stage] = (risk, target)
        out["rules"][stage] = {"risk": risk, "target": target, "mean_score": float(both["mean"].iloc[0])}
        print("%s : risk %.0f $, target %.0f $ (mean score %.4f)" % (stage, risk, target, both["mean"].iloc[0]))
    for account in ACCOUNTS:
        plans = {}
        for stage in STAGES:
            risk, target = rules[stage]
            table = pd.read_csv(P09 / ("%s_%s.csv" % (account, stage)))
            rows = table[(table["risk"] == risk) & (table["target"] == target)]
            rows = rows.sort_values("score", ascending=False)
            best = rows.iloc[0]
            plans[stage] = PhasePlan(best["kind"], int(best["count"]), risk, target)
        policy = Policy(plans["eval"], plans["phase1"], plans["phase2"])
        out["accounts"][account] = {"policy": policy.to_dict()}
        print("%s : eval %s | phase 1 %s | phase 2 %s" % (account, plans["eval"], plans["phase1"], plans["phase2"]))
    with open(config.RESULTS_DIR / "policy_dll.json", "w") as handle:
        json.dump(out, handle, indent=1)


if __name__ == "__main__":
    main()
