"""
Step p06: Monte Carlo value of a prop firm account (lib/propfirm.py), for the two frozen configs
(best of discovery in ES_micro and NQ_micro, results/selection.json), traded in MICROS.

Streams (pre-registration):
    A  validation days only, real results (out of sample)            -> the strategy as it is
    B  all discovery + validation days, average gross result removed, costs kept -> zero edge + costs
    C  same as B without any cost                                     -> zero edge, pure rules
EV per account = mean over 20 000 accounts of (what you receive - what you pay).

    run: python p06_montecarlo.py
    out: results/montecarlo.csv
"""
import json

import numpy as np
import pandas as pd

import _paths
from engine import day_trades
from grid_def import signals, stops, targets, times_ns
from propfirm import bulenox_opt2, phidias_e2l, tradeify_miami

N_ACC = 20000
HORIZON = 250
RISKS = [0.0025, 0.005, 0.01, 0.05, 0.10, 0.20, 0.33]
TICK_VALUE = {"ES": 1.25, "NQ": 0.50}

PHIDIAS = [  # size, drawdown, target, max micros, bonus, live credit, live max micros, price one-time, list price
    ("25K", 500, 1500, 20, 1000, 500, 20, 69.25, 277),
    ("50K", 650, 2500, 50, 2000, 1000, 30, 144.60, 723),
    ("100K", 800, 3500, 70, 3000, 1500, 40, 148.00, 900),
    ("150K", 1000, 4500, 90, 4500, 2000, 50, 168.75, 1125),
]
TRADEIFY = [  # size, drawdown, target, max micros, DLL, min payout, price with code NOV (soft DLL)
    ("10K", 500, 1000, 10, 300, 200, 79.10),
    ("25K", 1000, 2000, 20, 600, 400, 153.30),
    ("50K", 1500, 3500, 30, 900, 600, 263.20),
]
BULENOX = [  # size, k, drawdown, target, DLL, reserve, max payout, price, activation
    ("25K", 25, 1500, 1500, 500, 1600, 1000, 145, 143),
    ("50K", 50, 2500, 3000, 1100, 2600, 1500, 175, 148),
]
COMM = {"phidias": 1.58, "tradeify": 1.82, "bulenox": 1.88}


def config_days(asset, chosen):
    """Per day (disc + val): period, side, gross ticks (slip 0), net ticks (slip 1), mae ticks (slip 1), stop ticks."""
    sig, _ = signals()
    st, _, _ = stops(asset)
    tp, _, _ = targets(asset)
    w_ns, x_ns = times_ns()
    days = pd.read_parquet(_paths.WORK + "/days_%s.parquet" % asset)
    days = days[days["period"].isin(["disc", "val"])].reset_index(drop=True)
    win = np.load(_paths.WORK + "/win_%s.npz" % asset)
    s = sig[chosen["sig"]]
    rows = []
    for _, d in days.iterrows():
        a = int(d["w0"])
        b = int(d["w1"])
        args = (win["t"][a:b], win["o"][a:b], win["h"][a:b], win["l"][a:b], win["c"][a:b], int(d["box_hi"]),
                int(d["box_lo"]), float(d["atr5"]), float(d["atr20"]), int(s[0]), int(s[1]), w_ns[s[2]], x_ns[s[3]],
                st[chosen["sl"]], tp[chosen["tp"]])
        r = {"date": d["date"], "period": d["period"], "trade": 0, "gross": 0.0, "net": 0.0, "mae": 0.0, "dsl": 0}
        if np.isnan(d["atr5"]) or np.isnan(d["atr20"]):
            rows.append(r)
            continue
        t1 = day_trades(*args, 1)
        t0 = day_trades(*args, 0)
        if t1.shape[0] > 0:
            side = int(t1[0, 0])
            keep = True
            f = chosen["filt"]
            if f == 1:
                keep = d["small_box"] == 1
            elif f == 2:
                keep = d["small_box"] == 0
            elif f == 3:
                keep = d["night"] != 0 and side == d["night"]
            elif f == 4:
                keep = d["night"] != 0 and side == -d["night"]
            if keep:
                r["trade"] = 1
                r["gross"] = float(t0[0, 4])
                r["net"] = float(t1[0, 4])
                r["mae"] = float(t1[0, 7])
                r["dsl"] = int(t1[0, 3])
        rows.append(r)
    return pd.DataFrame(rows)


def streams(df, tv, comm):
    tr = df["trade"].values == 1
    mean_gross = df.loc[tr, "gross"].mean()
    out = {}
    for name in ["A", "B", "C"]:
        if name == "A":
            sub = df[df["period"] == "val"]
        else:
            sub = df
        t = sub["trade"].values == 1
        pnl = np.zeros(len(sub))
        mae = np.zeros(len(sub))
        g = sub["gross"].values
        net = sub["net"].values
        m = sub["mae"].values
        if name == "A":
            pnl[t] = net[t] * tv - comm
            mae[t] = m[t] * tv - comm
        elif name == "B":
            pnl[t] = (g[t] - mean_gross - (g[t] - net[t])) * tv - comm
            mae[t] = m[t] * tv - comm
        else:
            pnl[t] = (g[t] - mean_gross) * tv
            mae[t] = m[t] * tv
        mae = np.minimum(mae, np.minimum(pnl, 0.0))
        out[name] = (pnl, mae, sub["dsl"].values.astype(float), t)
    return out


def want_of(dsl, traded, risk_usd, tv):
    w = np.zeros(len(dsl), dtype=np.int64)
    for i in range(len(dsl)):
        if traded[i] and dsl[i] > 0:
            w[i] = int(np.floor(risk_usd / (dsl[i] * tv)))
    return w


def main():
    with open(_paths.OUT + "/selection.json") as f:
        sel = json.load(f)
    rows = []
    for cell in ["ES_micro", "NQ_micro"]:
        asset = cell.split("_")[0]
        tv = TICK_VALUE[asset]
        chosen = sel["cells"][cell]["chosen"]
        df = config_days(asset, chosen)
        df.to_csv(_paths.OUT + "/mc_input_%s.csv" % cell, index=False)
        print(cell, chosen["label"], "trades", int(df["trade"].sum()), flush=True)
        for firm in ["phidias", "tradeify", "bulenox"]:
            st = streams(df, tv, COMM[firm])
            for sname, (pnl, mae, dsl, traded) in st.items():
                for risk in RISKS:
                    seed = 1000
                    if firm == "phidias":
                        for size, dd, tgt, cap, bonus, credit, lcap, price, lprice in PHIDIAS:
                            w = want_of(dsl, traded, risk * dd, tv)
                            wl = want_of(dsl, traded, risk * credit, tv)
                            res = phidias_e2l(pnl, mae, w, wl, float(dd), float(tgt), cap, float(credit), lcap,
                                              N_ACC, HORIZON, seed)
                            got = res[:, 1] * 0.8 * bonus + 0.8 * res[:, 2]
                            rows.append({"cell": cell, "stream": sname, "risk": risk, "firm": "Phidias E2L",
                                         "size": size, "price": price, "p_eval": res[:, 0].mean(),
                                         "p_payout": res[:, 1].mean(), "mean_received": got.mean(),
                                         "ev": got.mean() - price, "ev_no_live": (res[:, 1] * 0.8 * bonus).mean() - price,
                                         "ev_list_price": got.mean() - lprice, "trade_days_share": float(np.mean(w > 0)),
                                         "median_days": float(np.median(res[:, 3]))})
                    elif firm == "tradeify":
                        for size, dd, tgt, cap, dll, minp, price in TRADEIFY:
                            w = want_of(dsl, traded, risk * dd, tv)
                            res = tradeify_miami(pnl, mae, w, float(dd), float(tgt), cap, float(dll), float(minp),
                                                 12000.0, N_ACC, HORIZON, seed)
                            got = 0.8 * res[:, 1]
                            rows.append({"cell": cell, "stream": sname, "risk": risk, "firm": "Tradeify Miami V2",
                                         "size": size, "price": price, "p_eval": res[:, 0].mean(),
                                         "p_payout": float(np.mean(res[:, 1] > 0)), "mean_received": got.mean(),
                                         "ev": got.mean() - price, "ev_no_live": got.mean() - price,
                                         "ev_list_price": float("nan"), "trade_days_share": float(np.mean(w > 0)),
                                         "median_days": float(np.median(res[:, 2]))})
                    else:
                        for size, kk, dd, tgt, dll, reserve, maxp, price, act in BULENOX:
                            w = want_of(dsl, traded, risk * dd, tv)
                            res = bulenox_opt2(pnl, mae, w, kk, float(dd), float(tgt), float(dll), float(reserve),
                                               float(maxp), 21, N_ACC, HORIZON, seed)
                            got = 0.9 * res[:, 1] - res[:, 0] * act
                            rows.append({"cell": cell, "stream": sname, "risk": risk, "firm": "Bulenox Option 2",
                                         "size": size, "price": price, "p_eval": res[:, 0].mean(),
                                         "p_payout": float(np.mean(res[:, 2] > 0)), "mean_received": got.mean(),
                                         "ev": got.mean() - price, "ev_no_live": got.mean() - price,
                                         "ev_list_price": float("nan"), "trade_days_share": float(np.mean(w > 0)),
                                         "median_days": float(np.median(res[:, 3]))})
    out = pd.DataFrame(rows)
    out.to_csv(_paths.OUT + "/montecarlo.csv", index=False)
    pd.set_option("display.width", 250)
    best = out.sort_values("ev", ascending=False).groupby(["cell", "stream", "firm", "size"]).head(1)
    print(best.sort_values(["cell", "firm", "size", "stream"]).round(3).to_string())


if __name__ == "__main__":
    main()
