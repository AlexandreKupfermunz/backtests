"""Nested comparisons: log-loss gain per day, t-test, positive blocks,
and an economic check (for information only)."""
import numpy as np
import pandas as pd

PAIRS = [("prior", "M0"), ("M0", "M1"), ("M1", "M2"), ("M2", "M3a"), ("M2", "M3b"), ("M2", "M3"), ("M0", "M3")]


def compare(preds, prefix):
    rows = []
    for a, b in PAIRS:
        col_a = "ll_prior" if a == "prior" else prefix + a
        col_b = prefix + b
        gain = preds[col_a] - preds[col_b]  # > 0: b is better
        per_day = gain.groupby(preds["day"]).mean()
        t = per_day.mean() / per_day.std() * np.sqrt(len(per_day))
        row = {"from": a, "to": b, "gain_per_obs": float(gain.mean()),
               "gain_pct": float(100 * gain.mean() / preds[col_a].mean()),
               "t_days": float(t), "n_days": int(len(per_day))}
        if "block" in preds:
            per_block = gain.groupby(preds["block"]).mean()
            row["blocks_positive"] = int((per_block > 0).sum())
            row["n_blocks"] = int(len(per_block))
        rows.append(row)
    return pd.DataFrame(rows)


def economic(preds, d, k, model, frac=0.10, cost=3.0, group="block"):
    """Trades the 10 % of decisions with the largest |P(bull) - P(bear)|."""
    m = preds.merge(d[["day", "m", "atr", "R"]], on=["day", "m"])
    edge = m["p2_" + model] - m["p0_" + model]
    m["edge"] = edge
    K = k * m["atr"]
    long_pnl = np.where(m["y"] == 2, K, np.where(m["y"] == 0, -K, m["R"] * m["atr"]))
    m["long_pnl"] = long_pnl
    out = []
    for g, gg in m.groupby(group):
        thr = gg["edge"].abs().quantile(1 - frac)
        sel = gg[gg["edge"].abs() >= thr]
        pnl = np.sign(sel["edge"]) * sel["long_pnl"] - cost
        out.append(pnl.groupby(sel["day"]).sum())
    per_day = pd.concat(out)
    allsel = []
    for g, gg in m.groupby(group):
        thr = gg["edge"].abs().quantile(1 - frac)
        allsel.append(gg[gg["edge"].abs() >= thr])
    allsel = pd.concat(allsel)
    pnl_trades = np.sign(allsel["edge"]) * allsel["long_pnl"] - cost
    # overlapping trades: the result is only indicative
    return {"model": model, "trades": int(len(allsel)),
            "ticks_per_trade_net": float(pnl_trades.mean()),
            "long_share": float((allsel["edge"] > 0).mean()),
            "t_days": float(per_day.mean() / per_day.std() * np.sqrt(len(per_day)))}
