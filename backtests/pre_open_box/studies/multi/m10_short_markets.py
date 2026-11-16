"""
CL, 6E and RTY on the data that exists (June / September 2026 -> 2026-11-17). EXPLORATORY.

These days are inside the hold-out period: for these three markets the hold-out is used up
(amendment in results/multi/preregistration.json, written before this script was run).
ES, GC, BTC and NQ keep their hold-out closed.

1. Test 1: the NQ rules, unchanged, same clock hours (NY shorts 5 min 3R; China 2 min 5R).
2. Grid on each market's own opens (table 4.5), all days, evaluable config = 30+ trades, null test 2000 runs.

Outputs: results/multi/short_markets_transfer.csv, results/multi/short_markets_cells.csv
"""
import os

import numpy as np
import pandas as pd

import _paths  # noqa: F401
from m04_test1_transfer import RULES, run_rule, side_values, verdict
from pre_open.multi import design
from pre_open.multi.data import MarketArrays
from pre_open.multi.markets import MARKETS
from pre_open.multi.sessions import SESSIONS
from pre_open.multi.stats import grid_stats, null_test, best_smoothed, exit_slice
from pre_open.multi.study import AtrTables, SessionDays, run_grid, run_one, side_series, t_stat, max_drawdown

OUT = os.path.join(_paths.PROJECT_DIR, "results", "multi")
SHORT_MARKETS = ["CL", "6E", "RTY"]
MIN_T = 30
LAST = design.HOLDOUT[1]


def numbers(cnt, mean, t):
    ok = cnt >= MIN_T
    if not ok.any():
        return {"evaluable configs": 0, "share > 0": np.nan, "best t": np.nan, "configs t > 2": 0}
    return {"evaluable configs": int(ok.sum()), "share > 0": float(np.mean(mean[ok] > 0)),
            "best t": float(np.nanmax(np.where(ok, t, np.nan))), "configs t > 2": int(np.sum(ok & (t > 2)))}


def main():
    tr_rows = []
    cell_rows = []
    rng_seed = design.NULL_SEED
    for key in SHORT_MARKETS:
        m = MARKETS[key]
        arr = MarketArrays(key)
        first = str(pd.Timestamp(arr.ts[0]).normalize().date())
        # ---------------- 1. NQ rules unchanged
        for rule_name, skey, tf, target, sides in RULES:
            df = run_rule(arr, m, skey, tf, target, first, LAST)
            n_days = len(df)
            half = np.arange(n_days) < n_days // 2
            for side in sides:
                brk, drift, drift2 = side_values(df, side)
                n, mean, t = t_stat(brk)
                _, m1, _ = t_stat(brk[half])
                _, m2, _ = t_stat(brk[~half])
                _, md, _ = t_stat(drift)
                halves_ok = bool(np.isfinite(m1) and np.isfinite(m2) and np.sign(m1) == np.sign(m2))
                drift_ok = bool(mean > md)
                if drift2 is not None:
                    _, md2, _ = t_stat(drift2)
                    drift_ok = drift_ok and bool(mean > md2)
                x = brk[np.isfinite(brk)]
                tr_rows.append({"market": key, "rule": rule_name, "side": side, "first day": first, "days": n_days,
                                "trades": n, "mean R": mean, "t": t,
                                "win rate": float(np.mean(x > 0)) if len(x) else np.nan,
                                "total R": float(np.nansum(x)), "max DD R": max_drawdown(brk),
                                "1st half mean R": m1, "2nd half mean R": m2, "drift mean R": md,
                                "median risk ticks": float(np.nanmedian(df["risk_ticks"].values[np.isfinite(brk)]))
                                if n else np.nan,
                                "verdict": verdict(n, mean, t, halves_ok, drift_ok)})
        # ---------------- 2. grid on the market's own opens
        atr = AtrTables(arr, design.TIMEFRAMES)
        for skey in m.sessions:
            sd = SessionDays(arr, SESSIONS[skey], first, LAST)
            direction, r, rm, extras = run_grid(arr, m, sd, atr)
            all_days = np.ones(len(sd), dtype=np.bool_)
            nulls = {}
            rng = np.random.default_rng(rng_seed)
            null_best = {"long": [], "short": []}
            null_cnt = {"long": [], "short": []}
            for _ in range(design.N_NULL_RUNS):
                flip = rng.random(len(sd)) < 0.5
                for side in design.SIDES:
                    c, mn, tt = grid_stats(r, rm, direction, side, all_days, flip)
                    num = numbers(c, mn, tt)
                    null_best[side].append(num["best t"])
                    null_cnt[side].append(num["configs t > 2"])
            for side in design.SIDES:
                cnt, mean, t = grid_stats(r, rm, direction, side, all_days)
                num = numbers(cnt, mean, t)
                nb = np.array(null_best[side])
                nc = np.array(null_cnt[side])
                p_best = float((1 + np.sum(nb >= num["best t"])) / (1 + len(nb))) if np.isfinite(num["best t"]) else 1.0
                p_cnt = float((1 + np.sum(nc >= num["configs t > 2"])) / (1 + len(nc))) if num["configs t > 2"] else 1.0
                ok = cnt >= MIN_T
                box = np.zeros(cnt.shape, dtype=bool)
                for fi in range(len(design.FLATS)):
                    e0, e1 = exit_slice(0, fi)
                    box[:, e0:e1] = True
                share_box = float(np.mean(mean[ok & box] > 0)) if (ok & box).any() else np.nan
                # base rule of the plan on its own open: 5 min, box stop, 3R, end of session
                base = run_one(arr, m, SESSIONS[skey], first, LAST, 5, "box", "session", "3", atr, min_risk=True)
                b, drift, _ = side_series(base, side)
                nb5, mb5, tb5 = t_stat(b)
                _, md5, _ = t_stat(drift)
                cell_rows.append({"market": key, "session": skey, "side": side, "days": len(sd),
                                  "median box ticks": float(np.nanmedian(extras[0]["box_size"])),
                                  "evaluable configs (30+ trades)": num["evaluable configs"],
                                  "share configs > 0": num["share > 0"], "share box configs > 0": share_box,
                                  "best t": num["best t"], "luck best t (median)": float(np.nanmedian(nb)),
                                  "p best": p_best, "configs t > 2": num["configs t > 2"], "p count": p_cnt,
                                  "5min box 3R trades": nb5, "5min box 3R mean R": mb5, "5min box 3R t": tb5,
                                  "5min box 3R drift mean R": md5})
            print(key, skey, len(sd), "days", flush=True)
        del arr, atr
    tr = pd.DataFrame(tr_rows)
    cells = pd.DataFrame(cell_rows)
    tr.to_csv(os.path.join(OUT, "short_markets_transfer.csv"), index=False, float_format="%.4f")
    cells.to_csv(os.path.join(OUT, "short_markets_cells.csv"), index=False, float_format="%.4f")
    pd.set_option("display.width", 260)
    pd.set_option("display.max_columns", 30)
    print(tr.round(3).to_string(index=False))
    print(cells.round(3).to_string(index=False))


if __name__ == "__main__":
    main()
