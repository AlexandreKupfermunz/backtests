"""
Step 21: does the best R:R converge? (not walk-forward: only the stability of the best target)

For each open (New York shorts, China both sides, China longs only), with the bot's entries and fixed stop:
  - R per trade for targets 1, 1.5, 2, 2.5, 3, 4, 5, 6, 8R and none (MNQ commission, 1 tick slippage).
  - Rolling windows of 2, 3 and 4 calendar months, moving 1 month at a time.
  - In each window: the best target (highest mean R), the rank of every target, and how much R per trade
    today's target (NY 3R, China 5R) gives up vs the best of that window ("regret").
  - NOISE BASELINE: the same windows filled with trades drawn at random from the whole history
    (500 times). In that world the best target never changes, so any spread of the "best" is pure noise.
    If the real spread looks like the baseline, the best R:R is stable and the jumps are noise.
Windows with too few trades are skipped (NY < 12, China < 25). April-July 2026 has no data.

Run:  python scripts/step21_rr_stability.py     Outputs: results/rr_stability/*.csv, results/rr_stability_report.html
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
from pre_open.data.merge import load_combined_bars
from pre_open.data.candles import build_time_candles, add_atr
from step12_stops import SessionTrades, SETUPS
from step19_scale_out import Runner

OUT = os.path.join(config.RESULTS_DIR, "rr_stability")
TARGETS = [1.0, 1.5, 2.0, 2.5, 3.0, 4.0, 5.0, 6.0, 8.0, 0.0]
LABELS = ["1R", "1.5R", "2R", "2.5R", "3R", "4R", "5R", "6R", "8R", "none"]
WINDOWS = [2, 3, 4]
N_NULL = 500
SEED = 21
BLUE = "#2a78d6"
ORANGE = "#eb6834"
AQUA = "#1baf7a"
GRAY = "#8f8d87"
INK = "#0b0b0b"
INK_2 = "#52514e"
SURFACE = "#fcfcfb"
GRID = "#e6e5e1"


def window_list(months, k):
    """Consecutive calendar months, k at a time, step 1 month."""
    out = []
    for i in range(len(months) - k + 1):
        out.append(months[i:i + k])
    return out


def best_index(mean_by_target):
    return int(np.argmax(mean_by_target))


def analyse(name, r_matrix, dates, today_idx, min_trades, rng):
    """r_matrix: trades x targets. Returns per-window rows, frequency table, regret table."""
    months_all = pd.period_range(dates.min().to_period("M"), dates.max().to_period("M"), freq="M")
    trade_month = dates.to_period("M")
    rows = []
    freq_rows = []
    regret_rows = []
    rank_rows = []
    n_t = len(TARGETS)
    for k in WINDOWS:
        wins = window_list(list(months_all), k)
        best_obs = []
        sizes = []
        ranks = []
        regrets = []
        for w in wins:
            m = np.isin(trade_month, w)
            n = int(m.sum())
            if n < min_trades:
                continue
            means = r_matrix[m].mean(axis=0)
            b = best_index(means)
            order = (-means).argsort().argsort() + 1
            best_obs.append(b)
            sizes.append(n)
            ranks.append(order)
            regrets.append(means[b] - means)
            rows.append({"open": name, "window months": k, "from": str(w[0]), "to": str(w[-1]), "trades": n,
                         "best target": LABELS[b], "best mean R": means[b], "today's target mean R": means[today_idx],
                         "today's rank": int(order[today_idx]), "regret of today's target R/trade": means[b] - means[today_idx]})
        best_obs = np.array(best_obs)
        ranks = np.array(ranks)
        regrets = np.array(regrets)

        # noise baseline: same window sizes, trades drawn from the whole history
        null_counts = np.zeros(n_t)
        null_today_rank = []
        for _ in range(N_NULL):
            for n in sizes:
                idx = rng.integers(0, len(r_matrix), size=n)
                means = r_matrix[idx].mean(axis=0)
                b = best_index(means)
                null_counts[b] += 1
                null_today_rank.append(int(((-means).argsort().argsort() + 1)[today_idx]))
        null_share = null_counts / null_counts.sum()
        obs_share = np.bincount(best_obs, minlength=n_t) / len(best_obs)
        for j in range(n_t):
            freq_rows.append({"open": name, "window months": k, "target": LABELS[j],
                              "best in real windows %": 100 * obs_share[j], "best in noise baseline %": 100 * null_share[j],
                              "average rank (1 = best)": float(ranks[:, j].mean()),
                              "top-3 in real windows %": 100 * float(np.mean(ranks[:, j] <= 3)),
                              "average regret R/trade": float(regrets[:, j].mean())})
        # how concentrated is the "best": share of windows whose best is the full-history best or a neighbour
        full_best = best_index(r_matrix.mean(axis=0))
        near = [j for j in [full_best - 1, full_best, full_best + 1] if 0 <= j < n_t]
        regret_rows.append({"open": name, "window months": k, "windows": len(best_obs),
                            "median trades per window": float(np.median(sizes)),
                            "best over the whole history": LABELS[full_best],
                            "windows whose best is that target or a neighbour % (real)": 100 * float(np.isin(best_obs, near).mean()),
                            "same, noise baseline %": 100 * float(null_share[near].sum()),
                            "today's target in the top 3, real %": 100 * float(np.mean(ranks[:, today_idx] <= 3)),
                            "same, noise baseline %_": 100 * float(np.mean(np.array(null_today_rank) <= 3)),
                            "regret of today's target, mean R/trade": float(regrets[:, today_idx].mean()),
                            "fixed target with the lowest average regret": LABELS[int(np.argmin(regrets.mean(axis=0)))]})
        for i in range(len(ranks)):
            rank_rows.append([name, k, i] + list(ranks[i]))
    return rows, freq_rows, regret_rows, rank_rows


def style(ax):
    ax.set_facecolor(SURFACE)
    for side in ["top", "right"]:
        ax.spines[side].set_visible(False)
    for side in ["left", "bottom"]:
        ax.spines[side].set_color(GRID)
    ax.tick_params(colors=INK_2, labelsize=8.5)


def to_img(fig):
    buf = io.BytesIO()
    fig.savefig(buf, format="png", dpi=150, bbox_inches="tight", facecolor=SURFACE)
    plt.close(fig)
    return '<img src="data:image/png;base64,' + base64.b64encode(buf.getvalue()).decode() + '"/>'


def chart_best_over_time(win):
    opens = list(dict.fromkeys(win["open"]))
    fig, axes = plt.subplots(1, len(opens), figsize=(12.5, 3.6), sharey=True)
    colors = {2: GRAY, 3: BLUE, 4: ORANGE}
    for ax, name in zip(axes, opens):
        style(ax)
        ax.grid(axis="y", color=GRID, linewidth=0.8)
        for k in WINDOWS:
            x = win[(win["open"] == name) & (win["window months"] == k)]
            xs = pd.PeriodIndex(x["to"], freq="M").to_timestamp()
            ys = x["best target"].map({l: i for i, l in enumerate(LABELS)})
            ax.plot(xs, ys, color=colors[k], linewidth=1.6 if k > 2 else 1.1, marker="o", markersize=3,
                    label=str(k) + "-month windows")
        ax.set_yticks(range(len(LABELS)))
        ax.set_yticklabels(LABELS)
        ax.set_title(name, fontsize=10.5, color=INK, loc="left")
        ax.xaxis.set_major_locator(plt.matplotlib.dates.YearLocator())
        ax.xaxis.set_major_formatter(plt.matplotlib.dates.DateFormatter("%Y"))
    axes[0].set_ylabel("Best target in the window", color=INK_2, fontsize=9)
    axes[0].legend(loc="upper left", bbox_to_anchor=(0, -0.1), ncol=3, frameon=False, fontsize=9)
    return to_img(fig)


def chart_frequency(freq, k):
    opens = list(dict.fromkeys(freq["open"]))
    fig, axes = plt.subplots(1, len(opens), figsize=(12.5, 3.4), sharey=True)
    for ax, name in zip(axes, opens):
        style(ax)
        ax.grid(axis="y", color=GRID, linewidth=0.8)
        x = freq[(freq["open"] == name) & (freq["window months"] == k)]
        pos = np.arange(len(x))
        ax.bar(pos - 0.2, x["best in real windows %"], width=0.38, color=BLUE, label="Real windows")
        ax.bar(pos + 0.2, x["best in noise baseline %"], width=0.38, color=GRAY, label="Noise baseline (best never changes)")
        ax.set_xticks(pos)
        ax.set_xticklabels(LABELS, fontsize=7.5)
        ax.set_title(name, fontsize=10.5, color=INK, loc="left")
    axes[0].set_ylabel("% of " + str(k) + "-month windows where it is best", color=INK_2, fontsize=9)
    axes[0].legend(loc="upper left", frameon=False, fontsize=8.5)
    return to_img(fig)


def chart_rank_heatmap(r_by_open, dates_by_open):
    """Mean R per trade by 3-month window and target, as distance to the window's best (0 = best)."""
    opens = list(r_by_open.keys())
    fig, axes = plt.subplots(len(opens), 1, figsize=(11.5, 2.4 * len(opens)))
    for ax, name in zip(axes, opens):
        r = r_by_open[name]
        dates = dates_by_open[name]
        months = pd.period_range(dates.min().to_period("M"), dates.max().to_period("M"), freq="M")
        tm = dates.to_period("M")
        cols = []
        labels = []
        for w in window_list(list(months), 3):
            m = np.isin(tm, w)
            if m.sum() < (12 if name.startswith("New") else 25):
                continue
            means = r[m].mean(axis=0)
            cols.append(means - means.max())
            labels.append(str(w[-1]))
        mat = np.array(cols).T
        im = ax.imshow(mat, aspect="auto", cmap="Blues", vmin=-0.6, vmax=0.0, interpolation="nearest")
        ax.set_yticks(range(len(LABELS)))
        ax.set_yticklabels(LABELS, fontsize=7.5)
        step = max(1, len(labels) // 10)
        ax.set_xticks(range(0, len(labels), step))
        ax.set_xticklabels(labels[::step], fontsize=7.5)
        ax.set_title(name + ": R per trade minus the best target of each 3-month window (dark = best)", fontsize=10, color=INK, loc="left")
        for side in ["top", "right", "left", "bottom"]:
            ax.spines[side].set_visible(False)
    fig.tight_layout()
    return to_img(fig)


def tbl(df, digits=2):
    return df.to_html(index=False, border=0, classes="tbl", float_format=lambda x: ("{:." + str(digits) + "f}").format(x))


def main():
    os.makedirs(OUT, exist_ok=True)
    rng = np.random.default_rng(SEED)
    bars = load_combined_bars()
    ts = bars["ts_ny"].values.astype("datetime64[ns]").astype(np.int64)
    bars_np = (ts, bars["open"].values.astype(np.float64), bars["high"].values.astype(np.float64),
               bars["low"].values.astype(np.float64), bars["close"].values.astype(np.float64))
    c5 = build_time_candles(bars, 5)
    add_atr(c5, 14, "atr14")
    c5 = c5[["end", "atr14"]]
    del bars
    slip = config.SLIPPAGE_TICKS * config.TICK_SIZE

    opens = []
    for s in SETUPS:
        st = SessionTrades(s, bars_np, c5, slip)
        runner = Runner(st, bars_np, slip)
        r = np.column_stack([runner.leg(tp, ("stages", ()))[0] for tp in TARGETS])
        ok = ~np.isnan(r).any(axis=1)
        if s["key"] == "newyork":
            opens.append(("New York shorts", r[ok], st.dates[ok], TARGETS.index(3.0), 12))
        else:
            opens.append(("China both sides", r[ok], st.dates[ok], TARGETS.index(5.0), 25))
            longs = ok & (st.direction > 0)
            opens.append(("China longs only", r[longs], st.dates[longs], TARGETS.index(5.0), 25))

    win_rows = []
    freq_rows = []
    sum_rows = []
    for name, r, dates, today_idx, min_n in opens:
        a, b, c, _ = analyse(name, r, pd.DatetimeIndex(dates), today_idx, min_n, rng)
        win_rows += a
        freq_rows += b
        sum_rows += c
    win = pd.DataFrame(win_rows)
    freq = pd.DataFrame(freq_rows)
    summ = pd.DataFrame(sum_rows).rename(columns={"same, noise baseline %_": "today's target in the top 3, noise baseline %"})
    win.to_csv(os.path.join(OUT, "windows.csv"), index=False, float_format="%.4f")
    freq.to_csv(os.path.join(OUT, "best_target_frequency.csv"), index=False, float_format="%.2f")
    summ.to_csv(os.path.join(OUT, "summary.csv"), index=False, float_format="%.3f")

    full = []
    for name, r, dates, today_idx, min_n in opens:
        row = {"open": name, "trades": len(r)}
        for j, l in enumerate(LABELS):
            row[l] = float(r[:, j].mean())
        full.append(row)
    full = pd.DataFrame(full)
    full.to_csv(os.path.join(OUT, "whole_history_by_target.csv"), index=False, float_format="%.4f")

    r_by_open = {o[0]: o[1] for o in opens}
    d_by_open = {o[0]: pd.DatetimeIndex(o[2]) for o in opens}
    html = TEMPLATE.format(css=CSS, full=tbl(full, 3), summ=tbl(summ, 1), over_time=chart_best_over_time(win),
                           freq3=chart_frequency(freq, 3), freq2=chart_frequency(freq, 2), freq4=chart_frequency(freq, 4),
                           heat=chart_rank_heatmap(r_by_open, d_by_open),
                           freq_tbl=tbl(freq[freq["window months"] == 3].drop(columns=["window months"]), 1),
                           win_tbl=tbl(win[win["window months"] == 3].drop(columns=["window months"]), 3))
    with open(os.path.join(config.RESULTS_DIR, "rr_stability_report.html"), "w") as fh:
        fh.write(html)
    pd.set_option("display.width", 320)
    pd.set_option("display.max_columns", 30)
    print(full.round(3).to_string(index=False))
    print(summ.round(1).to_string(index=False))
    for name in r_by_open:
        print(name)
        print(freq[freq.open == name].pivot_table(index="target", columns="window months",
                                                  values=["best in real windows %", "best in noise baseline %"], sort=False).round(0).to_string())


CSS = """
body { font-family: -apple-system, 'Segoe UI', Helvetica, Arial, sans-serif; background: #fcfcfb; color: #0b0b0b;
       max-width: 1100px; margin: 32px auto; padding: 0 20px; line-height: 1.55; font-size: 15px; }
h1 { font-size: 27px; margin-bottom: 4px; } h2 { font-size: 20px; margin-top: 40px; border-bottom: 1px solid #e6e5e1; padding-bottom: 4px; }
.sub { color: #52514e; margin-top: 0; } .tbl { border-collapse: collapse; font-size: 12px; margin: 8px 0 14px 0; }
.tbl th { text-align: left; color: #52514e; font-weight: 600; border-bottom: 1px solid #d5d4cf; padding: 4px 9px 4px 0; }
.tbl td { padding: 3px 9px 3px 0; border-bottom: 1px solid #efeee9; font-variant-numeric: tabular-nums; }
img { max-width: 100%; } .note { color: #52514e; font-size: 13px; }
"""

TEMPLATE = """<!DOCTYPE html><html><head><meta charset="utf-8"><title>Does the best R:R converge?</title>
<style>{css}</style></head><body>
<h1>Does the best R:R converge?</h1>
<p class="sub">Best target in rolling 2, 3 and 4-month windows (step 1 month), compared with a noise baseline where the best target
never changes (same window sizes, trades drawn at random from the whole history, 500 times). Same entries and stop as the bot, MNQ commission.</p>
<h2>Whole history, mean R per trade by target</h2>
{full}
<h2>Summary</h2>
<p class="note">"Real" vs "noise baseline": if they are close, the spread of the best target is what pure noise gives, so the best R:R is stable.
"Regret" = R per trade lost by keeping today's target vs the (unknowable) best target of each window.</p>
{summ}
<h2>Best target over time</h2>
{over_time}
<p class="note">Dot = the window ending that month. April to July 2026 has no data.</p>
<h2>How often each target is the best: real windows vs noise baseline</h2>
<h3>3-month windows</h3>
{freq3}
<h3>2-month windows</h3>
{freq2}
<h3>4-month windows</h3>
{freq4}
<h2>The whole picture, 3-month windows</h2>
{heat}
<p class="note">Each column is a window; dark = best target of that window, lighter = further below the best (scale 0 to -0.6R per trade).</p>
<h3>3-month windows: frequency, average rank and regret per target</h3>
{freq_tbl}
<h3>Every 3-month window</h3>
{win_tbl}
</body></html>
"""


if __name__ == "__main__":
    main()
