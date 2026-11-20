"""
Step p06: validation of the frozen selections (selection.json), robustness and transfer to CL, 6E, RTY.

Verdict (official selections only): mean > 0, t > 2, better than the same trades in the opposite direction
(mirror) and, if the exit has a target and a stop, a win rate better than the random walk
(per trade: stop / (target + stop) ; one-sided normal test on the number of wins, p < 0.05).
Information selections: at best A_SURVEILLER.
Robustness: 2 ticks per order (outcome files *_s2), by year, by side.
Transfer: the same signal and exit on CL, 6E and RTY, all their days (outcome files <asset>_all).

Outputs: results/validation.csv, validation_trades.csv, robustness.csv, transfer.csv
"""
import json
import os

import numpy as np
import pandas as pd
from scipy.stats import norm

import _paths
import signals as sg
from engine import SL_LIST, TP_LIST, exit_table, sl_distance, tp_distance
from markets import MARKETS, SHORT_HISTORY


def load(asset, tag):
    path = os.path.join(_paths.WORK, "outcomes_%s_%s.npz" % (asset, tag))
    if not os.path.exists(path):
        return None, None
    ev = pd.read_parquet(os.path.join(_paths.WORK, "events_%s.parquet" % asset))
    z = np.load(path)
    return ev.loc[z["ev"]].reset_index(), z["pnl"]


def trades(ev, pnl, row, slot):
    mem = sg.members(ev, row)
    p0 = pnl[mem, 0, slot].astype(np.float64)
    p1 = pnl[mem, 1, slot].astype(np.float64)
    ok = np.isfinite(p0)
    t = ev.iloc[mem[ok]].copy()
    t["pnl"] = p0[ok]
    t["pnl_mirror"] = p1[ok]
    return t


def random_walk(t, slot, asset):
    """Expected win rate of a random walk for exits with a target AND a stop (else NaN)."""
    ex = exit_table()[slot]
    tp = TP_LIST[ex[1]]
    sl = SL_LIST[ex[2]]
    if tp[0] == 0 or sl[0] == 0:
        return np.nan, np.nan
    slip = MARKETS[asset].slip_ticks
    probs = []
    for _, r in t.iterrows():
        E = int(r["E0"]) + int(r["side"]) * slip
        d_tp = tp_distance(tp[0], tp[1], int(r["side"]), E, int(r["ref_hi"]), int(r["ref_lo"]), float(r["D"]))
        d_sl = sl_distance(sl[0], sl[1], int(r["side"]), E, d_tp, float(r["struct_px"]), float(r["D"]))
        probs.append(d_sl / float(d_tp + d_sl))
    probs = np.array(probs)
    wins = float(np.sum(t["pnl"].values > 0))
    z = (wins - probs.sum()) / np.sqrt(np.sum(probs * (1 - probs)))
    return float(probs.mean()), float(norm.sf(z))


def summary(t, asset, n_opens):
    tv = MARKETS[asset].tick_value
    p = t["pnl"].values
    r = {"trades": len(p)}
    if len(p) == 0:
        return r
    r["mean_ticks"] = float(p.mean())
    r["mean_usd_1micro"] = float(p.mean() * tv)
    r["mean_in_D"] = float(np.mean(p / t["D"].values))
    if len(p) > 1:
        r["t"] = float(p.mean() / p.std(ddof=1) * np.sqrt(len(p)))
    r["win_rate"] = float(np.mean(p > 0))
    r["total_usd_1micro"] = float(p.sum() * tv)
    eq = np.cumsum(p)
    r["max_drawdown_usd"] = float(np.min(eq - np.maximum.accumulate(np.concatenate([[0.0], eq]))[1:]) * tv)
    r["mirror_mean_ticks"] = float(t["pnl_mirror"].mean())
    r["trades_per_open"] = float(len(p) / max(n_opens, 1))
    return r


def verdict(r, official):
    mean = r.get("mean_ticks", np.nan)
    t = r.get("t", np.nan)
    if not (mean > 0):
        return "REJETE"
    ok_rw = True
    if np.isfinite(r.get("rw_p", np.nan)):
        ok_rw = r["rw_p"] < 0.05
    if official and t > 2 and mean > r["mirror_mean_ticks"] and ok_rw:
        return "CONFIRME"
    if t >= 1:
        return "A_SURVEILLER"
    return "REJETE"


def main():
    sel = json.load(open(os.path.join(_paths.OUT, "selection.json")))["selected"]
    table = pd.read_csv(os.path.join(_paths.OUT, "signal_table.csv"), index_col="sig")
    labels = [r[4] for r in exit_table()]
    rows = []
    trades_out = []
    robust = []
    transfer = []
    for s in sel:
        row = table.loc[int(s["sel_sig"])]
        slot = int(s["sel_slot"])
        asset = row["asset"]
        official = s["to_validation"] == "officiel"
        for period, tag in [("discovery", "disc"), ("validation", "val")]:
            ev, pnl = load(asset, tag)
            n_opens = int(ev[ev["session"] == row["session"]]["inst"].nunique())
            t = trades(ev, pnl, row, slot)
            r = {"cell": s["cell"], "why": s["to_validation"], "period": period, "sig": int(s["sel_sig"]),
                 "ref": row["ref"], "L": int(row["L"]), "mode": row["mode"], "min_dist_D": row["min_dist_D"],
                 "exit": labels[slot]}
            r.update(summary(t, asset, n_opens))
            r["rw_win_rate"], r["rw_p"] = random_walk(t, slot, asset)
            if period == "validation":
                r["verdict"] = verdict(r, official)
            rows.append(r)
            t2 = t[["trade_date", "session", "side", "E0", "ref_hi", "ref_lo", "D", "pnl", "pnl_mirror"]].copy()
            t2.insert(0, "period", period)
            t2.insert(0, "cell", s["cell"])
            trades_out.append(t2)
            years = pd.to_datetime(t["trade_date"]).dt.year.values
            for y in np.unique(years):
                ry = {"cell": s["cell"], "period": period, "scenario": "annee %d" % y}
                ry.update(summary(t[years == y], asset, n_opens))
                robust.append(ry)
            for side, name in [(1, "longs"), (-1, "shorts")]:
                rs = {"cell": s["cell"], "period": period, "scenario": name}
                rs.update(summary(t[t["side"].values == side], asset, n_opens))
                robust.append(rs)
            ev2, pnl2 = load(asset, tag + "_s2")
            if ev2 is not None:
                r2 = {"cell": s["cell"], "period": period, "scenario": "2 ticks per order"}
                r2.update(summary(trades(ev2, pnl2, row, slot), asset, n_opens))
                robust.append(r2)
        for other in SHORT_HISTORY:
            ev3, pnl3 = load(other, "all")
            if ev3 is None:
                continue
            row3 = row.copy()
            row3["asset"] = other
            n_opens = int(ev3[ev3["session"] == row["session"]]["inst"].nunique())
            t3 = trades(ev3, pnl3, row3, slot)
            r3 = {"selection": s["cell"], "asset": other, "session": row["session"], "exit": labels[slot],
                  "first_day": ev3["trade_date"].min(), "last_day": ev3["trade_date"].max()}
            r3.update(summary(t3, other, n_opens))
            transfer.append(r3)
    res = pd.DataFrame(rows)
    res.to_csv(os.path.join(_paths.OUT, "validation.csv"), index=False, float_format="%.4f")
    pd.concat(trades_out, ignore_index=True).to_csv(os.path.join(_paths.OUT, "validation_trades.csv"), index=False,
                                                     float_format="%.4f")
    rob = pd.DataFrame(robust)
    rob.to_csv(os.path.join(_paths.OUT, "robustness.csv"), index=False, float_format="%.4f")
    tr = pd.DataFrame(transfer)
    tr.to_csv(os.path.join(_paths.OUT, "transfer.csv"), index=False, float_format="%.4f")
    pd.set_option("display.width", 260)
    pd.set_option("display.max_columns", 40)
    cols = ["cell", "period", "trades", "mean_ticks", "mean_usd_1micro", "mean_in_D", "t", "win_rate", "rw_win_rate",
            "rw_p", "mirror_mean_ticks", "max_drawdown_usd", "verdict"]
    cols = [c for c in cols if c in res.columns]
    print(res[cols].round(3).to_string(index=False))
    print(rob[["cell", "period", "scenario", "trades", "mean_ticks", "t", "win_rate"]].round(3).to_string(index=False))
    if len(tr):
        print(tr.round(3).to_string(index=False))


if __name__ == "__main__":
    main()
