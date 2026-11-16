"""
Step 8: final study on ALL the data, with a clean split for NEW ideas.

Data: merged file (range bars where available, 1 min bars for the gaps), 643 days.
DISCOVERY  : 2024-01-02 -> 2025-12-11 (489 days). ALL the searching is done here.
VALIDATION : 2025-12-12 -> 2026-11-13 (154 days). The new ideas (new filters, retest
             entry, candle-size ensemble) were never looked at on these days.

Grid on discovery = 12 signal variants (6 candle sizes x {market entry, retest entry})
x 602 exits x 1432 filter sets (53 filters: none, each alone, every pair).

FROZEN RULES (written before running, not changed after):
A) Data-driven candidates: a config qualifies if, on discovery,
     trades >= 100, t-stat >= 2.5, and mean R > 0 in EACH half-year
     (2024H1, 2024H2, 2025H1, 2025H2).
   Keep the best exit for each (signal variant, filter set), then the 20 best by t-stat.
B) Pre-specified candidates (answer direct questions):
     base shorts only, base both sides (5 min, market, box stop, 3R, fixed, flat 15:55),
     same with retest entry (30 min), ensemble of the 6 candle sizes (shorts / both),
     base shorts only + each NEW filter.
Then every frozen candidate is measured on validation. Nothing is re-chosen after.

Also: null test on discovery (is the best better than luck?) and PBO (CSCV) on
discovery for three families (how often does the in-sample winner lose out-of-sample?).

Outputs in results/study/.
Run:  python scripts/step08_study.py
"""
import json
import os
import time

import numpy as np
import pandas as pd

import _paths  # noqa: F401  (puts pre_open_box/ on sys.path)
import config
from pre_open.data.merge import load_combined_bars
from pre_open.pipeline import MarketData, Candidates
from pre_open.execution.exits import build_exit_grid, ExitConfig
from pre_open.features.filters import FILTER_NAMES
from pre_open.analysis.grid import (simulate_all_exits, build_filter_sets, filter_pass, filter_set_masks,
                                    masked_sums, t_stat_from_sums)
from pre_open.analysis.null_test import run_null_test
from pre_open.analysis.pbo import cscv_pbo
from pre_open.analysis.walk_forward import daily_stats

OUT_DIR = os.path.join(config.RESULTS_DIR, "study")
VARIANTS = []
for _tf in config.TIMEFRAMES_MIN:
    VARIANTS.append({"key": str(_tf) + "m_market", "tf": _tf, "mode": "market", "minutes": 0})
for _tf in config.TIMEFRAMES_MIN:
    VARIANTS.append({"key": str(_tf) + "m_retest30", "tf": _tf, "mode": "retest", "minutes": 30})

MIN_TRADES_D = 100
MIN_T_D = 2.5
N_DATA_DRIVEN = 20
HALF_YEARS = [("2024H1", "2024-01-01", "2024-06-30"), ("2024H2", "2024-07-01", "2024-12-31"),
              ("2025H1", "2025-01-01", "2025-06-30"), ("2025H2", "2025-07-01", "2025-12-11")]
PBO_BLOCKS = 10
NULL_RUNS = 200
BASE_EXIT = ExitConfig("box", 0.0, 3.0, "none", 0.0, 0.0, "15:55")
NEW_FILTERS = ["preopen_trend", "box_vs_on_mid", "daily_trend_sma20", "prev_close_strength", "news_0830",
               "no_news_0830", "gap_large", "gap_small", "on_range_small", "on_range_large"]


def set_index(set_names, filters):
    """Index of a filter set from a list of filter names (order does not matter)."""
    if len(filters) == 0:
        return set_names.index("none")
    if len(filters) == 1:
        return set_names.index(filters[0])
    a = FILTER_NAMES.index(filters[0])
    b = FILTER_NAMES.index(filters[1])
    if a < b:
        return set_names.index(filters[0] + " & " + filters[1])
    else:
        return set_names.index(filters[1] + " & " + filters[0])


def config_daily(pv, s, e, day_mask):
    """Daily R of one config on the selected days (0 = no trade), and the trade flags."""
    r = pv["sim"].r_actual[e, day_mask].astype(np.float64)
    traded = pv["masks"][s, day_mask] & ~np.isnan(r)
    return np.where(traded, r, 0.0), traded


def per_trade_stats(daily, traded):
    r = daily[traded]
    n = len(r)
    if n < 2:
        return {"trades": n, "mean_r": np.nan, "t_stat": np.nan, "total_r": float(r.sum()), "win_rate": np.nan}
    return {"trades": n, "mean_r": float(r.mean()), "t_stat": float(r.mean() / r.std(ddof=1) * np.sqrt(n)),
            "total_r": float(r.sum()), "win_rate": float((r > 0).mean())}


def main():
    clock = time.time()
    os.makedirs(OUT_DIR, exist_ok=True)
    market = MarketData(bars=load_combined_bars())
    days = market.trading_days()
    in_d = np.asarray(days <= pd.Timestamp(config.DISCOVERY_END))
    in_v = np.asarray(days >= pd.Timestamp(config.VALIDATION_START))
    print("Discovery:", days[in_d][0].date(), "->", days[in_d][-1].date(), "(" + str(in_d.sum()) + " days)")
    print("Validation:", days[in_v][0].date(), "->", days[in_v][-1].date(), "(" + str(in_v.sum()) + " days)")

    exits = build_exit_grid()
    exit_names = [e.name for e in exits]
    first, second, set_names = build_filter_sets()
    base_exit = exit_names.index(BASE_EXIT.name)
    print(str(len(VARIANTS)) + " variants x " + str(len(exits)) + " exits x " + str(len(set_names)) + " filter sets = "
          + format(len(VARIANTS) * len(exits) * len(set_names), ",") + " configs")

    half_masks = []
    for _, start, end in HALF_YEARS:
        half_masks.append(np.asarray((days >= pd.Timestamp(start)) & (days <= pd.Timestamp(end))))

    # ------------------------------------------------------------ simulate every variant once
    per_variant = {}
    for v in VARIANTS:
        t0 = time.time()
        cands = Candidates(market, v["tf"], days, v["mode"], v["minutes"])
        sim = simulate_all_exits(cands, exits, market)
        passed = filter_pass(cands.states.values, cands.direction, cands.has_trade)
        masks = filter_set_masks(passed, cands.has_trade, first, second)
        pv = {"cands": cands, "sim": sim, "masks": masks}
        sd = masked_sums(masks[:, in_d], sim.r_actual[:, in_d])
        mean_d, _, t_d = t_stat_from_sums(sd["count"], sd["sum"], sd["sumsq"])
        all_pos = np.ones(mean_d.shape, dtype=bool)
        block_means = []
        for hm in half_masks:
            sb = masked_sums(masks[:, hm], sim.r_actual[:, hm])
            with np.errstate(divide="ignore", invalid="ignore"):
                bm = sb["sum"] / sb["count"]
            block_means.append(bm)
            all_pos = all_pos & (sb["count"] > 0) & (bm > 0)
        sv = masked_sums(masks[:, in_v], sim.r_actual[:, in_v])
        mean_v, _, t_v = t_stat_from_sums(sv["count"], sv["sum"], sv["sumsq"])
        pv.update({"count_d": sd["count"], "mean_d": mean_d, "t_d": t_d, "all_pos": all_pos,
                   "block_means": block_means, "count_v": sv["count"], "mean_v": mean_v, "t_v": t_v})
        per_variant[v["key"]] = pv
        print("  " + v["key"] + ": " + str(int(cands.has_trade.sum())) + " trade days, " + str(round(time.time() - t0, 1)) + " s")

    # ------------------------------------------------------------ A) data-driven candidates (discovery only)
    rows = []
    for v in VARIANTS:
        pv = per_variant[v["key"]]
        ok = (pv["count_d"] >= MIN_TRADES_D) & (pv["t_d"] >= MIN_T_D) & pv["all_pos"]
        for s, e in zip(*np.nonzero(ok)):
            rows.append({"variant": v["key"], "set_id": int(s), "exit_id": int(e), "filters": set_names[s],
                         "exit": exit_names[e], "trades_d": int(pv["count_d"][s, e]),
                         "mean_r_d": float(pv["mean_d"][s, e]), "t_d": float(pv["t_d"][s, e]),
                         "h1_2024": float(pv["block_means"][0][s, e]), "h2_2024": float(pv["block_means"][1][s, e]),
                         "h1_2025": float(pv["block_means"][2][s, e]), "h2_2025": float(pv["block_means"][3][s, e])})
    qualified = pd.DataFrame(rows).sort_values("t_d", ascending=False)
    n_qualified = len(qualified)
    best_per_pair = qualified.drop_duplicates(subset=["variant", "set_id"], keep="first")
    data_driven = best_per_pair.head(N_DATA_DRIVEN)
    best_per_pair.head(300).to_csv(os.path.join(OUT_DIR, "discovery_qualified_top.csv"), index=False, float_format="%.4f")
    print("Configs passing the discovery rules: " + format(n_qualified, ",") + " ("
          + str(len(best_per_pair)) + " distinct variant + filter pairs)")

    # ------------------------------------------------------------ B) pre-specified candidates
    s_short = set_index(set_names, ["short_only"])
    s_none = set_index(set_names, [])
    frozen = []
    for _, row in data_driven.iterrows():
        frozen.append({"name": "data-driven: " + row["variant"] + " | " + row["filters"] + " | " + row["exit"],
                       "kind": "single", "variant": row["variant"], "set_id": int(row["set_id"]), "exit_id": int(row["exit_id"])})
    frozen.append({"name": "BASE shorts only (5m, box, 3R)", "kind": "single", "variant": "5m_market", "set_id": s_short, "exit_id": base_exit})
    frozen.append({"name": "base both sides (5m, box, 3R)", "kind": "single", "variant": "5m_market", "set_id": s_none, "exit_id": base_exit})
    frozen.append({"name": "retest 30 min, shorts only", "kind": "single", "variant": "5m_retest30", "set_id": s_short, "exit_id": base_exit})
    frozen.append({"name": "ensemble 6 candle sizes, shorts only", "kind": "ensemble",
                   "variants": [v["key"] for v in VARIANTS if v["mode"] == "market"], "set_id": s_short, "exit_id": base_exit})
    frozen.append({"name": "ensemble 6 candle sizes, both sides", "kind": "ensemble",
                   "variants": [v["key"] for v in VARIANTS if v["mode"] == "market"], "set_id": s_none, "exit_id": base_exit})
    for f in NEW_FILTERS:
        frozen.append({"name": "base shorts + NEW " + f, "kind": "single", "variant": "5m_market",
                       "set_id": set_index(set_names, ["short_only", f]), "exit_id": base_exit})
    with open(os.path.join(OUT_DIR, "frozen_candidates.json"), "w") as fh:
        json.dump({"frozen_at": time.strftime("%Y-%m-%dT%H:%M:%S"), "rules": __doc__, "candidates": frozen}, fh, indent=1)
    print("Frozen " + str(len(frozen)) + " candidates (saved before any validation result is printed).")

    # ------------------------------------------------------------ validation of the frozen list
    out = []
    for c in frozen:
        if c["kind"] == "single":
            pv = per_variant[c["variant"]]
            d_daily, d_tr = config_daily(pv, c["set_id"], c["exit_id"], in_d)
            v_daily, v_tr = config_daily(pv, c["set_id"], c["exit_id"], in_v)
        else:
            d_parts = [config_daily(per_variant[k], c["set_id"], c["exit_id"], in_d) for k in c["variants"]]
            v_parts = [config_daily(per_variant[k], c["set_id"], c["exit_id"], in_v) for k in c["variants"]]
            d_daily = np.mean([p[0] for p in d_parts], axis=0)
            v_daily = np.mean([p[0] for p in v_parts], axis=0)
            d_tr = np.any([p[1] for p in d_parts], axis=0)
            v_tr = np.any([p[1] for p in v_parts], axis=0)
        sd = per_trade_stats(d_daily, d_tr)
        sv = per_trade_stats(v_daily, v_tr)
        dd = daily_stats(d_daily, days[in_d])
        vd = daily_stats(v_daily, days[in_v])
        out.append({"candidate": c["name"],
                    "D trades": sd["trades"], "D mean R": sd["mean_r"], "D t": sd["t_stat"], "D total R": dd["total_r"],
                    "D t daily": dd["t_stat_daily"],
                    "V trades": sv["trades"], "V mean R": sv["mean_r"], "V t": sv["t_stat"], "V total R": vd["total_r"],
                    "V t daily": vd["t_stat_daily"], "V max DD": vd["max_drawdown_r"]})
    validation = pd.DataFrame(out)
    validation.to_csv(os.path.join(OUT_DIR, "validation.csv"), index=False, float_format="%.4f")

    # ------------------------------------------------------------ whole grid: does discovery rank predict validation?
    t_d_all = []
    t_v_all = []
    for v in VARIANTS:
        pv = per_variant[v["key"]]
        keep = (pv["count_d"] >= MIN_TRADES_D) & (pv["count_v"] >= 15) & np.isfinite(pv["t_d"]) & np.isfinite(pv["t_v"])
        t_d_all.append(pv["t_d"][keep])
        t_v_all.append(pv["t_v"][keep])
    t_d_all = np.concatenate(t_d_all)
    t_v_all = np.concatenate(t_v_all)
    order = np.argsort(-t_d_all)
    rank_corr = float(np.corrcoef(pd.Series(t_d_all).rank().values, pd.Series(t_v_all).rank().values)[0, 1])
    grid_rows = [{"group": "all configs", "configs": len(t_d_all), "median D t": float(np.median(t_d_all)),
                  "median V t": float(np.median(t_v_all)), "share V t > 0": float(np.mean(t_v_all > 0))}]
    for n in [10, 100, 1000, 10000, 100000]:
        sel = order[:n]
        grid_rows.append({"group": "discovery top " + format(n, ","), "configs": n, "median D t": float(np.median(t_d_all[sel])),
                          "median V t": float(np.median(t_v_all[sel])), "share V t > 0": float(np.mean(t_v_all[sel] > 0))})
    grid_table = pd.DataFrame(grid_rows)
    grid_table.to_csv(os.path.join(OUT_DIR, "grid_discovery_to_validation.csv"), index=False, float_format="%.4f")

    # ------------------------------------------------------------ null test on discovery
    per_tf = []
    for v in VARIANTS:
        pv = per_variant[v["key"]]
        per_tf.append({"r_actual": pv["sim"].r_actual[:, in_d], "r_mirror": pv["sim"].r_mirror[:, in_d],
                       "states": pv["cands"].states.values[in_d], "direction": pv["cands"].direction[in_d],
                       "has_trade": pv["cands"].has_trade[in_d]})
    print("Null test on discovery (" + str(NULL_RUNS) + " runs)...")
    real, runs = run_null_test(per_tf, first, second, MIN_TRADES_D, NULL_RUNS, config.RANDOM_SEED, progress=False)
    runs = pd.DataFrame(runs)
    null_rows = []
    for key in ["t_rank_1", "t_rank_10", "t_rank_100", "t_rank_1000", "count_t_above_3"]:
        null_rows.append({"statistic": key, "real": real[key], "null_median": float(runs[key].median()),
                          "null_95pct": float(runs[key].quantile(0.95)),
                          "p_value": float((1 + (runs[key] >= real[key]).sum()) / (1 + len(runs)))})
    null_table = pd.DataFrame(null_rows)
    null_table.to_csv(os.path.join(OUT_DIR, "null_discovery.csv"), index=False, float_format="%.4f")

    # ------------------------------------------------------------ PBO on discovery
    d_index = np.nonzero(in_d)[0]
    blocks = np.array_split(d_index, PBO_BLOCKS)
    families = {
        "exits x candle sizes x entries, shorts only": [s_short],
        "exits x candle sizes x entries, both sides": [s_none],
        "filters (short_only + any 1 filter) x exits x candle sizes x entries":
            [s_short] + [set_index(set_names, ["short_only", f]) for f in FILTER_NAMES if f != "short_only"],
    }
    pbo_rows = []
    for fam_name, sets in families.items():
        bc, bs, bq = [], [], []
        for v in VARIANTS:
            pv = per_variant[v["key"]]
            cs, ss, qs = [], [], []
            for blk in blocks:
                sb = masked_sums(pv["masks"][sets][:, blk], pv["sim"].r_actual[:, blk])
                cs.append(sb["count"].ravel())
                ss.append(sb["sum"].ravel())
                qs.append(sb["sumsq"].ravel())
            bc.append(np.stack(cs, axis=1))
            bs.append(np.stack(ss, axis=1))
            bq.append(np.stack(qs, axis=1))
        res = cscv_pbo(np.concatenate(bc).astype(np.float64), np.concatenate(bs).astype(np.float64),
                       np.concatenate(bq).astype(np.float64), MIN_TRADES_D / 2)
        res["family"] = fam_name
        pbo_rows.append(res)
    pbo_table = pd.DataFrame(pbo_rows)[["family", "configs", "splits", "pbo", "median_oos_rank_of_best",
                                        "median_is_t_of_best", "median_oos_t_of_best", "median_oos_t_of_all"]]
    pbo_table.to_csv(os.path.join(OUT_DIR, "pbo.csv"), index=False, float_format="%.4f")

    # ------------------------------------------------------------ print
    pd.set_option("display.width", 250)
    pd.set_option("display.max_colwidth", 95)
    print("")
    print("NULL TEST (discovery):")
    print(null_table.round(3).to_string(index=False))
    print("")
    print("PBO (discovery, " + str(PBO_BLOCKS) + " blocks):")
    print(pbo_table.round(3).to_string(index=False))
    print("")
    print("WHOLE GRID, discovery -> validation (rank correlation " + str(round(rank_corr, 3)) + "):")
    print(grid_table.round(3).to_string(index=False))
    print("")
    print("FROZEN CANDIDATES on validation:")
    print(validation.round(3).to_string(index=False))
    with open(os.path.join(OUT_DIR, "summary.json"), "w") as fh:
        json.dump({"rank_corr_d_to_v": rank_corr, "n_qualified": n_qualified,
                   "n_pairs_qualified": int(len(best_per_pair)), "seconds": time.time() - clock}, fh, indent=1)
    print("time", round(time.time() - clock, 1), "s")


if __name__ == "__main__":
    main()
