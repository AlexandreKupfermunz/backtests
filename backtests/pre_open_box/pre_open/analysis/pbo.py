"""
Probability of Backtest Overfitting (PBO) with CSCV
(Bailey, Borwein, Lopez de Prado, Zhu, 2015).

Question: if I pick the config with the best in-sample t-stat, how often is
it BELOW the median config out-of-sample?

Method:
1. Cut the days into S blocks (in time order).
2. For every way of choosing S/2 blocks as "in-sample" (the other half is
   "out-of-sample"): pick the best config in-sample, look at its rank
   out-of-sample (0 = worst, 1 = best).
3. PBO = share of splits where that rank is below 0.5.

PBO near 0   -> the selection works (the best stays good).
PBO near 0.5 -> the selection is a coin flip (the in-sample ranking is noise).
PBO above 0.5 -> picking the best is worse than picking at random.
"""
import itertools

import numpy as np


def _t_stat(count, total, sumsq):
    with np.errstate(divide="ignore", invalid="ignore"):
        mean = total / count
        var = (sumsq - count * mean * mean) / (count - 1)
        t = mean / np.sqrt(np.maximum(var, 1e-12)) * np.sqrt(count)
    return t


def cscv_pbo(block_count, block_sum, block_sumsq, min_trades_in_sample):
    """Arrays of shape (n_configs, n_blocks). Returns a dict of results."""
    n_configs, n_blocks = block_count.shape
    half = n_blocks // 2
    total_c = block_count.sum(axis=1)
    total_s = block_sum.sum(axis=1)
    total_q = block_sumsq.sum(axis=1)
    ranks = []
    is_best = []
    oos_of_best = []
    oos_median = []
    for combo in itertools.combinations(range(n_blocks), half):
        idx = list(combo)
        c_is = block_count[:, idx].sum(axis=1)
        s_is = block_sum[:, idx].sum(axis=1)
        q_is = block_sumsq[:, idx].sum(axis=1)
        t_is = _t_stat(c_is, s_is, q_is)
        t_is = np.where((c_is >= min_trades_in_sample) & np.isfinite(t_is), t_is, -np.inf)
        best = int(np.argmax(t_is))
        t_oos = _t_stat(total_c - c_is, total_s - s_is, total_q - q_is)
        valid = np.isfinite(t_oos) & (c_is >= min_trades_in_sample)
        values = t_oos[valid]
        below = np.sum(values < t_oos[best])
        equal = np.sum(values == t_oos[best])
        rank = (below + 0.5 * equal) / len(values)
        ranks.append(rank)
        is_best.append(t_is[best])
        oos_of_best.append(t_oos[best])
        oos_median.append(np.median(values))
    ranks = np.array(ranks)
    return {
        "configs": int(n_configs),
        "splits": int(len(ranks)),
        "pbo": float(np.mean(ranks < 0.5)),
        "median_oos_rank_of_best": float(np.median(ranks)),
        "median_is_t_of_best": float(np.median(is_best)),
        "median_oos_t_of_best": float(np.median(oos_of_best)),
        "median_oos_t_of_all": float(np.median(oos_median)),
    }
