"""
Builds results/multi_report.html (and PNG copies in results/multi/figures/) from the CSV files of tests 0-4.
Run after m01 ... m07.
"""
import base64
import io
import json
import os

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.colors import LinearSegmentedColormap, TwoSlopeNorm
import numpy as np
import pandas as pd

import _paths  # noqa: F401
from pre_open.multi import design

RES = os.path.join(_paths.PROJECT_DIR, "results")
OUT = os.path.join(RES, "multi")
FIG = os.path.join(OUT, "figures")
BLUE = "#2a78d6"
RED = "#e34948"
MID = "#f0efec"
INK = "#0b0b0b"
INK_2 = "#52514e"
SURFACE = "#fcfcfb"
CMAP = LinearSegmentedColormap.from_list("div", [RED, MID, BLUE])
LIMIT = 0.3


def save(fig, name):
    os.makedirs(FIG, exist_ok=True)
    fig.savefig(os.path.join(FIG, name + ".png"), dpi=130, bbox_inches="tight", facecolor=SURFACE)
    buf = io.BytesIO()
    fig.savefig(buf, format="png", dpi=130, bbox_inches="tight", facecolor=SURFACE)
    plt.close(fig)
    return '<img alt="' + name + '" src="data:image/png;base64,' + base64.b64encode(buf.getvalue()).decode() + '"/>'


def heat_panel(ax, mat, title, chosen=None):
    ax.imshow(np.clip(mat, -LIMIT, LIMIT), cmap=CMAP, norm=TwoSlopeNorm(vmin=-LIMIT, vcenter=0.0, vmax=LIMIT),
              aspect="auto")
    for i in range(mat.shape[0]):
        for j in range(mat.shape[1]):
            if np.isfinite(mat[i, j]):
                ax.text(j, i, "{:+.2f}".format(mat[i, j]).replace("+0.", "+.").replace("-0.", "-."),
                        ha="center", va="center", fontsize=6.5, color=INK)
    if chosen is not None:
        ax.add_patch(plt.Rectangle((chosen[1] - 0.5, chosen[0] - 0.5), 1, 1, fill=False, lw=1.6, ec=INK))
    ax.set_xticks(range(len(design.TARGET_LABELS)))
    ax.set_xticklabels(design.TARGET_LABELS, fontsize=7.5, color=INK_2)
    ax.set_yticks(range(len(design.TIMEFRAMES)))
    ax.set_yticklabels([str(x) + " min" for x in design.TIMEFRAMES], fontsize=7.5, color=INK_2)
    ax.set_xlabel("Target (R)", fontsize=8, color=INK_2)
    ax.set_title(title, fontsize=9, color=INK)
    for side in ["top", "right", "left", "bottom"]:
        ax.spines[side].set_visible(False)


def config_matrix(cfg, market, session, side, stop, flat):
    sub = cfg[(cfg["market"] == market) & (cfg["session"] == session) & (cfg["side"] == side)
              & (cfg["stop"] == stop) & (cfg["flat"] == flat)]
    mat = np.full((len(design.TIMEFRAMES), len(design.TARGET_LABELS)), np.nan)
    for _, row in sub.iterrows():
        if row["trades"] >= design.MIN_TRADES_CONFIG:
            i = design.TIMEFRAMES.index(int(row["tf"]))
            j = design.TARGET_LABELS.index(str(row["target"]))
            mat[i, j] = row["mean R"]
    return mat


def table(df, fmt=None):
    if fmt is None:
        fmt = "{:.3f}"
    return df.to_html(index=False, float_format=lambda x: fmt.format(x), na_rep="", border=0, classes="t")


def main():
    cfg = pd.read_csv(os.path.join(OUT, "grid_configs.csv"), dtype={"target": str})
    cells = pd.read_csv(os.path.join(OUT, "cells_discovery.csv"))
    val = pd.read_csv(os.path.join(OUT, "cells_validation.csv"))
    tr = pd.read_csv(os.path.join(OUT, "transfer.csv"))
    tz = pd.read_csv(os.path.join(OUT, "test0_timezones.csv"))
    s0 = pd.read_csv(os.path.join(OUT, "test0_sessions.csv"))
    with open(os.path.join(OUT, "test0_summary.json")) as fh:
        summ = json.load(fh)
    with open(os.path.join(OUT, "preregistration.json")) as fh:
        prereg = json.load(fh)

    # ---- heatmaps: box stop, both sides x both flats, one figure per market x session
    heat = []
    for (market, session), grp in cells.groupby(["market", "session"], sort=False):
        fig, axes = plt.subplots(1, 4, figsize=(19, 3.4))
        k = 0
        for side in design.SIDES:
            c = grp[grp["side"] == side].iloc[0]
            for flat in design.FLATS:
                mat = config_matrix(cfg, market, session, side, "box", flat)
                chosen = None
                if c.get("chosen flat") == flat:
                    chosen = (design.TIMEFRAMES.index(int(c["chosen tf"])),
                              design.TARGET_LABELS.index(str(c["chosen target"]).replace(".0", "")
                                                         if str(c["chosen target"]) not in design.TARGET_LABELS
                                                         else str(c["chosen target"])))
                heat_panel(axes[k], mat, side + "s, exit " + ("end of session" if flat == "session" else "short"),
                           chosen)
                k += 1
        fig.suptitle(market + " | " + session + " : mean R per trade, box stop, DISCOVERY (frame = chosen setting)",
                     fontsize=10, color=INK, x=0.01, ha="left")
        heat.append("<h3>" + market + " | " + session + "</h3>" + save(fig, "heat_box_" + market + "_" + session))

    # ---- all stops for the cells that only fail rule 3
    near = cells[cells[["rule1 trades", "rule2 share box", "rule4 drift fade", "rule5 blocks"]].all(axis=1)]
    stops_html = []
    for _, c in near.iterrows():
        fig, axes = plt.subplots(1, 6, figsize=(27, 3.4))
        for k, stop in enumerate(design.STOPS):
            mat = config_matrix(cfg, c["market"], c["session"], c["side"], stop, c["chosen flat"])
            heat_panel(axes[k], mat, design.STOP_LABELS[stop])
        fig.suptitle(c["cell"] + " : mean R, the 6 stops, exit " + c["chosen flat"] + ", DISCOVERY",
                     fontsize=10, color=INK, x=0.01, ha="left")
        stops_html.append("<h3>" + c["cell"] + "</h3>" + save(fig, "heat_stops_" + c["cell"].replace("|", "_")))

    tz_view = tz[["file", "detected zone", "18:00 NY share | Europe/Brussels", "18:00 NY share | America/New_York",
                  "mismatch weeks | Europe/Brussels", "mismatch weeks | America/New_York"]].copy()
    tz_view.columns = ["file", "detected zone", "18:00 NY reopen if Brussels", "18:00 NY reopen if New York",
                       "mismatch weeks if Brussels", "mismatch weeks if New York"]
    s0_view = s0[["market", "session", "days kept", "median box ticks", "open volume jump (median after/before)",
                  "max jump ticks", "dropped"]].copy()
    s0_view.columns = ["market", "open", "days kept", "median box (ticks)", "volume jump at the open",
                       "biggest jump (ticks)", "days removed"]
    tr_view = tr[["market", "rule", "side", "trades", "mean R", "t", "1st half mean R", "2nd half mean R",
                  "drift mean R (same side, same time)", "beats drift", "verdict"]].copy()
    tr_view.columns = ["market", "rule", "side", "trades", "mean R", "t", "1st half", "2nd half",
                       "drift", "beats drift", "verdict"]
    c_view = cells[["cell", "share box configs > 0", "configs t > 2", "luck configs t > 2 (95 %)", "p count",
                    "p count BH", "best t", "p best", "PBO", "chosen", "check trades", "check mean R", "check t",
                    "drift mean R", "fade mean R", "blocks positive", "retained (discovery)"]].copy()
    c_view.columns = ["cell", "share box stop > 0", "settings t>2", "chance t>2 (95 %)", "p count", "p BH (38)",
                      "best t", "p best", "PBO", "chosen setting", "trades", "mean R", "t", "drift",
                      "fade", "blocks > 0 (of 4)", "retained"]
    rules = cells[["cell", "rule1 trades", "rule2 share box", "rule3 luck BH", "rule4 drift fade", "rule5 blocks"]].copy()
    rules.columns = ["cell", "1. >= 100 trades", "2. >= 70 % box stop > 0", "3. beats chance (BH)",
                     "4. beats drift and fade", "5. >= 3 blocks of 4"]
    pl = cells[["cell", "placebo +90 mean R", "placebo +90 t", "placebo +210 mean R", "placebo +210 t",
                "box 15 min mean R", "box 60 min mean R"]].copy()
    pl.columns = ["case", "placebo +90 min R", "t", "placebo +210 min R", "t ", "box 15 min R", "box 60 min R"]
    v_view = val[["cell", "setting (frozen on discovery)", "discovery mean R", "discovery t", "validation trades",
                  "validation mean R", "validation t", "validation max DD R", "verdict"]].copy()
    v_view.columns = ["cell", "frozen setting", "discovery R", "discovery t", "validation trades", "validation R",
                      "validation t", "validation max DD", "verdict"]

    short_tables = ""
    p_tr = os.path.join(OUT, "short_markets_transfer.csv")
    p_ce = os.path.join(OUT, "short_markets_cells.csv")
    if os.path.exists(p_tr) and os.path.exists(p_ce):
        st = pd.read_csv(p_tr)[["market", "rule", "side", "first day", "trades", "mean R", "t", "drift mean R",
                                "median risk ticks", "verdict"]]
        sc = pd.read_csv(p_ce)[["market", "session", "side", "days", "median box ticks",
                                "evaluable configs (30+ trades)", "share configs > 0", "best t", "p best",
                                "configs t > 2", "p count", "5min box 3R trades", "5min box 3R mean R",
                                "5min box 3R t", "5min box 3R drift mean R"]]
        short_tables = "<h3>NQ rules without any change</h3>" + table(st) + "<h3>Grid on their opens</h3>" + table(sc)

    frac_tables = ""
    p_fc = os.path.join(OUT, "fraction_cells.csv")
    if os.path.exists(p_fc):
        fc = pd.read_csv(p_fc)
        cols1 = ["cell", "share configs > 0", "best t", "p best", "configs t > 2", "p count", "p count BH (50)",
                 "chosen", "chosen mean R", "chosen t", "drift mean R", "retained"]
        cols2 = ["cell"] + [c for c in fc.columns if c.startswith("share > 0, stop")] + \
                [c for c in fc.columns if c.startswith("NO min risk: share > 0, stop")]
        frac_tables = table(fc[cols1]) + "<h3>Share of settings > 0 per stop size (with / without minimum risk)</h3>" \
            + table(fc[cols2])
        p_fv = os.path.join(OUT, "fraction_validation.csv")
        if os.path.exists(p_fv) and os.path.getsize(p_fv) > 5:
            frac_tables += "<h3>Validation (information)</h3>" + table(pd.read_csv(p_fv))

    css = """
    body{font-family:-apple-system,Segoe UI,Helvetica,Arial,sans-serif;background:#fcfcfb;color:#0b0b0b;
         max-width:1250px;margin:28px auto;padding:0 18px;line-height:1.45}
    h1{font-size:24px} h2{font-size:19px;margin-top:34px;border-bottom:1px solid #e3e2de;padding-bottom:4px}
    h3{font-size:14px;color:#52514e;margin:18px 0 4px}
    .t{border-collapse:collapse;font-size:12px;margin:8px 0}
    .t th{background:#f0efec;text-align:left;padding:4px 7px;font-weight:600}
    .t td{padding:3px 7px;border-bottom:1px solid #eeede9}
    .box{background:#f0efec;border-radius:6px;padding:12px 16px;margin:12px 0}
    img{max-width:100%} .muted{color:#52514e;font-size:13px}
    """
    html = ["<!DOCTYPE html><html><head><meta charset='utf-8'><title>Pre-open box: multi-market study</title>",
            "<style>" + css + "</style></head><body>",
            "<h1>Pre-open box breakout: multi-market study (tests 0 to 4)</h1>",
            "<p class='muted'>Pre-registration written on " + prereg["written_at"] + " (results/multi/preregistration.json, "
            + str(len(prereg.get("amendments", []))) + " dated amendments, all written before the result they concern). "
            "Discovery " + " -> ".join(design.DISCOVERY) + ", validation " + " -> ".join(design.VALIDATION)
            + ", hold-out " + " -> ".join(design.HOLDOUT) + " (CLOSED).</p>",
            "<div class='box'><b>In short.</b><br>"
            "1. Time zones are checked: the 6 files of the zip and NQ_4R / NQ_1min are in Brussels time, "
            "ES_4R_100D and NQ_4R_test in New York time.<br>"
            "2. CL, 6E and RTY have only 2 to 5 months of data, all inside the hold-out period: waiting. "
            "The NQ has no new days: it is only a code check (100 % identical to the old engine).<br>"
            "3. Test 1: the NQ rules do not transfer to the ES, to gold or to BTC.<br>"
            "4. Tests 2 to 4: <b>no cell is retained</b>. None beats chance after the correction for 38 cells, "
            "not even the NQ. Two cells have p &lt; 5 % before correction: NQ New York shorts (already known) and "
            "<b>gold London longs</b>. But gold London longs loses in validation (-0.12R, t -1.1).<br>"
            "5. Tests 5 to 8 and 10-11 do not apply without a retained cell. The hold-out stays closed until "
            "CL, 6E and RTY have done tests 0 to 8.</div>",
            "<h2>Test 0: time zones</h2>",
            "<p>All these markets stop at 17:00 and reopen at 18:00 New York time. We convert every "
            "reopen with every candidate time zone: the right one puts it at 18:00 almost always, also during "
            "the weeks when the US and Europe do not change the clock on the same day. (BTC only 64 %: "
            "it trades 24/7 since 29 May 2026, and its other 'gaps' are minutes without any trade.)</p>",
            table(tz_view),
            "<h2>Test 0: data per market and per open</h2>",
            "<p>ES = ES_1R completed with ES_4R for the missing days (" + json.dumps(summ["ES days by file"]) + "). "
            "Range bar rule (1/25 of the calmest box): "
            + ", ".join(k + " " + ("ok" if summ[k]["rule 1/25 ok"] else "TOO COARSE") + " (" +
                        str(round(summ[k]["box / range bar"], 1)) + ")"
                        for k in ["NQ", "ES", "RTY", "GC", "CL", "6E", "BTC"]) + ".</p>",
            table(s0_view),
            "<p>Data errors removed: " + "; ".join(r[2] + " (" + r[0] + " -> " + r[1] + ")"
                                                          for r in summ["bad intervals (dropped)"]["NQ"]) + ".</p>",
            "<p>NQ code check: " + json.dumps(summ["NQ new vs old signals"]) + "</p>",
            "<h2>Test 1: NQ rules without any change (discovery + validation)</h2>",
            "<p>Costs of the micro contract of each market (1 micro tick of slippage per market order, micro commission). "
            "Drift = being on the same side at the same hour with the same risk, without looking at the breakout.</p>",
            table(tr_view),
            "<h2>Tests 2 and 3: grid (792 settings per cell) and chance, discovery only</h2>",
            "<p>'chance t>2 (95 %)' = 95th percentile of the number of settings with t &gt; 2 when the direction is a coin "
            "flip (2000 draws, the market trend stays inside the chance). 'p BH (38)' = Benjamini-Hochberg "
            "corrected p for the 38 cells of the family.</p>",
            table(c_view),
            "<h3>Decision rule (written before)</h3>", table(rules),
            "<h3>Hour placebo and box length (information)</h3>", table(pl),
            "<h2>Heat maps (box stop)</h2>"] + heat + [
            "<h2>The 6 stops, for the cells that only miss rule 3</h2>"] + stops_html + [
            "<h2>Test 4: validation</h2>",
            "<p>No cell retained, so no official validation. The cells that ONLY miss rule 3 are "
            "shown here as INFORMATION (amendment written before). They stay dropped.</p>",
            table(v_view),
            "<h2>CL, 6E and RTY on their short data (EXPLORATORY)</h2>",
            "<p>Asked by Alexandre (dated amendment). These days are inside the hold-out period: for these 3 markets "
            "the hold-out is used up. No separate discovery and validation, evaluable setting = 30 trades.</p>",
            short_tables,
            "<h2>Stop = fraction of the box size (idea of 19/11, EXPLORATORY)</h2>",
            "<p>Stop at 0.25 / 0.5 / 0.75 / 1 x the box size from the entry, target = 1 to 10 x this stop. NQ and ES, "
            "3 opens, discovery only, 528 settings per cell, chance 2000 draws, BH on 50 cells.</p>",
            frac_tables,
            "<h2>Tests 5 to 11</h2>",
            "<p>5 (R:R stability), 6 (NQ ideas), 7 (correlations), 8 (portfolio), 10 (prop firms), 11 (bot): "
            "do not apply, no cell retained. The current prop firm plan (NQ New York shorts + China longs) does not change.</p>"
            "<p>9 (hold-out): not opened. It opens only once, at the end. First we need CL, 6E and RTY data "
            "since February 2024, then tests 0 to 8 for them. The script is ready: "
            "<code>python studies/multi/m09_test9_holdout.py --dry-run</code> (validation) then without --dry-run (only once).</p>",
            "</body></html>"]
    path = os.path.join(RES, "multi_report.html")
    with open(path, "w") as fh:
        fh.write("\n".join(html))
    print("written", path, round(os.path.getsize(path) / 1e6, 1), "MB")


if __name__ == "__main__":
    main()
