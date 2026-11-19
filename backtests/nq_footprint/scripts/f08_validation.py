"""
Step f08: validation of the frozen selections (selection.json), with the pre-registered REFERENCE:
same side, same exit, same window, entry at EVERY candle close of the window (one position at a time).

Needs the outcomes of the validation candidates (f05 val) and of every candle (f05 val all=1, f05 disc all=1).
Outputs: results/validation.csv, results/validation_trades.csv
"""
import json
import os

import numpy as np
import pandas as pd

import _paths
import fp_signals as sg
import fp_trades
from f05_outcomes import load_candles
from f06_grid import exit_ids as make_exit_ids


def load_outcomes(tag):
    z = np.load(os.path.join(_paths.WORK, "outcomes_%s.npz" % tag))
    return {k: z[k] for k in z.files}


def run_config(cd, oc, row, slot):
    cf = sg.CandFeatures(cd, oc["cand"])
    members = np.flatnonzero(sg.mask(cf, row))
    return fp_trades.trades_for(oc["cand"], oc["close_s"], oc["pnl"], oc["t_exit"], members, slot)


def reference(cd, oc_all, row, slot):
    """Every candle of the same side and window (no footprint condition)."""
    cand = oc_all["cand"]
    close_min = oc_all["close_s"] // 60
    lo, hi = sg.WINDOWS[row["window"]]
    members = np.flatnonzero((cand[:, 2] == int(row["side"])) & (close_min >= lo) & (close_min < hi))
    return fp_trades.trades_for(cand, oc_all["close_s"], oc_all["pnl"], oc_all["t_exit"], members, slot)


def verdict(row, official):
    mean = row.get("mean_pts", np.nan)
    t = row.get("t", np.nan)
    beats = row.get("beats_reference", False)
    if not (mean > 0):
        return "REJETE"
    if official and t > 2 and beats:
        return "CONFIRME"
    if t >= 1:
        return "A_SURVEILLER"
    return "REJETE"


def main():
    cd = load_candles()
    sel = json.load(open(os.path.join(_paths.OUT, "selection.json")))["selected"]
    table = pd.read_csv(os.path.join(_paths.OUT, "signal_configs.csv"), index_col="sig")
    slots = pd.read_csv(os.path.join(_paths.OUT, "exit_slots.csv"), index_col="slot")
    ex_ids, slot_r = make_exit_ids(slots)
    days = pd.DatetimeIndex(cd["days_ns"].astype("datetime64[ns]"))
    n_days = {"discovery": int(np.sum((days >= _paths.DISCOVERY[0]) & (days <= _paths.DISCOVERY[1]))),
              "validation": int(np.sum((days >= _paths.VALIDATION[0]) & (days <= _paths.VALIDATION[1])))}
    oc = {"discovery": load_outcomes("disc"), "validation": load_outcomes("val")}
    oc_all = {"discovery": load_outcomes("disc_all"), "validation": load_outcomes("val_all")}
    rows = []
    trades_out = []
    for s in sel:
        row = table.loc[int(s["sel_sig"])]
        slot = int(slot_r[int(s["sel_exit_id"]), int(row["ri"])])
        official = s["to_validation"] == "officiel"
        for period in ["discovery", "validation"]:
            tr = run_config(cd, oc[period], row, slot)
            ref = reference(cd, oc_all[period], row, slot)
            r = {"cell": s["cell"], "why": s["to_validation"], "period": period, "sig": int(s["sel_sig"]),
                 "exit": s["sel_exit"], "window": row["window"], "r_ticks": int(row["r_ticks"]),
                 "va_pct": int(row["va_pct"]), "pos": row["pos"], "va_width_atr": row["va_width_atr"],
                 "filter": row["filter"]}
            r.update(fp_trades.summary(tr, n_days[period]))
            r["reference_trades"] = int(len(ref))
            if len(ref) > 0:
                r["reference_mean_pts"] = float(ref["pnl"].mean())
                r["beats_reference"] = bool(r.get("mean_pts", -np.inf) > ref["pnl"].mean())
            if period == "validation":
                r["verdict"] = verdict(r, official)
            rows.append(r)
            tr = tr.copy()
            tr.insert(0, "period", period)
            tr.insert(0, "cell", s["cell"])
            tr["date"] = days[tr["d"].values].strftime("%Y-%m-%d")
            tr["signal_close"] = [("%02d:%02d" % (x // 3600, (x % 3600) // 60)) for x in tr["close_s"]]
            trades_out.append(tr)
    res = pd.DataFrame(rows)
    res.to_csv(os.path.join(_paths.OUT, "validation.csv"), index=False, float_format="%.4f")
    pd.concat(trades_out, ignore_index=True).to_csv(os.path.join(_paths.OUT, "validation_trades.csv"), index=False,
                                                     float_format="%.4f")
    pd.set_option("display.width", 250)
    pd.set_option("display.max_columns", 30)
    cols = ["cell", "period", "trades", "mean_pts", "t", "total_pts", "win_rate", "max_drawdown_pts", "pts_per_day",
            "reference_mean_pts", "beats_reference", "verdict"]
    print(res[cols].round(3).to_string(index=False))


if __name__ == "__main__":
    main()
