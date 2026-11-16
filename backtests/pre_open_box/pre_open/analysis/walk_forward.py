"""
Walk-forward on a small, FIXED shortlist of configs.

Why a shortlist: the 2.5M-config grid showed that picking the best of a
huge list mostly picks luck. Here the list is small (288 configs) and was
fixed before running this walk-forward.

How it works:
1. Simulate every shortlist config on every day once -> matrix R[config, day]
   (NaN = no trade that day).
2. Cut the days into windows: a TRAIN part (past) and a TEST part (the next
   month). In each window, rank the configs on the train part only.
3. Trade the chosen config(s) on the test part. Glue all test parts
   together = out-of-sample result of the whole procedure.

Two ways to choose in each window:
- top_k = 1  : the single best config (classic walk-forward)
- top_k = 10 : the 10 best configs, equal weight (each takes 1/10 of the risk).
               This is less sensitive to luck in the ranking.
"""
from dataclasses import dataclass

import numpy as np
import pandas as pd

from pre_open.pipeline import Candidates
from pre_open.execution.exits import ExitConfig
from pre_open.execution.simulator import compute_risk, run_exit
from pre_open.features.filters import FILTER_NAMES
from pre_open.analysis.grid import filter_pass

# ---------------------------------------------------------------- the shortlist
SHORTLIST_TIMEFRAMES = [5, 10]
SHORTLIST_STOPS = [("box", 0.0), ("atr", 3.0)]
SHORTLIST_TARGETS_R = [3.0, 4.0, 0.0]
SHORTLIST_TRAILS = [("none", 0.0, 0.0), ("breakeven", 1.0, 0.0), ("step", 1.0, 0.0)]
SHORTLIST_FLAT_TIME = "15:55"
SHORTLIST_SIDES = [[], ["short_only"]]
SHORTLIST_CONTEXT = [[], ["box_rel_small"], ["beyond_on_extreme"], ["vol_regime_low"]]


@dataclass(frozen=True)
class ShortlistConfig:
    tf: int
    exit: ExitConfig
    filters: tuple

    @property
    def name(self):
        if len(self.filters) == 0:
            filter_text = "no_filter"
        else:
            filter_text = "+".join(self.filters)
        return str(self.tf) + "min|" + self.exit.name + "|" + filter_text


def build_shortlist():
    configs = []
    for tf in SHORTLIST_TIMEFRAMES:
        for stop_type, stop_value in SHORTLIST_STOPS:
            for tp_r in SHORTLIST_TARGETS_R:
                for trail_type, trigger, distance in SHORTLIST_TRAILS:
                    exit_cfg = ExitConfig(stop_type, stop_value, tp_r, trail_type, trigger, distance,
                                          SHORTLIST_FLAT_TIME)
                    for side in SHORTLIST_SIDES:
                        for context in SHORTLIST_CONTEXT:
                            configs.append(ShortlistConfig(tf, exit_cfg, tuple(side + context)))
    return configs


def find_config(configs, tf, exit_cfg, filters):
    for i, cfg in enumerate(configs):
        if cfg.tf == tf and cfg.exit == exit_cfg and cfg.filters == tuple(filters):
            return i
    raise ValueError("config not in the shortlist")


# ---------------------------------------------------------------- simulation

def simulate_shortlist(market, days, configs):
    """R and net points for every config and day. NaN = no trade."""
    n_days = len(days)
    r = np.full((len(configs), n_days), np.nan)
    pts = np.full((len(configs), n_days), np.nan)
    cands_by_tf = {}
    passed_by_tf = {}
    sim_cache = {}
    for i, cfg in enumerate(configs):
        if cfg.tf not in cands_by_tf:
            cands = Candidates(market, cfg.tf, days)
            cands_by_tf[cfg.tf] = cands
            passed_by_tf[cfg.tf] = filter_pass(cands.states.values, cands.direction, cands.has_trade)
        cands = cands_by_tf[cfg.tf]

        key = (cfg.tf, cfg.exit)
        if key not in sim_cache:
            risk = compute_risk(cfg.exit, cands.direction, cands.entry_fill, cands.extra)
            flat = cands.flat_bar(cfg.exit.flat_time)
            profit, _, _ = run_exit(cfg.exit, market.price_arrays, cands.entry_bar, flat, cands.last_bar,
                                    cands.direction, cands.entry_fill, risk, market.slip)
            net = profit - market.commission_points
            sim_cache[key] = (net / risk, net)
        r_all, pts_all = sim_cache[key]

        take = cands.has_trade.copy()
        for name in cfg.filters:
            take = take & passed_by_tf[cfg.tf][FILTER_NAMES.index(name)]
        r[i, take] = r_all[take]
        pts[i, take] = pts_all[take]
    return r, pts


# ---------------------------------------------------------------- windows

@dataclass(frozen=True)
class WalkForwardDesign:
    name: str
    train_days: int      # 0 = anchored (all past days)
    test_days: int
    top_k: int
    objective: str       # "t_stat" or "mean_r"


def make_windows(n_days, first_test_day, test_days, train_days):
    """List of (train_start, train_end, test_start, test_end), end excluded."""
    windows = []
    start = first_test_day
    while start < n_days:
        end = min(start + test_days, n_days)
        if train_days == 0:
            train_start = 0
        else:
            train_start = max(0, start - train_days)
        windows.append((train_start, start, start, end))
        start = end
    return windows


def score_configs(r_train, objective, min_trades):
    valid = ~np.isnan(r_train)
    count = valid.sum(axis=1)
    r0 = np.where(valid, r_train, 0.0)
    total = r0.sum(axis=1)
    with np.errstate(divide="ignore", invalid="ignore"):
        mean = total / count
        var = ((r0 - mean[:, None]) ** 2 * valid).sum(axis=1) / (count - 1)
        t = mean / np.sqrt(var) * np.sqrt(count)
    if objective == "t_stat":
        score = t
    elif objective == "mean_r":
        score = mean
    else:
        raise ValueError("unknown objective " + objective)
    score = np.where(count >= min_trades, score, -np.inf)
    score = np.where(np.isfinite(score), score, -np.inf)
    return score, count, mean, t


def run_walk_forward(r, configs, design, first_test_day, min_trades_ratio=0.12):
    """
    Returns:
    - daily: np.array of daily R (NaN outside the test days). For top_k > 1,
      the daily R is the average of the k configs (no trade counts as 0).
    - choices: DataFrame, one row per window.
    """
    n_cfg, n_days = r.shape
    windows = make_windows(n_days, first_test_day, design.test_days, design.train_days)
    daily = np.full(n_days, np.nan)
    rows = []
    for (a, b, c, d) in windows:
        min_trades = int(round(min_trades_ratio * (b - a)))
        score, count, mean, t = score_configs(r[:, a:b], design.objective, min_trades)
        order = np.argsort(-score)
        picks = []
        for idx in order[:design.top_k]:
            if np.isfinite(score[idx]):
                picks.append(int(idx))
        if len(picks) == 0:
            daily[c:d] = 0.0
            rows.append({"train_start": a, "test_start": c, "test_end": d, "picks": "", "best_name": "none",
                         "train_t": np.nan, "train_mean_r": np.nan, "test_r": 0.0, "test_trades": 0})
            continue
        test = r[picks, c:d]
        daily[c:d] = np.nan_to_num(test).mean(axis=0)
        train_daily = np.nan_to_num(r[picks, a:b]).mean(axis=0)
        rows.append({
            "train_start": a, "test_start": c, "test_end": d,
            "picks": ",".join(str(p) for p in picks),
            "best_name": configs[picks[0]].name,
            "train_t": float(t[picks[0]]),
            "train_mean_r": float(mean[picks[0]]),
            "train_daily_r": float(train_daily.mean()),
            "test_r": float(np.nan_to_num(test).mean(axis=0).sum()),
            "test_trades": int((~np.isnan(test)).sum()),
        })
    return daily, pd.DataFrame(rows)


# ---------------------------------------------------------------- stats on a daily R series

def daily_stats(daily, dates):
    """daily = R per day (0 on days without trade), only the days to evaluate."""
    x = np.asarray(daily, dtype=np.float64)
    n = len(x)
    equity = np.cumsum(x)
    peak = np.maximum.accumulate(np.concatenate([[0.0], equity]))[1:]
    by_month = pd.Series(x, index=pd.DatetimeIndex(dates)).groupby(pd.Grouper(freq="MS")).sum()
    std = x.std(ddof=1)
    if std > 0:
        sharpe = x.mean() / std * np.sqrt(252.0)
        t_days = x.mean() / std * np.sqrt(n)
    else:
        sharpe = np.nan
        t_days = np.nan
    return {
        "days": n,
        "total_r": float(equity[-1]),
        "mean_r_per_day": float(x.mean()),
        "t_stat_daily": float(t_days),
        "sharpe_annual": float(sharpe),
        "max_drawdown_r": float((equity - peak).min()),
        "months_positive": float((by_month > 0).mean()),
        "worst_month_r": float(by_month.min()),
    }
