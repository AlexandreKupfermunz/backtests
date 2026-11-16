"""
Data-mining (null) test.

Question: we tried thousands of configs. How good would the BEST one look
if the breakout direction had no information at all?

Method (sign randomisation):
1. For each day, flip a coin. Heads: keep the real trade. Tails: take the
   mirror trade (same entry time, same risk, opposite direction).
2. Re-check the directional filters with the new direction.
3. Run the WHOLE grid again and keep the best t-stat (and other ranks).
4. Repeat many times. This gives the distribution of "best result by luck".

If the real best t-stat is not clearly above this distribution, the best
config is most likely a lucky one, even if its own p-value looks small.
The same coin is used for every candle size on a given day, so the
correlation between configs is kept.
"""
import numpy as np

from pre_open.analysis.grid import filter_pass, filter_set_masks, masked_sums, t_stat_from_sums

RANKS = [1, 10, 100, 1000]


def grid_t_values(per_tf, flip, first, second, min_trades):
    """All t-stats of the grid (configs with enough trades) for one coin-flip vector."""
    all_t = []
    for item in per_tf:
        direction = item["direction"]
        has_trade = item["has_trade"]
        if flip is None:
            d = direction
            r = item["r_actual"]
        else:
            d = np.where(flip, -direction, direction)
            r = np.where(flip[None, :], item["r_mirror"], item["r_actual"])
        passed = filter_pass(item["states"], d, has_trade)
        masks = filter_set_masks(passed, has_trade, first, second)
        sums = masked_sums(masks, r)
        _, _, t = t_stat_from_sums(sums["count"], sums["sum"], sums["sumsq"])
        keep = sums["count"] >= min_trades
        all_t.append(t[keep])
    return np.concatenate(all_t)


def rank_values(t_values):
    out = {}
    finite = t_values[np.isfinite(t_values)]
    sorted_desc = np.sort(finite)[::-1]
    for k in RANKS:
        if len(sorted_desc) >= k:
            out["t_rank_" + str(k)] = float(sorted_desc[k - 1])
        else:
            out["t_rank_" + str(k)] = np.nan
    out["count_t_above_2"] = int(np.sum(finite > 2.0))
    out["count_t_above_3"] = int(np.sum(finite > 3.0))
    out["n_configs"] = int(len(finite))
    return out


def run_null_test(per_tf, first, second, min_trades, n_runs, seed, progress=True):
    rng = np.random.default_rng(seed)
    n_days = len(per_tf[0]["direction"])
    real = rank_values(grid_t_values(per_tf, None, first, second, min_trades))
    runs = []
    for run in range(n_runs):
        flip = rng.random(n_days) < 0.5
        runs.append(rank_values(grid_t_values(per_tf, flip, first, second, min_trades)))
        if progress and (run + 1) % 20 == 0:
            print("  null run " + str(run + 1) + "/" + str(n_runs))
    return real, runs
