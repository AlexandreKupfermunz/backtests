"""
Step 6: walk-forward on the 288-config shortlist.

Data: 1 min bars from 2024-01-02 to the research end (2025-12-11).
One data source for the whole walk-forward. The hold-out days are NOT loaded.

PRIMARY design (fixed before running, do not change after seeing results):
    train on the last 252 trading days, trade the next 21 days,
    rank by t-stat of R, trade the TOP 10 configs with equal weight.
Other designs are sensitivity checks only (top 1, shorter train, anchored, mean R).

Every design starts trading on the same day (day 252), so all results and
benchmarks cover exactly the same out-of-sample days.

IMPORTANT LIMIT: the shortlist itself (sides, exits, filters) was chosen by
looking at these same years (steps 2 and 4). So this walk-forward tests if
RE-OPTIMISING inside the shortlist helps. It is not a clean test of the
shortlist. The clean test is the hold-out (step 7).

Outputs in results/:
    wf_summary.csv, wf_daily.csv, wf_choices.csv, wf_shortlist.csv,
    walk_forward_report.html, preregistration.json
Run:  python scripts/step06_walk_forward.py
"""
import base64
import io
import json
import os
from datetime import datetime

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

import _paths  # noqa: F401  (puts pre_open_box/ on sys.path)
import config
from pre_open.pipeline import MarketData
from pre_open.execution.exits import ExitConfig
from pre_open.analysis.walk_forward import (build_shortlist, find_config, simulate_shortlist, WalkForwardDesign,
                                            run_walk_forward, daily_stats)

FIRST_TEST_DAY = 252
PRIMARY = WalkForwardDesign("primary: train 252d, top 10, t-stat", 252, 21, 10, "t_stat")
SENSITIVITY = [
    WalkForwardDesign("train 252d, top 1, t-stat", 252, 21, 1, "t_stat"),
    WalkForwardDesign("train 126d, top 1, t-stat", 126, 21, 1, "t_stat"),
    WalkForwardDesign("anchored, top 1, t-stat", 0, 21, 1, "t_stat"),
    WalkForwardDesign("train 252d, top 1, mean R", 252, 21, 1, "mean_r"),
    WalkForwardDesign("train 126d, top 10, t-stat", 126, 21, 10, "t_stat"),
]
ORIGINAL_EXIT = ExitConfig("box", 0.0, 3.0, "none", 0.0, 0.0, "15:55")

BLUE = "#2a78d6"
ORANGE = "#eb6834"
AQUA = "#1baf7a"
YELLOW = "#eda100"
GRAY = "#8f8d87"
INK = "#0b0b0b"
INK_2 = "#52514e"
SURFACE = "#fcfcfb"
GRID = "#e6e5e1"


def paired_t(a, b):
    diff = np.asarray(a) - np.asarray(b)
    return float(diff.mean() / diff.std(ddof=1) * np.sqrt(len(diff)))


def chart(dates, series):
    fig, ax = plt.subplots(figsize=(8.6, 3.6))
    ax.set_facecolor(SURFACE)
    for side in ["top", "right"]:
        ax.spines[side].set_visible(False)
    for side in ["left", "bottom"]:
        ax.spines[side].set_color(GRID)
    ax.tick_params(colors=INK_2, labelsize=9)
    ax.grid(axis="y", color=GRID, linewidth=0.8)
    ax.set_axisbelow(True)
    for label, values, color in series:
        y = np.cumsum(values)
        ax.plot(dates, y, color=color, linewidth=2, label=label)
        ax.annotate("{:+.1f}R".format(y[-1]), xy=(dates[-1], y[-1]), xytext=(6, 0), textcoords="offset points",
                    va="center", fontsize=9, color=INK)
    ax.axhline(0, color=GRAY, linewidth=0.8)
    ax.set_ylabel("Cumulative R", color=INK_2, fontsize=9)
    ax.set_xlim(right=dates[-1] + pd.Timedelta(days=35))
    ax.legend(loc="upper left", bbox_to_anchor=(0.0, -0.12), ncol=2, frameon=False, fontsize=9)
    buf = io.BytesIO()
    fig.savefig(buf, format="png", dpi=150, bbox_inches="tight", facecolor=SURFACE)
    plt.close(fig)
    return '<img src="data:image/png;base64,' + base64.b64encode(buf.getvalue()).decode() + '"/>'


def main():
    res = config.RESULTS_DIR
    with open(os.path.join(res, "split.json")) as f:
        split = json.load(f)
    research_end = pd.Timestamp(split["research_end"])

    market = MarketData(data_file=config.DATA_FILE_1MIN, cache_file=config.CACHE_FILE_1MIN)
    all_days = market.trading_days()
    days = all_days[all_days <= research_end]
    print("Walk-forward days:", days[0].date(), "->", days[-1].date(), "(" + str(len(days)) + ")")
    print("Out-of-sample (trading) days:", days[FIRST_TEST_DAY].date(), "->", days[-1].date(),
          "(" + str(len(days) - FIRST_TEST_DAY) + ")")

    configs = build_shortlist()
    r, pts = simulate_shortlist(market, days, configs)
    pd.DataFrame({"config_id": np.arange(len(configs)), "name": [c.name for c in configs]}).to_csv(
        os.path.join(res, "wf_shortlist.csv"), index=False)
    print("Shortlist:", len(configs), "configs")

    oos = slice(FIRST_TEST_DAY, len(days))
    oos_dates = days[oos]
    daily_table = pd.DataFrame(index=oos_dates)
    summary_rows = []
    choices_all = []

    designs = [PRIMARY] + SENSITIVITY
    for design in designs:
        daily, choices = run_walk_forward(r, configs, design, FIRST_TEST_DAY)
        daily_table[design.name] = daily[oos]
        stats = daily_stats(daily[oos], oos_dates)
        stats["name"] = design.name
        stats["kind"] = "walk-forward"
        summary_rows.append(stats)
        choices = choices.assign(design=design.name,
                                 test_from=[str(days[c].date()) for c in choices["test_start"]])
        choices_all.append(choices)

    i_orig = find_config(configs, 5, ORIGINAL_EXIT, [])
    i_short = find_config(configs, 5, ORIGINAL_EXIT, ["short_only"])
    benchmarks = [
        ("fixed: original idea (5 min, box, 3R)", np.nan_to_num(r[i_orig, oos])),
        ("fixed: original idea, shorts only", np.nan_to_num(r[i_short, oos])),
        ("fixed: average of all 288 configs", np.nan_to_num(r[:, oos]).mean(axis=0)),
    ]
    for label, values in benchmarks:
        daily_table[label] = values
        stats = daily_stats(values, oos_dates)
        stats["name"] = label
        stats["kind"] = "benchmark"
        summary_rows.append(stats)

    # For context only: the best single config IN HINDSIGHT on the test days (not tradable)
    totals = np.nansum(r[:, oos], axis=1)
    best_hindsight = int(np.argmax(totals))
    values = np.nan_to_num(r[best_hindsight, oos])
    stats = daily_stats(values, oos_dates)
    stats["name"] = "hindsight best (not tradable): " + configs[best_hindsight].name
    stats["kind"] = "reference"
    summary_rows.append(stats)

    # Distribution of the 288 fixed configs on the test days
    fixed_totals = np.nansum(r[:, oos], axis=1)

    summary = pd.DataFrame(summary_rows)
    summary = summary[["kind", "name", "total_r", "mean_r_per_day", "t_stat_daily", "sharpe_annual",
                       "max_drawdown_r", "months_positive", "worst_month_r", "days"]]
    primary_daily = daily_table[PRIMARY.name].values
    paired_vs_orig = paired_t(primary_daily, benchmarks[0][1])
    paired_vs_short = paired_t(primary_daily, benchmarks[1][1])
    paired_vs_avg = paired_t(primary_daily, benchmarks[2][1])

    summary.to_csv(os.path.join(res, "wf_summary.csv"), index=False, float_format="%.4f")
    daily_table.to_csv(os.path.join(res, "wf_daily.csv"), float_format="%.5f")
    choices = pd.concat(choices_all, ignore_index=True)
    choices.to_csv(os.path.join(res, "wf_choices.csv"), index=False, float_format="%.4f")

    pd.set_option("display.width", 220)
    print(summary.round(3).to_string(index=False))
    print("Paired t primary vs original:", round(paired_vs_orig, 2), " vs shorts only:", round(paired_vs_short, 2),
          " vs shortlist average:", round(paired_vs_avg, 2))
    print("Fixed configs on test days: median total", round(float(np.median(fixed_totals)), 1),
          "R, share positive", round(float((fixed_totals > 0).mean()), 2))

    # ---------------------------------------------------------------- what the primary design picked
    prim = choices[choices["design"] == PRIMARY.name]
    pick_counts = {}
    for text in prim["picks"]:
        for p in text.split(","):
            if p != "":
                name = configs[int(p)].name
                pick_counts[name] = pick_counts.get(name, 0) + 1
    picks_table = pd.DataFrame(sorted(pick_counts.items(), key=lambda kv: -kv[1]), columns=["config", "windows picked"])
    n_windows = len(prim)
    all_picks = []
    for k in pick_counts:
        for _ in range(pick_counts[k]):
            all_picks.append(k)
    share_short = float(np.mean(["short_only" in k for k in all_picks]))
    share_calm = float(np.mean(["vol_regime_low" in k for k in all_picks]))
    first_half = prim.head(len(prim) // 2)
    calm_first = []
    for text in first_half["picks"]:
        for p in text.split(","):
            if p != "":
                calm_first.append("vol_regime_low" in configs[int(p)].name)
    share_calm_first = float(np.mean(calm_first))
    single = choices[choices["design"] == SENSITIVITY[0].name][["test_from", "best_name", "train_t", "test_r", "test_trades"]]

    # ---------------------------------------------------------------- pre-registration for the hold-out
    prereg = {
        "written_at": datetime.now().isoformat(timespec="seconds"),
        "rule": "Decided before opening the hold-out. Run step07_holdout_test.py ONCE. Do not change these after seeing the hold-out.",
        "holdout_range_bars": [split["holdout_start"], split["holdout_end"]],
        "fresh_1min_after": split["holdout_end"],
        "fixed_configs": {
            "original_both_sides": configs[i_orig].name,
            "original_shorts_only": configs[i_short].name,
        },
        "walk_forward_primary": {
            "train_days": PRIMARY.train_days, "test_days": PRIMARY.test_days,
            "top_k": PRIMARY.top_k, "objective": PRIMARY.objective,
            "shortlist": "pre_open/analysis/walk_forward.py build_shortlist() (288 configs)",
            "data": "1 min bars, training uses only past days",
        },
        "success_rule": ("Call it working if, on the hold-out + fresh 1 min data together, the config has a mean R per "
                         "trade > 0 and the shorts-only version is not worse than both sides. A t-stat above 2 is not "
                         "expected with ~220 days; the point is to see if the sign holds."),
    }
    with open(os.path.join(res, "preregistration.json"), "w") as f:
        json.dump(prereg, f, indent=2)

    # ---------------------------------------------------------------- report
    chart_html = chart(oos_dates, [
        ("Walk-forward primary (top 10)", primary_daily, BLUE),
        ("Fixed: original idea", benchmarks[0][1], AQUA),
        ("Fixed: original idea, shorts only", benchmarks[1][1], ORANGE),
        ("Fixed: average of the 288", benchmarks[2][1], GRAY),
    ])
    fmt = lambda x: "{:.2f}".format(x)
    html = REPORT.format(
        css=CSS,
        wf_days=str(days[0].date()) + " to " + str(days[-1].date()),
        oos_days=str(oos_dates[0].date()) + " to " + str(oos_dates[-1].date()) + ", " + str(len(oos_dates)) + " days",
        n_windows=n_windows,
        chart=chart_html,
        summary=summary.to_html(index=False, float_format=fmt, border=0, classes="tbl"),
        paired_orig=fmt(paired_vs_orig), paired_short=fmt(paired_vs_short), paired_avg=fmt(paired_vs_avg),
        fixed_median=fmt(float(np.median(fixed_totals))), fixed_pos="{:.0f}%".format(100 * float((fixed_totals > 0).mean())),
        share_short="{:.0f}%".format(100 * share_short),
        share_calm="{:.0f}%".format(100 * share_calm),
        share_calm_first="{:.0f}%".format(100 * share_calm_first),
        picks=picks_table.head(15).to_html(index=False, border=0, classes="tbl"),
        single=single.to_html(index=False, float_format=fmt, border=0, classes="tbl"),
        prereg="<pre>" + json.dumps(prereg, indent=2) + "</pre>",
    )
    with open(os.path.join(res, "walk_forward_report.html"), "w") as f:
        f.write(html)
    print("Report: " + os.path.join(res, "walk_forward_report.html"))


CSS = """
body { font-family: -apple-system, 'Segoe UI', Helvetica, Arial, sans-serif; background: #fcfcfb; color: #0b0b0b;
       max-width: 940px; margin: 32px auto; padding: 0 20px; line-height: 1.5; font-size: 15px; }
h1 { font-size: 26px; margin-bottom: 4px; } h2 { font-size: 19px; margin-top: 34px; border-bottom: 1px solid #e6e5e1; }
.sub { color: #52514e; margin-top: 0; }
.tbl { border-collapse: collapse; font-size: 12.5px; margin: 8px 0 14px 0; }
.tbl th { text-align: left; color: #52514e; font-weight: 600; border-bottom: 1px solid #d5d4cf; padding: 4px 10px 4px 0; }
.tbl td { padding: 3px 10px 3px 0; border-bottom: 1px solid #efeee9; font-variant-numeric: tabular-nums; }
img { max-width: 100%; } pre { background: #f3f2ee; padding: 10px; font-size: 12px; overflow-x: auto; }
.note { color: #52514e; font-size: 13px; }
"""

REPORT = """<!DOCTYPE html><html><head><meta charset="utf-8"><title>Walk-forward, pre-open box breakout</title>
<style>{css}</style></head><body>
<h1>Walk-forward: pre-open box breakout</h1>
<p class="sub">288-config shortlist, 1 min bars {wf_days}. Trading (out-of-sample) days: {oos_days}, {n_windows} monthly windows.</p>

<h2>Result</h2>
{chart}
{summary}
<p class="note">Daily R: R of the day (0 on days without trade). For top 10, each config takes 1/10 of the risk.
t_stat_daily uses every day, so it is lower than a per-trade t-stat. "Hindsight best" is the best config chosen
AFTER seeing the test days: it is only there to show the ceiling, nobody could trade it.</p>
<p>Paired t-stat of the daily difference, primary walk-forward minus: original idea {paired_orig},
shorts-only original {paired_short}, average of the 288 {paired_avg}.
(Above +2 would mean re-optimising clearly helps.)</p>
<p>The 288 fixed configs on the same days: median total {fixed_median}R, {fixed_pos} of them positive.</p>

<h2>What the primary design picked, and why it lost</h2>
<p>Share of picks with the calm-volatility filter: {share_calm} overall, {share_calm_first} in the first half of the windows.
Those configs were the best in 2024, a calm year. 2025 was volatile, so the filter blocked most trades
and the walk-forward missed the big moves. Share of picks that are shorts only: {share_short}.
A shorts-only config has half the trades, so its t-stat is lower for the same edge, and the ranking rarely picks it.
Re-optimising chases the last regime. A fixed simple rule did better.</p>
{picks}
<h2>Classic walk-forward (top 1, train 252d): choice per window</h2>
{single}

<h2>Important limit</h2>
<p>The shortlist (sides, exits, filters) was chosen by looking at these same years. So this walk-forward only tests
if <b>re-optimising inside the shortlist</b> helps. It does not prove the shortlist itself. The clean test is the
hold-out: range bars 2025-12-12 to 2026-03-13 plus the 1 min data after that.</p>

<h2>Frozen plan for the hold-out</h2>
{prereg}
</body></html>
"""

if __name__ == "__main__":
    main()
