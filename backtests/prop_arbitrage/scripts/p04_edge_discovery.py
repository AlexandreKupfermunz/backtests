"""p04: edge per bracket on the DISCOVERY period + choice of the sizes (selection.json)."""
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from lib import accounts
from lib import bracket
from lib import config
from lib import contracts
from lib import evaluate
from lib import grid
from lib import stats


def size_selection():
    """Pre-registered rule (no P&L): stop in points closest to 0.5 x median range."""
    selection = {"rule": "stop (points) closest to %.2f x median range of the window (discovery)"
                 % grid.NOISE_FRACTION, "accounts": {}}
    for account in accounts.ALL_ACCOUNTS:
        acc = accounts.ACCOUNTS[account]
        symbol = acc["symbol"]
        days = evaluate.load_days(account, "A")
        if acc["split"]:
            ref = days[days["period"] == "discovery"]
        else:
            ref = days
        median_points = float(ref["window_range_ticks"].median()) * config.TICK_SIZE[symbol]
        goal = grid.NOISE_FRACTION * median_points
        chosen = {}
        for name, br in grid.BRACKETS.items():
            best = None
            best_gap = None
            for count in br["sizes"]:
                if br["kind"] == "mini":
                    point_value = contracts.MINI_POINT_VALUE[symbol]
                else:
                    point_value = contracts.MICRO_POINT_VALUE[symbol]
                stop_points = br["stop"] / (count * point_value)
                gap = abs(stop_points - goal)
                if best_gap is None or gap < best_gap:
                    best = count
                    best_gap = gap
            chosen[name] = {"kind": br["kind"], "count": best,
                            "stop_points": br["stop"] / (best * (contracts.MINI_POINT_VALUE[symbol]
                                                                if br["kind"] == "mini"
                                                                else contracts.MICRO_POINT_VALUE[symbol]))}
        selection["accounts"][account] = {"median_window_range_points": median_points,
                                          "goal_stop_points": goal, "brackets": chosen}
    return selection


def edge_row(account, strategy, name, br, count, period, rng):
    res = evaluate.both_sides_pnl(account, strategy, period, br["kind"], count, br["stop"], br["target"])
    if res is None:
        return None
    pnl, outcome = evaluate.pick(res, "signal")
    mirror_pnl, _ = evaluate.pick(res, "mirror")
    n = len(pnl)
    resolved = outcome != bracket.OUTCOME_CUT
    wins = outcome == bracket.OUTCOME_TARGET
    stop_dollars = res["stop_ticks"] * res["one_tick"]
    target_dollars = res["target_ticks"] * res["one_tick"]
    costs = res["commission"] + 2 * res["one_tick"]
    fair = (stop_dollars + costs) / (stop_dollars + target_dollars)
    if resolved.sum() > 0:
        win_rate = wins.sum() / resolved.sum()
    else:
        win_rate = np.nan
    coin = rng.random((grid.RANDOM_DRAWS, n)) < 0.5
    random_means = np.where(coin, res["long_pnl"][None, :], res["short_pnl"][None, :]).mean(axis=1)
    p_random = (1 + (random_means >= pnl.mean()).sum()) / (1 + grid.RANDOM_DRAWS)
    mean, t_stat = stats.mean_and_t(pnl)
    return {
        "account": account, "strategy": strategy, "bracket": name, "kind": br["kind"], "count": count,
        "period": period, "n_trades": n,
        "stop_ticks": res["stop_ticks"], "target_ticks": res["target_ticks"],
        "stop_points": res["stop_ticks"] * config.TICK_SIZE[accounts.ACCOUNTS[account]["symbol"]],
        "unresolved_pct": 100 * (1 - resolved.mean()),
        "win_rate_resolved": win_rate, "fair_win_rate": fair,
        "mean_pnl": mean, "t_stat": t_stat, "total_pnl": pnl.sum(),
        "mirror_mean_pnl": mirror_pnl.mean(),
        "random_mean_pnl": random_means.mean(), "random_sd": random_means.std(),
        "p_random": p_random,
        "long_share": float((res["side"] == 1).mean()),
    }


def main():
    rng = np.random.default_rng(grid.RANDOM_SEED)
    selection = size_selection()
    with open(config.RESULTS_DIR / "selection.json", "w") as handle:
        json.dump(selection, handle, indent=1)
    rows = []
    for account in grid.EDGE_ACCOUNTS + grid.CONTROL_ACCOUNTS + ["CL_US"]:
        if account == "CL_US":
            period = "all"
        else:
            period = "discovery"
        for strategy in grid.STRATEGY_NAMES:
            for name, br in grid.BRACKETS.items():
                for count in br["sizes"]:
                    row = edge_row(account, strategy, name, br, count, period, rng)
                    if row is not None:
                        rows.append(row)
    table = pd.DataFrame(rows)
    main_family = table["account"].isin(grid.EDGE_ACCOUNTS)
    table["q_bh"] = np.nan
    table.loc[main_family, "q_bh"] = stats.benjamini_hochberg(table.loc[main_family, "p_random"].to_numpy())
    control = table["account"].isin(grid.CONTROL_ACCOUNTS)
    table.loc[control, "q_bh"] = stats.benjamini_hochberg(table.loc[control, "p_random"].to_numpy())
    table["edge_discovery"] = (table["q_bh"] < grid.BH_ALPHA) & (table["mean_pnl"] > 0) & (table["mirror_mean_pnl"] < 0)
    table.to_csv(config.RESULTS_DIR / "p04_edge_discovery.csv", index=False)
    show = ["account", "strategy", "bracket", "count", "n_trades", "unresolved_pct", "win_rate_resolved",
            "fair_win_rate", "mean_pnl", "t_stat", "mirror_mean_pnl", "random_mean_pnl", "p_random", "q_bh",
            "edge_discovery"]
    with pd.option_context("display.width", 250, "display.max_rows", 200, "display.float_format", "{:.3f}".format):
        print(table[show].to_string(index=False))


if __name__ == "__main__":
    main()
