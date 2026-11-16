"""
Step 11: report for the three session opens (results/sessions_report.html).
Reads results/sessions/ (step 10) and recomputes the drift checks and the
New York + China combination.

Run:  python scripts/step11_sessions_report.py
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
from pre_open.data.merge import load_combined_bars
from pre_open.analysis.session_tools import SessionArrays, run_box_config, drift_table
from pre_open.analysis.walk_forward import daily_stats

SES = os.path.join(config.RESULTS_DIR, "sessions")
BLUE = "#2a78d6"
ORANGE = "#eb6834"
AQUA = "#1baf7a"
GRAY = "#8f8d87"
INK = "#0b0b0b"
INK_2 = "#52514e"
SURFACE = "#fcfcfb"
GRID = "#e6e5e1"
CHINA_WEIGHT = 0.5


def tbl(df, digits=2):
    return df.to_html(index=False, border=0, classes="tbl", float_format=lambda x: ("{:." + str(digits) + "f}").format(x))


def to_img(fig):
    buf = io.BytesIO()
    fig.savefig(buf, format="png", dpi=150, bbox_inches="tight", facecolor=SURFACE)
    plt.close(fig)
    return '<img src="data:image/png;base64,' + base64.b64encode(buf.getvalue()).decode() + '"/>'


def chart_combo(df):
    fig, ax = plt.subplots(figsize=(8.8, 3.6))
    ax.set_facecolor(SURFACE)
    for side in ["top", "right"]:
        ax.spines[side].set_visible(False)
    for side in ["left", "bottom"]:
        ax.spines[side].set_color(GRID)
    ax.tick_params(colors=INK_2, labelsize=9)
    ax.grid(axis="y", color=GRID, linewidth=0.8)
    series = [("New York shorts (5 min, 3R)", df["ny"], ORANGE),
              ("China both sides (2 min, 5R)", df["china"], AQUA),
              ("New York + China at half risk", df["ny"] + CHINA_WEIGHT * df["china"], BLUE)]
    for label, s, color in series:
        y = s.cumsum()
        ax.plot(y.index, y.values, color=color, linewidth=2, label=label)
        ax.annotate("{:+.0f}R".format(y.iloc[-1]), xy=(y.index[-1], y.iloc[-1]), xytext=(6, 0),
                    textcoords="offset points", fontsize=9, color=INK, va="center")
    ax.axvline(pd.Timestamp(config.VALIDATION_START), color=GRAY, linestyle="--", linewidth=1)
    ax.text(pd.Timestamp(config.VALIDATION_START), ax.get_ylim()[1], "  validation", fontsize=8, color=INK_2, va="top")
    ax.axhline(0, color=GRAY, linewidth=0.8)
    ax.set_ylabel("Cumulative R", color=INK_2, fontsize=9)
    ax.set_xlim(right=df.index[-1] + pd.Timedelta(days=70))
    ax.legend(loc="upper left", bbox_to_anchor=(0, -0.12), ncol=3, frameon=False, fontsize=9)
    return to_img(fig)


def main():
    summary = pd.read_csv(os.path.join(SES, "summary.csv"))
    frozen = pd.read_csv(os.path.join(SES, "frozen_validation.csv"))
    heat = pd.read_csv(os.path.join(SES, "heatmap_box_stop.csv"))
    with open(os.path.join(SES, "heatmaps.json")) as fh:
        heat_imgs = json.load(fh)

    arr = SessionArrays(load_combined_bars())
    drift = {}
    for key, tf, tp in [("newyork", 5, 3.0), ("china", 2, 5.0), ("china", 5, 3.0), ("london", 5, 3.0)]:
        dates, d, r, rm = run_box_config(arr, key, tf, tp)
        drift[(key, tf)] = drift_table(dates, d, r, rm, config.DISCOVERY_END)
        if key == "newyork":
            ny = pd.Series(np.nan_to_num(np.where(d < 0, r, np.nan)), index=pd.DatetimeIndex(dates))
        if key == "china" and tf == 2:
            cn = pd.Series(np.nan_to_num(r), index=pd.DatetimeIndex(dates))
    for k, v in drift.items():
        v.to_csv(os.path.join(SES, "drift_" + k[0] + "_" + str(k[1]) + "min.csv"), index=False, float_format="%.4f")

    df = pd.concat([ny.rename("ny"), cn.rename("china")], axis=1, sort=True).fillna(0.0)
    corr_day = float(df["ny"].corr(df["china"]))
    monthly = df.groupby(df.index.to_period("M")).sum()
    corr_month = float(monthly["ny"].corr(monthly["china"]))
    in_d = df.index <= pd.Timestamp(config.DISCOVERY_END)
    combo_rows = []
    for name, w in [("New York shorts only", 0.0), ("+ China at half risk", CHINA_WEIGHT), ("+ China at full risk", 1.0)]:
        x = df["ny"] + w * df["china"]
        for per, mask in [("discovery", in_d), ("validation", ~in_d), ("all", np.ones(len(df), dtype=bool))]:
            s = daily_stats(x[mask].values, x[mask].index)
            combo_rows.append({"portfolio": name, "period": per, "total R": s["total_r"], "t (daily)": s["t_stat_daily"],
                               "Sharpe": s["sharpe_annual"], "max drawdown R": s["max_drawdown_r"],
                               "months positive": s["months_positive"]})
    combo = pd.DataFrame(combo_rows)
    combo.to_csv(os.path.join(SES, "combo_ny_china.csv"), index=False, float_format="%.4f")

    def region(sess, side, candles, targets):
        x = heat[(heat.session == sess) & (heat.side == side) & heat.candle.isin(candles) & heat.target.isin(targets)]
        return {"D mean R": x["mean R D"].mean(), "V mean R": x["mean R V"].mean()}
    reg_rows = []
    all_c = [1, 2, 3, 4, 5, 6, 8, 10, 12, 15, 20, 30]
    for label, sess, side, cs, ts in [
        ("NY shorts, base: 5 min, 3R", "newyork", "short", [5], [3.0]),
        ("NY shorts, 1-4 min candles x 3.5-5R", "newyork", "short", [1, 2, 3, 4], [3.5, 4.0, 5.0]),
        ("NY shorts, 10-30 min candles x 3-5R", "newyork", "short", [10, 12, 15, 20, 30], [3.0, 3.5, 4.0, 5.0]),
        ("NY shorts, small targets 1-1.5R (all candles)", "newyork", "short", all_c, [1.0, 1.5]),
        ("China both sides, 5 min, 3R", "china", "both", [5], [3.0]),
        ("China both sides, 1-4 min x 4-10R", "china", "both", [1, 2, 3, 4], [4.0, 5.0, 6.0, 8.0, 10.0]),
        ("China longs, 1-4 min x 4-10R", "china", "long", [1, 2, 3, 4], [4.0, 5.0, 6.0, 8.0, 10.0]),
        ("China shorts, 1-4 min x 4-10R", "china", "short", [1, 2, 3, 4], [4.0, 5.0, 6.0, 8.0, 10.0]),
        ("London both sides, all candles x 3-5R", "london", "both", all_c, [3.0, 3.5, 4.0, 5.0]),
    ]:
        row = {"region": label}
        row.update(region(sess, side, cs, ts))
        reg_rows.append(row)
    regions = pd.DataFrame(reg_rows)

    summ = summary.rename(columns={"session": "session", "p best": "p (best vs luck)", "p count": "p (count t>2 vs luck)"})
    summ = summ.drop(columns=["first day", "last day"])
    s_t = summ.set_index("session").T.reset_index().rename(columns={"index": "measure"})

    h_ny = combo[(combo.portfolio == "New York shorts only") & (combo.period == "all")].iloc[0]
    h_cb = combo[(combo.portfolio == "+ China at half risk") & (combo.period == "all")].iloc[0]
    html = TEMPLATE.format(
        css=CSS, summary=tbl(s_t, 3),
        heat_china=heat_imgs[0], heat_london=heat_imgs[1], heat_ny=heat_imgs[2],
        regions=tbl(regions, 3), frozen=tbl(frozen, 2),
        drift_ny=tbl(drift[("newyork", 5)], 3), drift_cn2=tbl(drift[("china", 2)], 3),
        drift_cn5=tbl(drift[("china", 5)], 3), drift_ldn=tbl(drift[("london", 5)], 3),
        corr_day="{:.2f}".format(corr_day), corr_month="{:.2f}".format(corr_month),
        combo=tbl(combo, 2), combo_chart=chart_combo(df),
        sharpe_ny="{:.2f}".format(h_ny["Sharpe"]), sharpe_cb="{:.2f}".format(h_cb["Sharpe"]),
        dd_ny="{:.0f}".format(h_ny["max drawdown R"]), dd_cb="{:.0f}".format(h_cb["max drawdown R"]),
    )
    with open(os.path.join(config.RESULTS_DIR, "sessions_report.html"), "w") as fh:
        fh.write(html)
    print("Sessions report written.")
    print(combo.round(2).to_string(index=False))


CSS = """
body { font-family: -apple-system, 'Segoe UI', Helvetica, Arial, sans-serif; background: #fcfcfb; color: #0b0b0b;
       max-width: 1000px; margin: 32px auto; padding: 0 20px; line-height: 1.55; font-size: 15px; }
h1 { font-size: 27px; margin-bottom: 4px; } h2 { font-size: 20px; margin-top: 40px; border-bottom: 1px solid #e6e5e1; padding-bottom: 4px; }
h3 { font-size: 15.5px; margin-top: 22px; } .sub { color: #52514e; margin-top: 0; }
.box { background: #f3f2ee; border-left: 4px solid #eb6834; padding: 12px 18px; margin: 18px 0; }
.tbl { border-collapse: collapse; font-size: 12.5px; margin: 8px 0 14px 0; }
.tbl th { text-align: left; color: #52514e; font-weight: 600; border-bottom: 1px solid #d5d4cf; padding: 4px 10px 4px 0; }
.tbl td { padding: 3px 10px 3px 0; border-bottom: 1px solid #efeee9; font-variant-numeric: tabular-nums; }
img { max-width: 100%; } .note { color: #52514e; font-size: 13px; } li { margin: 3px 0; }
"""

TEMPLATE = """<!DOCTYPE html><html><head><meta charset="utf-8"><title>Box breakout at the China, London and New York opens</title>
<style>{css}</style></head><body>
<h1>Box breakout at the China, London and New York opens</h1>
<p class="sub">Same idea everywhere: box = 30 min before the open, trade the first candle that closes outside it.
12 candle sizes, 12 targets, 3 stops, 3 stop managements, 2 exit times, 3 sides. NQ, Jan 2024 to Nov 2026.</p>

<div class="box"><b>Verdict</b>
<ul>
<li><b>New York</b> stays the best: short breakouts make money in both periods and it is not drift
(simply being short at the same time makes little). The base rules (5 min, 3R) are already on the plateau.</li>
<li><b>China open</b>: a smaller but consistent edge, both sides, best with short candles (1-4 min) and big targets (4R+).
Part of it was the overnight upward drift in 2024-2025, but following the breakout beat fading it in both periods.</li>
<li><b>London open</b>: no edge. The breakout loses money in almost every config.</li>
<li>China and New York are <b>uncorrelated</b> (daily {corr_day}, monthly {corr_month}). Adding China at half risk raised the
Sharpe from {sharpe_ny} to {sharpe_cb} on all data (in both periods), with drawdown {dd_ny}R vs {dd_cb}R.</li>
</ul></div>

<h2>1. Session times</h2>
<table class="tbl">
<tr><th>Session</th><th>Box (local)</th><th>Signals until</th><th>Flat (or early flat)</th><th>Box in New York time</th><th>Box in Brussels time</th></tr>
<tr><td>China (Shanghai / Hong Kong)</td><td>09:00-09:30 Beijing</td><td>14:00</td><td>14:55 (12:00)</td><td>20:00-20:30 winter, 21:00-21:30 summer (evening before)</td><td>02:00-02:30 winter, 03:00-03:30 summer</td></tr>
<tr><td>London</td><td>07:30-08:00 London</td><td>12:00</td><td>13:25 (10:30)</td><td>02:30-03:00 (03:30-04:00 in DST-mismatch weeks)</td><td>08:30-09:00</td></tr>
<tr><td>New York</td><td>09:00-09:30 New York</td><td>15:00</td><td>15:55 (12:00)</td><td>09:00-09:30</td><td>15:00-15:30 (14:00-14:30 in mismatch weeks)</td></tr>
</table>
<p class="note">Local holidays are not removed for China and London (NQ trades anyway, but there is no cash open those days).
NYSE holidays are removed for New York. Discovery = 2024-01-02 to 2025-12-11, validation = 2025-12-12 to 2026-11-13.</p>

<h2>2. Overview per session (discovery searching, validation checking)</h2>
{summary}
<p class="note">share configs &gt; 0: share of all configs with a positive mean R on all data. best D t vs luck: best t-stat on discovery,
and the best t-stat of 500 grids where the direction is a coin flip. PBO: chance that the in-sample winner is below
average out-of-sample. D-&gt;V rank corr: does the discovery ranking predict validation?</p>

<h2>3. Candle size x target (box stop, no trailing)</h2>
<p>Blue = positive mean R per trade, orange = negative. All 3 years. The shape matters more than any single cell.</p>
{heat_ny}
{heat_china}
{heat_london}
<h3>Regions: do they hold in both periods?</h3>
{regions}
<p><b>Targets:</b> 1R to 1.5R targets are clearly worse everywhere. 3R to 5R is the sweet spot in New York; in China,
4R or more (or no target). <b>Candle sizes:</b> shorter candles (1 to 4 min) are a little better than 5 min in both sessions,
long candles (10 to 30 min) are about half as good: waiting longer means entering later, further from the box.
In New York the gain from 1-4 min over 5 min is small and not stable across periods (5 min was better on validation),
so the base rules do not need to change.</p>

<h2>4. Frozen candidates on validation</h2>
{frozen}
<p class="note">Data-driven candidates: discovery trades &gt;= 100, t &gt;= 2.5, positive in each half-year. London had none.</p>

<h2>5. Drift check: is it the breakout, or just the trend?</h2>
<p>Same entry time and same risk, but different direction rules. If "always long" is as good as the breakout, the breakout adds nothing.</p>
<h3>New York, 5 min, 3R</h3>{drift_ny}
<h3>China, 2 min, 5R</h3>{drift_cn2}
<h3>China, 5 min, 3R</h3>{drift_cn5}
<h3>London, 5 min, 3R</h3>{drift_ldn}
<p>New York: the short breakouts beat "always short" by a lot, in both periods. Real direction information.
China: in discovery, "always long" explains most of the result (overnight drift); in validation the drift was gone but the
breakout still worked, and following beat fading in both periods. London: nothing is stable.</p>

<h2>6. New York + China together</h2>
{combo_chart}
{combo}
<p>China trades end before the New York box starts, so the two never overlap. Their results are independent, so adding
China smooths the equity curve. Half risk on China is the cautious choice: its evidence is weaker than New York's.</p>

<h2>7. What to do</h2>
<ul>
<li>Keep the New York rules exactly as they are (5 min, shorts only, box stop, 3R).</li>
<li>Add China as a <b>second, smaller</b> strategy: 2 min candles, both sides, box stop, 5R target, flat 14:55 Beijing,
at half the New York risk. It must be automated: the box is at 02:00-03:30 Brussels time.</li>
<li>Forward test both in sim first. Use separate stop rules for each (China has its own, smaller edge).</li>
<li>Do not trade London.</li>
<li>The China choice (2 min, 5R) comes from a wide, smooth region, not one lucky cell; the pre-set 5 min / 3R version was
also positive in both periods.</li>
</ul>
</body></html>
"""

if __name__ == "__main__":
    main()
