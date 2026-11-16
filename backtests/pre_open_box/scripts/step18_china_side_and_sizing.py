"""
Step 18: two checks asked after step 17.
  1. Whole contracts: how far are the dollar results (whole MNQ contracts) from the "ideal" R results
     (every trade risks exactly the budget)? Old rule (skip if 1 MNQ > budget) vs the bot's rule
     (min 1 MNQ, max loss = 1.6 x budget, max 10 contracts).
  2. China: longs only vs both sides (same 2 min candles, box stop, 5R), on discovery, validation and
     in the Tradeify Select 50K simulation (whole contracts, all fees), with New York shorts unchanged.

Run:  python scripts/step18_china_side_and_sizing.py      Outputs: results/prop_firm/sizing_check.csv, china_side.csv
"""
import os

import numpy as np
import pandas as pd

import _paths  # noqa: F401  (puts pre_open_box/ on sys.path)
import config
from pre_open.data.merge import load_combined_bars
from pre_open.data.candles import build_time_candles, add_atr
from pre_open.analysis.walk_forward import daily_stats
import step14_prop_firm as pf

OUT = os.path.join(config.RESULTS_DIR, "prop_firm")


def r_stats(x):
    x = np.asarray(x, dtype=float)
    n = len(x)
    eq = np.cumsum(x)
    peak = np.maximum.accumulate(np.concatenate([[0.0], eq]))[1:]
    return {"trades": n, "mean R": x.mean(), "t": x.mean() / x.std(ddof=1) * np.sqrt(n), "total R": eq[-1],
            "max DD R": (eq - peak).min()}


def main():
    bars = load_combined_bars()
    ts = bars["ts_ny"].values.astype("datetime64[ns]").astype(np.int64)
    bars_np = (ts, bars["open"].values.astype(np.float64), bars["high"].values.astype(np.float64),
               bars["low"].values.astype(np.float64), bars["close"].values.astype(np.float64))
    c5 = build_time_candles(bars, 5)
    add_atr(c5, 14, "atr14")
    c5 = c5[["end", "atr14"]]
    del bars
    trades, days = pf.build_trade_table(bars_np, c5, config.SLIPPAGE_TICKS * config.TICK_SIZE)
    trades["in_d"] = trades["day"] <= pd.Timestamp(config.DISCOVERY_END)

    # ---------------------------------------------------------------- 1. whole contracts vs ideal
    rows = []
    for label, sess, side, budget in [("New York shorts", "newyork", 0, 250.0), ("China both sides", "china", 0, 125.0),
                                      ("China longs only", "china", 1, 125.0), ("China shorts only", "china", -1, 125.0)]:
        t = trades[trades.session == sess]
        if side != 0:
            t = t[t.direction == side]
        r_mnq = (t["pts"].values * pf.MNQ_POINT_VALUE - pf.COMMISSION_RT) / (t["risk_pts"].values * pf.MNQ_POINT_VALUE)
        row = {"version": label, "risk budget $": budget, "max loss $": pf.MAX_LOSS_FACTOR * budget, "signals": len(t),
               "ideal $ (every signal risks exactly the budget)": float(np.sum(r_mnq) * budget)}
        for rule, name in [("skip", "old rule (skip if 1 MNQ > budget)"), ("bot", "bot rule (min 1 MNQ, max loss cap)")]:
            contracts = np.array([pf.contracts_for(budget, rp, rule, pf.MAX_LOSS_FACTOR * budget) for rp in t["risk_pts"].values])
            real_risk = contracts * t["risk_pts"].values * pf.MNQ_POINT_VALUE
            pnl = contracts * (t["pts"].values * pf.MNQ_POINT_VALUE - pf.COMMISSION_RT)
            taken = contracts > 0
            row[name + ": trades taken"] = int(taken.sum())
            row[name + ": real risk, mean % of budget"] = float(100 * np.mean(real_risk[taken]) / budget)
            row[name + ": worst loss $"] = float(pnl.min())
            row[name + ": total $"] = float(np.sum(pnl))
        rows.append(row)
    sizing = pd.DataFrame(rows)
    sizing.to_csv(os.path.join(OUT, "sizing_check.csv"), index=False, float_format="%.2f")

    # ---------------------------------------------------------------- 2. China longs only vs both sides
    side_rows = []
    cn = trades[trades.session == "china"]
    for label, sel in [("China both sides", cn), ("China longs only", cn[cn.direction > 0]), ("China shorts only", cn[cn.direction < 0])]:
        for per, m in [("discovery", sel.in_d), ("validation", ~sel.in_d), ("all", np.ones(len(sel), dtype=bool))]:
            s = r_stats(sel.loc[m, "r"].values)
            s.update({"version": label, "period": per})
            side_rows.append(s)
    side = pd.DataFrame(side_rows)[["version", "period", "trades", "mean R", "t", "total R", "max DD R"]]

    # portfolio: NY shorts + 0.5 x China (daily R)
    port_rows = []
    ny = trades[trades.session == "newyork"].groupby("day")["r"].sum()
    for label, sel in [("NY + China both sides (half risk)", cn), ("NY + China longs only (half risk)", cn[cn.direction > 0])]:
        c = sel.groupby("day")["r"].sum()
        df = pd.concat([ny.rename("ny"), c.rename("cn")], axis=1, sort=True).reindex(days).fillna(0.0)
        x = df["ny"] + 0.5 * df["cn"]
        in_d = x.index <= pd.Timestamp(config.DISCOVERY_END)
        for per, m in [("discovery", in_d), ("validation", ~in_d), ("all", np.ones(len(x), dtype=bool))]:
            s = daily_stats(x[m].values, x[m].index)
            port_rows.append({"portfolio": label, "period": per, "total R": s["total_r"], "Sharpe": s["sharpe_annual"],
                              "max DD R": s["max_drawdown_r"], "months positive": s["months_positive"]})
    port = pd.DataFrame(port_rows)

    # Tradeify Select 50K, whole contracts, all fees (same engine as step 14)
    rng = np.random.default_rng(pf.SEED)
    paths = pf.block_paths(len(days), pf.N_PATHS, pf.HORIZON_DAYS, pf.BLOCK_DAYS, rng)
    prop_rows = []
    for china_side, label in [("both", "China both sides"), ("long", "China longs only")]:
        for rcn in [125.0, 250.0]:
            for edge, cut in [("historical", 0.0), ("half", 0.5)]:
                a = pf.day_arrays(trades, days, 250.0, rcn, cut, china_side)
                res, d_eval = pf.first_attempt_stats(a[0], a[1], a[2], paths)
                out = pf.run_program(a[0], a[1], a[2], paths, 2000.0, pf.MAX_ATTEMPTS)
                net = pf.SPLIT * out[5] - out[0]
                prop_rows.append({"China": label, "NY risk $": 250.0, "China risk $": rcn, "edge": edge,
                                  "pass 1st try": float(np.mean(res == 1)),
                                  "months to pass (median, if passed)": float(np.median(d_eval[res == 1])) / 21.0,
                                  "EV 12 months $": float(net.mean()), "median $": float(np.median(net)),
                                  "chance to lose money": float(np.mean(net < 0))})
    prop = pd.DataFrame(prop_rows)

    side.to_csv(os.path.join(OUT, "china_side.csv"), index=False, float_format="%.4f")
    port.to_csv(os.path.join(OUT, "china_side_portfolio.csv"), index=False, float_format="%.4f")
    prop.to_csv(os.path.join(OUT, "china_side_tradeify.csv"), index=False, float_format="%.4f")
    pd.set_option("display.width", 300)
    pd.set_option("display.max_columns", 30)
    print(sizing.round(2).to_string(index=False))
    print(side.round(3).to_string(index=False))
    print(port.round(3).to_string(index=False))
    print(prop.round(3).to_string(index=False))


if __name__ == "__main__":
    main()
