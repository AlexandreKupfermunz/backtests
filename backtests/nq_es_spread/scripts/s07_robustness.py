"""
Step s07: execution and robustness checks of the configs checked in validation (pre-registration
'execution_robustness_selected_only'). Nothing was confirmed, so these numbers only say how much the
execution details weigh: delays 1-5 s, leg risk, missed leg, 2 ticks, rounding of the sizes, points version,
without the ES_4R days, by year, by hour.

Outputs: results/robustness.csv, results/hedge_rounding.csv
"""
import os

import numpy as np
import pandas as pd

import _paths
import signals as sgn
import groups
import evaluate
from s06_validation import selected_configs



def stats_row(pnl):
    pnl = np.asarray(pnl, dtype=np.float64)
    n = len(pnl)
    row = {"trades": n}
    if n > 0:
        row["mean_usd"] = float(pnl.mean())
        row["total_usd"] = float(pnl.sum())
    if n > 1:
        row["t"] = float(pnl.mean() / pnl.std(ddof=1) * np.sqrt(n))
    return row


def best_integer_pair(k):
    """a, b <= 10 with the smallest |b / (a k) - 1| (k = MES per MNQ), ties -> fewer contracts."""
    best = (np.inf, 1, 1)
    for a in range(1, 11):
        for b in range(1, 11):
            err = abs(b / (a * k) - 1.0)
            if err < best[0] - 1e-12:
                best = (err, a, b)
    return best[1], best[2]


def pnl_for_sizes(tr, a_n, b_n, slip=1.0):
    """Pair PnL ($) from the fills for a MNQ and b MES (convergence direction)."""
    s = np.where(tr["z"].values > 0, 1.0, -1.0)
    d_nq = tr["exit_nq"].values - tr["entry_nq"].values
    d_es = tr["exit_es"].values - tr["entry_es"].values
    gross = -s * a_n * 0.5 * d_nq + s * b_n * 1.25 * d_es
    cost = a_n * (2 * slip * 0.5 + 1.5) + b_n * (2 * slip * 1.25 + 1.5)
    return gross - cost


def hedge_rounding(mn, betas30):
    """Rounding error of the hedge over all signal minutes (R15, bg, W 60, discovery)."""
    sg = sgn.build_signal(mn, "R15", "bg", 60, betas30, {})
    disc = groups.day_rows(mn, *_paths.DISCOVERY)
    k = (sg["b_exact"][disc] / sgn.A_MNQ).ravel()
    k = k[np.isfinite(k)]
    rows = []
    for label in ["4 MNQ", "2 MNQ", "1 MNQ", "best pair a<=10, b<=10"]:
        if label == "best pair a<=10, b<=10":
            sample = k[:: max(len(k) // 20000, 1)]
            err = []
            sizes = []
            for kk in sample:
                a_n, b_n = best_integer_pair(kk)
                err.append(b_n / (a_n * kk) - 1.0)
                sizes.append((a_n, b_n))
            err = np.array(err)
            common = pd.Series([str(s) for s in sizes]).value_counts().head(3).to_dict()
        else:
            a_n = int(label.split()[0])
            b_n = np.clip(np.rint(a_n * k), 1, 10)
            err = b_n / (a_n * k) - 1.0
            common = pd.Series(b_n).value_counts().head(3).to_dict()
        rows.append({"size": label, "MES_per_MNQ_median": float(np.median(k)),
                     "abs_error_median": float(np.median(np.abs(err))),
                     "abs_error_p90": float(np.percentile(np.abs(err), 90)),
                     "abs_error_max": float(np.max(np.abs(err))), "most_common": str(common)})
    return pd.DataFrame(rows)


def main():
    mn = sgn.Minutes()
    sec = groups.SecondData()
    betas30 = sgn.rolling_betas(mn)
    years = mn.days.year.values
    periods = {"discovery": groups.day_rows(mn, *_paths.DISCOVERY),
               "validation": groups.day_rows(mn, *_paths.VALIDATION)}
    configs = selected_configs()
    rows = []
    for _, c in configs.iterrows():
        arrays, sg = groups.group_arrays(mn, c["horizon"], c["version"], int(c["W"]), betas30, {})
        is_pair = int(c["typ"]) == 0
        args = (int(c["ki"]), int(c["si"]), int(c["w"]), int(c["tg"]), int(c["st"]), int(c["hi"]), int(c["typ"]))
        for pname, day_rows in periods.items():
            def add(scenario, pnl):
                r = {"cell": c["cell"], "period": pname, "scenario": scenario}
                r.update(stats_row(pnl))
                rows.append(r)

            base = groups.trades(mn, sec, arrays, day_rows, *args)
            add("base (1 s, 1 tick)", base["pnl"])
            add("2 ticks per order", base["pnl"] - base["extra_cost_2ticks"])
            for dl in [2, 3, 5]:
                tr = groups.trades(mn, sec, arrays, day_rows, *args, delay_nq=dl, delay_es=dl)
                add("delai %d s" % dl, tr["pnl"])
            if is_pair:
                for lag in [1, 3, 5]:
                    tr = groups.trades(mn, sec, arrays, day_rows, *args, delay_nq=1, delay_es=1 + lag)
                    add("ES filled %d s after NQ" % lag, tr["pnl"])
                    tr = groups.trades(mn, sec, arrays, day_rows, *args, delay_nq=1 + lag, delay_es=1)
                    add("NQ filled %d s after ES" % lag, tr["pnl"])
                miss = groups.trades(mn, sec, arrays, day_rows, *args, delay_nq=1, delay_es=31)
                add("jambe ES ratee (30 s)", miss["pnl"])
                if len(miss) == len(base):
                    add("leg missed 10 % of the time", 0.9 * base["pnl"].values + 0.1 * miss["pnl"].values)
                b_exact4 = sg["b_exact"][base["d"].astype(int).values, base["j0"].astype(int).values]
                b2 = np.clip(np.rint(b_exact4 / 2.0), 1, 10)
                add("2 MNQ (pnl x 2 to compare)", 2.0 * pnl_for_sizes(base, 2, b2))
                ab = [best_integer_pair(x / 4.0) for x in b_exact4]
                a_b = np.array([p[0] for p in ab])
                b_b = np.array([p[1] for p in ab])
                add("best whole pair (pnl x 4/a)", pnl_for_sizes(base, a_b, b_b) * 4.0 / a_b)
                if c["horizon"] in sgn.ROLLING_H:
                    ps = sgn.build_points_signal(mn, c["horizon"], int(c["W"]))
                    p_arr = {key: np.ascontiguousarray(ps[key]) for key in ["z", "beta", "sigma", "a_nq", "a_es",
                                                                          "t_nq", "t_es", "b", "pnq"]}
                    p_arr["leader"] = np.ascontiguousarray(ps["leader_nq"])
                    tr = groups.trades(mn, sec, p_arr, day_rows, *args, pts=True)
                    add("version points", tr["pnl"])
            es4r = mn.es4r[base["d"].astype(int).values] > 0.5
            add("without the ES_4R days", base["pnl"].values[~es4r])
            add("ES_4R days only", base["pnl"].values[es4r])
            yr = years[base["d"].astype(int).values]
            for y in sorted(set(yr)):
                add("annee %d" % y, base["pnl"].values[yr == y])
            hour = 8 + base["j0"].values.astype(int) // 60
            for h in sorted(set(hour)):
                add("signal %02dh" % h, base["pnl"].values[hour == h])
        print(c["cell"], "done", flush=True)
    res = pd.DataFrame(rows)
    res.to_csv(os.path.join(_paths.OUT, "robustness.csv"), index=False, float_format="%.4f")
    hr = hedge_rounding(mn, betas30)
    hr.to_csv(os.path.join(_paths.OUT, "hedge_rounding.csv"), index=False, float_format="%.4f")
    pd.set_option("display.width", 250)
    pd.set_option("display.max_rows", 400)
    print(hr.to_string(index=False))
    print(res.round(2).to_string(index=False))


if __name__ == "__main__":
    main()
