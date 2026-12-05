# r02: daily grids -> features + labels for every decision time.
import sys
import json
import numpy as np
import pandas as pd
import _paths  # noqa: F401  (vwap_regimes/ on sys.path and as working folder)
from lib.data import load_grid
from lib.features import day_features, day_labels, KS

NPZ = sys.argv[1]
g = load_grid(NPZ)
print("raw days", g["n_raw_days"], "kept", len(g["days"]), flush=True)

rows = []
for i, d in enumerate(g["days"]):
    m, f = day_features(g["h"][i], g["l"][i], g["c"][i], g["av"][i], g["bv"][i])
    lab = day_labels(g["h"][i], g["l"][i], g["c"][i], m, f["atr"])
    df = pd.DataFrame(f)
    for k in lab:
        df[k] = lab[k]
    df["day"] = d
    df["m"] = m
    rows.append(df)
data = pd.concat(rows, ignore_index=True)

def period(d):
    if d <= 20250825:
        return "discovery"
    if d <= 20260623:
        return "validation"
    return "holdout"
data["period"] = [period(d) for d in data["day"]]
data.to_pickle("data_cache/dataset.pkl")

info = {"days_raw": int(g["n_raw_days"]), "days_kept": int(len(g["days"]))}
info["days_per_period"] = data.groupby("period")["day"].nunique().to_dict()
disc = data[data["period"] == "discovery"]
shares = {}
for k in KS:
    lab = disc["lab_%s" % k]
    shares[str(k)] = {
        "bear": float((lab == 0).mean()), "range": float((lab == 1).mean()),
        "bull": float((lab == 2).mean()), "ambiguous": float((lab == -1).mean()),
    }
info["discovery_label_shares"] = shares
best = min(KS, key=lambda k: abs(shares[str(k)]["range"] - 1 / 3))
info["k_chosen"] = best
info["atr_ticks_discovery"] = {"median": float(disc["atr"].median()), "p10": float(disc["atr"].quantile(0.1)), "p90": float(disc["atr"].quantile(0.9))}
json.dump(info, open("results/r02_build.json", "w"), indent=1)
print(json.dumps(info, indent=1))
