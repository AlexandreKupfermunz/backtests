"""
Step s06: validation of the frozen selections (selection.json) and of the 2 pair cells of amendment 1.
Nothing passed the discovery statistics, so every check here is FOR INFORMATION (best verdict: A_SURVEILLER).

Outputs: results/validation.csv, results/validation_trades.csv (trades of each config, discovery and validation)
"""
import json
import os

import numpy as np
import pandas as pd

import _paths
import signals as sgn
import groups
import evaluate
from s05_selection import config_trades

AMENDMENT_1_CELLS = ["R15|pair|es_strong", "R1|pair|es_strong"]


def selected_configs():
    with open(os.path.join(_paths.OUT, "selection.json")) as fh:
        sel = json.load(fh)
    rows = []
    for s in sel["selected"]:
        rows.append((s, s["to_validation"]))
    cells = pd.read_csv(os.path.join(_paths.OUT, "discovery_cells.csv"))
    for c in AMENDMENT_1_CELLS:
        s = cells[cells["cell"] == c].iloc[0].to_dict()
        rows.append((s, "info (amendement 1, paire)"))
    out = []
    for s, why in rows:
        out.append({"cell": s["cell"], "why": why, "horizon": s["horizon"], "type": s["type"], "side": s["side"],
                    "version": s["sel_version"], "W": int(s["sel_W"]), "k": float(s["sel_k"]),
                    "window": s["sel_window"], "target": s["sel_target"], "stop": s["sel_stop"],
                    "time": str(s["sel_time"]), "ki": int(s["sel_ki"]), "si": int(s["sel_si"]), "w": int(s["sel_w"]),
                    "tg": int(s["sel_tg"]), "st": int(s["sel_st"]), "hi": int(s["sel_hi"]), "typ": int(s["sel_typ"]),
                    "official": why == "officiel"})
    return pd.DataFrame(out)


def main():
    mn = sgn.Minutes()
    sec = groups.SecondData()
    betas30 = sgn.rolling_betas(mn)
    disc_rows = groups.day_rows(mn, *_paths.DISCOVERY)
    val_rows = groups.day_rows(mn, *_paths.VALIDATION)
    configs = selected_configs()
    rows = []
    all_trades = []
    caches = {}
    for _, c in configs.iterrows():
        cache = caches.setdefault(c["horizon"], {})
        for period, day_rows in [("discovery", disc_rows), ("validation", val_rows)]:
            tr = config_trades(mn, sec, betas30, c, day_rows, cache=cache)
            ref = evaluate.reference_pnl(mn, tr, int(c["typ"]), day_rows)
            row = {"cell": c["cell"], "why": c["why"], "period": period}
            for col in ["version", "W", "k", "window", "target", "stop", "time"]:
                row[col] = c[col]
            row.update(evaluate.summary(tr, len(day_rows), ref))
            if period == "validation":
                row["verdict"] = evaluate.verdict(row, bool(c["official"]))
                if c["horizon"] == "BOX":
                    row["verdict"] += " (validation partly seen already)"
            tr = tr.copy()
            tr.insert(0, "period", period)
            tr.insert(0, "cell", c["cell"])
            tr["date"] = mn.days[tr["d"].astype(int).values].strftime("%Y-%m-%d")
            tr["signal_time"] = [("%02d:%02d" % (8 + int(j) // 60, int(j) % 60)) for j in tr["j0"]]
            tr["reference_pnl"] = ref
            all_trades.append(tr)
            rows.append(row)
    res = pd.DataFrame(rows)
    res.to_csv(os.path.join(_paths.OUT, "validation.csv"), index=False, float_format="%.4f")
    pd.concat(all_trades, ignore_index=True).to_csv(os.path.join(_paths.OUT, "validation_trades.csv"), index=False,
                                                     float_format="%.4f")
    pd.set_option("display.width", 250)
    pd.set_option("display.max_columns", 40)
    cols = ["cell", "why", "period", "trades", "mean_usd", "t", "total_usd", "win_rate", "max_drawdown_usd",
            "usd_per_day", "reference_mean_usd", "beats_reference", "verdict"]
    print(res[cols].round(3).to_string(index=False))


if __name__ == "__main__":
    main()
