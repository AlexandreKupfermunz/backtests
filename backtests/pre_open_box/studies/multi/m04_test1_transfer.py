"""
Test 1: the NQ rules, WITHOUT ANY CHANGE, on the other markets (written before the grid).

Rules (frozen in results/preregistration.json and results/multi/preregistration.json):
  A. New York 09:30, 5 min candle, shorts only, stop = box high, target 3R, flat 15:55 NY
  B. China 09:30 Beijing, 2 min candle, stop = other side of the box, target 5R, flat 14:55 Beijing:
     longs only, shorts only, both sides
Days: discovery + validation (2024-02-22 -> 2026-06-23). The hold-out stays closed.
Costs: the market's micro (1 micro tick of slippage per market order, micro commission). No minimum risk.

Criteria (written before): mean R > 0; same sign in both halves; breakout better than being on the same side
at the same time with the same risk (drift); t > 2 = works, 1 < t <= 2 = watch, else = does not transfer.

Also the code control: NQ with the costs of the old study ($4.50 per NQ, 1 tick) vs
results/final/final_rules_trades.csv (old engine), trade by trade.

Outputs: results/multi/transfer.csv, transfer_trades.csv, transfer_nq_code_check.csv
"""
import os

import numpy as np
import pandas as pd

import _paths  # noqa: F401
from pre_open.multi import design
from pre_open.multi.data import MarketArrays
from pre_open.multi.markets import MARKETS
from pre_open.multi.sessions import SESSIONS
from pre_open.multi.study import SessionDays, stop_risk, simulate, t_stat, max_drawdown, TARGETS, N_T

OUT = os.path.join(_paths.PROJECT_DIR, "results", "multi")
MARKETS_NOW = design.MARKETS_READY
RULES = [
    ("A. NY shorts 5 min 3R", "newyork", 5, 3.0, ["short"]),
    ("B. Chine 2 min 5R", "china", 2, 5.0, ["long", "short", "both"]),
]
FIRST = design.FIRST_DAY
LAST = design.VALIDATION[1]


def run_rule(arr, market, session_key, tf, target, first, last, slip=None, comm=None):
    if slip is None:
        slip = market.slip_ticks
    if comm is None:
        comm = market.commission_ticks()
    sd = SessionDays(arr, SESSIONS[session_key], first, last)
    br = sd.breakouts(tf, slip)
    risk = stop_risk("box", br, None)
    t_i = list(TARGETS).index(target)
    r, exit_bar = simulate(arr, sd, br, risk, "session", slip, comm)
    rm, _ = simulate(arr, sd, br, risk, "session", slip, comm, mirror=True)
    out = pd.DataFrame({"local_date": sd.local, "direction": br["direction"], "risk_ticks": risk,
                        "entry_fill": br["entry_fill"], "r": r[:, t_i], "r_mirror": rm[:, t_i],
                        "exit_bar": exit_bar[:, t_i]})
    out["entry_ts"] = pd.NaT
    ok = br["entry_bar"] >= 0
    out.loc[ok, "entry_ts"] = pd.DatetimeIndex(arr.ts[br["entry_bar"][ok]].astype("datetime64[ns]"))
    return out


def side_values(df, side):
    d = df["direction"].values
    r = df["r"].values
    rm = df["r_mirror"].values
    if side == "long":
        brk = np.where(d > 0, r, np.nan)
        drift = np.where(d > 0, r, np.where(d < 0, rm, np.nan))
        drift_other = None
    elif side == "short":
        brk = np.where(d < 0, r, np.nan)
        drift = np.where(d < 0, r, np.where(d > 0, rm, np.nan))
        drift_other = None
    else:
        brk = np.where(d != 0, r, np.nan)
        drift = np.where(d > 0, r, np.where(d < 0, rm, np.nan))           # always long
        drift_other = np.where(d < 0, r, np.where(d > 0, rm, np.nan))     # always short
    return brk, drift, drift_other


def verdict(n, mean, t, halves_ok, drift_ok):
    if n < 2 or not np.isfinite(t):
        return "not enough trades"
    base = (mean > 0) and halves_ok and drift_ok
    if base and t > 2:
        return "it works"
    if base and t > 1:
        return "watch it"
    return "does not transfer"


def main():
    os.makedirs(OUT, exist_ok=True)
    rows = []
    trades = []
    for key in MARKETS_NOW:
        m = MARKETS[key]
        arr = MarketArrays(key)
        floor = design.min_risk_ticks(m)
        for rule_name, skey, tf, target, sides in RULES:
            df = run_rule(arr, m, skey, tf, target, FIRST, LAST)
            n_days = len(df)
            half = np.arange(n_days) < n_days // 2
            for side in sides:
                brk, drift, drift2 = side_values(df, side)
                n, mean, t = t_stat(brk)
                n1, m1, t1 = t_stat(brk[half])
                n2, m2, t2 = t_stat(brk[~half])
                _, md, td = t_stat(drift)
                halves_ok = (np.sign(m1) == np.sign(m2)) and np.isfinite(m1) and np.isfinite(m2)
                drift_ok = mean > md
                md2 = np.nan
                if drift2 is not None:
                    _, md2, _ = t_stat(drift2)
                    drift_ok = drift_ok and (mean > md2)
                fade = -np.nan_to_num(brk, nan=0.0)
                _, mf, _ = t_stat(np.where(np.isfinite(brk), np.where(df["direction"].values != 0,
                                                                       df["r_mirror"].values, np.nan), np.nan))
                x = brk[np.isfinite(brk)]
                small = int(np.sum(np.isfinite(brk) & (df["risk_ticks"].values < floor)))
                rows.append({
                    "market": key, "rule": rule_name, "side": side, "days": n_days, "trades": n,
                    "mean R": mean, "t": t, "win rate": float(np.mean(x > 0)) if len(x) else np.nan,
                    "total R": float(np.nansum(x)), "max DD R": max_drawdown(brk),
                    "1st half mean R": m1, "1st half t": t1, "2nd half mean R": m2, "2nd half t": t2,
                    "drift mean R (same side, same time)": md, "drift 2 (always short) mean R": md2,
                    "fade mean R": mf, "halves same sign": halves_ok, "beats drift": drift_ok,
                    "median risk ticks": float(np.nanmedian(df["risk_ticks"].values[np.isfinite(brk)])),
                    "trades under min risk (info)": small,
                    "verdict": verdict(n, mean, t, halves_ok, drift_ok),
                    "independent evidence": "non (controle du code)" if key == "NQ" else (
                        "oui" if m.independent else "non (famille indices US)"),
                })
            tr = df[df["direction"] != 0].copy()
            tr["market"] = key
            tr["rule"] = rule_name
            trades.append(tr)
            print(key, rule_name, "done", flush=True)
        del arr

    res = pd.DataFrame(rows)
    res.to_csv(os.path.join(OUT, "transfer.csv"), index=False, float_format="%.4f")
    pd.concat(trades).to_csv(os.path.join(OUT, "transfer_trades.csv"), index=False, float_format="%.4f")

    # ---------------- code control: NQ with the old costs vs the old trade list
    arr = MarketArrays("NQ")
    old = pd.read_csv(os.path.join(_paths.PROJECT_DIR, "results", "final", "final_rules_trades.csv"))
    old["trade_date"] = pd.to_datetime(old["trade_date"])
    old = old[old["trade_date"] <= pd.Timestamp(LAST)]
    df = run_rule(arr, MARKETS["NQ"], "newyork", 5, 3.0, "2024-01-01", LAST, slip=1, comm=4.5 / 20.0 / 0.25)
    new = df[df["direction"] < 0].set_index("local_date")
    common = new.index.intersection(pd.DatetimeIndex(old["trade_date"]))
    o = old.set_index("trade_date").loc[common]
    n = new.loc[common]
    same_entry = np.abs(n["entry_fill"].values * 0.25 - o["entry_price"].values) < 1e-6
    same_r = np.abs(n["r"].values - o["r"].values) < 0.01
    check = pd.DataFrame([{
        "old trades (<= validation end)": len(old), "new trades": len(new), "common days": len(common),
        "only old": len(old) - len(common), "only new": len(new) - len(common),
        "same entry price": float(np.mean(same_entry)), "same R (+-0.01)": float(np.mean(same_r)),
        "old mean R (common)": float(o["r"].mean()), "new mean R (common)": float(n["r"].mean()),
        "old mean R (all)": float(old["r"].mean()), "new mean R (all)": float(new["r"].mean()),
    }])
    diff = pd.DataFrame({"date": common, "old_r": o["r"].values, "new_r": n["r"].values,
                         "old_entry": o["entry_price"].values, "new_entry": n["entry_fill"].values * 0.25})
    diff = diff[np.abs(diff["old_r"] - diff["new_r"]) >= 0.01]
    check.to_csv(os.path.join(OUT, "transfer_nq_code_check.csv"), index=False, float_format="%.4f")
    diff.to_csv(os.path.join(OUT, "transfer_nq_code_diff.csv"), index=False, float_format="%.4f")
    only_old = sorted(set(pd.DatetimeIndex(old["trade_date"])) - set(common))
    only_new = sorted(set(new.index) - set(common))

    pd.set_option("display.width", 250)
    cols = ["market", "rule", "side", "trades", "mean R", "t", "win rate", "total R", "max DD R",
            "1st half mean R", "2nd half mean R", "drift mean R (same side, same time)", "drift 2 (always short) mean R",
            "beats drift", "verdict"]
    print(res[cols].round(3).to_string(index=False))
    print(res[["market", "rule", "side", "median risk ticks", "trades under min risk (info)", "fade mean R"]].round(3).to_string(index=False))
    print(check.round(4).T.to_string())
    print("only old:", [str(d.date()) for d in only_old][:20])
    print("only new:", [str(d.date()) for d in only_new][:20])
    print(diff.head(10).to_string())


if __name__ == "__main__":
    main()
