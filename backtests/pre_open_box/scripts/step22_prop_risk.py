"""
Step 22: best risk per trade for New York and China, for Tradeify and Bulenox 50K accounts.

Trades: the bot's rules (NY shorts 5 min 3R, China 2 min 5R; China both sides or longs only), MNQ,
sized exactly like the bot (min 1 contract, max loss 1.6 x risk, max 10), commission $1.50, 1 tick slippage.

Accounts (12 months per simulated path, block bootstrap of whole days, up to 5 evaluation attempts):
  Tradeify Select 50K -> Select Flex  (rules and code: step14_prop_firm.py). $115.50 with code NOV, reset $109.
  Bulenox 50K Option 1 -> Master      real-time trailing $2,500 on equity incl. open profit (pre_open/analysis/prop_rules.py)
  Bulenox 50K Option 2 -> Master      end-of-day trailing $2,500, daily loss limit $1,100
  Bulenox fees (ASSUMPTIONS, check at checkout): qualification $19.25 (Option 1) / $43.75 (Option 2) per 30 days
  (about 21 trading days), Master activation $148.

Grid: NY risk 150..500, China risk 0..250, China both sides or longs only; historical edge and half the edge.
Run:  python scripts/step22_prop_risk.py   Outputs: results/prop_risk/*.csv and results/prop_risk_report.html
"""
import base64
import io
import os
import time

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

import _paths  # noqa: F401  (puts pre_open_box/ on sys.path)
import config
from pre_open.data.merge import load_combined_bars
from pre_open.data.candles import build_time_candles, add_atr
from pre_open.execution.managed_stops import StopRule, simulate
from pre_open.analysis import prop_rules as br
from step12_stops import SessionTrades, SETUPS
import step14_prop_firm as pf

OUT = os.path.join(config.RESULTS_DIR, "prop_risk")
N_PATHS = 4000
SEED = 22
COMM = 1.50
NY_RISKS = [150.0, 200.0, 250.0, 300.0, 350.0, 400.0, 500.0]
CN_RISKS = [0.0, 75.0, 125.0, 175.0, 250.0]
BUL_FEE = {1: 19.25, 2: 43.75}
BUL_ACTIVATION = 148.0
TRADEIFY_CUSHIONS = [1000.0, 2000.0, 3000.0]
BLUE = "#2a78d6"
INK = "#0b0b0b"
INK_2 = "#52514e"
SURFACE = "#fcfcfb"


def build(bars_np, c5, slip):
    ts, o, h, l, c = bars_np
    rows = []
    all_days = set()
    paths = []
    for setup in SETUPS:
        st = SessionTrades(setup, bars_np, c5, slip)
        all_days.update(pd.DatetimeIndex(st.all_dates).tolist())
        rule = StopRule("fixed", tp_r=setup["base_tp"])
        pts, exit_bar, reason, mfe = simulate(rule, (o, h, l, c, ts), {}, st.entry_bar, st.flat, st.last,
                                              st.direction, st.entry_fill, st.risk, st.atr, slip)
        ok = ~np.isnan(pts)
        n = int(ok.sum())
        eb = st.entry_bar[ok].astype(np.int64)
        xb = exit_bar[ok].astype(np.int64)
        dirn = st.direction[ok].astype(np.int64)
        entry = st.entry_fill[ok].astype(np.float64)
        final = pts[ok].astype(np.float64)
        off = np.zeros(n, dtype=np.int64)
        ln = np.zeros(n, dtype=np.int64)
        size = int(np.sum(2 * (xb - eb + 1) + 4))
        buf = np.zeros(size)
        used = br.zigzag(h, l, eb, xb, dirn, entry, final, 1.0, off, ln, buf)
        buf = buf[:used]
        for k in range(n):
            seg = buf[off[k]:off[k] + ln[k]]
            rows.append({"session": setup["key"], "direction": int(dirn[k]), "day": st.dates[ok][k],
                         "risk_pts": float(st.risk[ok][k]), "pts": float(final[k]), "worst_pts": float(min(seg.min(), final[k]))})
            paths.append(seg)
    trades = pd.DataFrame(rows)
    trades["r_mnq"] = (trades["pts"] * 2.0 - COMM) / (trades["risk_pts"] * 2.0)
    return trades, paths, pd.DatetimeIndex(sorted(all_days))


def arrays(trades, paths, days, risk_ny, risk_cn, china_side, haircut):
    n = len(days)
    pos = {d: i for i, d in enumerate(days)}
    contracts = np.zeros((n, 2), dtype=np.int64)
    pnl = np.zeros((n, 2))
    low = np.zeros((n, 2))
    poff = np.zeros((n, 2), dtype=np.int64)
    plen = np.zeros((n, 2), dtype=np.int64)
    flat = []
    size = 0
    mean_r = trades.groupby("session")["r_mnq"].mean().to_dict()
    for k, row in enumerate(trades.itertuples(index=False)):
        if row.session == "china":
            slot = 0
            risk = risk_cn
            if china_side == "long" and row.direction < 0:
                continue
        else:
            slot = 1
            risk = risk_ny
        if risk <= 0:
            continue
        i = pos[row.day]
        nc = pf.contracts_for(risk, row.risk_pts, "bot", pf.MAX_LOSS_FACTOR * risk)
        cut = haircut * mean_r[row.session] * row.risk_pts * 2.0
        contracts[i, slot] = nc
        pnl[i, slot] = row.pts * 2.0 - COMM - cut
        low[i, slot] = min(row.worst_pts * 2.0 - COMM, pnl[i, slot])
        seg = paths[k]
        poff[i, slot] = size
        plen[i, slot] = len(seg)
        flat.append(seg)
        size += len(seg)
    if flat:
        path = np.concatenate(flat)
    else:
        path = np.zeros(1)
    return contracts, pnl, low, poff, plen, path


def summarise(firm, ny, cn, side, edge, fees, passed, first_try, pass_day, first_pay, received, extra):
    net = received - fees
    paid = first_pay >= 0
    row = {"account": firm, "NY risk $": ny, "China risk $": cn, "China side": side, "edge": edge,
           "pass 1st try": float(np.mean(first_try)), "funded within 12 months": float(np.mean(passed)),
           "months to funded (median)": float(np.median(pass_day[passed == 1])) / 21.0 if passed.any() else np.nan,
           "payout within 12 months": float(np.mean(paid)),
           "months to 1st payout (median)": float(np.median(first_pay[paid])) / 21.0 if paid.any() else np.nan,
           "avg fees $": float(np.mean(fees)), "EV 12 months $": float(np.mean(net)), "median $": float(np.median(net)),
           "chance to lose money": float(np.mean(net < 0)), "5% worst $": float(np.percentile(net, 5)),
           "95% best $": float(np.percentile(net, 95))}
    row.update(extra)
    return row


def run_tradeify(a, paths, ny, cn, side, edge):
    contracts, pnl, low = a[0], a[1], a[2]
    best = None
    for cushion in TRADEIFY_CUSHIONS:
        out = pf.run_program(contracts, pnl, low, paths, cushion, pf.MAX_ATTEMPTS)
        fees, attempts, passed, first_try, pass_day, paid, n_pay, breached = out
        received = pf.SPLIT * paid
        ev = float(np.mean(received - fees))
        if best is None or ev > best[0]:
            best = (ev, cushion, fees, passed, first_try, pass_day, received)
    ev, cushion, fees, passed, first_try, pass_day, received = best
    # first payout timing for the chosen cushion
    first_pay = np.full(len(paths), -1, dtype=np.int64)
    for p in range(len(paths)):
        if passed[p] == 1:
            g, m, b, dd, fp = pf.run_funded(contracts, pnl, low, paths[p], pass_day[p], cushion)
            if fp >= 0:
                first_pay[p] = pass_day[p] + fp
    return summarise("Tradeify Select 50K", ny, cn, side, edge, fees, passed, first_try, pass_day, first_pay,
                     received, {"keep after payout $": cushion})


def run_bulenox(mode, a, paths, ny, cn, side, edge):
    contracts, pnl, low, poff, plen, path = a
    out = br.bulenox_program(mode, contracts, pnl, low, poff, plen, path, paths, 0.0, BUL_FEE[mode], BUL_ACTIVATION,
                             pf.MAX_ATTEMPTS)
    fees, passed, first_try, pass_day, paid, received, n_pay, breached, first_pay = out
    return summarise("Bulenox 50K Option " + str(mode), ny, cn, side, edge, fees, passed, first_try, pass_day,
                     first_pay, received, {"keep after payout $": 0.0})


def heat(table, account, side, value, title, fmt, cmap="Blues"):
    x = table[(table.account == account) & (table["China side"].isin([side, "-"])) & (table.edge == "half")]
    piv = x.pivot_table(index="China risk $", columns="NY risk $", values=value)
    fig, ax = plt.subplots(figsize=(6.4, 2.9))
    im = ax.imshow(piv.values, aspect="auto", cmap=cmap, origin="lower")
    ax.set_xticks(range(len(piv.columns)))
    ax.set_xticklabels(["$" + str(int(v)) for v in piv.columns], fontsize=8.5)
    ax.set_yticks(range(len(piv.index)))
    ax.set_yticklabels(["$" + str(int(v)) for v in piv.index], fontsize=8.5)
    ax.set_xlabel("New York risk per trade", color=INK_2, fontsize=9)
    ax.set_ylabel("China risk per trade", color=INK_2, fontsize=9)
    vmax = np.nanmax(piv.values)
    vmin = np.nanmin(piv.values)
    for i in range(piv.shape[0]):
        for j in range(piv.shape[1]):
            v = piv.values[i, j]
            dark = (v - vmin) > 0.6 * (vmax - vmin + 1e-9)
            ax.text(j, i, fmt(v), ha="center", va="center", fontsize=7.5, color="white" if dark else INK)
    ax.set_title(title, fontsize=10, color=INK, loc="left")
    for s in ["top", "right", "left", "bottom"]:
        ax.spines[s].set_visible(False)
    buf = io.BytesIO()
    fig.savefig(buf, format="png", dpi=150, bbox_inches="tight", facecolor=SURFACE)
    plt.close(fig)
    return '<img src="data:image/png;base64,' + base64.b64encode(buf.getvalue()).decode() + '"/>'


def main():
    clock = time.time()
    os.makedirs(OUT, exist_ok=True)
    bars = load_combined_bars()
    ts = bars["ts_ny"].values.astype("datetime64[ns]").astype(np.int64)
    bars_np = (ts, bars["open"].values.astype(np.float64), bars["high"].values.astype(np.float64),
               bars["low"].values.astype(np.float64), bars["close"].values.astype(np.float64))
    c5 = build_time_candles(bars, 5)
    add_atr(c5, 14, "atr14")
    c5 = c5[["end", "atr14"]]
    del bars
    trades, paths_list, days = build(bars_np, c5, config.SLIPPAGE_TICKS * config.TICK_SIZE)
    print(str(len(trades)) + " trades, " + str(len(days)) + " days, built in " + str(int(time.time() - clock)) + " s")
    rng = np.random.default_rng(SEED)
    sim_paths = pf.block_paths(len(days), N_PATHS, pf.HORIZON_DAYS, pf.BLOCK_DAYS, rng)

    rows = []
    combos = []
    for ny in NY_RISKS:
        for cn in CN_RISKS:
            if cn == 0:
                combos.append((ny, cn, "-"))
            else:
                combos.append((ny, cn, "both"))
                combos.append((ny, cn, "long"))
    for ny, cn, side in combos:
        for edge, cut in [("historical", 0.0), ("half", 0.5)]:
            if side == "long":
                side_arg = "long"
            else:
                side_arg = "both"
            a = arrays(trades, paths_list, days, ny, cn, side_arg, cut)
            rows.append(run_tradeify(a, sim_paths, ny, cn, side, edge))
            rows.append(run_bulenox(1, a, sim_paths, ny, cn, side, edge))
            rows.append(run_bulenox(2, a, sim_paths, ny, cn, side, edge))
        print("NY " + str(int(ny)) + " China " + str(int(cn)) + " " + side + " done, " + str(int(time.time() - clock)) + " s")
    table = pd.DataFrame(rows)
    table.to_csv(os.path.join(OUT, "grid.csv"), index=False, float_format="%.4f")

    # picks per account
    pick_rows = []
    for account in table.account.unique():
        g = table[table.account == account]
        h = g[g.edge == "historical"].set_index(["NY risk $", "China risk $", "China side"])
        f = g[g.edge == "half"].set_index(["NY risk $", "China risk $", "China side"])
        both = h.join(f, lsuffix=" (hist)", rsuffix=" (half)")
        choices = [
            ("highest EV, historical edge", both["EV 12 months $ (hist)"].idxmax()),
            ("highest EV, half the edge", both["EV 12 months $ (half)"].idxmax()),
            ("highest typical result (median), half the edge", both["median $ (half)"].idxmax()),
            ("highest pass rate, 1st try (historical)", both["pass 1st try (hist)"].idxmax()),
        ]
        for label, key in choices:
            r = both.loc[key]
            pick_rows.append({"account": account, "criterion": label, "NY risk $": key[0], "China risk $": key[1],
                              "China side": key[2],
                              "pass 1st try (hist)": r["pass 1st try (hist)"], "pass 1st try (half)": r["pass 1st try (half)"],
                              "months to funded (hist)": r["months to funded (median) (hist)"],
                              "payout in 12 months (hist)": r["payout within 12 months (hist)"],
                              "EV (hist)": r["EV 12 months $ (hist)"], "EV (half)": r["EV 12 months $ (half)"],
                              "median (hist)": r["median $ (hist)"], "median (half)": r["median $ (half)"],
                              "chance to lose (hist)": r["chance to lose money (hist)"],
                              "chance to lose (half)": r["chance to lose money (half)"]})
    picks = pd.DataFrame(pick_rows)
    picks.to_csv(os.path.join(OUT, "picks.csv"), index=False, float_format="%.3f")

    # report
    parts = []
    for account in table.account.unique():
        for side in ["both", "long"]:
            parts.append("<h3>" + account + ", China " + ("both sides" if side == "both" else "longs only") + " (half the edge)</h3>")
            parts.append(heat(table, account, side, "EV 12 months $", "Expected value over 12 months ($)",
                              lambda v: "{:,.0f}".format(v)))
            parts.append(heat(table, account, side, "pass 1st try", "Pass on the 1st try",
                              lambda v: "{:.0%}".format(v), cmap="Greens"))
            parts.append(heat(table, account, side, "chance to lose money", "Chance to lose money",
                              lambda v: "{:.0%}".format(v), cmap="Oranges"))
    html = TEMPLATE.format(css=CSS, picks=picks.to_html(index=False, border=0, classes="tbl",
                                                          float_format=lambda x: "{:,.2f}".format(x)),
                           heat="\n".join(parts))
    with open(os.path.join(config.RESULTS_DIR, "prop_risk_report.html"), "w") as fh:
        fh.write(html)
    pd.set_option("display.width", 320)
    pd.set_option("display.max_columns", 30)
    print(picks.round(3).to_string(index=False))
    print("done in " + str(int(time.time() - clock)) + " s")


CSS = """
body { font-family: -apple-system, 'Segoe UI', Helvetica, Arial, sans-serif; background: #fcfcfb; color: #0b0b0b;
       max-width: 1100px; margin: 32px auto; padding: 0 20px; line-height: 1.55; font-size: 15px; }
h1 { font-size: 27px; margin-bottom: 4px; } h2 { font-size: 20px; margin-top: 36px; border-bottom: 1px solid #e6e5e1; }
.tbl { border-collapse: collapse; font-size: 11.5px; } .tbl th { text-align: left; color: #52514e; border-bottom: 1px solid #d5d4cf; padding: 4px 8px 4px 0; }
.tbl td { padding: 3px 8px 3px 0; border-bottom: 1px solid #efeee9; font-variant-numeric: tabular-nums; }
img { max-width: 100%; } .note { color: #52514e; font-size: 13px; }
"""

TEMPLATE = """<!DOCTYPE html><html><head><meta charset="utf-8"><title>Risk per trade for Tradeify and Bulenox</title>
<style>{css}</style></head><body>
<h1>Risk per trade for Tradeify and Bulenox (50K)</h1>
<p class="note">Bot's trades on MNQ, sized like the bot. 12 months per path, all fees included, up to 5 evaluation attempts.
Bulenox fees are assumptions (check at checkout). "Half the edge" removes half of the average R from every trade.</p>
<h2>Picks per account</h2>
{picks}
<h2>Maps (half the edge)</h2>
{heat}
</body></html>
"""


if __name__ == "__main__":
    main()
