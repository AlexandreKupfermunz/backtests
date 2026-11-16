"""
Step 17: report for limit entries and targets by side (results/limits_report.html).
Reads results/limits/ (step 16). Run step16_limit_entries.py first.

Run:  python scripts/step17_limit_report.py
"""
import base64
import io
import json
import os

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

import _paths  # noqa: F401  (puts pre_open_box/ on sys.path)
import config

LIM = os.path.join(config.RESULTS_DIR, "limits")
BLUE = "#2a78d6"
ORANGE = "#eb6834"
GRAY = "#8f8d87"
INK = "#0b0b0b"
INK_2 = "#52514e"
SURFACE = "#fcfcfb"
GRID = "#e6e5e1"
TARGET_ORDER = ["1R", "1.5R", "2R", "2.5R", "3R", "4R", "5R", "8R", "no target"]


def tbl(df, digits=2):
    return df.to_html(index=False, border=0, classes="tbl", float_format=lambda x: ("{:." + str(digits) + "f}").format(x))


def to_img(fig):
    buf = io.BytesIO()
    fig.savefig(buf, format="png", dpi=150, bbox_inches="tight", facecolor=SURFACE)
    plt.close(fig)
    return '<img src="data:image/png;base64,' + base64.b64encode(buf.getvalue()).decode() + '"/>'


def style(ax):
    ax.set_facecolor(SURFACE)
    for side in ["top", "right"]:
        ax.spines[side].set_visible(False)
    for side in ["left", "bottom"]:
        ax.spines[side].set_color(GRID)
    ax.tick_params(colors=INK_2, labelsize=8.5)
    ax.grid(axis="y", color=GRID, linewidth=0.8)


def chart_extension(ext):
    """Mean R by extension third: discovery vs validation, for the four session-sides."""
    fig, axes = plt.subplots(1, 4, figsize=(12.5, 3.6), sharey=True)
    panels = [("New York", "shorts"), ("New York", "longs"), ("China", "longs"), ("China", "shorts")]
    for ax, (sess, side) in zip(axes, panels):
        style(ax)
        ax.set_ylim(-0.42, 0.68)
        x = ext[(ext.session == sess) & (ext.side == side)]
        pos = np.arange(len(x))
        ax.bar(pos - 0.2, x["D mean R"], width=0.36, color=BLUE, label="Discovery")
        ax.bar(pos + 0.2, x["V mean R"], width=0.36, color=ORANGE, label="Validation")
        for p, v in zip(pos - 0.2, x["D mean R"]):
            ax.annotate("{:+.2f}".format(v), xy=(p, v), xytext=(0, 3 if v >= 0 else -10), textcoords="offset points",
                        ha="center", fontsize=6.8, color=INK)
        for p, v in zip(pos + 0.2, x["V mean R"]):
            ax.annotate("{:+.2f}".format(v), xy=(p, v), xytext=(0, 3 if v >= 0 else -10), textcoords="offset points",
                        ha="center", fontsize=6.8, color=INK)
        ax.axhline(0, color=GRAY, linewidth=0.8)
        ax.set_xticks(pos)
        ax.set_xticklabels(["small", "middle", "large"])
        ax.set_title(sess + " " + side, fontsize=10, color=INK, loc="left")
    axes[0].set_ylabel("Mean R per trade (market entry)", color=INK_2, fontsize=9)
    fig.text(0.5, -0.04, "How far the signal candle closed beyond the box (thirds)", ha="center", color=INK_2, fontsize=9)
    axes[0].legend(loc="upper left", frameon=False, fontsize=8.5)
    return to_img(fig)


def chart_targets(grid):
    """R per signal by target, market entry, discovery vs validation."""
    fig, axes = plt.subplots(1, 4, figsize=(11, 3.3), sharey=True)
    panels = [("New York", "shorts"), ("New York", "longs"), ("China", "longs"), ("China", "shorts")]
    for ax, (sess, side) in zip(axes, panels):
        style(ax)
        x = grid[(grid.session == sess) & (grid.side == side) & (grid.level == "market")].copy()
        x["order"] = x["target"].map({t: i for i, t in enumerate(TARGET_ORDER)})
        x = x.sort_values("order")
        pos = np.arange(len(x))
        ax.plot(pos, x["D R per signal"], color=BLUE, linewidth=2, marker="o", markersize=4, label="Discovery")
        ax.plot(pos, x["V R per signal"], color=ORANGE, linewidth=2, marker="o", markersize=4, label="Validation")
        ax.axhline(0, color=GRAY, linewidth=0.8)
        ax.set_xticks(pos)
        ax.set_xticklabels([t.replace("no target", "none") for t in x["target"]], fontsize=7.5)
        ax.set_title(sess + " " + side, fontsize=10, color=INK, loc="left")
    axes[0].set_ylabel("Mean R per trade", color=INK_2, fontsize=9)
    fig.text(0.5, -0.04, "Target", ha="center", color=INK_2, fontsize=9)
    axes[0].legend(loc="upper left", frameon=False, fontsize=8.5)
    return to_img(fig)


def main():
    grid = pd.read_csv(os.path.join(LIM, "grid.csv"))
    cands = pd.read_csv(os.path.join(LIM, "candidates_validation.csv"))
    robust = pd.read_csv(os.path.join(LIM, "robustness.csv"))
    adv = pd.read_csv(os.path.join(LIM, "adverse_selection.csv"))
    ext = pd.read_csv(os.path.join(LIM, "r_by_extension.csv"))
    ext_desc = pd.read_csv(os.path.join(LIM, "extension.csv"))
    lvl = pd.read_csv(os.path.join(LIM, "by_level.csv"))
    with open(os.path.join(LIM, "summary.json")) as fh:
        summary = json.load(fh)

    def a(sess, side, limit, col):
        x = adv[(adv.session == sess) & (adv.side == side) & (adv["limit"] == limit)]
        return float(x[col].iloc[0])

    def c(sess, side, cand, col):
        x = cands[(cands.session == sess) & (cands.side == side) & (cands.candidate == cand)]
        return x[col].iloc[0]

    def e(sess, side, third, col):
        x = ext[(ext.session == sess) & (ext.side == side) & (ext.extension.str.startswith(third))]
        return float(x[col].iloc[0])

    edge = "limit edge, until last signal"
    show_c = cands[["session", "side", "candidate", "entry", "target", "D fill %", "D R per signal", "D t",
                    "V fill %", "V R per signal", "V t", "V gain vs today", "all R per signal", "all max DD R"]]
    html = TEMPLATE.format(
        css=CSS,
        ny_fill=a("New York", "shorts", edge, "fill %"),
        ny_fill_r=a("New York", "shorts", edge, "market R on days the limit fills"),
        ny_miss_r=a("New York", "shorts", edge, "market R on days the limit misses"),
        ny_missed_winners=a("New York", "shorts", edge, "share of market +target winners missed %"),
        ny_edge_all=float(grid[(grid.session == "New York") & (grid.side == "shorts") & (grid.entry == edge) & (grid.target == "3R")]["all R per signal"].iloc[0]),
        ny_today_all=float(c("New York", "shorts", "A today", "all R per signal")),
        ny_best_entry=c("New York", "shorts", "C best limit", "entry"), ny_best_tp=c("New York", "shorts", "C best limit", "target"),
        ny_best_d=float(c("New York", "shorts", "C best limit", "D R per signal")),
        ny_today_d=float(c("New York", "shorts", "A today", "D R per signal")),
        ny_best_v=float(c("New York", "shorts", "C best limit", "V R per signal")),
        ny_today_v=float(c("New York", "shorts", "A today", "V R per signal")),
        ny_share_v=float(robust[(robust.session == "New York") & (robust.side == "shorts")]["better on V %"].iloc[0]),
        cnl_share_d=float(robust[(robust.session == "China") & (robust.side == "longs")]["better than market (same target) on D %"].iloc[0]),
        ext_small_d=e("New York", "shorts", "small", "D mean R"), ext_small_v=e("New York", "shorts", "small", "V mean R"),
        ext_large_d=e("New York", "shorts", "large", "D mean R"), ext_large_v=e("New York", "shorts", "large", "V mean R"),
        ny_ext_med=float(ext_desc[(ext_desc.session == "New York") & (ext_desc.side == "shorts")]["median extension pts (close beyond the box)"].iloc[0]),
        ny_ext_p90=float(ext_desc[(ext_desc.session == "New York") & (ext_desc.side == "shorts")]["extension 90th pct pts"].iloc[0]),
        nyl_best=c("New York", "longs", "B best target, market", "target"),
        nyl_best_all=float(c("New York", "longs", "B best target, market", "all R per signal")),
        nyl_best_v=float(c("New York", "longs", "B best target, market", "V R per signal")),
        nyl_t=summary["NY longs best discovery t"],
        cns_d=float(c("China", "shorts", "A today", "D R per signal")), cns_dt=float(c("China", "shorts", "A today", "D t")),
        cns_v=float(c("China", "shorts", "A today", "V R per signal")), cns_all=float(c("China", "shorts", "A today", "all R per signal")),
        cnl_all=float(c("China", "longs", "A today", "all R per signal")),
        ext_chart=chart_extension(ext), target_chart=chart_targets(grid),
        cands=tbl(show_c, 3), adv=tbl(adv, 2), ext=tbl(ext, 3), ext_desc=tbl(ext_desc, 1), robust=tbl(robust, 1), lvl=tbl(lvl, 3),
    )
    out = os.path.join(config.RESULTS_DIR, "limits_report.html")
    with open(out, "w") as fh:
        fh.write(html)
    print("written: " + out)


CSS = """
body { font-family: -apple-system, 'Segoe UI', Helvetica, Arial, sans-serif; background: #fcfcfb; color: #0b0b0b;
       max-width: 1080px; margin: 32px auto; padding: 0 20px; line-height: 1.55; font-size: 15px; }
h1 { font-size: 27px; margin-bottom: 4px; } h2 { font-size: 20px; margin-top: 40px; border-bottom: 1px solid #e6e5e1; padding-bottom: 4px; }
h3 { font-size: 15.5px; margin-top: 22px; } .sub { color: #52514e; margin-top: 0; }
.box { background: #f3f2ee; border-left: 4px solid #eb6834; padding: 12px 18px; margin: 18px 0; }
.tbl { border-collapse: collapse; font-size: 12px; margin: 8px 0 14px 0; }
.tbl th { text-align: left; color: #52514e; font-weight: 600; border-bottom: 1px solid #d5d4cf; padding: 4px 9px 4px 0; }
.tbl td { padding: 3px 9px 3px 0; border-bottom: 1px solid #efeee9; font-variant-numeric: tabular-nums; }
img { max-width: 100%; } .note { color: #52514e; font-size: 13px; } li { margin: 3px 0; }
"""

TEMPLATE = """<!DOCTYPE html><html><head><meta charset="utf-8"><title>Limit entries and targets by side</title>
<style>{css}</style></head><body>
<h1>Limit entries and targets by side</h1>
<p class="sub">Same signal and stop as the bot. Entry: market (today) or a limit order on a pullback (10 levels x 4 cancel times).
Targets 1R to none, longs and shorts separate. A missed trade counts 0R. All choices on discovery (to Dec 2025), checked on validation.</p>

<div class="box"><b>Verdict: keep market entries, keep New York shorts only at 3R, keep China at 5R.</b>
<ul>
<li><b>Limit orders lose money vs market orders, because they miss the best trades.</b> New York shorts, limit at the broken box edge:
it fills on {ny_fill:.0f}% of signals. On those days the market trade made {ny_fill_r:+.2f}R on average. On the days it does NOT fill,
the market trade made {ny_miss_r:+.2f}R. The limit misses {ny_missed_winners:.0f}% of the big winners. Result: {ny_edge_all:+.2f}R per signal vs {ny_today_all:+.2f}R today.</li>
<li><b>The trades that look "too far" from the box are the best ones.</b> New York shorts that closed far beyond the box
(largest third) made {ext_large_d:+.2f}R on discovery and {ext_large_v:+.2f}R on validation, vs {ext_small_d:+.2f}R / {ext_small_v:+.2f}R
for the ones closest to the box. A strong close beyond the box is momentum, not a bad price. (Median close {ny_ext_med:.0f} points beyond the box, 10% of days more than {ny_ext_p90:.0f}.)</li>
<li>The best limit on discovery ({ny_best_entry}, {ny_best_tp}) made {ny_best_d:+.3f}R vs {ny_today_d:+.3f}R there, then {ny_best_v:+.3f}R vs {ny_today_v:+.3f}R on validation.
Only {ny_share_v:.1f}% of the 360 New York short limit configs beat market on validation. For China longs, {cnl_share_d:.1f}% beat market even on discovery.
The 1 tick of slippage a limit saves is about 0.004R in New York: tiny next to the winners it misses.</li>
<li><b>New York longs: still no.</b> The best target is {nyl_best} ({nyl_best_all:+.2f}R per trade on all data, {nyl_best_v:+.2f}R on validation),
but the best discovery t is {nyl_t:.2f}, below the 2.0 rule set before the test. Longs like bigger targets than shorts, but the edge is too small to trade.</li>
<li><b>Targets by side change nothing.</b> New York shorts: 3R stays the best. China longs: 5R stays the best. China shorts: 4R vs 5R is noise.</li>
<li><b>Side note on China shorts:</b> they are weak. Discovery {cns_d:+.3f}R per trade (t {cns_dt:.2f}), validation {cns_v:+.3f}R, all data {cns_all:+.3f}R,
vs {cnl_all:+.3f}R for China longs. China's edge is mostly in the longs. Worth a separate check before the prop account.</li>
</ul></div>

<h2>1. Frozen candidates on validation</h2>
<p class="note">A today, B best target with market entry, C best limit (both chosen on discovery), D and E simple limits fixed before the test.
"Gain vs today" = R per signal vs today's rule on the same signal days.</p>
{cands}

<h2>2. Why limits fail: they miss the winners (adverse selection)</h2>
{adv}
<p class="note">A losing trade often comes back through your limit (so it fills). A strong winner leaves and never comes back (so it is missed).
That is why the trades a limit order gets are worse than average.</p>
<h3>By limit level (median over cancel times and targets)</h3>
{lvl}
<h3>Robustness: limit vs market with the same target</h3>
{robust}

<h2>3. Far from the box is good, not bad</h2>
{ext_chart}
{ext}
<h3>How far the signal candle closes beyond the box</h3>
{ext_desc}

<h2>4. Targets for longs and shorts (market entry)</h2>
{target_chart}
<p class="note">New York shorts peak at 3R in both periods. New York longs are near zero at every target.
China longs are flat from 4R to no target. China shorts are near zero on discovery at every target.</p>

<h2>Method</h2>
<ul class="note">
<li>Limit placed when the signal candle closes, active from the next range bar. Fill only if price trades 1 tick through the limit; fill price = limit.
On the fill bar the stop counts, the target does not. Not filled by the cancel time = missed (0R).</li>
<li>Stop always at the other side of the box. R of a limit trade = distance from the limit price to the stop (smaller than with market entry).</li>
<li>Market entry: next bar open + 1 tick slippage. Stop and time exits pay 1 tick. Commission as in all earlier steps.</li>
<li>Discovery = Jan 2024 to 11 Dec 2025, validation = 12 Dec 2025 to 13 Nov 2026.</li>
</ul>
</body></html>
"""


if __name__ == "__main__":
    main()
