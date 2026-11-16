"""
Step 13: report for the stop management study (results/stops_report.html).
Reads results/stops/ (step 12). Run step12_stops.py first.

Run:  python scripts/step13_stops_report.py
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

ST = os.path.join(config.RESULTS_DIR, "stops")
BLUE = "#2a78d6"
ORANGE = "#eb6834"
AQUA = "#1baf7a"
GRAY = "#8f8d87"
INK = "#0b0b0b"
INK_2 = "#52514e"
SURFACE = "#fcfcfb"
GRID = "#e6e5e1"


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
    ax.tick_params(colors=INK_2, labelsize=9)
    ax.grid(axis="y", color=GRID, linewidth=0.8)


def chart_equity(daily_ny, daily_cn):
    """Two small charts, one per session: cumulative R of three exits."""
    fig, axes = plt.subplots(1, 2, figsize=(10, 3.6), sharey=False)
    series = [("today", "Today: fixed stop", BLUE), ("step 1R, same target", "Your idea: step every 1R", ORANGE),
              ("best on discovery", "Best rule on discovery", AQUA)]
    for ax, (title, df) in zip(axes, [("New York shorts (target 3R)", daily_ny), ("China both sides (target 5R)", daily_cn)]):
        style(ax)
        ends = []
        for key, label, color in series:
            y = df[key].cumsum()
            ax.plot(y.index, y.values, color=color, linewidth=2, label=label)
            ends.append([y.iloc[-1], y.iloc[-1]])
        # end labels: push apart so they never overlap
        span = max(abs(e[0]) for e in ends) + 1.0
        gap = 0.07 * span
        order = sorted(range(len(ends)), key=lambda k: ends[k][0])
        for a, b in zip(order[:-1], order[1:]):
            if ends[b][1] - ends[a][1] < gap:
                ends[b][1] = ends[a][1] + gap
        for k in range(len(ends)):
            ax.annotate("{:+.0f}R".format(ends[k][0]), xy=(df.index[-1], ends[k][1]), xytext=(5, 0),
                        textcoords="offset points", fontsize=9, color=INK, va="center")
        ax.axvline(pd.Timestamp(config.VALIDATION_START), color=GRAY, linestyle="--", linewidth=1)
        ax.text(pd.Timestamp(config.VALIDATION_START), ax.get_ylim()[1], " validation", fontsize=8, color=INK_2, va="top")
        ax.axhline(0, color=GRAY, linewidth=0.8)
        ax.set_title(title, fontsize=10.5, color=INK, loc="left")
        ax.set_ylabel("Cumulative R", color=INK_2, fontsize=9)
        ax.set_xlim(right=df.index[-1] + pd.Timedelta(days=110))
        for lab in ax.get_xticklabels():
            lab.set_rotation(0)
        ax.xaxis.set_major_locator(plt.matplotlib.dates.YearLocator())
        ax.xaxis.set_major_formatter(plt.matplotlib.dates.DateFormatter("%Y"))
    axes[0].legend(loc="upper left", bbox_to_anchor=(0, -0.1), ncol=3, frameon=False, fontsize=9)
    return to_img(fig)


def chart_breakeven(grid):
    """Mean R per trade when the stop goes to breakeven at +X R (same target as today)."""
    fig, ax = plt.subplots(figsize=(7.2, 3.4))
    style(ax)
    levels = [0.5, 1.0, 1.5, 2.0]
    labels = ["+0.5R", "+1R", "+1.5R", "+2R", "never\n(today)"]
    for name, tp, color in [("New York shorts", 3, ORANGE), ("China both sides", 5, AQUA)]:
        g = grid[grid.session == name].set_index("rule")
        y = []
        for lv in levels:
            if float(lv).is_integer():
                txt = str(int(lv))
            else:
                txt = str(lv)
            y.append(g.loc["breakeven at +" + txt + "R | target " + str(tp) + "R", "all mean R"])
        y.append(g.loc["fixed stop | target " + str(tp) + "R", "all mean R"])
        x = np.arange(len(y))
        ax.plot(x, y, color=color, linewidth=2, marker="o", markersize=6, label=name)
        for xi, yi in zip(x, y):
            ax.annotate("{:+.2f}".format(yi), xy=(xi, yi), xytext=(0, 7), textcoords="offset points",
                        fontsize=8.5, color=INK, ha="center")
    ax.set_xticks(np.arange(5))
    ax.set_xticklabels(labels)
    ax.set_xlabel("Stop moves to breakeven when the trade reaches", color=INK_2, fontsize=9)
    ax.set_ylabel("Mean R per trade (all data)", color=INK_2, fontsize=9)
    ax.set_ylim(bottom=0)
    ax.legend(loc="upper left", frameon=False, fontsize=9)
    return to_img(fig)


def main():
    grid = pd.read_csv(os.path.join(ST, "grid.csv"))
    why = pd.read_csv(os.path.join(ST, "why_step_1r.csv"))
    far = pd.read_csv(os.path.join(ST, "how_far_trades_go.csv"))
    robust = pd.read_csv(os.path.join(ST, "robustness.csv"))
    fam = pd.read_csv(os.path.join(ST, "families.csv"))
    final = pd.read_csv(os.path.join(ST, "final_versions.csv"))
    money = pd.read_csv(os.path.join(ST, "final_versions_dollars.csv"))
    port = pd.read_csv(os.path.join(ST, "portfolio.csv"))
    mc = pd.read_csv(os.path.join(ST, "portfolio_monte_carlo.csv"))
    prop = pd.read_csv(os.path.join(ST, "prop_firm_example.csv"))
    costs = pd.read_csv(os.path.join(ST, "costs.csv"))
    with open(os.path.join(ST, "summary.json")) as fh:
        summary = json.load(fh)

    # daily R per session and version (written by step 12)
    per_session = {}
    for key in ["newyork", "china"]:
        path = os.path.join(ST, "daily_" + key + ".csv")
        per_session[key] = pd.read_csv(path, index_col=0, parse_dates=True)

    def val(session, version, period, col):
        x = final[(final.session == session) & (final.version == version) & (final.period == period)]
        return float(x[col].iloc[0])

    def w(session, case, col):
        x = why[(why.session == session) & (why.case.str.startswith(case))]
        return float(x[col].iloc[0])

    ny_today = val("New York shorts", "today", "all", "mean R")
    ny_step = val("New York shorts", "step 1R, same target", "all", "mean R")
    cn_today = val("China both sides", "today", "all", "mean R")
    cn_step = val("China both sides", "step 1R, same target", "all", "mean R")
    ny_best_rule = summary["versions"]["newyork"][3][1]
    cn_best_rule = summary["versions"]["china"][3][1]
    far_ny = far[far.session == "New York shorts"].set_index("level R")
    far_cn = far[far.session == "China both sides"].set_index("level R")

    final_show = final.drop(columns=["rule"])
    rules_used = final[final.period == "all"][["session", "version", "rule"]]
    fam_show = fam[["session", "family", "best rule on D", "D mean R", "V mean R", "V gain vs today R/trade", "V gain t",
                    "all mean R", "all max DD R", "family median D gain", "family median V gain"]]

    html = TEMPLATE.format(
        css=CSS,
        n_rules=summary["n_rules"],
        ny_today="{:+.2f}".format(ny_today), ny_step="{:+.2f}".format(ny_step),
        ny_drop="{:.0f}%".format(100 * (1 - ny_step / ny_today)),
        cn_today="{:+.2f}".format(cn_today), cn_step="{:+.2f}".format(cn_step),
        cn_drop="{:.0f}%".format(100 * (1 - cn_step / cn_today)),
        ny_dd_today="{:.0f}".format(val("New York shorts", "today", "all", "max DD R")),
        ny_dd_step="{:.0f}".format(val("New York shorts", "step 1R, same target", "all", "max DD R")),
        ny_reach1="{:.0f}%".format(far_ny.loc[1.0, "trades that reach it %"]),
        ny_reach3="{:.0f}%".format(far_ny.loc[3.0, "trades that reach it %"]),
        ny_losers1="{:.0f}%".format(far_ny.loc[1.0, "full -1R losers that had reached it first %"]),
        cn_reach1="{:.0f}%".format(far_cn.loc[1.0, "trades that reach it %"]),
        cn_reach5="{:.0f}%".format(far_cn.loc[5.0, "trades that reach it %"]),
        ny_saved="{:+.0f}".format(w("New York shorts", "today: full stop", "difference R")),
        ny_saved_n=int(w("New York shorts", "today: full stop", "trades")),
        ny_lost_t="{:.0f}".format(-w("New York shorts", "today: target", "difference R")),
        ny_lost_t_n=int(w("New York shorts", "today: target", "trades")),
        ny_lost_x="{:.0f}".format(-w("New York shorts", "today: time", "difference R")),
        cn_saved="{:+.0f}".format(w("China both sides", "today: full stop", "difference R")),
        cn_lost="{:.0f}".format(-(w("China both sides", "today: target", "difference R") + w("China both sides", "today: time", "difference R"))),
        ny_best_rule=ny_best_rule, cn_best_rule=cn_best_rule,
        ny_best_d="{:+.3f}".format(val("New York shorts", "best on discovery", "discovery", "mean R")),
        ny_today_d="{:+.3f}".format(val("New York shorts", "today", "discovery", "mean R")),
        ny_best_v="{:+.3f}".format(val("New York shorts", "best on discovery", "validation", "mean R")),
        ny_today_v="{:+.3f}".format(val("New York shorts", "today", "validation", "mean R")),
        cn_best_all="{:+.3f}".format(val("China both sides", "best on discovery", "all", "mean R")),
        cn_best_dd="{:.1f}".format(val("China both sides", "best on discovery", "all", "max DD R")),
        cn_today_dd="{:.1f}".format(val("China both sides", "today", "all", "max DD R")),
        cn_best_vt="{:.2f}".format(float(grid[(grid.session == "China both sides") & (grid.rule == cn_best_rule)]["V gain t"].iloc[0])),
        ny_share_d="{:.0f}%".format(float(robust.iloc[0]["better than today on D %"])),
        cn_share_d="{:.0f}%".format(float(robust.iloc[1]["better than today on D %"])),
        ny_corr="{:.2f}".format(float(robust.iloc[0]["rank corr D->V of the gain"])),
        cn_corr="{:.2f}".format(float(robust.iloc[1]["rank corr D->V of the gain"])),
        equity=chart_equity(per_session["newyork"], per_session["china"]),
        be_chart=chart_breakeven(grid),
        why=tbl(why[why.trades > 0], 1), far=tbl(far, 1), robust=tbl(robust, 2), fam=tbl(fam_show, 3),
        final=tbl(final_show, 3), rules_used=tbl(rules_used), money=tbl(money, 0), port=tbl(port, 2), mc=tbl(mc, 2),
        prop=tbl(prop, 2), costs=tbl(costs, 3),
    )
    out = os.path.join(config.RESULTS_DIR, "stops_report.html")
    with open(out, "w") as fh:
        fh.write(html)
    print("written: " + out)


CSS = """
body { font-family: -apple-system, 'Segoe UI', Helvetica, Arial, sans-serif; background: #fcfcfb; color: #0b0b0b;
       max-width: 1040px; margin: 32px auto; padding: 0 20px; line-height: 1.55; font-size: 15px; }
h1 { font-size: 27px; margin-bottom: 4px; } h2 { font-size: 20px; margin-top: 40px; border-bottom: 1px solid #e6e5e1; padding-bottom: 4px; }
h3 { font-size: 15.5px; margin-top: 22px; } .sub { color: #52514e; margin-top: 0; }
.box { background: #f3f2ee; border-left: 4px solid #eb6834; padding: 12px 18px; margin: 18px 0; }
.tbl { border-collapse: collapse; font-size: 12.5px; margin: 8px 0 14px 0; }
.tbl th { text-align: left; color: #52514e; font-weight: 600; border-bottom: 1px solid #d5d4cf; padding: 4px 10px 4px 0; }
.tbl td { padding: 3px 10px 3px 0; border-bottom: 1px solid #efeee9; font-variant-numeric: tabular-nums; }
img { max-width: 100%; } .note { color: #52514e; font-size: 13px; } li { margin: 3px 0; }
"""

TEMPLATE = """<!DOCTYPE html><html><head><meta charset="utf-8"><title>Final rules with other stops</title>
<style>{css}</style></head><body>
<h1>Final rules with other stops</h1>
<p class="sub">Same entries as the bot (New York shorts, 5 min, 3R; China both sides, 2 min, 5R). Only the exit changes.
{n_rules} exit rules per session: breakeven, step every X R, trailing in R, trailing in ATR, trailing behind candles,
half off + runner, each with targets 2 to 8R or none. NQ, Jan 2024 to Nov 2026.</p>

<div class="box"><b>Verdict: keep the fixed stop.</b>
<ul>
<li><b>Your step idea loses money.</b> Step every 1R (stop to breakeven at +1R, to +1R at +2R, and so on)
drops New York from {ny_today}R to {ny_step}R per trade ({ny_drop} less) and China from {cn_today}R to {cn_step}R ({cn_drop} less).
The drawdown barely improves (New York {ny_dd_today}R to {ny_dd_step}R).</li>
<li><b>Why:</b> the winners often pull back before they pay. In New York {ny_reach1} of trades reach +1R, but only {ny_reach3} reach +3R.
The step stop saves {ny_saved}R on {ny_saved_n} trades that would have lost the full 1R. But {ny_lost_t_n} trades that would have
hit the 3R target first pulled back to the moved stop: that costs {ny_lost_t}R, plus {ny_lost_x}R on time exits.
China: {cn_saved}R saved, {cn_lost}R lost.</li>
<li><b>The earlier the stop moves, the worse.</b> The chart below shows it for breakeven, and the typical rule of every family
is below today in both periods. Only rules that move the stop very late (after +2R) or very far (3R behind) are close to today,
because they almost never move.</li>
<li><b>No rule clearly beats today.</b> Only {ny_share_d} (New York) and {cn_share_d} (China) of the rules beat today on the
discovery period. The best New York rule on discovery ({ny_best_rule}) made {ny_best_d}R vs {ny_today_d}R there,
then {ny_best_v}R vs {ny_today_v}R on validation: worse.</li>
<li><b>China, one rule to watch, not to use yet:</b> {cn_best_rule}. It makes about the same ({cn_best_all}R per trade) with a
smaller drawdown ({cn_best_dd}R vs {cn_today_dd}R). But the gain is tiny (validation t {cn_best_vt}) and it was the best of 279 rules.
That is what luck looks like. Do not change the bot for it.</li>
<li>These conclusions are stable: the ranking of the rules on discovery predicts the ranking on validation
(rank correlation {ny_corr} New York, {cn_corr} China). Moving the stop early is <b>consistently</b> bad, not bad by chance.</li>
</ul></div>

<h2>1. Today vs your step idea vs the best rule on discovery</h2>
{equity}
<p class="note">The best rule is chosen on discovery only (left of the dashed line). Validation is the test.
The flat part from April to August 2026 is a hole in the data, not a pause in trading.</p>
{final}
<h3>Rules behind each version</h3>
{rules_used}

<h2>2. Why moving the stop early hurts</h2>
{be_chart}
<p>Same target as today, the stop only goes to breakeven at a given profit. The earlier the move, the lower the result.</p>
<h3>How far the trades go (today's entry, no target)</h3>
{far}
<p class="note">"Full -1R losers that had reached it first": share of today's full losses that had first been in profit by that much.
New York: {ny_losers1} of full losers had reached +1R first. That is the money a breakeven stop saves. But {ny_reach1} reach +1R
and only {ny_reach3} reach +3R, so the stop also kills many future winners. China: {cn_reach1} reach +1R, {cn_reach5} reach +5R.</p>
<h3>Step every 1R vs today, trade by trade</h3>
{why}

<h2>3. Every family, best rule chosen on discovery</h2>
{fam}
<p class="note">"Gain" = R per trade vs today on the SAME trades (paired). "Family median" = the typical rule of the family.
Every family median is negative in both periods.</p>
{robust}

<h2>4. Money and prop firm (MNQ, $250 New York, $125 China)</h2>
{money}
<h3>Portfolio: New York + China at half risk (daily R)</h3>
{port}
<h3>12 months, whole months resampled</h3>
{mc}
<h3>Prop firm EXAMPLE: $50k account, $2,000 trailing drawdown, $3,000 target</h3>
{prop}
<p class="note">Check your firm's real rules. "Half edge" removes half of the average R from every trade.</p>

<h2>5. Costs</h2>
{costs}
<p class="note">More slippage hurts every version about the same. MNQ commission ($1.5 per contract) weighs more on China,
where the stops are smaller.</p>

<h2>Method</h2>
<ul class="note">
<li>Entries, first stop and sizing are exactly the bot's. Today's version reproduces the earlier results exactly
(New York 328 trades, China 633 trades).</li>
<li>4-tick range bars (1 point each). On each bar: time exit, then stop, then target. If the stop and the target are in the same bar, the stop wins.
A moved stop is only used from the next bar. A bar that opens beyond the stop fills at the open.</li>
<li>Candle trail: the last COMPLETED candle only (no look-ahead). ATR = ATR(14) of 5 min candles at the signal.</li>
<li>Half off + runner needs at least 2 contracts. With 1 MNQ you cannot do it.</li>
<li>Discovery = Jan 2024 to 11 Dec 2025, validation = 12 Dec 2025 to Nov 2026.</li>
</ul>
</body></html>
"""


if __name__ == "__main__":
    main()
