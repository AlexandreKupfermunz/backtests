"""
Tools to turn a trade list into a trading plan: what to expect, how big to trade,
when to stop, and how a prop firm evaluation could go.

All simulations resample the REAL trades (bootstrap). They show the range of
outcomes the backtest edge can give. They do not prove the edge will continue.
"""
import numpy as np
import pandas as pd


def basic_stats(trades):
    r = trades["r"].values
    n = len(r)
    wins = r[r > 0]
    losses = r[r <= 0]
    equity = np.cumsum(r)
    peak = np.maximum.accumulate(np.concatenate([[0.0], equity]))[1:]
    streak = 0
    worst_streak = 0
    for x in r:
        if x <= 0:
            streak += 1
            if streak > worst_streak:
                worst_streak = streak
        else:
            streak = 0
    months = trades["trade_date"].dt.to_period("M")
    n_months = len(pd.period_range(months.min(), months.max(), freq="M"))
    by_month = trades.groupby(months)["r"].sum()
    return {
        "trades": n,
        "trades_per_month": n / n_months,
        "win_rate": float(np.mean(r > 0)),
        "avg_win_r": float(wins.mean()),
        "avg_loss_r": float(losses.mean()),
        "mean_r": float(r.mean()),
        "std_r": float(r.std(ddof=1)),
        "t_stat": float(r.mean() / r.std(ddof=1) * np.sqrt(n)),
        "profit_factor": float(wins.sum() / -losses.sum()),
        "total_r": float(equity[-1]),
        "max_drawdown_r": float((equity - peak).min()),
        "longest_losing_streak": int(worst_streak),
        "months": n_months,
        "months_positive": float((by_month > 0).sum() / n_months),
    }


def monthly_block_bootstrap(trades, n_months, n_paths, shift_r, rng):
    """
    Build n_paths futures of n_months months by drawing whole calendar months
    (with their real trades, in order) at random. This keeps the bad-month
    clustering. shift_r is added to every trade (negative = haircut on the edge).
    Returns (final R per path, max drawdown per path, number of trades per path).
    """
    months = trades["trade_date"].dt.to_period("M")
    all_months = pd.period_range(months.min(), months.max(), freq="M")
    blocks = []
    for mth in all_months:
        blocks.append(trades.loc[months == mth, "r"].values + shift_r)
    finals = np.empty(n_paths)
    drawdowns = np.empty(n_paths)
    counts = np.empty(n_paths)
    for p in range(n_paths):
        picks = rng.integers(0, len(blocks), size=n_months)
        path = np.concatenate([blocks[i] for i in picks])
        if len(path) == 0:
            finals[p] = 0.0
            drawdowns[p] = 0.0
            counts[p] = 0
            continue
        eq = np.cumsum(path)
        peak = np.maximum.accumulate(np.concatenate([[0.0], eq]))[1:]
        finals[p] = eq[-1]
        drawdowns[p] = (eq - peak).min()
        counts[p] = len(path)
    return finals, drawdowns, counts


def kill_switch_levels(r, checkpoints, n_paths, rng, low_pct=5.0):
    """
    Cumulative R after N trades if the edge is still there (resample the real trades).
    The low_pct percentile is a "stop and review" line: below it, the strategy is
    doing worse than 95% of its own normal paths.
    """
    max_n = max(checkpoints)
    draws = rng.choice(r, size=(n_paths, max_n), replace=True)
    cum = np.cumsum(draws, axis=1)
    rows = []
    for n in checkpoints:
        col = cum[:, n - 1]
        rows.append({"after_trades": n, "pct5": float(np.percentile(col, low_pct)),
                     "median": float(np.median(col)), "pct95": float(np.percentile(col, 100 - low_pct)),
                     "chance_below_0": float(np.mean(col < 0))})
    bands = {"n": np.arange(1, max_n + 1),
             "p5": np.percentile(cum, low_pct, axis=0),
             "p50": np.percentile(cum, 50, axis=0),
             "p95": np.percentile(cum, 100 - low_pct, axis=0)}
    return pd.DataFrame(rows), bands


def prop_firm_simulation(trades, start_balance, trailing_dd, target, risk_usd, point_value, commission_rt,
                         nq_commission_points, max_trades, n_paths, rng, edge_haircut=0.0):
    """
    Bootstrap of an evaluation account trading MNQ (or another micro contract).
    - contracts = floor(risk_usd / (risk in points x point value)); 0 = skip the trade (box too big)
    - trailing max loss: threshold = highest balance - trailing_dd, but never above the start balance
      (it stops trailing once it reaches the start balance; many firms work like this, check yours)
    - pass = balance >= start + target ; fail = balance <= threshold
    - edge_haircut = share of the average R removed from every trade (0.5 = plan for half the edge)
    """
    gross_pts = trades["pts_net"].values + nq_commission_points
    risk_pts = trades["risk_pts"].values
    contracts = np.floor(risk_usd / (risk_pts * point_value))
    pnl_usd = contracts * (gross_pts * point_value - commission_rt)
    if edge_haircut > 0:
        mean_r = float(trades["r"].mean())
        pnl_usd = pnl_usd - edge_haircut * mean_r * contracts * risk_pts * point_value
    n = len(pnl_usd)
    passed = 0
    failed = 0
    trades_to_pass = []
    for _ in range(n_paths):
        idx = rng.integers(0, n, size=max_trades)
        balance = start_balance
        peak = start_balance
        outcome = 0
        for k in range(max_trades):
            balance += pnl_usd[idx[k]]
            if balance > peak:
                peak = balance
            threshold = min(peak - trailing_dd, start_balance)
            if balance >= start_balance + target:
                outcome = 1
                trades_to_pass.append(k + 1)
                break
            if balance <= threshold:
                outcome = -1
                break
        if outcome == 1:
            passed += 1
        elif outcome == -1:
            failed += 1
    skipped = float(np.mean(contracts == 0))
    return {"pass": passed / n_paths, "fail": failed / n_paths, "undecided": 1 - (passed + failed) / n_paths,
            "median_trades_to_pass": float(np.median(trades_to_pass)) if trades_to_pass else np.nan,
            "share_trades_skipped": skipped, "avg_contracts": float(contracts[contracts > 0].mean())}
