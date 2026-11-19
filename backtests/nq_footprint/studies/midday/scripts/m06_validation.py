"""
Step m06: validation of the frozen selections (selection.json) and robustness.

Reference (pre-registered): same side, same exit, entry at EVERY candle closing 11:00-14:00 (one position at a time).
Verdict (official selections only): mean - engine bias of the exit family > 0, t > 2, beats the reference and,
for TP / SL exits (T1, T2, T10), win rate better than the random walk SL / (TP + SL) (binomial p < 0.05).
Information selections: at best A_SURVEILLER.
Robustness: delays 2 and 5 s, 2 ticks per order (outcome files from m03), by year.

Outputs: results/validation.csv, validation_trades.csv, robustness.csv
"""
import json
import os

import numpy as np
import pandas as pd
from scipy.stats import binom

import _mpaths
import _paths
import fp_trades
import m_signals as ms
from f05_outcomes import load_candles
from m04_grid import kept_exits

SCENARIOS = [("base", ""), ("delai 2 s", "_d2_s1"), ("delai 5 s", "_d5_s1"), ("2 ticks", "_d1_s2")]


def load_outcomes(tag):
    z = np.load(os.path.join(_mpaths.M_WORK, "outcomes_%s.npz" % tag))
    return {k: z[k] for k in z.files}


def engine_bias():
    e = pd.read_csv(os.path.join(_mpaths.M_OUT, "engine_check_v2_d1.csv"))
    e = e[e["mode"] == 0]
    fam = e.groupby("family")["mean_diff"].mean().to_dict()
    fam["T4_poc_R"] = float(np.mean([fam["T4_poc_R_row1"], fam["T4_poc_R_row4"]]))
    return fam


def run_config(oc, cm, row, slot):
    members = np.flatnonzero(ms.mask(cm, row))
    return fp_trades.trades_for(oc["cand"], oc["close_s"], oc["pnl"], oc["t_exit"], members, slot)


def reference(oc, row, slot):
    members = np.flatnonzero(oc["cand"][:, 2] == int(row["side"]))
    return fp_trades.trades_for(oc["cand"], oc["close_s"], oc["pnl"], oc["t_exit"], members, slot)


def random_walk_test(tr, label):
    """Win rate against the random walk SL / (TP + SL), one-sided binomial. TP / SL exits only."""
    if not (label.startswith("T1") or label.startswith("T2") or label.startswith("T10")):
        return np.nan, np.nan
    parts = label.split()
    tp = float(parts[2])
    sl = float(parts[4])
    p0 = sl / (tp + sl)
    wins = int(np.sum(tr["pnl"].values > 0))
    n = len(tr)
    return p0, float(binom.sf(wins - 1, n, p0))


def verdict(r, official, bias):
    mean = r.get("mean_pts", np.nan)
    t = r.get("t", np.nan)
    if not (mean > 0):
        return "REJETE"
    ok_rw = True
    if np.isfinite(r.get("rw_p", np.nan)):
        ok_rw = r["rw_p"] < 0.05
    if official and (mean - bias) > 0 and t > 2 and r.get("beats_reference", False) and ok_rw:
        return "CONFIRME"
    if t >= 1:
        return "A_SURVEILLER"
    return "REJETE"


def main():
    sel = json.load(open(os.path.join(_mpaths.M_OUT, "selection.json")))["selected"]
    table = pd.read_csv(os.path.join(_mpaths.M_OUT, "signal_table.csv"), index_col="sig")
    ex_k, slot_r = kept_exits()
    bias = engine_bias()
    cd = load_candles()
    days = pd.DatetimeIndex(cd["days_ns"].astype("datetime64[ns]"))
    rows = []
    trades_out = []
    robust = []
    for period, tag in [("discovery", "disc"), ("validation", "val")]:
        for sc_name, sc_tag in SCENARIOS:
            path = os.path.join(_mpaths.M_WORK, "outcomes_%s%s.npz" % (tag, sc_tag))
            if not os.path.exists(path):
                continue
            oc = load_outcomes(tag + sc_tag)
            cm = ms.CandMeasures(oc["cand"])
            n_days = len(np.unique(oc["cand"][:, 0]))
            for s in sel:
                row = table.loc[int(s["sel_sig"])]
                e_id = int(s["sel_exit_id"])
                slot = int(slot_r[e_id, int(row["ri"])])
                label = ex_k.loc[e_id, "exit_label"]
                fam = ex_k.loc[e_id, "family"]
                tr = run_config(oc, cm, row, slot)
                r = {"cell": s["cell"], "why": s["to_validation"], "period": period, "scenario": sc_name,
                     "sig": int(s["sel_sig"]), "exit": label, "measure": row["measure"],
                     "measure_thr": row["measure_thr"], "speed": row["speed"], "speed_thr": row["speed_thr"]}
                r.update(fp_trades.summary(tr, n_days))
                if sc_name == "base":
                    ref = reference(oc, row, slot)
                    r["reference_trades"] = int(len(ref))
                    r["reference_mean_pts"] = float(ref["pnl"].mean())
                    r["beats_reference"] = bool(r.get("mean_pts", -np.inf) > ref["pnl"].mean())
                    r["engine_bias_pts"] = float(bias.get(fam, 0.0))
                    p0, pb = random_walk_test(tr, label)
                    r["rw_win_rate"] = p0
                    r["rw_p"] = pb
                    if period == "validation":
                        r["verdict"] = verdict(r, s["to_validation"] == "officiel", r["engine_bias_pts"])
                    rows.append(r)
                    t2 = tr.copy()
                    t2.insert(0, "period", period)
                    t2.insert(0, "cell", s["cell"])
                    t2["date"] = days[t2["d"].values].strftime("%Y-%m-%d")
                    t2["signal_close"] = [("%02d:%02d" % (x // 3600, (x % 3600) // 60)) for x in t2["close_s"]]
                    trades_out.append(t2)
                    yrs = days[tr["d"].values].year
                    for y in np.unique(yrs):
                        ry = {"cell": s["cell"], "period": period, "scenario": "annee %d" % y}
                        ry.update(fp_trades.summary(tr[yrs == y], n_days))
                        robust.append(ry)
                robust.append({k: r[k] for k in r if k in ["cell", "period", "scenario", "trades", "mean_pts", "t",
                                                           "win_rate", "max_drawdown_pts"]})
    res = pd.DataFrame(rows)
    res.to_csv(os.path.join(_mpaths.M_OUT, "validation.csv"), index=False, float_format="%.4f")
    pd.concat(trades_out, ignore_index=True).to_csv(os.path.join(_mpaths.M_OUT, "validation_trades.csv"), index=False,
                                                     float_format="%.4f")
    rob = pd.DataFrame(robust)
    rob.to_csv(os.path.join(_mpaths.M_OUT, "robustness.csv"), index=False, float_format="%.4f")
    pd.set_option("display.width", 250)
    pd.set_option("display.max_columns", 30)
    cols = ["cell", "period", "trades", "mean_pts", "t", "win_rate", "rw_win_rate", "rw_p", "max_drawdown_pts",
            "pts_per_day", "reference_mean_pts", "beats_reference", "engine_bias_pts", "verdict"]
    cols = [c for c in cols if c in res.columns]
    print(res[cols].round(3).to_string(index=False))
    print(rob.round(3).to_string(index=False))


if __name__ == "__main__":
    main()
