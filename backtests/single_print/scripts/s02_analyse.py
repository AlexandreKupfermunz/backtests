"""
Step 2: analysis of the fills and report.

Questions:
  A. Do the single print levels do better than placebo levels?
  B. Which level matters (HIGH / LOW / MID / POC / IMB), in which direction?
  C. Which exit (fixed TP/SL, SP size, ATR, trailing)?
  D. Memory: after how many sessions does an SP stop telling anything?
  E. Chaining levels (e.g. short at the POC, target the MID).

Everything is first measured on DISCOVERY. The selection rule is
written below (SELECTION_RULE) before seeing the results.
The chosen settings are then measured ONCE on VALIDATION.

    python scripts/s02_analyse.py
"""
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import config as cfg                                     # noqa: E402
from lib import exits                                     # noqa: E402
from lib.stats import summary, blocks_positive            # noqa: E402

COMM_TICKS = cfg.COMMISSION_RT / cfg.TICK_VALUE
SLIP = cfg.STOP_SLIPPAGE_TICKS

# Rule written before the results
SELECTION_RULE = {
    "min_trades": 200,          # in discovery
    "min_t": 2.5,               # t journalier
    "min_blocks_positive": 3,   # out of 4 time blocks of the discovery
    "must_beat_placebo": True,  # real mean > placebo mean, same cell, same exit
    "max_selected": 10,
}

AGE_BINS = [0, 1, 3, 7, 15, 30, 10_000]
AGE_LABELS = ["1", "2-3", "4-7", "8-15", "16-30", "31+"]
SIZE_BINS = [0, 8, 16, 32, 64, 128, 100_000]
SIZE_LABELS = ["4-8", "9-16", "17-32", "33-64", "65-128", "129+"]


def load():
    out = cfg.RESULTS_DIR
    ev = pd.read_parquet(out / "events.parquet")
    pz = np.load(out / "paths.npz")
    paths = {k: pz[k] for k in pz.files}
    paths["horizons"] = [int(x) for x in paths["horizons"]]
    return ev, paths


def subset_paths(paths, mask):
    sub = {}
    n = len(mask)
    for k, v in paths.items():
        if isinstance(v, np.ndarray) and v.ndim >= 1 and v.shape[0] == n:
            sub[k] = v[mask]
        else:
            sub[k] = v
    return sub


def net_for(cfg_exit, ev, paths):
    """Net result (ticks, after commission) of each fill for one exit."""
    if cfg_exit["unit"].startswith("trail"):
        c = cfg_exit["col"]
        gross = paths["trail"][:, c].astype(float)
    else:
        tp, sl = exits.tp_sl_ticks(cfg_exit, ev)
        gross = exits.evaluate_tp_sl(tp, sl, cfg_exit["hold"], paths, SLIP)
    return gross - COMM_TICKS


def all_exit_configs():
    out = []
    for c in exits.tp_sl_configs():
        d = dict(c)
        d["name"] = exits.config_name(c)
        out.append(d)
    for i, c in enumerate(exits.TRAILING_CONFIGS):
        out.append({"unit": "trail_" + c["unit"], "col": i, "name": exits.trailing_name(c)})
    return out


REFERENCE_EXITS = [
    {"unit": "ticks", "tp": 8, "sl": 8, "hold": "end", "name": "TP8/SL8"},
    {"unit": "ticks", "tp": 16, "sl": 16, "hold": "end", "name": "TP16/SL16"},
    {"unit": "ticks", "tp": 30, "sl": 30, "hold": "end", "name": "TP30/SL30"},
    {"unit": "ticks", "tp": 60, "sl": 60, "hold": "end", "name": "TP60/SL60"},
]


def fmt(x, nd=2):
    if x is None or (isinstance(x, float) and not np.isfinite(x)):
        return "-"
    return ("%." + str(nd) + "f") % x


def table_md(df):
    cols = list(df.columns)
    lines = ["| " + " | ".join(str(c) for c in cols) + " |",
             "|" + "|".join(["---"] * len(cols)) + "|"]
    for row in df.itertuples(index=False):
        cells = []
        for v in row:
            if isinstance(v, float):
                cells.append(fmt(v))
            else:
                cells.append(str(v))
        lines.append("| " + " | ".join(cells) + " |")
    return "\n".join(lines)


def compare_groups(ev, paths, group_cols, exit_cfgs, split="discovery"):
    """For each group and each reference exit: real vs placebo."""
    m = (ev["split"] == split).to_numpy()
    e = ev[m].reset_index(drop=True)
    p = subset_paths(paths, m)
    rows = []
    for ex in exit_cfgs:
        net = net_for(ex, e, p)
        e2 = e.assign(net=net)
        for key, g in e2.groupby(group_cols, observed=True):
            if not isinstance(key, tuple):
                key = (key,)
            real = g[~g["is_placebo"]]
            plac = g[g["is_placebo"]]
            sr = summary(real["net"], real["session"])
            sp_ = summary(plac["net"], plac["session"])
            row = {}
            for c, k in zip(group_cols, key):
                row[c] = k
            row["exit"] = ex["name"]
            row["n_real"] = sr["n"]
            row["mean_real"] = sr["mean"]
            row["win_real"] = sr["win"]
            row["t_real"] = sr["t"]
            row["mean_placebo"] = sp_["mean"]
            row["real_minus_placebo"] = sr["mean"] - sp_["mean"]
            rows.append(row)
    return pd.DataFrame(rows)


def grid_search(ev, paths, split="discovery"):
    """All exits x cells (level, direction). Real and placebo."""
    m = (ev["split"] == split).to_numpy()
    e = ev[m].reset_index(drop=True)
    p = subset_paths(paths, m)
    cell_keys = e["level"].astype(str) + "|" + e["approach"].astype(str)
    rows = []
    configs = all_exit_configs()
    for ci, ex in enumerate(configs):
        net = net_for(ex, e, p)
        df = pd.DataFrame({"net": net, "cell": cell_keys, "placebo": e["is_placebo"].to_numpy(),
                           "session": e["session"].to_numpy(), "s_idx": e["s_idx"].to_numpy()})
        for (cell, plac), g in df.groupby(["cell", "placebo"]):
            s = summary(g["net"], g["session"])
            row = {"cell": cell, "placebo": bool(plac), "exit": ex["name"], "n": s["n"],
                   "mean": s["mean"], "win": s["win"], "t": s["t"]}
            if not plac:
                row["blocks_pos"] = blocks_positive(g["net"], g["s_idx"])
            rows.append(row)
    res = pd.DataFrame(rows)
    real = res[~res["placebo"]].drop(columns=["placebo"])
    plac = res[res["placebo"]][["cell", "exit", "mean", "t", "n"]].rename(
        columns={"mean": "mean_placebo", "t": "t_placebo", "n": "n_placebo"})
    return real.merge(plac, on=["cell", "exit"], how="left"), configs


def select(grid):
    r = SELECTION_RULE
    ok = (grid["n"] >= r["min_trades"]) & (grid["t"] >= r["min_t"]) & (grid["blocks_pos"] >= r["min_blocks_positive"])
    if r["must_beat_placebo"]:
        ok = ok & (grid["mean"] > grid["mean_placebo"])
    sel = grid[ok].sort_values("t", ascending=False).head(r["max_selected"])
    return sel


def validate(sel, ev, paths, configs):
    m = (ev["split"] == "validation").to_numpy()
    e = ev[m].reset_index(drop=True)
    p = subset_paths(paths, m)
    by_name = {c["name"]: c for c in configs}
    cell_keys = (e["level"].astype(str) + "|" + e["approach"].astype(str)).to_numpy()
    rows = []
    for r in sel.itertuples(index=False):
        ex = by_name[r.exit]
        net = net_for(ex, e, p)
        mk = (cell_keys == r.cell) & (~e["is_placebo"].to_numpy())
        s = summary(net[mk], e["session"].to_numpy()[mk])
        mp = (cell_keys == r.cell) & (e["is_placebo"].to_numpy())
        sp_ = summary(net[mp], e["session"].to_numpy()[mp])
        rows.append({"cell": r.cell, "exit": r.exit, "disc_mean": r.mean, "disc_t": r.t,
                     "val_n": s["n"], "val_mean": s["mean"], "val_t": s["t"],
                     "val_placebo_mean": sp_["mean"]})
    return pd.DataFrame(rows)


def level_to_level(ev, paths, split="discovery"):
    """
    Target = another level of the same SP (in the trade direction).
    SL = 8 / 16 / 30 ticks, or just behind the edge of the zone (+4 ticks).
    Split by direction of the SP and position of the POC compared with the MID.
    """
    m = (ev["split"] == split).to_numpy()
    e = ev[m].reset_index(drop=True)
    p = subset_paths(paths, m)
    rows = []
    levels = ["HIGH", "LOW", "MID", "POC", "IMB"]
    side = e["side"].to_numpy()
    # placebos are shifted but have the same shape: only distances matter
    for tgt in levels:
        # signed distance between the entry level and the target, in the trade direction
        entry_lvl = np.zeros(len(e))
        for name in levels:
            mk = (e["level"] == name).to_numpy()
            entry_lvl[mk] = e[name].to_numpy()[mk]
        dist = side * (e[tgt].to_numpy() - entry_lvl)
        valid_tgt = (dist >= 4) & (e[tgt].to_numpy() >= 0)
        tp = np.where(valid_tgt, dist, np.nan)
        # SL behind the edge of the zone, on the side opposite to the target
        edge = np.where(side == 1, e["LOW"].to_numpy(), e["HIGH"].to_numpy())
        sl_edge = side * (entry_lvl - edge) + 4
        sl_options = {"sl8": np.full(len(e), 8.0), "sl16": np.full(len(e), 16.0),
                      "sl30": np.full(len(e), 30.0), "sl_edge+4": np.maximum(sl_edge, 4.0)}
        for sl_name, sl in sl_options.items():
            gross = exits.evaluate_tp_sl(tp, sl, "end", p, SLIP)
            net = gross - COMM_TICKS
            df = pd.DataFrame({"net": net, "level": e["level"], "approach": e["approach"],
                               "sp_dir": e["direction"], "poc_vs_mid": e["poc_vs_mid"],
                               "placebo": e["is_placebo"], "session": e["session"]})
            df = df[np.isfinite(df["net"])]
            for key, g in df.groupby(["level", "approach", "sp_dir", "poc_vs_mid"]):
                real = g[~g["placebo"]]
                plac = g[g["placebo"]]
                if len(real) < 20:
                    continue
                sr = summary(real["net"], real["session"])
                sp_ = summary(plac["net"], plac["session"])
                rows.append({"entry": key[0], "target": tgt, "sl": sl_name, "approach": key[1],
                             "sp_dir": key[2], "poc_vs_mid": key[3], "n": sr["n"],
                             "mean": sr["mean"], "win": sr["win"], "t": sr["t"],
                             "mean_placebo": sp_["mean"]})
    return pd.DataFrame(rows)


def main():
    out = cfg.RESULTS_DIR
    ev, paths = load()
    if not cfg.COMPUTE_HOLDOUT:
        keep = (ev["split"] != "holdout").to_numpy()
        ev = ev[keep].reset_index(drop=True)
        paths = subset_paths(paths, keep)

    ev["age_bin"] = pd.cut(ev["age"], AGE_BINS, labels=AGE_LABELS, right=True)
    ev["size_bin"] = pd.cut(ev["size_ticks"], SIZE_BINS, labels=SIZE_LABELS, right=True)
    fill_bin = np.full(len(ev), "3e+", dtype=object)
    fill_bin[(ev["fill_no"] == 1).to_numpy()] = "2e"
    fill_bin[(ev["fill_no"] == 0).to_numpy()] = "1er trade"
    ev["fill_bin"] = fill_bin
    size_atr = ev["size_ticks"] / ev["atrd_ticks"]
    ev["size_atr_bin"] = pd.qcut(size_atr, 4, labels=["Q1 petite", "Q2", "Q3", "Q4 grande"], duplicates="drop")
    dir_label = np.full(len(ev), "neutre", dtype=object)
    dir_label[(ev["direction"] == 1).to_numpy()] = "bullish SP"
    dir_label[(ev["direction"] == -1).to_numpy()] = "bearish SP"
    ev["dir_label"] = dir_label

    sp = pd.read_csv(out / "sp_table.csv")
    rep = []
    rep.append("# NQ single prints: results\n")
    rep.append("Costs included: 1 tick on stops and market exits, 0 on touched limits, "
               "commission %.2f $ (= %.2f tick). Results in **net ticks per trade**." % (cfg.COMMISSION_RT, COMM_TICKS))
    rep.append("Placebo = the same SPs shifted by %d to %d ticks at random (%d copies). "
               "If the SPs have an effect, the real ones must beat the placebo.\n"
               % (cfg.PLACEBO_MIN_SHIFT_TICKS, cfg.PLACEBO_MAX_SHIFT_TICKS, cfg.PLACEBO_COPIES))

    # 0. vue d'ensemble
    real = ev[~ev["is_placebo"]]
    rep.append("## 0. Vue d'ensemble\n")
    rep.append("- %d single prints, median size %d ticks, %.2f per session" %
               (len(sp), int(sp["size_ticks"].median()), len(sp) / max(sp["created_idx"].max() + 1, 1)))
    rep.append("- %d real fills (discovery: %d, validation: %d)" %
               (len(real), int((real["split"] == "discovery").sum()), int((real["split"] == "validation").sum())))
    share_miss = float((real["miss_no"] > 0).mean())
    rep.append("- %.0f %% of the fills come after at least one touch without fill on this level\n" % (100 * share_miss))

    # A/B. levels, side, direction of the SP
    ref = REFERENCE_EXITS
    t1 = compare_groups(ev, paths, ["level", "approach"], ref)
    t1.to_csv(out / "A_level_approach.csv", index=False)
    rep.append("## A. Per level and per direction (discovery)\n")
    rep.append("from_above = price comes down to the level -> long ; from_below = it goes up -> short.\n")
    rep.append(table_md(t1[t1["exit"] == "TP16/SL16"].drop(columns=["exit"])))
    rep.append("")
    rep.append(table_md(t1[t1["exit"] == "TP60/SL60"].drop(columns=["exit"])))
    rep.append("")

    t2 = compare_groups(ev, paths, ["level", "approach", "dir_label"], ref)
    t2.to_csv(out / "B_level_approach_direction.csv", index=False)
    rep.append("## B. With the direction of the SP (TP30/SL30, discovery)\n")
    rep.append(table_md(t2[t2["exit"] == "TP30/SL30"].drop(columns=["exit"])))
    rep.append("")

    # D. memory
    t3 = compare_groups(ev, paths, ["age_bin"], ref)
    t3.to_csv(out / "D_age.csv", index=False)
    rep.append("## D. Memory: age of the SP in sessions (all levels, discovery)\n")
    rep.append("If an old SP tells nothing anymore, real_minus_placebo should go to 0 with age.\n")
    rep.append(table_md(t3[t3["exit"] == "TP30/SL30"].drop(columns=["exit"])))
    rep.append("")
    t3b = compare_groups(ev, paths, ["age_bin", "level"], [ref[2]])
    t3b.to_csv(out / "D_age_level.csv", index=False)

    t4 = compare_groups(ev, paths, ["fill_bin"], [ref[2]])
    t5 = compare_groups(ev, paths, ["traversed"], [ref[2]])
    t6 = compare_groups(ev, paths, ["size_bin"], [ref[2]])
    t7 = compare_groups(ev, paths, ["size_atr_bin"], [ref[2]])
    t8 = compare_groups(ev, paths, ["hour_ny"], [ref[2]])
    for name, t in [("D_fill_no", t4), ("D_traversed", t5), ("E_size", t6), ("E_size_atr", t7), ("E_hour", t8)]:
        t.to_csv(out / (name + ".csv"), index=False)
    rep.append("### Number of the trade on this level (TP30/SL30)\n")
    rep.append(table_md(t4.drop(columns=["exit"])))
    rep.append("\n### Was the zone already fully crossed before the trade? (TP30/SL30)\n")
    rep.append(table_md(t5.drop(columns=["exit"])))
    rep.append("\n## E. Size of the SP (TP30/SL30)\n")
    rep.append(table_md(t6.drop(columns=["exit"])))
    rep.append("\n### Size / daily ATR (quartiles)\n")
    rep.append(table_md(t7.drop(columns=["exit"])))
    rep.append("\n### Entry hour (New York)\n")
    rep.append(table_md(t8.drop(columns=["exit"])))
    rep.append("")

    # C. grille de sorties
    print("grille de sorties...")
    grid, configs = grid_search(ev, paths)
    grid.to_csv(out / "C_grid_discovery.csv.gz", index=False)
    n_t2_real = int((grid["t"] > 2).sum())
    n_t2_plac = int((grid["t_placebo"] > 2).sum())
    rep.append("## C. Exit grid (discovery)\n")
    rep.append("- %d settings (level cell x direction, exit)." % len(grid))
    rep.append("- Settings with t > 2: **real %d**, **placebo %d**. "
               "If they are close, what we find comes from the luck of the search, not from the SPs." % (n_t2_real, n_t2_plac))
    best = grid[grid["n"] >= 100].sort_values("t", ascending=False).head(20)
    rep.append("\nThe 20 best (at least 100 trades):\n")
    rep.append(table_md(best[["cell", "exit", "n", "mean", "win", "t", "blocks_pos", "mean_placebo", "t_placebo"]]))
    rep.append("")

    # selection and validation
    sel = select(grid)
    sel.to_csv(out / "selection.csv", index=False)
    with open(out / "selection_rule.json", "w") as f:
        json.dump(SELECTION_RULE, f, indent=2)
    rep.append("## Selection and validation\n")
    rep.append("Rule (written before): %s\n" % json.dumps(SELECTION_RULE))
    if len(sel) == 0:
        rep.append("**No setting passes the rule.** Nothing to validate.\n")
    else:
        val = validate(sel, ev, paths, configs)
        val.to_csv(out / "validation.csv", index=False)
        rep.append(table_md(val))
        rep.append("")

    # E bis. chaining levels
    print("level -> level...")
    l2l = level_to_level(ev, paths)
    l2l.to_csv(out / "F_level_to_level.csv", index=False)
    rep.append("## F. Level to level (discovery)\n")
    rep.append("Your example: bearish SP (sp_dir = -1), price goes up into it (from_below), "
               "POC above the MID (poc_vs_mid = 1), short at the POC, target the MID.\n")
    ex_mask = ((l2l["entry"] == "POC") & (l2l["target"] == "MID") & (l2l["approach"] == "from_below")
               & (l2l["sp_dir"] == -1) & (l2l["poc_vs_mid"] == 1))
    rep.append(table_md(l2l[ex_mask]))
    rep.append("\nAll combinations with at least 100 trades, sorted by t:\n")
    rep.append(table_md(l2l[l2l["n"] >= 100].sort_values("t", ascending=False).head(25)))
    rep.append("")

    (out / "report_single_prints.md").write_text("\n".join(rep), encoding="utf-8")
    print("rapport :", out / "report_single_prints.md")


if __name__ == "__main__":
    main()
