"""p05: validation (for information) of the sizes frozen in selection.json."""
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from lib import config
from lib import grid
from scripts_shared import edge_row  # noqa: E402


def main():
    with open(config.RESULTS_DIR / "selection.json") as handle:
        selection = json.load(handle)
    discovery = pd.read_csv(config.RESULTS_DIR / "p04_edge_discovery.csv")
    rng = np.random.default_rng(grid.RANDOM_SEED + 1)
    rows = []
    for account in grid.EDGE_ACCOUNTS + grid.CONTROL_ACCOUNTS:
        for strategy in grid.STRATEGY_NAMES:
            for name, br in grid.BRACKETS.items():
                count = selection["accounts"][account]["brackets"][name]["count"]
                row = edge_row(account, strategy, name, br, count, "validation", rng)
                match = discovery[(discovery["account"] == account) & (discovery["strategy"] == strategy)
                                  & (discovery["bracket"] == name) & (discovery["count"] == count)]
                row["discovery_mean_pnl"] = float(match["mean_pnl"].iloc[0])
                row["discovery_q_bh"] = float(match["q_bh"].iloc[0])
                row["discovery_edge"] = bool(match["edge_discovery"].iloc[0])
                row["edge_confirmed"] = row["discovery_edge"] and row["mean_pnl"] > 0 and row["p_random"] < 0.05
                rows.append(row)
    table = pd.DataFrame(rows)
    table.to_csv(config.RESULTS_DIR / "p05_validation.csv", index=False)
    show = ["account", "strategy", "bracket", "count", "n_trades", "unresolved_pct", "win_rate_resolved",
            "fair_win_rate", "mean_pnl", "t_stat", "mirror_mean_pnl", "p_random",
            "discovery_mean_pnl", "discovery_edge", "edge_confirmed"]
    with pd.option_context("display.width", 250, "display.float_format", "{:.3f}".format):
        print(table[show].to_string(index=False))


if __name__ == "__main__":
    main()
