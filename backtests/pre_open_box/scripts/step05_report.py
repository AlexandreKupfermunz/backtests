"""
Step 5: build results/report.html from the outputs of steps 2, 3 and 4.

Run:  python scripts/step05_report.py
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
from pre_open.pipeline import MarketData
from pre_open.execution.exits import ExitConfig
from pre_open.analysis.single import run_single, summarize

# Colors (validated default categorical palette, light mode)
BLUE = "#2a78d6"
ORANGE = "#eb6834"
AQUA = "#1baf7a"
GRAY = "#8f8d87"
INK = "#0b0b0b"
INK_2 = "#52514e"
SURFACE = "#fcfcfb"
GRID = "#e6e5e1"

ORIGINAL_EXIT = ExitConfig("box", 0.0, 3.0, "none", 0.0, 0.0, "15:55")


# ---------------------------------------------------------------- helpers

def style_axes(ax):
    ax.set_facecolor(SURFACE)
    for side in ["top", "right"]:
        ax.spines[side].set_visible(False)
    for side in ["left", "bottom"]:
        ax.spines[side].set_color(GRID)
    ax.tick_params(colors=INK_2, labelsize=9)
    ax.grid(axis="y", color=GRID, linewidth=0.8)
    ax.set_axisbelow(True)


def fig_to_img(fig):
    buf = io.BytesIO()
    fig.savefig(buf, format="png", dpi=150, bbox_inches="tight", facecolor=SURFACE)
    plt.close(fig)
    return '<img src="data:image/png;base64,' + base64.b64encode(buf.getvalue()).decode() + '"/>'


def table_html(df, float_digits=2):
    return df.to_html(index=False, float_format=lambda x: ("{:." + str(float_digits) + "f}").format(x),
                      border=0, classes="tbl")


def t_of(r):
    r = np.asarray(r)
    if len(r) < 2:
        return np.nan
    return float(np.mean(r) / np.std(r, ddof=1) * np.sqrt(len(r)))


# ---------------------------------------------------------------- charts

def chart_equity(trades_early, trades_research, research_start):
    trades = pd.concat([trades_early, trades_research]).sort_values("trade_date")
    fig, ax = plt.subplots(figsize=(8.6, 3.6))
    style_axes(ax)
    series = [("All trades", trades, BLUE), ("Shorts", trades[trades["side"] == "short"], ORANGE),
              ("Longs", trades[trades["side"] == "long"], AQUA)]
    for label, t, color in series:
        x = t["trade_date"].values
        y = t["r"].cumsum().values
        ax.plot(x, y, color=color, linewidth=2, label=label)
        ax.annotate(label + "  " + "{:+.0f}R".format(y[-1]), xy=(x[-1], y[-1]), xytext=(6, 0),
                    textcoords="offset points", va="center", fontsize=9, color=INK)
    ax.axvline(research_start, color=GRAY, linewidth=1, linestyle="--")
    ax.text(research_start, ax.get_ylim()[1], "  research (range bars) starts", color=INK_2, fontsize=8, va="top")
    ax.text(trades["trade_date"].iloc[0], ax.get_ylim()[1], "unseen period (1 min bars)", color=INK_2, fontsize=8, va="top")
    ax.axhline(0, color=GRAY, linewidth=0.8)
    ax.set_ylabel("Cumulative R", color=INK_2, fontsize=9)
    ax.legend(loc="upper left", bbox_to_anchor=(0.0, -0.12), ncol=3, frameon=False, fontsize=9)
    ax.set_xlim(right=trades["trade_date"].iloc[-1] + pd.Timedelta(days=60))
    return fig_to_img(fig)


def chart_null(null_runs, real_best):
    fig, ax = plt.subplots(figsize=(8.6, 3.0))
    style_axes(ax)
    values = null_runs["t_rank_1"].values
    bins = np.linspace(min(values.min(), real_best) - 0.2, max(values.max(), real_best) + 0.2, 36)
    ax.hist(values, bins=bins, color=BLUE, edgecolor=SURFACE, linewidth=1.5)
    ax.axvline(real_best, color=ORANGE, linewidth=2)
    share = float(np.mean(values >= real_best))
    ax.annotate("our best config: t = {:.2f}\n{:.0f}% of random grids do as well or better".format(real_best, share * 100),
                xy=(real_best, ax.get_ylim()[1] * 0.85), xytext=(10, 0), textcoords="offset points",
                fontsize=9, color=INK, va="center")
    ax.set_xlabel("Best t-stat of the whole grid, when the trade direction is a coin flip (500 runs)",
                  color=INK_2, fontsize=9)
    ax.set_ylabel("Runs", color=INK_2, fontsize=9)
    return fig_to_img(fig)


def chart_decay(merged):
    ranked = merged.sort_values("t_stat_research", ascending=False)
    labels = []
    research_t = []
    early_t = []
    for n in [10, 100, 1000, 10000]:
        top = ranked.head(n)
        labels.append("Top " + format(n, ","))
        research_t.append(float(top["t_stat_research"].median()))
        early_t.append(float(top["t_stat_early"].median()))
    labels.append("All configs")
    research_t.append(float(ranked["t_stat_research"].median()))
    early_t.append(float(ranked["t_stat_early"].median()))

    fig, ax = plt.subplots(figsize=(8.6, 3.2))
    style_axes(ax)
    x = np.arange(len(labels))
    w = 0.36
    b1 = ax.bar(x - w / 2 - 0.01, research_t, width=w, color=BLUE, label="Research period (where they were ranked)")
    b2 = ax.bar(x + w / 2 + 0.01, early_t, width=w, color=ORANGE, label="Unseen earlier period")
    for bars in [b1, b2]:
        for rect in bars:
            ax.annotate("{:.2f}".format(rect.get_height()), xy=(rect.get_x() + rect.get_width() / 2, rect.get_height()),
                        xytext=(0, 2), textcoords="offset points", ha="center", fontsize=8, color=INK)
    ax.set_xticks(x)
    ax.set_xticklabels(labels, fontsize=9, color=INK_2)
    ax.set_ylabel("Median t-stat", color=INK_2, fontsize=9)
    ax.legend(loc="upper right", frameon=False, fontsize=9)
    return fig_to_img(fig)


# ---------------------------------------------------------------- main

def main():
    res = config.RESULTS_DIR
    with open(os.path.join(res, "split.json")) as f:
        split = json.load(f)
    research_start = pd.Timestamp(split["research_start"])

    grid = pd.read_parquet(os.path.join(res, "grid_all.parquet"))
    early_grid = pd.read_parquet(os.path.join(res, "grid_early_1min.parquet"))
    exits = pd.read_csv(os.path.join(res, "exits.csv"))
    sets = pd.read_csv(os.path.join(res, "filter_sets.csv"))
    null_runs = pd.read_csv(os.path.join(res, "null_runs.csv"))
    null_summary = pd.read_csv(os.path.join(res, "null_summary.csv"))
    filters_both = pd.read_csv(os.path.join(res, "check1min_filters.csv"))
    top = pd.read_csv(os.path.join(res, "grid_top.csv"))

    # Original idea, trade by trade, on both data sets
    m4 = MarketData()
    research_days, holdout_days = m4.split_days(config.HOLDOUT_FRACTION)
    m1 = MarketData(data_file=config.DATA_FILE_1MIN, cache_file=config.CACHE_FILE_1MIN)
    early_days = m1.trading_days()[m1.trading_days() < research_start]

    rows = []
    side_rows = []
    equity_trades = None
    for tf in config.TIMEFRAMES_MIN:
        t_r = run_single(m4, tf, ORIGINAL_EXIT, [], research_days)
        t_e = run_single(m1, tf, ORIGINAL_EXIT, [], early_days)
        both = pd.concat([t_e, t_r])
        rows.append({"candle": str(tf) + " min",
                     "research trades": len(t_r), "research mean R": t_r["r"].mean(), "research t": t_of(t_r["r"]),
                     "unseen trades": len(t_e), "unseen mean R": t_e["r"].mean(), "unseen t": t_of(t_e["r"]),
                     "both: mean R": both["r"].mean(), "both: t": t_of(both["r"])})
        for side in ["long", "short"]:
            s_r = t_r[t_r["side"] == side]["r"]
            s_e = t_e[t_e["side"] == side]["r"]
            side_rows.append({"candle": str(tf) + " min", "side": side,
                              "research trades": len(s_r), "research mean R": s_r.mean(), "research t": t_of(s_r),
                              "unseen trades": len(s_e), "unseen mean R": s_e.mean(), "unseen t": t_of(s_e)})
        if tf == 5:
            equity_trades = (t_e, t_r)
            s_all = summarize(both, len(early_days) + len(research_days))
    original = pd.DataFrame(rows)
    sides = pd.DataFrame(side_rows)
    short_wins = 0
    exceptions = []
    for tf in config.TIMEFRAMES_MIN:
        for period in ["research", "unseen"]:
            long_r = sides[(sides["candle"] == str(tf) + " min") & (sides["side"] == "long")][period + " mean R"].iloc[0]
            short_r = sides[(sides["candle"] == str(tf) + " min") & (sides["side"] == "short")][period + " mean R"].iloc[0]
            if short_r > long_r:
                short_wins += 1
            else:
                exceptions.append(str(tf) + " min in the " + period + " period")
    n_cases = 2 * len(config.TIMEFRAMES_MIN)
    if len(exceptions) == 0:
        side_sentence = "Shorts beat longs in all " + str(n_cases) + " cases (every candle size, both periods)"
    else:
        side_sentence = ("Shorts beat longs in " + str(short_wins) + " of " + str(n_cases)
                         + " cases (candle sizes x periods). Exception: " + ", ".join(exceptions))

    # Exit families without filter, both periods
    merged = grid.merge(early_grid, on=["tf", "exit_id", "filter_set_id"], suffixes=("_research", "_early"))
    merged = merged[merged["trades_research"] >= split["min_trades"]]
    nf = merged[merged["filter_set_id"] == 0].merge(exits, on="exit_id")
    family_tables = []
    for col, title in [("stop", "Stop"), ("take_profit", "Target"), ("trail", "Stop management")]:
        g = nf.groupby(col)[["mean_r_research", "mean_r_early"]].median().reset_index()
        g.columns = [title, "median mean R research", "median mean R unseen"]
        g = g.sort_values("median mean R unseen", ascending=False)
        family_tables.append(table_html(g, 3))

    # Filters, both periods
    f = filters_both.rename(columns={"filters": "filter", "median_diff_r_research": "change in R research",
                                     "median_diff_r_early": "change in R unseen",
                                     "share_exits_better_research": "share of exits better (research)",
                                     "share_exits_better_early": "share of exits better (unseen)"})
    f = f[["filter", "change in R research", "change in R unseen", "share of exits better (research)",
           "share of exits better (unseen)"]]
    good = f[(f["change in R research"] > 0.02) & (f["change in R unseen"] > 0.02)].sort_values(
        "change in R unseen", ascending=False)
    flipped = f[(f["change in R research"] > 0.02) & (f["change in R unseen"] < 0)]
    user_ideas = f[f["filter"].str.startswith(("ema", "close_vs_ema", "delta"))].sort_values("change in R unseen",
                                                                                          ascending=False)

    # Complexity: no filter vs 1 vs 2 filters
    m2 = merged.merge(sets[["filter_set_id", "n_filters"]], on="filter_set_id")
    comp = []
    for k in [0, 1, 2]:
        s = m2[m2["n_filters"] == k]
        comp.append({"filters in the config": k, "configs": len(s),
                     "rank correlation research vs unseen": s["t_stat_research"].rank().corr(s["t_stat_early"].rank()),
                     "median unseen t": s["t_stat_early"].median()})
    comp = pd.DataFrame(comp)

    best = top.iloc[0]
    real_best = float(null_summary.loc[null_summary["statistic"] == "t_rank_1", "real"].iloc[0])
    p_best = float(null_summary.loc[null_summary["statistic"] == "t_rank_1", "p_value"].iloc[0])
    distinct = top.drop_duplicates(subset=["tf", "filters", "trades", "mean_r", "t_stat"])
    top_named = distinct.head(10)[["tf", "filters", "exit_name", "trades", "mean_r", "t_stat"]]
    top_named = top_named.merge(merged[["tf", "exit_id", "filter_set_id", "t_stat_early", "mean_r_early"]].merge(
        top[["tf", "exit_id", "filter_set_id", "filters", "exit_name"]], on=["tf", "exit_id", "filter_set_id"]),
        on=["tf", "filters", "exit_name"], how="left")
    top_named = top_named[["tf", "filters", "exit_name", "trades", "mean_r", "t_stat", "mean_r_early", "t_stat_early"]]
    top_named.columns = ["candle", "filters", "exit", "trades", "research mean R", "research t", "unseen mean R",
                         "unseen t"]

    o5 = original[original["candle"] == "5 min"].iloc[0]
    n_configs = len(grid)

    html = TEMPLATE.format(
        css=CSS,
        research=split["research_start"] + " to " + split["research_end"] + " (" + str(split["research_days"]) + " days)",
        holdout=str(split["holdout_start"]) + " to " + str(split["holdout_end"]) + " (" + str(split["holdout_days"]) + " days)",
        early=str(early_days[0].date()) + " to " + str(early_days[-1].date()) + " (" + str(len(early_days)) + " days)",
        n_configs=format(n_configs, ","),
        n_exits=len(exits), n_sets=len(sets), n_tf=len(config.TIMEFRAMES_MIN),
        min_trades=split["min_trades"],
        o5_both_r="{:+.2f}".format(o5["both: mean R"]), o5_both_t="{:.2f}".format(o5["both: t"]),
        o5_trades=int(o5["research trades"] + o5["unseen trades"]),
        o5_dd="{:.1f}".format(s_all["max_drawdown_r"]), o5_pf="{:.2f}".format(s_all["profit_factor"]),
        original_table=table_html(original, 2),
        sides_table=table_html(sides, 2),
        side_sentence=side_sentence,
        equity_chart=chart_equity(equity_trades[0], equity_trades[1], research_start),
        best_t="{:.2f}".format(real_best), p_best_pct="{:.0f}%".format(p_best * 100),
        null_median="{:.2f}".format(float(null_runs["t_rank_1"].median())),
        null_chart=chart_null(null_runs, real_best),
        null_table=table_html(null_summary, 3),
        top_table=table_html(top_named, 2),
        decay_chart=chart_decay(merged),
        comp_table=table_html(comp, 3),
        family_stop=family_tables[0], family_tp=family_tables[1], family_trail=family_tables[2],
        good_filters=table_html(good, 3), flipped_filters=table_html(flipped, 3),
        user_filters=table_html(user_ideas, 3),
        slip=config.SLIPPAGE_TICKS, comm=config.COMMISSION_PER_ROUND_TURN,
    )
    out = os.path.join(res, "report.html")
    with open(out, "w") as fh:
        fh.write(html)
    print("Report written to " + out)


CSS = """
body { font-family: -apple-system, 'Segoe UI', Helvetica, Arial, sans-serif; background: #fcfcfb; color: #0b0b0b;
       max-width: 940px; margin: 32px auto; padding: 0 20px; line-height: 1.5; font-size: 15px; }
h1 { font-size: 26px; margin-bottom: 4px; }
h2 { font-size: 19px; margin-top: 38px; border-bottom: 1px solid #e6e5e1; padding-bottom: 4px; }
h3 { font-size: 15px; margin-top: 22px; }
.sub { color: #52514e; margin-top: 0; }
.verdict { background: #f3f2ee; border-left: 4px solid #2a78d6; padding: 12px 18px; margin: 18px 0; }
.verdict li { margin: 4px 0; }
.tbl { border-collapse: collapse; font-size: 12.5px; margin: 8px 0 14px 0; }
.tbl th { text-align: left; color: #52514e; font-weight: 600; border-bottom: 1px solid #d5d4cf; padding: 4px 10px 4px 0; }
.tbl td { padding: 3px 10px 3px 0; border-bottom: 1px solid #efeee9; font-variant-numeric: tabular-nums; }
img { max-width: 100%; }
.note { color: #52514e; font-size: 13px; }
.cols { display: flex; gap: 22px; flex-wrap: wrap; }
code { background: #f0efea; padding: 1px 4px; border-radius: 3px; font-size: 13px; }
"""

TEMPLATE = """<!DOCTYPE html>
<html><head><meta charset="utf-8"><title>Pre-open box breakout, NQ</title><style>{css}</style></head><body>
<h1>Pre-open box breakout on NQ</h1>
<p class="sub">Box = high/low of 09:00-09:30 New York. Trade the first candle that closes outside it.</p>

<div class="verdict"><b>Verdict</b>
<ul>
<li>The <b>original idea works a little, and it held on unseen data</b>. 5 min candles, stop at the other side of the box, 3R target:
{o5_both_r}R per trade over {o5_trades} trades (t = {o5_both_t}, profit factor {o5_pf}, max drawdown {o5_dd}R).
It is positive for every candle size, in both periods.</li>
<li><b>The edge is in the shorts.</b> Short breakouts make money in both periods. Long breakouts are about flat.</li>
<li><b>The big search found nothing real on top of that.</b> The best of {n_configs} configs (t = {best_t}) is what luck gives:
{p_best_pct} of random-direction grids do as well. The research top 10 are average configs on unseen data.</li>
<li><b>EMA trend and cumulative delta filters add nothing.</b> More filters = more noise: configs with 2 filters generalise worst.</li>
<li>The hold-out, {holdout}, is still untouched. It is the final test after walk-forward.</li>
</ul></div>

<h2>1. Setup</h2>
<ul>
<li>Research data (all the searching): NQ 4-tick range bars, {research}.</li>
<li>Hold-out, never used: {holdout}.</li>
<li>Extra unseen period: NQ 1 min bars, {early}. It is <i>before</i> the range bar file, so no config was ever chosen on it.
On the research days, the 1 min bars give almost the same results as the range bars (correlation 0.88 across all configs), so it is a fair stand-in.</li>
<li>Time: the files are in Brussels time and are converted to New York time. The box is always 09:00-09:30 New York, also in the weeks where US and EU clocks change on different dates.
NYSE holidays are removed (no cash open).</li>
<li>Rules: one candidate per day = the first candle that closes outside the box (before 15:00). If a filter rejects it, no trade that day.
Entry at the open of the next range bar. Flat at 15:55 or 12:00.</li>
<li>Costs: {slip} tick slippage on entry, stop and time exits, ${comm} commission per round turn (NQ). Targets are limit orders.
If stop and target are hit in the same bar, the stop counts.</li>
<li>Results are in R (R = initial risk). With a box stop the risk changes every day, so R is the fair unit (fixed risk per trade).</li>
</ul>

<h2>2. The original idea</h2>
<p>Box stop, 3R target, no filter, for every candle size:</p>
{original_table}
{equity_chart}
<p class="note">5 min candles. The dashed line is where the range bar data starts. Before it, 1 min bars.</p>
<h3>Longs vs shorts</h3>
{sides_table}
<p>{side_sentence}. NQ went up a lot in both periods,
so this is not the uptrend helping. Downside breaks at the open tend to run further than upside ones.
Careful: I looked at this split after seeing the results. It is a lead to test, not a proven fact.</p>

<h2>3. The big search</h2>
<p>{n_tf} candle sizes x {n_exits} exit models x {n_sets} filter sets (none, each filter alone, every pair) = {n_configs} configs with at least {min_trades} trades.</p>
<h3>Top 10 in research, and what they did on unseen data</h3>
<p class="note">Configs with exactly the same trades (for example flat at 12:00 vs 15:55 when every trade ends before noon) are shown once.</p>
{top_table}
<h3>Is the best config better than luck?</h3>
<p>Test: replace the direction of each day by a coin flip (the mirror trade: same time, same risk), re-run the <i>whole</i> grid, keep the best t-stat. 500 times.
With random directions, the best config has a median t of {null_median}. Our best is {best_t}.</p>
{null_chart}
{null_table}
<p class="note">p_value = share of random grids that do at least as well. Below 0.05 would mean "more than luck". Nothing is.</p>
<h3>Do research winners stay winners?</h3>
{decay_chart}
<p>The top 10 drop to the level of an average config. Larger groups (top 100 to 10,000) keep a little, because they contain the robust families
(wide stops, big targets), not because of their exact filters.</p>
{comp_table}
<p>The simpler the config, the better it carries over. Pairs of filters are mostly fitting noise.</p>

<h2>4. What carried over to the unseen period</h2>
<h3>Exits (no filter, median over candle sizes and other exit settings)</h3>
<div class="cols"><div>{family_stop}</div><div>{family_tp}</div><div>{family_trail}</div></div>
<p>Give the trade room and let it run: box or wide stop, target of 3R or more, or no target.
A plain fixed stop is the best stop management in both periods; breakeven at 1R is close.
Tight stops (15 points) and tight trailing (0.5R, or 1R from the start) lose the edge. The moves need room.</p>
<h3>Filters that helped in both periods</h3>
{good_filters}
<h3>Filters that looked good in research but flipped on unseen data</h3>
{flipped_filters}
<h3>Your filter ideas: EMA trend and cumulative delta</h3>
{user_filters}
<p>Change in R is close to 0 or negative in both periods. Trend and delta before the breakout do not tell us which breakouts work.</p>

<h2>5. Next step: walk-forward on a small, fixed set</h2>
<p>Do not walk-forward the {n_configs} configs: the optimiser would pick a lucky one in every window.
Fix a short list now, before looking at more data:</p>
<ul>
<li>Candle: 5 or 10 min.</li>
<li>Side: both, or shorts only.</li>
<li>Stop: box, or 3 x ATR. Target: 3R, 4R or none. Stop management: fixed, breakeven at 1R, or step 1R.</li>
<li>Filter: none, small box vs ADR, close beyond the overnight high/low, or calm volatility regime.</li>
</ul>
<p>That is 2 x 2 x 2 x 3 x 3 x 4 = 288 configs. Walk-forward on the 1 min data from 2024 to the research end, then one final test on the
hold-out range bars, plus the 1 min data after March 2026 (also unseen).</p>
</body></html>
"""

if __name__ == "__main__":
    main()
