"""
Step 9: final report and trading plan (results/final_report.html).

Uses the merged data (643 days) and the results of step 8 (results/study/).
Final rules (decided in step 8, not changed here):
    5 min candles, SHORTS ONLY, stop at the box high, target 3R, no trailing, flat at 15:55 New York.

Run:  python scripts/step09_final_report.py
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
from pre_open.pipeline import MarketData, Candidates
from pre_open.execution.exits import ExitConfig
from pre_open.analysis.single import run_single
from pre_open.analysis.money import basic_stats, monthly_block_bootstrap, kill_switch_levels, prop_firm_simulation

FINAL_EXIT = ExitConfig("box", 0.0, 3.0, "none", 0.0, 0.0, "15:55")
OUT = os.path.join(config.RESULTS_DIR, "final")
STUDY = os.path.join(config.RESULTS_DIR, "study")
SEED = 11
MNQ_POINT_VALUE = 2.0
MNQ_COMMISSION_RT = 1.5        # dollars per contract, round turn (check your broker)
NQ_COMMISSION_POINTS = config.COMMISSION_PER_ROUND_TURN / config.POINT_VALUE
PROP_EXAMPLES = [(50000, 2000, 3000), (100000, 3000, 6000), (150000, 4500, 9000)]   # EXAMPLES: use your firm's rules
PROP_RISKS = [150, 250, 400]

BLUE = "#2a78d6"
ORANGE = "#eb6834"
AQUA = "#1baf7a"
GRAY = "#8f8d87"
INK = "#0b0b0b"
INK_2 = "#52514e"
SURFACE = "#fcfcfb"
GRID = "#e6e5e1"


def style(ax):
    ax.set_facecolor(SURFACE)
    for side in ["top", "right"]:
        ax.spines[side].set_visible(False)
    for side in ["left", "bottom"]:
        ax.spines[side].set_color(GRID)
    ax.tick_params(colors=INK_2, labelsize=9)
    ax.grid(axis="y", color=GRID, linewidth=0.8)
    ax.set_axisbelow(True)


def to_img(fig):
    buf = io.BytesIO()
    fig.savefig(buf, format="png", dpi=150, bbox_inches="tight", facecolor=SURFACE)
    plt.close(fig)
    return '<img src="data:image/png;base64,' + base64.b64encode(buf.getvalue()).decode() + '"/>'


def tbl(df, digits=2):
    return df.to_html(index=False, border=0, classes="tbl", float_format=lambda x: ("{:." + str(digits) + "f}").format(x))


def chart_equity(shorts, both, longs):
    fig, ax = plt.subplots(figsize=(8.8, 3.7))
    style(ax)
    for label, t, color in [("Shorts only (final rules)", shorts, ORANGE), ("Both sides", both, BLUE), ("Longs only", longs, AQUA)]:
        y = t["r"].cumsum().values
        x = t["trade_date"].values
        ax.plot(x, y, color=color, linewidth=2, label=label)
        ax.annotate("{:+.0f}R".format(y[-1]), xy=(x[-1], y[-1]), xytext=(6, 0), textcoords="offset points",
                    fontsize=9, color=INK, va="center")
    ax.axvline(pd.Timestamp(config.VALIDATION_START), color=GRAY, linestyle="--", linewidth=1)
    ax.text(pd.Timestamp(config.VALIDATION_START), ax.get_ylim()[1], "  validation (Dec 2025 ->)", fontsize=8,
            color=INK_2, va="top")
    ax.axhline(0, color=GRAY, linewidth=0.8)
    ax.text(pd.Timestamp("2026-06-01"), ax.get_ylim()[0] + 4, "no data\nApr-Jul 2026", fontsize=8, color=INK_2, ha="center")
    ax.set_ylabel("Cumulative R", color=INK_2, fontsize=9)
    ax.set_xlim(right=shorts["trade_date"].iloc[-1] + pd.Timedelta(days=70))
    ax.legend(loc="upper left", bbox_to_anchor=(0, -0.12), ncol=3, frameon=False, fontsize=9)
    return to_img(fig)


def chart_mc(results):
    fig, ax = plt.subplots(figsize=(8.8, 3.2))
    style(ax)
    lo = min(np.percentile(v[0], 0.5) for v in results.values())
    hi = max(np.percentile(v[0], 99.5) for v in results.values())
    bins = np.linspace(lo, hi, 60)
    colors = {"historical edge": ORANGE, "half the edge": BLUE, "no edge": GRAY}
    for label, (finals, _) in results.items():
        ax.hist(finals, bins=bins, histtype="step", linewidth=2, color=colors[label], label=label)
    ax.axvline(0, color=INK_2, linewidth=0.8)
    ax.set_xlabel("Total R after 12 months (10,000 simulated years, real months drawn at random)", color=INK_2, fontsize=9)
    ax.set_ylabel("Simulated years", color=INK_2, fontsize=9)
    ax.legend(frameon=False, fontsize=9)
    return to_img(fig)


def chart_kill(bands, levels):
    fig, ax = plt.subplots(figsize=(8.8, 3.2))
    style(ax)
    ax.fill_between(bands["n"], bands["p5"], bands["p95"], color=BLUE, alpha=0.15, linewidth=0, label="90% of normal paths")
    ax.plot(bands["n"], bands["p50"], color=BLUE, linewidth=2, label="median path")
    ax.plot(bands["n"], bands["p5"], color=ORANGE, linewidth=2, label="stop-and-review line (5th percentile)")
    for _, row in levels.iterrows():
        ax.annotate("{:+.1f}R".format(row["pct5"]), xy=(row["after_trades"], row["pct5"]), xytext=(0, -12),
                    textcoords="offset points", ha="center", fontsize=8, color=INK)
    ax.axhline(0, color=GRAY, linewidth=0.8)
    ax.set_xlabel("Number of live trades", color=INK_2, fontsize=9)
    ax.set_ylabel("Cumulative R", color=INK_2, fontsize=9)
    ax.legend(frameon=False, fontsize=9, loc="upper left")
    return to_img(fig)


def main():
    os.makedirs(OUT, exist_ok=True)
    rng = np.random.default_rng(SEED)
    market = MarketData(bars=load_combined_bars())
    days = market.trading_days()

    shorts = run_single(market, 5, FINAL_EXIT, ["short_only"], days)
    both = run_single(market, 5, FINAL_EXIT, [], days)
    longs = run_single(market, 5, FINAL_EXIT, ["long_only"], days)
    shorts.to_csv(os.path.join(OUT, "final_rules_trades.csv"), index=False)

    stats_rows = []
    for label, t in [("Shorts only (final)", shorts), ("Both sides", both), ("Longs only", longs)]:
        s = basic_stats(t)
        s["version"] = label
        stats_rows.append(s)
    stats = pd.DataFrame(stats_rows)[["version", "trades", "trades_per_month", "win_rate", "avg_win_r", "avg_loss_r",
                                      "mean_r", "t_stat", "profit_factor", "total_r", "max_drawdown_r",
                                      "longest_losing_streak", "months_positive"]]
    s_final = stats_rows[0]

    year = shorts.groupby(shorts["trade_date"].dt.year)["r"].agg(["count", "mean", "sum"]).reset_index()
    year.columns = ["year", "trades", "mean R", "total R"]
    risk_pct = np.percentile(shorts["risk_pts"], [10, 25, 50, 75, 90])
    reasons = shorts["exit_reason"].value_counts(normalize=True)
    hold = float(((shorts["exit_time"] - shorts["entry_time"]).dt.total_seconds() / 60).median())

    # ---------------------------------------------------------------- costs
    cost_rows = []
    for slip in [1, 2, 4, 8]:
        for label, comm in [("NQ, $4.5 round turn", NQ_COMMISSION_POINTS), ("MNQ, $1.5 round turn", MNQ_COMMISSION_RT / MNQ_POINT_VALUE)]:
            config.SLIPPAGE_TICKS = slip
            market.slip = slip * config.TICK_SIZE
            market.commission_points = comm
            c = Candidates(market, 5, days)
            t = run_single(market, 5, FINAL_EXIT, ["short_only"], days, cands=c)
            cost_rows.append({"slippage (ticks per market order)": slip, "contract and commission": label,
                              "mean R per trade": t["r"].mean(), "total R": t["r"].sum()})
    config.SLIPPAGE_TICKS = 1
    market.slip = config.TICK_SIZE
    market.commission_points = NQ_COMMISSION_POINTS
    costs = pd.DataFrame(cost_rows)

    # ---------------------------------------------------------------- 12-month simulation
    mu = float(shorts["r"].mean())
    mc = {}
    mc_rows = []
    for label, shift in [("historical edge", 0.0), ("half the edge", -0.5 * mu), ("no edge", -mu)]:
        finals, dds, counts = monthly_block_bootstrap(shorts, 12, 10000, shift, rng)
        mc[label] = (finals, dds)
        mc_rows.append({"scenario": label, "median 12-month R": np.median(finals), "bad year (5%)": np.percentile(finals, 5),
                        "good year (95%)": np.percentile(finals, 95), "chance of a losing year": np.mean(finals < 0),
                        "median max drawdown R": np.median(dds), "bad max drawdown (5%) R": np.percentile(dds, 5),
                        "trades per year": np.median(counts)})
    mc_table = pd.DataFrame(mc_rows)

    sizing_rows = []
    hist = mc_table.iloc[0]
    half = mc_table.iloc[1]
    for risk in [0.25, 0.5, 1.0, 2.0]:
        sizing_rows.append({"risk per trade (% of account)": risk,
                            "median year, historical edge (%)": hist["median 12-month R"] * risk,
                            "median year, half edge (%)": half["median 12-month R"] * risk,
                            "bad drawdown, half edge (%)": half["bad max drawdown (5%) R"] * risk})
    sizing = pd.DataFrame(sizing_rows)

    # ---------------------------------------------------------------- kill switch and proof
    levels, bands = kill_switch_levels(shorts["r"].values, [20, 40, 60, 100, 150], 20000, rng)
    sd = float(shorts["r"].std(ddof=1))
    n_proof_hist = int(round((2 * sd / mu) ** 2))
    n_proof_half = int(round((2 * sd / (mu / 2)) ** 2))

    # ---------------------------------------------------------------- prop firm (examples)
    prop_rows = []
    for acct, dd, target in PROP_EXAMPLES:
        for risk in PROP_RISKS:
            for label, cut in [("historical", 0.0), ("half edge", 0.5)]:
                res = prop_firm_simulation(shorts, acct, dd, target, risk, MNQ_POINT_VALUE, MNQ_COMMISSION_RT,
                                           NQ_COMMISSION_POINTS, 400, 4000, rng, edge_haircut=cut)
                prop_rows.append({"account": acct, "trailing DD $": dd, "target $": target, "risk per trade $": risk,
                                  "edge": label, "pass": res["pass"], "fail": res["fail"],
                                  "median trades to pass": res["median_trades_to_pass"],
                                  "trades skipped (box too big)": res["share_trades_skipped"]})
    prop = pd.DataFrame(prop_rows)
    p250 = prop[prop["risk per trade $"] == 250]
    p250_hist = p250[p250["edge"] == "historical"]["pass"]
    half_all = prop[prop["edge"] == "half edge"]["pass"]
    skip150 = float(prop[prop["risk per trade $"] == 150]["trades skipped (box too big)"].iloc[0])
    skip250 = float(prop[prop["risk per trade $"] == 250]["trades skipped (box too big)"].iloc[0])
    prop_text = ("With the historical edge, $250 risk per trade passes " + "{:.0f}% to {:.0f}%".format(100 * p250_hist.min(), 100 * p250_hist.max())
                 + " of the time in these examples. With half the edge, the best setting passes "
                 + "{:.0f}%".format(100 * half_all.max()) + " of the time and the median setting "
                 + "{:.0f}%".format(100 * half_all.median()) + ": at best a coin flip. So a prop evaluation is a cheap way to trade this edge with a capped loss (the fee), "
                 + "not a sure income. Keep the risk near $250: with $150 the box is too big for 1 MNQ on "
                 + "{:.0f}% of days and you skip those trades; with $250 only {:.0f}%.".format(100 * skip150, 100 * skip250))

    # ---------------------------------------------------------------- study results (step 8)
    validation = pd.read_csv(os.path.join(STUDY, "validation.csv"))
    pbo = pd.read_csv(os.path.join(STUDY, "pbo.csv"))
    null_d = pd.read_csv(os.path.join(STUDY, "null_discovery.csv"))
    grid_dv = pd.read_csv(os.path.join(STUDY, "grid_discovery_to_validation.csv"))
    with open(os.path.join(STUDY, "summary.json")) as fh:
        study_summary = json.load(fh)
    dd_driven = validation[validation["candidate"].str.startswith("data-driven")]
    base_v = validation[validation["candidate"].str.startswith("BASE")].iloc[0]
    n_dd_beat = int((dd_driven["V total R"] > base_v["V total R"]).sum())
    new_f = validation[validation["candidate"].str.contains("NEW")].copy()
    new_f["filter"] = new_f["candidate"].str.replace("base shorts + NEW ", "", regex=False)
    new_f = new_f[["filter", "D trades", "D mean R", "D t", "V trades", "V mean R", "V t", "V total R"]]
    others = validation[~validation["candidate"].str.contains("NEW") & ~validation["candidate"].str.startswith("data-driven")]
    others = others[["candidate", "D trades", "D mean R", "D t", "V trades", "V mean R", "V t", "V total R", "V max DD"]]
    dd_show = dd_driven[["candidate", "D trades", "D mean R", "D t", "V trades", "V mean R", "V t", "V total R"]].copy()
    dd_show["candidate"] = dd_show["candidate"].str.replace("data-driven: ", "", regex=False)

    summary = {
        "trades": s_final["trades"], "mean_r": s_final["mean_r"], "t": s_final["t_stat"],
        "pf": s_final["profit_factor"], "dd": s_final["max_drawdown_r"], "streak": s_final["longest_losing_streak"],
        "per_month": s_final["trades_per_month"], "win": s_final["win_rate"],
        "n_proof_hist": n_proof_hist, "n_proof_half": n_proof_half,
    }
    with open(os.path.join(OUT, "final_summary.json"), "w") as fh:
        json.dump(summary, fh, indent=1)
    for name, df in [("costs", costs), ("monte_carlo_12m", mc_table), ("sizing", sizing), ("kill_switch", levels),
                     ("prop_firm_examples", prop), ("stats", stats), ("by_year", year)]:
        df.to_csv(os.path.join(OUT, name + ".csv"), index=False, float_format="%.4f")

    l40 = levels[levels["after_trades"] == 40].iloc[0]
    l100 = levels[levels["after_trades"] == 100].iloc[0]
    html = TEMPLATE.format(
        css=CSS,
        n_days=len(days), first_day=str(days[0].date()), last_day=str(days[-1].date()),
        trades=s_final["trades"], per_month="{:.1f}".format(s_final["trades_per_month"]),
        win="{:.0f}%".format(100 * s_final["win_rate"]), mean_r="{:+.2f}".format(s_final["mean_r"]),
        t="{:.2f}".format(s_final["t_stat"]), pf="{:.2f}".format(s_final["profit_factor"]),
        dd="{:.0f}".format(s_final["max_drawdown_r"]), streak=s_final["longest_losing_streak"],
        avg_win="{:+.2f}".format(s_final["avg_win_r"]), avg_loss="{:+.2f}".format(s_final["avg_loss_r"]),
        equity=chart_equity(shorts, both, longs), stats=tbl(stats, 2), year=tbl(year, 2),
        risk_p10="{:.0f}".format(risk_pct[0]), risk_p50="{:.0f}".format(risk_pct[2]), risk_p90="{:.0f}".format(risk_pct[4]),
        risk_mnq="{:.0f}".format(risk_pct[2] * MNQ_POINT_VALUE), risk_nq="{:.0f}".format(risk_pct[2] * config.POINT_VALUE),
        pct_stop="{:.0f}%".format(100 * reasons.get("stop", 0)), pct_target="{:.0f}%".format(100 * reasons.get("target", 0)),
        pct_time="{:.0f}%".format(100 * reasons.get("time", 0)), hold="{:.0f}".format(hold),
        n_configs="10.3 million", null_p="{:.2f}".format(float(null_d.loc[0, "p_value"])),
        null_real="{:.2f}".format(float(null_d.loc[0, "real"])), null_med="{:.2f}".format(float(null_d.loc[0, "null_median"])),
        rank_corr="{:.2f}".format(study_summary["rank_corr_d_to_v"]),
        pbo=tbl(pbo, 3), grid_dv=tbl(grid_dv, 2), dd_driven=tbl(dd_show, 2), n_dd_beat=n_dd_beat,
        base_v_total="{:+.1f}".format(base_v["V total R"]), new_filters=tbl(new_f, 2), others=tbl(others, 2),
        costs=tbl(costs, 3), mc_chart=chart_mc(mc), mc=tbl(mc_table, 2), sizing=tbl(sizing, 2),
        kill_chart=chart_kill(bands, levels), kill=tbl(levels, 2),
        k40="{:+.1f}".format(l40["pct5"]), k100="{:+.1f}".format(l100["pct5"]),
        n_proof_hist=n_proof_hist, n_proof_half=n_proof_half,
        months_hist="{:.0f}".format(n_proof_hist / s_final["trades_per_month"]),
        years_half="{:.1f}".format(n_proof_half / s_final["trades_per_month"] / 12),
        prop=tbl(prop, 2), prop_text=prop_text,
    )
    with open(os.path.join(config.RESULTS_DIR, "final_report.html"), "w") as fh:
        fh.write(html)
    print("Final report written. Key numbers:", json.dumps(summary))


CSS = """
body { font-family: -apple-system, 'Segoe UI', Helvetica, Arial, sans-serif; background: #fcfcfb; color: #0b0b0b;
       max-width: 960px; margin: 32px auto; padding: 0 20px; line-height: 1.55; font-size: 15px; }
h1 { font-size: 27px; margin-bottom: 4px; } h2 { font-size: 20px; margin-top: 40px; border-bottom: 1px solid #e6e5e1; padding-bottom: 4px; }
h3 { font-size: 15.5px; margin-top: 22px; }
.sub { color: #52514e; margin-top: 0; }
.box { background: #f3f2ee; border-left: 4px solid #eb6834; padding: 12px 18px; margin: 18px 0; }
.rules { background: #f3f2ee; border-left: 4px solid #2a78d6; padding: 12px 18px; margin: 14px 0; }
.tbl { border-collapse: collapse; font-size: 12.5px; margin: 8px 0 14px 0; }
.tbl th { text-align: left; color: #52514e; font-weight: 600; border-bottom: 1px solid #d5d4cf; padding: 4px 10px 4px 0; }
.tbl td { padding: 3px 10px 3px 0; border-bottom: 1px solid #efeee9; font-variant-numeric: tabular-nums; }
img { max-width: 100%; } .note { color: #52514e; font-size: 13px; } li { margin: 3px 0; }
"""

TEMPLATE = """<!DOCTYPE html><html><head><meta charset="utf-8"><title>NQ pre-open box: final report and trading plan</title>
<style>{css}</style></head><body>
<h1>NQ pre-open box: final report and trading plan</h1>
<p class="sub">All data merged: {n_days} trading days, {first_day} to {last_day}. Range bars where available, 1 min bars for the gaps.</p>

<div class="box"><b>Bottom line</b>
<ul>
<li>One thing works and kept working on data it had not seen: <b>short the first 5 min close below the pre-open box</b>,
stop at the box high, target 3R. Over {trades} trades: {mean_r}R per trade, t = {t}, profit factor {pf}.</li>
<li>Everything else I tried on top of it (2.5 + 10.3 million configs, new filters, retest entries, candle-size mixes,
monthly re-optimisation) did <b>not</b> beat this simple version on unseen days.</li>
<li>The edge is real-looking but <b>small and bumpy</b>: worst drawdown {dd}R, {streak} losses in a row, about 1 month in 3 is negative.
Plan for half the backtest edge.</li>
<li>Your next unseen data is the future. Trade it small, with fixed rules, and a written stop rule.</li>
</ul></div>

<h2>1. The rules (frozen)</h2>
<div class="rules"><ol>
<li>Times are New York. Box = high and low from 09:00 to 09:30.</li>
<li>Build 5 min candles from 09:30. Take only the <b>first</b> candle that closes outside the box (closing before 15:00).</li>
<li>If it closes <b>below</b> the box low: sell at market at the start of the next candle. If the first close is above the box: no trade today.</li>
<li>Stop (stop-market) at the box high. Target (limit) at entry - 3 x (box high - entry). One bracket order (OCO).</li>
<li>No trailing, no breakeven. If still open at 15:55, close at market.</li>
<li>Skip NYSE holidays. Half days: same rules, the trade closes at the session end.</li>
<li>Size: fixed money risk per trade. Contracts = risk in $ / (box high - entry in points x $ per point), rounded down. If 0, skip.</li>
</ol></div>
<p>Typical trade: {win} winners. Average win {avg_win}R, average loss {avg_loss}R. {pct_stop} end at the stop, {pct_target} at the target,
{pct_time} at 15:55. Median time in the trade: {hold} minutes. Risk per trade: median {risk_p50} points
(10% of days below {risk_p10}, 10% above {risk_p90}). At the median that is ${risk_mnq} per MNQ or ${risk_nq} per NQ.</p>

<h2>2. How it did on all the data</h2>
{equity}
{stats}
{year}
<p>Longs are about flat over three years. They add trades and drawdown, not profit. That is why the final rules are shorts only.</p>

<h2>3. Does it work on unseen data? (the full test history)</h2>
<ol>
<li><b>Grid search</b> on Mar-Dec 2025 range bars: the original idea was slightly positive, nothing in 2.5 million configs beat luck.</li>
<li><b>Unseen 1 min data, 2024 to Mar 2025</b>: the original idea was positive for every candle size. The grid winners were average.</li>
<li><b>Walk-forward</b> (re-optimising every month): worse than the fixed rules.</li>
<li><b>Hold-out + your new file</b>, Dec 2025 to Nov 2026, opened once with frozen rules: shorts +0.34R per trade, same as before.
But the newest part (Aug-Nov 2026) was slightly negative.</li>
<li><b>Final study (this report)</b>: new ideas searched on Jan 2024 - Dec 11 2025 only, then the frozen list checked on the last 154 days.</li>
</ol>

<h3>Final study: is the best of {n_configs} configs better than luck?</h3>
<p>Best t-stat on discovery {null_real}, best by luck (coin-flip directions) {null_med} on average: p = {null_p}. No.
But the grid has more good configs than luck gives (more configs with t &gt; 3 than in 95% of random grids):
the shorts edge shows up in many variations.</p>
<h3>PBO: when you pick the in-sample winner, how often is it below average out-of-sample?</h3>
{pbo}
<p class="note">PBO 0.5 = picking the best is a coin flip. Choosing between exits helps a little (0.27 to 0.35).
Choosing a filter does not help at all (about 0.5).</p>
<h3>Whole grid: does the discovery ranking predict the validation days?</h3>
<p>Rank correlation {rank_corr}. Top configs keep a positive sign more often than average, but their size shrinks a lot.</p>
{grid_dv}
<h3>The 20 best data-driven configs (frozen before validation)</h3>
{dd_driven}
<p>Big in-sample numbers, much smaller on validation. {n_dd_beat} of 20 made more than the plain base on validation ({base_v_total}R).
The scalping ones (15 point stop, 1R target, trailing) lost money.</p>
<h3>Your new filter ideas (each added to the base, frozen before validation)</h3>
{new_filters}
<p>No new filter clearly improves the base in both periods with enough trades. news_0830 looked best in discovery and was 0 on validation.
on_range_large (wide overnight range) was +0.40R in both periods: the only consistent one, but with half the trades and a lower
total. Keep it on a watch list, do not trade it yet.</p>
<h3>Other ideas</h3>
{others}
<p>Retest entries (limit at the box edge) miss the best trades: the strong breakdowns never come back. Mixing candle sizes only dilutes.</p>

<h2>4. What to expect</h2>
{mc_chart}
{mc}
<p class="note">Each simulated year is 12 real months drawn at random (keeps bad months together). "Half the edge" removes half of the
average R from every trade. "No edge" shows what pure luck does with these trade sizes: it is the reason a 12-month loss is possible even
if the edge is real.</p>

<h3>Costs do not kill it</h3>
{costs}
<p>The stop is wide (median {risk_p50} points), so a few ticks of slippage are a small part of 1R. Execution risk is low for this strategy.</p>

<h2>5. How much to risk</h2>
{sizing}
<p><b>Personal account: 0.25% to 0.5% per trade.</b> With half the edge, that is about +4% to +8% a year with a bad drawdown of
-8% to -16%. 1% per trade doubles both. Do not go above 1%: {streak} losses in a row happened in the backtest.</p>

<h3>Prop firm evaluation (EXAMPLE rules, replace with your firm's)</h3>
<p>MNQ only, ${mnq_comm} round turn assumed. Trailing max loss stops trailing at the start balance. 4,000 simulated evaluations each.</p>
{prop}
<p>{prop_text}</p>
<p>The trailing drawdown is the real enemy: this strategy needs room. Risk about 1/8 to 1/12 of the trailing drawdown per trade
(for example $250 on a $2,000 or $3,000 drawdown). Bigger risk passes faster when it works but fails much more often.
Small risk with a far target can take more than a year (about 9 trades a month).</p>

<h2>6. Live plan</h2>
<h3>Step 1: build it exactly (2 to 4 weeks)</h3>
<ul>
<li>Automate the rules in Sierra Chart (ACSIL): bar close at :35:00 for the 09:30 candle, New York time on the chart,
holiday list, OCO bracket (stop-market + limit), flatten at 15:55.</li>
<li>Run it in sim next to this backtest. Every day, check the live trade is the same as the backtest trade (same day, same entry, same exit).
The goal is to find bugs and real slippage, not to judge the edge (too few trades).</li>
</ul>
<h3>Step 2: trade small</h3>
<ul>
<li>1 to 2 MNQ, or a prop evaluation with risk per trade about 1/10 of the trailing drawdown.</li>
<li>Write every trade in a journal: backtest R vs live R.</li>
</ul>
<h3>Step 3: stop rule (decide it now, not during a drawdown)</h3>
{kill_chart}
{kill}
<p>If cumulative live R is below the orange line, the strategy is doing worse than 95% of its normal paths: stop and review.
In numbers: below {k40}R after 40 trades, or below {k100}R after 100 trades. Also stop if the drawdown is deeper than -25R
(worse than anything in the backtest).</p>
<h3>Step 4: be patient about proof</h3>
<p>With this edge and this noise, about {n_proof_hist} trades (around {months_hist} months) are needed before live results alone
reach t = 2, if the edge is as big as in the backtest. If it is half as big: {n_proof_half} trades (about {years_half} years).
So you will not "prove" it live quickly. You trade it because of the backtest evidence, at a size where being wrong is cheap.</p>
<h3>Rules for yourself</h3>
<ul>
<li>Do not add filters or change exits after a bad month. We tested it: re-optimising made results worse.</li>
<li>Do not skip trades by feeling. Most of the profit comes from a few big 3R winners; skipping one can erase a month.</li>
<li>Do not trade the longs "to get more action". They are flat.</li>
</ul>

<h2>7. What would give more confidence (best next research)</h2>
<ul>
<li><b>Older NQ data (2019 to 2023)</b>: fully unseen, with the 2020 crash and the 2022 bear market. Even 1 min bars are enough
(1 min and range bars gave the same results, correlation 0.88). This is the most valuable test left.</li>
<li><b>The same rules on ES, YM and RTY</b>: if short breakouts of the pre-open box also work there, the edge is much more likely to be real.</li>
<li><b>Missing NQ months</b> (April to July 2026).</li>
<li>Then, if all of that holds: test on_range_large as a size multiplier (not a filter).</li>
</ul>
</body></html>
"""

if __name__ == "__main__":
    TEMPLATE = TEMPLATE.replace("{mnq_comm}", str(MNQ_COMMISSION_RT))
    main()
