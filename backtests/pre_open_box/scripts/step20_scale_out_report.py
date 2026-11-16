"""
Step 20: report for step 19 (results/scale_out_report.html).
Run:  python scripts/step20_scale_out_report.py   (after step19_scale_out.py)
"""
import base64
import io
import os

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

import _paths  # noqa: F401  (puts pre_open_box/ on sys.path)
import config

SO = os.path.join(config.RESULTS_DIR, "scale_out")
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


def chart(daily):
    fig, axes = plt.subplots(1, 2, figsize=(11, 3.6))
    series = [("A today", "Today: fixed stop", BLUE), ("B your idea (lock +1R at +2R)", "Lock +1R at +2R", ORANGE),
              ("C your idea as a ladder, no target", "Ladder from +2R, no target", AQUA)]
    for ax, sname in zip(axes, ["New York shorts", "China both sides"]):
        ax.set_facecolor(SURFACE)
        for side in ["top", "right"]:
            ax.spines[side].set_visible(False)
        for side in ["left", "bottom"]:
            ax.spines[side].set_color(GRID)
        ax.tick_params(colors=INK_2, labelsize=9)
        ax.grid(axis="y", color=GRID, linewidth=0.8)
        ends = []
        for key, label, color in series:
            y = daily[sname + " | " + key].cumsum()
            ax.plot(y.index, y.values, color=color, linewidth=2, label=label)
            ends.append([y.iloc[-1], y.iloc[-1]])
        span = max(abs(e[0]) for e in ends) + 1.0
        order = sorted(range(len(ends)), key=lambda k: ends[k][0])
        for a, b in zip(order[:-1], order[1:]):
            if ends[b][1] - ends[a][1] < 0.07 * span:
                ends[b][1] = ends[a][1] + 0.07 * span
        for e in ends:
            ax.annotate("{:+.0f}R".format(e[0]), xy=(daily.index[-1], e[1]), xytext=(5, 0), textcoords="offset points",
                        fontsize=9, color=INK, va="center")
        ax.axvline(pd.Timestamp(config.VALIDATION_START), color=GRAY, linestyle="--", linewidth=1)
        ax.axhline(0, color=GRAY, linewidth=0.8)
        ax.set_title(sname, fontsize=10.5, color=INK, loc="left")
        ax.set_ylabel("Cumulative R", color=INK_2, fontsize=9)
        ax.set_xlim(right=daily.index[-1] + pd.Timedelta(days=110))
        ax.xaxis.set_major_locator(plt.matplotlib.dates.YearLocator())
        ax.xaxis.set_major_formatter(plt.matplotlib.dates.DateFormatter("%Y"))
    axes[0].legend(loc="upper left", bbox_to_anchor=(0, -0.1), ncol=3, frameon=False, fontsize=9)
    return to_img(fig)


def main():
    cands = pd.read_csv(os.path.join(SO, "candidates_validation.csv"))
    why = pd.read_csv(os.path.join(SO, "why_your_idea.csv"))
    ends = pd.read_csv(os.path.join(SO, "how_trades_end.csv"))
    feas = pd.read_csv(os.path.join(SO, "contracts_feasibility.csv"))
    robust = pd.read_csv(os.path.join(SO, "robustness.csv"))
    prop = pd.read_csv(os.path.join(SO, "prop_firm.csv"))
    daily = pd.read_csv(os.path.join(SO, "daily_candidates.csv"), index_col=0, parse_dates=True)

    def c(setup, cand, col):
        x = cands[(cands.setup == setup) & (cands.candidate.str.startswith(cand))]
        return float(x[col].iloc[0])

    def e(setup, lvl, col):
        x = ends[(ends.setup == setup) & (ends.reached == lvl)]
        return float(x[col].iloc[0])

    def w(setup, case, col):
        x = why[(why.setup == setup) & (why.case.str.startswith(case))]
        return float(x[col].iloc[0])

    def p(cand, edge, col):
        x = prop[(prop.candidate.str.startswith(cand)) & (prop.edge == edge)]
        return float(x[col].iloc[0])

    html = TEMPLATE.format(
        css=CSS,
        ny_r2=e("New York shorts", "+2R", "share of trades %"),
        ny_r2_tp=e("New York shorts", "+2R", "then hit today's target %"),
        ny_r2_sl=e("New York shorts", "+2R", "then full -1R loss %"),
        ny_r1=e("New York shorts", "+1R", "share of trades %"),
        ny_r1_sl=e("New York shorts", "+1R", "then full -1R loss %"),
        ny_saved_n=int(w("New York shorts", "today full loss", "trades")),
        ny_saved=w("New York shorts", "today full loss", "difference R"),
        ny_lost_n=int(w("New York shorts", "today hit the target", "trades")),
        ny_lost=-w("New York shorts", "today hit the target", "difference R"),
        ny_today=c("New York shorts", "A", "all mean R"), ny_idea=c("New York shorts", "B", "all mean R"),
        ny_ladder=c("New York shorts", "C", "all mean R"),
        ny_win_today=c("New York shorts", "A", "all win %"), ny_win_idea=c("New York shorts", "B", "all win %"),
        cn_today=c("China both sides", "A", "all mean R"), cn_idea=c("China both sides", "B", "all mean R"),
        ny_v_idea_gain=c("New York shorts", "B", "V gain vs today"),
        ny_both=float(robust[(robust.setup == "New York shorts") & (robust.family == "all")]["better on both %"].iloc[0]),
        cn_both=float(robust[(robust.setup == "China both sides") & (robust.family == "all")]["better on both %"].iloc[0]),
        ny_one=float(feas[(feas.setup == "New York shorts") & (feas["risk per trade $"] == 250)]["1 contract %"].iloc[0]),
        p_today=p("A", "historical", "EV 12 months $"), p_idea=p("B", "historical", "EV 12 months $"),
        p_ladder=p("C", "historical", "EV 12 months $"),
        p_today_lose=100 * p("A", "historical", "chance to lose money"), p_idea_lose=100 * p("B", "historical", "chance to lose money"),
        equity=chart(daily),
        ends=tbl(ends, 1), why=tbl(why[why.trades > 0], 1), cands=tbl(cands, 3), robust=tbl(robust, 2),
        prop=tbl(prop, 2), feas=tbl(feas, 1),
    )
    out = os.path.join(config.RESULTS_DIR, "scale_out_report.html")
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

TEMPLATE = """<!DOCTYPE html><html><head><meta charset="utf-8"><title>Securing profit: staged stops and scale-outs</title>
<style>{css}</style></head><body>
<h1>Securing profit: staged stops and several contracts</h1>
<p class="sub">722 exit structures per setup: lock +L R at +T R, ladders, 2 and 3 contracts with their own targets and stop moves.
Same entries as the bot. MNQ commission. Choices on discovery (to Dec 2025), checked on validation, then on the Tradeify 50K account.</p>

<div class="box"><b>Verdict: keep the fixed stop and today's target. Securing profit costs more than it saves.</b>
<ul>
<li><b>The painful trades are rarer than they feel.</b> New York: {ny_r2:.0f}% of trades reach +2R. Of those, {ny_r2_tp:.0f}% go on to the 3R target
and only {ny_r2_sl:.0f}% come all the way back to the stop. {ny_r1:.0f}% reach +1R; of those, {ny_r1_sl:.0f}% end at -1R.</li>
<li><b>Your idea (lock +1R at +2R):</b> it saves {ny_saved:.0f}R on {ny_saved_n} trades that went +2R then lost, but it cuts {ny_lost_n} winners
that dipped back to +1R before reaching 3R: -{ny_lost:.0f}R. New York goes from {ny_today:+.3f}R to {ny_idea:+.3f}R per trade,
China from {cn_today:+.3f}R to {cn_idea:+.3f}R. The win rate only rises from {ny_win_today:.0f}% to {ny_win_idea:.0f}%.
On validation alone it was slightly better in New York ({ny_v_idea_gain:+.3f}R per trade), but much worse on discovery: no evidence of a gain.</li>
<li>As a ladder with no target: {ny_ladder:+.3f}R per trade in New York. Worse again.</li>
<li><b>No structure beats today in both periods:</b> {ny_both:.1f}% in New York, {cn_both:.1f}% for China. The best ones on discovery fell back on validation.</li>
<li><b>Prop firm:</b> expected value over 12 months ${p_today:,.0f} today vs ${p_idea:,.0f} with your idea and ${p_ladder:,.0f} with the ladder.
Chance to lose money {p_today_lose:.0f}% vs {p_idea_lose:.0f}%. The smoother path does not make passing easier.</li>
<li><b>Splitting is often impossible anyway:</b> at $250 risk, {ny_one:.0f}% of New York trades are 1 MNQ. You cannot split 1 contract.</li>
</ul></div>

<h2>1. Today vs your idea</h2>
{equity}
<p class="note">Dashed line: start of validation. The flat part from April to August 2026 is a hole in the data.</p>
<h3>Trade by trade: lock +1R at +2R vs today</h3>
{why}
<h3>What happens after a trade reaches +1R, +2R, +3R (today's exit)</h3>
{ends}

<h2>2. Frozen candidates on validation</h2>
<p class="note">A today; B and C your idea (fixed before the test); D, E, F best on discovery with 1, 2, 3 contracts; G best mean/sd on discovery.</p>
{cands}
<h3>Robustness: share of structures better than today</h3>
{robust}

<h2>3. Tradeify Select 50K (NY $200 + China $100 per trade, exact sizing)</h2>
{prop}

<h2>4. Can you split the position?</h2>
{feas}
<p class="note">Contracts from the bot's sizing (min 1, max loss 1.6 x risk). A 2-contract structure needs 2+ contracts, a 3-contract one needs 3+.</p>

<h2>Method</h2>
<ul class="note">
<li>Stops move only from the next bar after the trigger is reached. Stop and target in the same bar: stop. Stops and time exits pay 1 tick.</li>
<li>Several contracts = weighted average of single legs on the same price path (exact fractions; real trades need whole contracts).</li>
<li>MNQ commission $1.50 per contract, so today shows about 0.01R less than in earlier steps.</li>
<li>Discovery = Jan 2024 to 11 Dec 2025, validation = 12 Dec 2025 to 13 Nov 2026.</li>
</ul>
</body></html>
"""


if __name__ == "__main__":
    main()
