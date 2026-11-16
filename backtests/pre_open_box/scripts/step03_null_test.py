"""
Step 3: data-mining (null) test on the whole grid.

Compares the real grid with NULL_RUNS grids where the trade direction of
each day was replaced by a coin flip (see pre_open/analysis/null_test.py).

Read the output like this:
- p_value of t_rank_1 : chance that pure luck gives a best config at least
  as good as our best config. Below 0.05 = the best config is probably not
  only luck. Above = the best config can be explained by the search itself.
- t_rank_10 / 100 / 1000 and counts: same idea for the top 10, top 100...
  This tells if there is MORE good stuff in the grid than luck would give.

Outputs: results/null_runs.csv, results/null_summary.csv
Run:  python scripts/step03_null_test.py
"""
import json
import os
import time

import numpy as np
import pandas as pd

import _paths  # noqa: F401  (puts pre_open_box/ on sys.path)
import config
from pre_open.analysis.grid import build_filter_sets
from pre_open.analysis.null_test import run_null_test


def load_sims():
    per_tf = []
    for tf in config.TIMEFRAMES_MIN:
        data = np.load(os.path.join(config.RESULTS_DIR, "sim_tf" + str(tf) + ".npz"))
        per_tf.append({
            "tf": tf,
            "r_actual": data["r_actual"],
            "r_mirror": data["r_mirror"],
            "states": data["states"],
            "direction": data["direction"],
            "has_trade": data["has_trade"],
        })
    return per_tf


def main():
    clock = time.time()
    with open(os.path.join(config.RESULTS_DIR, "split.json")) as f:
        split = json.load(f)
    min_trades = split["min_trades"]
    per_tf = load_sims()
    first, second, _ = build_filter_sets()

    print("Null test: " + str(config.NULL_RUNS) + " random-direction grids (min trades " + str(min_trades) + ")")
    real, runs = run_null_test(per_tf, first, second, min_trades, config.NULL_RUNS, config.RANDOM_SEED)
    runs = pd.DataFrame(runs)
    runs.to_csv(os.path.join(config.RESULTS_DIR, "null_runs.csv"), index=False)

    rows = []
    for key, value in real.items():
        if key == "n_configs":
            continue
        null_values = runs[key].values
        p_value = (1 + np.sum(null_values >= value)) / (1 + len(null_values))
        rows.append({
            "statistic": key,
            "real": value,
            "null_median": float(np.median(null_values)),
            "null_95pct": float(np.percentile(null_values, 95)),
            "null_max": float(np.max(null_values)),
            "p_value": float(p_value),
        })
    summary = pd.DataFrame(rows)
    summary.to_csv(os.path.join(config.RESULTS_DIR, "null_summary.csv"), index=False, float_format="%.4f")
    print(summary.to_string(index=False))
    print("Configs per grid:", real["n_configs"], "  time:", round(time.time() - clock, 1), "s")


if __name__ == "__main__":
    main()
