"""
Step 6: independent recode of the PRIMARY mean reversion trades (bar-by-bar state machine).
Indicators (band, ER, ATR) were already checked by s03; here we re-check the trade logic:
quiet days, signal, stop distance, target, time exit, fills, sequencing.

Usage: python scripts/s06_recode_mr.py NQ
"""
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import config
from lib.indicators import compute_all, noise_details


def main():
    mkt = sys.argv[1]
    m = config.MARKETS[mkt]
    p = config.BASE_PARAMS
    tick = m["tick"]
    slip = p["slippage_ticks"] * tick
    comm = m["commission_rt"] / m["point_value"]
    out_dir = config.RESULTS_DIR / mkt / "round2"

    bars = pd.read_pickle(config.CACHE_DIR / f"{mkt}_5m.pkl")
    ind = compute_all(bars, p)
    nd = noise_details(bars, p["noise_days"], p["noise_gap_adjust"])
    base = pd.read_csv(config.RESULTS_DIR / mkt / "A_base_trades.csv", parse_dates=["entry_time"])
    early = base[base["entry_time"].dt.hour * 60 + base["entry_time"].dt.minute < 600]
    trend_days = set(early["entry_time"].dt.date)

    t = list(bars.index)
    o = bars["open"].tolist()
    h = bars["high"].tolist()
    l = bars["low"].tolist()
    c = bars["close"].tolist()
    atr = ind["atr"].tolist()
    er = ind["er"].tolist()
    z = nd["z"].tolist()
    up = nd["upper"].tolist()
    lo = nd["lower"].tolist()
    dopen = nd["day_open"].tolist()
    n = len(t)

    trades = []
    i = 1
    while i < n:
        ti = t[i]
        mi = ti.hour * 60 + ti.minute
        s = i - 1
        ok = (600 <= mi <= 900) and (t[i] - t[s]).total_seconds() == 300 and ti.date() not in trend_days
        if ok:
            vals = [z[s], atr[s], er[s], up[s], lo[s]]
            if any(v is None or (isinstance(v, float) and np.isnan(v)) for v in vals):
                ok = False
        if ok and lo[s] < c[s] < up[s] and abs(z[s]) >= 0.5 and er[s] < 0.30:
            d = -1 if z[s] > 0 else 1
            if d == -1:
                entry = o[i] - slip
                dist = max(up[s] - entry, 0.5 * atr[s])
            else:
                entry = o[i] + slip
                dist = max(entry - lo[s], 0.5 * atr[s])
            target = round(dopen[s] / tick) * tick
            if (d == 1 and target > entry) or (d == -1 and target < entry):
                stop = entry - d * dist
                j = i
                exit_px = None
                while True:
                    tj = t[j]
                    mj = tj.hour * 60 + tj.minute
                    same_day = tj.date() == ti.date()
                    if (not same_day) or mj >= 16 * 60:
                        j -= 1
                        exit_px = c[j] - d * slip
                        break
                    if mj == 955:
                        exit_px = o[j] - d * slip
                        break
                    if j - i >= 12:
                        exit_px = o[j] - d * slip
                        break
                    if d == 1:
                        if j > i and o[j] <= stop:
                            exit_px = o[j] - slip
                        elif l[j] <= stop:
                            exit_px = stop - slip
                        elif j > i and o[j] >= target:
                            exit_px = o[j]
                        elif h[j] >= target + tick:
                            exit_px = target
                    else:
                        if j > i and o[j] >= stop:
                            exit_px = o[j] + slip
                        elif h[j] >= stop:
                            exit_px = stop + slip
                        elif j > i and o[j] <= target:
                            exit_px = o[j]
                        elif l[j] <= target - tick:
                            exit_px = target
                    if exit_px is not None:
                        break
                    j += 1
                pnl = d * (exit_px - entry) - comm
                trades.append((ti, d, pnl / dist))
                i = j + 1
                continue
        i += 1

    rec = pd.DataFrame(trades, columns=["entry_time", "direction", "R"])
    main_df = pd.read_csv(out_dir / "p3_mr_primary_trades.csv", parse_dates=["entry_time"])
    mg = main_df.merge(rec, on=["entry_time", "direction"], how="inner", suffixes=("_main", "_recode"))
    res = {
        "main_trades": int(len(main_df)),
        "recode_trades": int(len(rec)),
        "same_trades": int(len(mg)),
        "max_abs_R_diff": float((mg["R_main"] - mg["R_recode"]).abs().max()) if len(mg) else None,
        "main_total_R": float(main_df["R"].sum()),
        "recode_total_R": float(rec["R"].sum()),
    }
    print(json.dumps(res, indent=2))
    with open(out_dir / "recode_mr_check.json", "w") as f:
        json.dump(res, f, indent=2)


if __name__ == "__main__":
    main()
