"""
Step l03: validation of the leader settings frozen on the discovery (information only:
no cell passed Benjamini-Hochberg). Also the plain "follow the leader" setting (box stop, no target,
15:55) for every pair, so the user sees what the simple idea gives. The hold-out is not touched.
Output: results/nq_es/leader_validation_info.csv
"""
import os

import numpy as np
import pandas as pd

import _paths
import leader


def stats(x):
    x = x[np.isfinite(x)]
    n = len(x)
    if n < 2:
        return n, np.nan, np.nan
    return n, float(x.mean()), float(x.mean() / x.std(ddof=1) * np.sqrt(n))


def evaluate(r, rm, direction, g, e, days_mask):
    d = direction[g, days_mask]
    x = r[g, e, days_mask]
    xm = rm[g, e, days_mask]
    trades = np.where(d != 0, x, np.nan)
    always_long = np.where(d > 0, x, np.where(d < 0, xm, np.nan))
    always_short = np.where(d < 0, x, np.where(d > 0, xm, np.nan))
    longs = np.where(d > 0, x, np.nan)
    shorts = np.where(d < 0, x, np.nan)
    n, mean, t = stats(trades)
    out = {"trades": n, "mean R": mean, "t": t, "total R": float(np.nansum(trades)),
           "always long mean R": stats(always_long)[1], "always short mean R": stats(always_short)[1],
           "longs: n": stats(longs)[0], "longs: mean R": stats(longs)[1],
           "shorts: n": stats(shorts)[0], "shorts: mean R": stats(shorts)[1]}
    beats = mean > out["always long mean R"] and mean > out["always short mean R"]
    if n < 2:
        out["verdict"] = "pas assez de trades"
    elif mean > 0 and t > 2 and beats:
        out["verdict"] = "CONFIRME (info)"
    elif mean > 0 and t > 1 and beats:
        out["verdict"] = "A SURVEILLER (info)"
    else:
        out["verdict"] = "REJETE (info)"
    return out


def main():
    z = np.load(os.path.join(_paths.WORK, "leader_grid.npz"))
    r = z["r"]
    rm = z["r_mirror"]
    direction = z["direction"]
    days = pd.DatetimeIndex(z["days"].astype("datetime64[ns]"))
    groups = pd.read_csv(os.path.join(_paths.WORK, "leader_groups.csv"))
    disc = np.asarray((days >= _paths.DISCOVERY[0]) & (days <= _paths.DISCOVERY[1]))
    val = np.asarray((days >= _paths.VALIDATION[0]) & (days <= _paths.VALIDATION[1]))
    cells = pd.read_csv(os.path.join(_paths.OUT, "leader_discovery_cells.csv"))
    rows = []
    for _, c in cells[cells["to validation"].fillna("") != ""].iterrows():
        g = int(c["group"])
        e = int(c["exit"])
        setting = str(int(c["tf"])) + "min|" + c["stop"] + "|" + c["modifier"] + "|flat_" + c["flat"] + "|tp" + str(c["target"])
        for period, mask in [("discovery", disc), ("validation", val)]:
            row = {"why": c["to validation"], "leader": c["leader"], "traded": c["traded"], "filter": c["filter"],
                   "mode": c["mode"], "setting": setting, "period": period}
            row.update(evaluate(r, rm, direction, g, e, mask))
            rows.append(row)
    plain_exit = leader.exit_index(leader.STOPS.index("box"), 0, 0, leader.N_T - 1)
    for leader_key, traded_key in leader.PAIRS:
        for tf in leader.TFS:
            g = groups[(groups["leader"] == leader_key) & (groups["tf"] == tf) & (groups["filter"] == "all")
                       & (groups["mode"] == "suivre")].index[0]
            for period, mask in [("discovery", disc), ("validation", val)]:
                row = {"why": "idee simple", "leader": leader_key, "traded": traded_key, "filter": "all",
                       "mode": "suivre", "setting": str(tf) + "min|box|none|flat_session|tpnone", "period": period}
                row.update(evaluate(r, rm, direction, g, plain_exit, mask))
                rows.append(row)
    res = pd.DataFrame(rows)
    res.to_csv(os.path.join(_paths.OUT, "leader_validation_info.csv"), index=False, float_format="%.4f")
    pd.set_option("display.width", 300)
    pd.set_option("display.max_columns", 30)
    print(res.round(3).to_string(index=False))


if __name__ == "__main__":
    main()
