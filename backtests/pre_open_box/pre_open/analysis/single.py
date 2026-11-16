"""
Backtest ONE config and return the full trade list.

Used to check trades by hand, for the report, and later for the
walk-forward and the final hold-out test.
"""
import numpy as np
import pandas as pd

from pre_open.pipeline import Candidates
from pre_open.execution.simulator import compute_risk, run_exit, REASON_NAMES
from pre_open.features.filters import FILTER_NAMES
from pre_open.analysis.grid import filter_pass


def run_single(market, tf, exit_cfg, filter_names, days, cands=None):
    if cands is None:
        cands = Candidates(market, tf, days)

    risk = compute_risk(exit_cfg, cands.direction, cands.entry_fill, cands.extra)
    flat = cands.flat_bar(exit_cfg.flat_time)
    profit, exit_bar, reason = run_exit(exit_cfg, market.price_arrays, cands.entry_bar, flat, cands.last_bar,
                                        cands.direction, cands.entry_fill, risk, market.slip)

    take = cands.has_trade & (risk > 0)
    if len(filter_names) > 0:
        passed = filter_pass(cands.states.values, cands.direction, cands.has_trade)
        for name in filter_names:
            take = take & passed[FILTER_NAMES.index(name)]

    idx = np.nonzero(take)[0]
    d = cands.direction[idx]
    entry = cands.entry_fill[idx]
    r_pts = risk[idx]
    net = profit[idx] - market.commission_points
    bar_times = market.bar_times

    trades = pd.DataFrame({
        "trade_date": cands.days[idx],
        "side": np.where(d > 0, "long", "short"),
        "box_high": cands.extra["box_high"].values[idx],
        "box_low": cands.extra["box_low"].values[idx],
        "signal_time": cands.table["signal_time"].values[idx],
        "signal_close": cands.table["signal_close"].values[idx],
        "entry_time": bar_times[cands.entry_bar[idx]],
        "entry_price": entry,
        "risk_pts": r_pts,
        "stop_price": entry - d * r_pts,
        "target_price": np.where(exit_cfg.tp_r > 0, entry + d * exit_cfg.tp_r * r_pts, np.nan),
        "exit_time": bar_times[exit_bar[idx]],
        "exit_price": entry + d * profit[idx],
        "exit_reason": [REASON_NAMES[int(x)] for x in reason[idx]],
        "pts_net": net,
        "r": net / r_pts,
    })
    trades["usd_net_1_nq"] = trades["pts_net"] * 20.0
    return trades


def summarize(trades, n_period_days):
    r = trades["r"].values
    n = len(r)
    if n < 2:
        return {"trades": n}
    equity = np.cumsum(r)
    peak = np.maximum.accumulate(np.concatenate([[0.0], equity]))[1:]
    drawdown = equity - peak
    wins = r[r > 0].sum()
    losses = -r[r < 0].sum()
    return {
        "trades": n,
        "win_rate": float(np.mean(r > 0)),
        "mean_r": float(np.mean(r)),
        "t_stat": float(np.mean(r) / np.std(r, ddof=1) * np.sqrt(n)),
        "profit_factor": float(wins / losses) if losses > 0 else np.inf,
        "total_r": float(equity[-1]),
        "max_drawdown_r": float(drawdown.min()),
        "total_pts": float(trades["pts_net"].sum()),
        "trades_per_month": float(n / n_period_days * 21.0),
    }
