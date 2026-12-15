"""
Step 5: round 2 (see results/preregistration_round2.json, written before this runs).

  Part 1: deciles of z (inside / outside the band) x ER -> forward move
  Part 2: partial exits on the 09:40-09:55 trend trades
  Part 3: mean reversion inside the band (quiet days and all days), 32 variants, random direction test
  Part 4: trend 09:40-09:55 + mean reversion together

Usage: python scripts/s05_round2.py NQ
"""
import itertools
import json
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import config
from lib import engine
from lib.indicators import compute_all, noise_details
from lib.round2 import PERIODS, period_of, r_stats, simulate_partial, simulate_mr


def log(msg):
    print(time.strftime("%H:%M:%S"), msg, flush=True)


def clustered_mean_t(values, days):
    """Mean and t-stat with standard errors clustered by day."""
    x = np.asarray(values, dtype=float)
    n = len(x)
    if n < 10:
        return np.nan, np.nan
    m = x.mean()
    resid = pd.Series(x - m).groupby(np.asarray(days)).sum().to_numpy()
    g = len(resid)
    if g < 2:
        return m, np.nan
    var = (resid ** 2).sum() / n ** 2 * g / (g - 1)
    if var <= 0:
        return m, np.nan
    return m, m / np.sqrt(var)


def main():
    mkt = sys.argv[1]
    market = config.MARKETS[mkt]
    out_dir = config.RESULTS_DIR / mkt / "round2"
    out_dir.mkdir(parents=True, exist_ok=True)
    prereg = config.RESULTS_DIR / "preregistration_round2.json"
    if not prereg.exists():
        print("Run s04_preregistration.py first.")
        return
    rng = np.random.default_rng(config.RANDOM_SEED + 2)
    p = dict(config.BASE_PARAMS)
    tick = market["tick"]
    comm_pts = market["commission_rt"] / market["point_value"]
    summary = {}

    bars = pd.read_pickle(config.CACHE_DIR / f"{mkt}_5m.pkl")
    ind = compute_all(bars, p)
    nd = noise_details(bars, p["noise_days"], p["noise_gap_adjust"])
    bd = engine.BarData(bars, ind["atr"])
    flat_idx, at_open = bd.flat_targets(p["flat_time"])
    n = len(bars)
    minute = bd.minute
    day = bd.day
    start_ns = bd.start_ns
    contiguous = np.zeros(n, dtype=bool)
    contiguous[1:] = (start_ns[1:] - start_ns[:-1]) == 5 * 60 * 10**9

    # ---------- round-1 trades, early version ----------
    candidates = bd.entry_candidates(p["first_entry"], p["last_entry"])
    table = pd.read_pickle(config.CACHE_DIR / f"{mkt}_outcomes_base.pkl")
    lookup = engine.table_lookup(table)
    sig = engine.signal_directions(bars, ind, p, n)
    trades = engine.sequence_trades(sig, candidates, table, lookup)
    trades["entry_time"] = bars.index[trades["entry_bar"].to_numpy()]
    early = trades[minute[trades["entry_bar"].to_numpy()] < 600].copy()
    early_days = set(pd.DatetimeIndex(early["entry_time"]).normalize())
    log(f"early trend trades: {len(early)} on {len(early_days)} days")

    # ================= PART 1: deciles =================
    s_idx = np.flatnonzero((minute >= 9 * 60 + 35) & (minute <= 14 * 60 + 55))
    s_idx = s_idx[s_idx + 1 < n]
    s_idx = s_idx[contiguous[s_idx + 1]]
    s_idx = s_idx[np.isfinite(nd["z"].to_numpy()[s_idx]) & np.isfinite(bd.atr[s_idx])]
    z_all = nd["z"].to_numpy()
    er_all = ind["er"].to_numpy()
    up_all = nd["upper"].to_numpy()
    lo_all = nd["lower"].to_numpy()
    rows = []
    for s in s_idx:
        e = s + 1
        last = flat_idx[e]
        if last < 0:
            continue
        if at_open[e]:
            cap = last - 1
        else:
            cap = last
        rec = {"s": s, "z": z_all[s], "er": er_all[s],
               "inside": (bd.c[s] < up_all[s]) and (bd.c[s] > lo_all[s]),
               "after_955": minute[s] >= 9 * 60 + 55}
        for k, label in ((3, "f15"), (6, "f30"), (12, "f60")):
            end = min(s + k, cap)
            if end < e:
                rec[label] = np.nan
            else:
                rec[label] = (bd.c[end] - bd.o[e]) / bd.atr[s]
        rows.append(rec)
    dec = pd.DataFrame(rows)
    dec["time"] = bars.index[dec["s"].to_numpy()]
    dec["day"] = dec["time"].dt.normalize()
    dec["period"] = period_of(dec["time"])
    dec["quiet_day"] = ~dec["day"].isin(early_days)
    disc = dec[dec["period"] == "discovery"]
    cuts = np.quantile(disc["z"], np.linspace(0, 1, 11)[1:-1])
    er_med = float(disc["er"].median())
    dec["decile"] = np.searchsorted(cuts, dec["z"].to_numpy()) + 1
    dec["er_group"] = np.where(dec["er"] < er_med, "er_low", "er_high")
    dec_rows = []
    subsets = {
        "all_bars": dec,
        "after_955_quiet_days": dec[dec["after_955"] & dec["quiet_day"]],
    }
    for sub_name, sub in subsets.items():
        for period in ("discovery", "validation"):
            sp = sub[sub["period"] == period]
            for er_g in ("all", "er_low", "er_high"):
                if er_g == "all":
                    se = sp
                else:
                    se = sp[sp["er_group"] == er_g]
                for d in range(1, 11):
                    sd = se[se["decile"] == d]
                    row = {"subset": sub_name, "period": period, "er": er_g, "decile": d,
                           "n": int(len(sd)), "z_mean": round(float(sd["z"].mean()), 3) if len(sd) else np.nan,
                           "share_inside_band": round(float(sd["inside"].mean()), 3) if len(sd) else np.nan}
                    for label in ("f15", "f30", "f60"):
                        ok = sd[label].notna()
                        m, t = clustered_mean_t(sd.loc[ok, label], sd.loc[ok, "day"])
                        row[label] = round(float(m), 4) if np.isfinite(m) else np.nan
                        row[label + "_t"] = round(float(t), 2) if np.isfinite(t) else np.nan
                    dec_rows.append(row)
    dec_table = pd.DataFrame(dec_rows)
    dec_table.to_csv(out_dir / "p1_deciles.csv", index=False)

    # Direct reversion score inside the band: forward move times -sign(z), for |z| >= 0.5
    rev_rows = []
    for sub_name, sub in subsets.items():
        for period in ("discovery", "validation"):
            sp = sub[(sub["period"] == period) & sub["inside"] & (sub["z"].abs() >= 0.5)]
            for er_g in ("all", "er_low", "er_high"):
                if er_g == "all":
                    se = sp
                else:
                    se = sp[sp["er_group"] == er_g]
                row = {"subset": sub_name, "period": period, "er": er_g, "n": int(len(se))}
                for label in ("f15", "f30", "f60"):
                    ok = se[label].notna()
                    val = -np.sign(se.loc[ok, "z"]) * se.loc[ok, label]
                    m, t = clustered_mean_t(val, se.loc[ok, "day"])
                    row[label] = round(float(m), 4)
                    row[label + "_t"] = round(float(t), 2)
                rev_rows.append(row)
    rev = pd.DataFrame(rev_rows)
    rev.to_csv(out_dir / "p1_reversion_inside_band.csv", index=False)
    summary["part1_er_median_discovery"] = er_med
    summary["part1_z_cuts_discovery"] = [round(float(c), 3) for c in cuts]
    log("part 1 done")
    print(rev.to_string(), flush=True)

    # ================= PART 2: partial exits =================
    part_rows = []
    early_e = early["entry_bar"].to_numpy()
    early_d = early["direction"].to_numpy()
    early_period = period_of(early["entry_time"])
    variants = [("base", None, False)]
    for t_r in (1.0, 1.5, 2.0, 3.0):
        for be in (False, True):
            variants.append((f"half_at_{t_r}R" + ("_BE" if be else ""), t_r, be))
    for name, t_r, be in variants:
        if t_r is None:
            r = early["R"].to_numpy()
        else:
            r = np.array([simulate_partial(bd, e, d, flat_idx, at_open, p, tick, comm_pts, t_r, be)
                          for e, d in zip(early_e, early_d)])
        for period in ("all", "discovery", "validation", "holdout"):
            if period == "all":
                mask = np.ones(len(r), dtype=bool)
            else:
                mask = early_period == period
            if period == "holdout":
                continue
            st = r_stats(r[mask])
            st.update({"variant": name, "period": period})
            part_rows.append(st)
    parts = pd.DataFrame(part_rows)
    parts.to_csv(out_dir / "p2_partial_exits.csv", index=False)
    log("part 2 done")
    print(parts[parts["period"] == "all"].to_string(), flush=True)

    # ================= PART 3: mean reversion =================
    e_all = np.flatnonzero((minute >= 600) & (minute <= 900) & contiguous)
    e_all = e_all[flat_idx[e_all] >= e_all]
    s_all = e_all - 1
    ok = np.isfinite(z_all[s_all]) & np.isfinite(bd.atr[s_all]) & np.isfinite(er_all[s_all])
    e_all = e_all[ok]
    s_all = s_all[ok]
    inside = (bd.c[s_all] < up_all[s_all]) & (bd.c[s_all] > lo_all[s_all])
    day_open = nd["day_open"].to_numpy()
    e_day = pd.DatetimeIndex(bars.index[e_all]).normalize()
    quiet = ~e_day.isin(list(early_days))

    def run_mr(universe, z_min, er_max, stop_mode, target_mode, keep_rows=False):
        cond = inside & (np.abs(z_all[s_all]) >= z_min) & (er_all[s_all] < er_max)
        if universe == "quiet_days":
            cond = cond & quiet
        busy_until = -1
        out = []
        for e, s in zip(e_all[cond], s_all[cond]):
            if e <= busy_until:
                continue
            if z_all[s] > 0:
                d = -1
            else:
                d = 1
            a = bd.atr[s]
            entry_raw = bd.o[e]
            if stop_mode == "S_band":
                if d == -1:
                    dist = up_all[s] - (entry_raw - tick)
                else:
                    dist = (entry_raw + tick) - lo_all[s]
                if dist < 0.5 * a:
                    dist = 0.5 * a
            else:
                dist = 1.5 * a
            if target_mode == "T_open":
                target = day_open[s]
            else:
                target = (entry_raw + day_open[s]) / 2.0
            target = np.round(target / tick) * tick
            res = simulate_mr(bd, e, d, dist, target, flat_idx, at_open, tick, comm_pts, p["slippage_ticks"], 12)
            if res is None:
                continue
            j, r, pnl, reason = res
            row = {"entry_bar": e, "direction": d, "exit_bar": j, "R": r, "pnl_pts": pnl, "reason": reason,
                   "stop_dist": dist, "target": target}
            out.append(row)
            busy_until = j
        df = pd.DataFrame(out)
        if len(df) > 0:
            df["entry_time"] = bars.index[df["entry_bar"].to_numpy()]
            df["period"] = period_of(df["entry_time"])
        return df

    grid_rows = []
    primary_df = None
    for universe, z_min, er_max, stop_mode, target_mode in itertools.product(
            ("quiet_days", "all_days"), (0.5, 0.75), (0.30, 1.00), ("S_band", "S_atr"), ("T_open", "T_half")):
        df = run_mr(universe, z_min, er_max, stop_mode, target_mode)
        is_primary = (universe == "quiet_days" and z_min == 0.5 and er_max == 0.30
                      and stop_mode == "S_band" and target_mode == "T_open")
        if is_primary:
            primary_df = df
        for period in ("discovery", "validation"):
            sub = df[df["period"] == period] if len(df) else df
            st = r_stats(sub["R"].to_numpy() if len(sub) else [])
            st.update({"universe": universe, "z_min": z_min, "er_max": er_max, "stop": stop_mode,
                       "target": target_mode, "period": period, "primary": is_primary})
            if len(sub):
                st["usd_per_trade_1NQ"] = round(float(sub["pnl_pts"].mean() * market["point_value"]), 1)
            grid_rows.append(st)
    grid = pd.DataFrame(grid_rows)
    grid.to_csv(out_dir / "p3_mr_grid.csv", index=False)
    primary_df.to_csv(out_dir / "p3_mr_primary_trades.csv", index=False)

    g_disc = grid[grid["period"] == "discovery"].reset_index(drop=True)
    g_val = grid[grid["period"] == "validation"].reset_index(drop=True)
    pos_disc = g_disc["mean_R"] > 0
    summary["part3_grid"] = {
        "variants": int(len(g_disc)),
        "positive_in_discovery": int(pos_disc.sum()),
        "positive_in_validation": int((g_val["mean_R"] > 0).sum()),
        "positive_in_both": int((pos_disc & (g_val["mean_R"] > 0)).sum()),
        "t_above_2_discovery": int((g_disc["t"] > 2).sum()),
        "t_above_2_validation": int((g_val["t"] > 2).sum()),
    }

    # random direction test on the primary, discovery and validation
    rd = {}
    for period in ("discovery", "validation"):
        sub = primary_df[primary_df["period"] == period]
        r_real = sub["R"].to_numpy()
        r_flip = []
        for _, tr in sub.iterrows():
            e = int(tr["entry_bar"])
            d = -int(tr["direction"])
            target_m = 2.0 * bd.o[e] - tr["target"]
            res = simulate_mr(bd, e, d, tr["stop_dist"], target_m, flat_idx, at_open, tick, comm_pts,
                              p["slippage_ticks"], 12)
            if res is None:
                r_flip.append(np.nan)
            else:
                r_flip.append(res[1])
        r_flip = np.array(r_flip)
        r_flip = np.where(np.isfinite(r_flip), r_flip, r_real)
        totals = np.array([np.where(rng.random(len(r_real)) < 0.5, r_real, r_flip).sum() for _ in range(2000)])
        rd[period] = {"real_total_R": round(float(r_real.sum()), 2), "random_median": round(float(np.median(totals)), 2),
                      "p": float((totals >= r_real.sum()).mean()), "mirror_total_R": round(float(r_flip.sum()), 2)}
    summary["part3_random_direction_primary"] = rd

    prim_disc = g_disc[g_disc["primary"]].iloc[0]
    prim_val = g_val[g_val["primary"]].iloc[0]
    verdict = "REJECTED"
    if prim_val["mean_R"] > 0 and prim_val["t"] > 2 and prim_disc["mean_R"] > 0 and rd["discovery"]["p"] < 0.05:
        verdict = "CONFIRMED"
    elif prim_val["mean_R"] > 0:
        verdict = "WATCH"
    summary["part3_primary"] = {"discovery": prim_disc.to_dict(), "validation": prim_val.to_dict(), "verdict": verdict}
    summary["part3_primary_exit_reasons"] = primary_df["reason"].value_counts().to_dict()
    log(f"part 3 done, primary verdict {verdict}")
    print(grid.to_string(), flush=True)

    # ================= PART 4: combination =================
    tr_early = early[["entry_time", "R"]].copy()
    tr_early["leg"] = "trend_early"
    tr_mr = primary_df[["entry_time", "R"]].copy()
    tr_mr["leg"] = "mean_reversion"
    combo = pd.concat([tr_early, tr_mr]).sort_values("entry_time")
    combo["period"] = period_of(combo["entry_time"])
    comb = {}
    for period in ("discovery", "validation"):
        c = combo[combo["period"] == period]
        week = c.set_index("entry_time").groupby([pd.Grouper(freq="W"), "leg"])["R"].sum().unstack(fill_value=0.0)
        corr = float(week.corr().iloc[0, 1]) if week.shape[1] == 2 else float("nan")
        comb[period] = {"trend_only": r_stats(c[c["leg"] == "trend_early"]["R"]),
                        "mr_only": r_stats(c[c["leg"] == "mean_reversion"]["R"]),
                        "combined": r_stats(c["R"]),
                        "weekly_corr": round(corr, 3)}
    summary["part4_combination"] = comb
    combo.to_csv(out_dir / "p4_combined_trades.csv", index=False)

    with open(out_dir / "summary.json", "w") as f:
        json.dump(summary, f, indent=2, default=str)
    log("all done")
    print(json.dumps(summary, indent=1, default=str), flush=True)


if __name__ == "__main__":
    main()
