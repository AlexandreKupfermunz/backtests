"""p07: portfolio of the 5 accounts.

1. Correlation of the daily P&L (eval bracket, frozen sizes) between accounts and ES.
2. Common Monte Carlo: the 5 accounts bought on the same day live the same dates
   (common block bootstrap). CL has its own dates (they fall in the hold-out period
   of the others): it is drawn separately, so it is independent.
3. Budget of 10, 20, 30 evals: P(no payout), P(net loss), distribution.
4. Anti-hedging: accounts 1 and 2 (NQ) never in a position at the same time (same for GC 3 and 5).
"""
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from lib import cases
from lib import config
from lib import evaluate
from lib import grid
from lib import lucid_rules as R
from lib import montecarlo
from lib import stats

JOINT = ["NQ_US", "NQ_ASIA", "GC_US", "GC_ASIA"]
ALL5 = ["NQ_US", "NQ_ASIA", "GC_US", "CL_US", "GC_ASIA"]
N_SIMS = 20000
BUDGETS = [10, 20, 30]


def daily_pnl_series(account, strategy, selection):
    count = selection["accounts"][account]["brackets"]["eval"]["count"]
    br = grid.BRACKETS["eval"]
    res = evaluate.both_sides_pnl(account, strategy, "all", br["kind"], count, br["stop"], br["target"])
    pnl, _ = evaluate.pick(res, "signal")
    keep = res["period"] != "holdout"
    return pd.Series(pnl[keep], index=res["days"][keep])


def correlations(selection):
    out = {}
    for strategy in ["A", "B"]:
        series = {}
        for account in JOINT + ["ES_US", "CL_US"]:
            series[account] = daily_pnl_series(account, strategy, selection)
        frame = pd.DataFrame(series)
        names = list(frame.columns)
        pnl_corr = {}
        sign_corr = {}
        counts = {}
        for a in names:
            pnl_corr[a] = {}
            sign_corr[a] = {}
            counts[a] = {}
            for b in names:
                both = frame[[a, b]].dropna()
                counts[a][b] = len(both)
                if len(both) < 30:
                    pnl_corr[a][b] = None
                    sign_corr[a][b] = None
                else:
                    pnl_corr[a][b] = round(stats.pearson(both[a], both[b]), 3)
                    sign_corr[a][b] = round(stats.pearson(np.sign(both[a]), np.sign(both[b])), 3)
        out[strategy] = {"pnl": pnl_corr, "win_loss": sign_corr, "common_days": counts}
    return out


def joint_simulation(strategy, flux, selection, seed):
    """Returns a DataFrame (n_sims x accounts) of the net gain per account (after the eval price)."""
    pools = {}
    case_of = {}
    for account in ALL5:
        case, pool = cases.build_case(account, strategy, flux, selection)
        pools[account] = pool
        case_of[account] = case
    # common dates: the union of the days of the joined accounts (NY and Shanghai = same calendar date)
    common = sorted(set().union(*[set(pools[a]["day"]) for a in JOINT]))
    date_pos = {d: i for i, d in enumerate(common)}
    nets = {}
    flags = {}
    for account in ALL5:
        case = case_of[account]
        rng = np.random.default_rng(seed + 5)
        if account == "CL_US":
            sampler = montecarlo.IndependentBlockSampler(len(pools[account]), N_SIMS, 5,
                                                         np.random.default_rng(seed + 99))
            res = montecarlo.simulate(case, sampler, N_SIMS, rng)
        else:
            mapping = np.full(len(common), -1, dtype=np.int64)
            for i, d in enumerate(pools[account]["day"]):
                mapping[date_pos[d]] = i
            shared = montecarlo.SharedDates(len(common), N_SIMS, 5, np.random.default_rng(seed))
            sampler = montecarlo.MappedSampler(shared, mapping)
            res = montecarlo.simulate(case, sampler, N_SIMS, rng, shared_dates=shared)
        nets[account] = R.TRADER_SPLIT * res["payout_sum"] - R.EVAL_PRICE
        flags[account] = res["payouts"] >= 1
    return pd.DataFrame(nets), pd.DataFrame(flags)


def budget_table(nets, flags, rng):
    rows = []
    for budget in BUDGETS:
        rounds = budget // len(ALL5)
        picks = rng.integers(0, len(nets), size=(100000, rounds))
        total = nets.sum(axis=1).to_numpy()[picks].sum(axis=1)
        any_payout = flags.any(axis=1).to_numpy()[picks].any(axis=1)
        rows.append({"evals": budget, "cost": budget * R.EVAL_PRICE,
                     "p_no_payout_at_all": float(1 - any_payout.mean()),
                     "p_net_loss": float((total < 0).mean()),
                     "mean_net": float(total.mean()), "median_net": float(np.median(total)),
                     "p05_net": float(np.percentile(total, 5)), "p95_net": float(np.percentile(total, 95))})
    return rows


def anti_hedging():
    out = {}
    pairs = [("NQ_US", "NQ_ASIA"), ("GC_US", "GC_ASIA")]
    for a, b in pairs:
        for strategy in ["A", "B"]:
            da = evaluate.load_days(a, strategy)
            db = evaluate.load_days(b, strategy)
            ia = da[da["side"] != 0][["entry_sec", "cut_sec"]].to_numpy()
            ib = db[db["side"] != 0][["entry_sec", "cut_sec"]].to_numpy()
            violations = 0
            for start, end in ia:
                overlap = (ib[:, 0] < end) & (ib[:, 1] > start)
                violations = violations + int(overlap.sum())
            out["%s vs %s (%s)" % (a, b, strategy)] = {"trades_a": len(ia), "trades_b": len(ib),
                                                       "violations": violations}
    return out


def main():
    selection = cases.load_selection()
    result = {"correlations": correlations(selection), "anti_hedging": anti_hedging(), "joint": {}}
    rng = np.random.default_rng(grid.RANDOM_SEED + 3)
    for strategy in ["A", "B"]:
        for flux in ["A", "B"]:
            nets, flags = joint_simulation(strategy, flux, selection, grid.RANDOM_SEED + 11)
            total = nets.sum(axis=1)
            key = "strategy_%s_flux_%s" % (strategy, flux)
            result["joint"][key] = {
                "ev_per_account": nets.mean().round(1).to_dict(),
                "ev_total_5": float(total.mean()),
                "sd_total_5": float(total.std()),
                "p_total_negative": float((total < 0).mean()),
                "total_percentiles": {str(q): float(np.percentile(total, q)) for q in [5, 25, 50, 75, 95]},
                "corr_net": nets.corr().round(3).to_dict(),
                "corr_payout_flag": flags.astype(float).corr().round(3).to_dict(),
                "budgets": budget_table(nets, flags, rng),
            }
            print(key, "EV total 5 = %.0f, P(total<0) = %.3f" % (total.mean(), (total < 0).mean()), flush=True)
    with open(config.RESULTS_DIR / "p07_portfolio.json", "w") as handle:
        json.dump(result, handle, indent=1)
    print(json.dumps(result["anti_hedging"], indent=1))
    print(json.dumps(result["correlations"]["A"]["pnl"], indent=1))


if __name__ == "__main__":
    main()
