"""
Step 12: the FINAL rules again, with other ways to move the stop.

Entries do not change (same days, same signal, same entry price, same first stop):
    New York  5 min candles, SHORTS ONLY, stop at the box high, signals until 15:00, flat 15:55
    China     2 min candles, BOTH SIDES, stop at the other side of the box, signals until 14:00, flat 14:55 (Beijing)
Only the exit changes: how the stop moves after the entry, and the target.

Stop rules tested (see pre_open/execution/managed_stops.py):
    fixed (today's bot), breakeven, step every X R (your idea: at +1R stop to 0, at +2R stop to +1R ...),
    trailing at a distance in R, trailing at k x ATR, trailing behind the last completed candle,
    and taking half the position off at +1R or +2R and letting the rest run.
Each stop rule is run with targets 2, 3, 4, 5, 8R and no target.

Protocol (same split as steps 8 and 10):
    DISCOVERY  -> 2025-12-11 : rank the rules here only
    VALIDATION 2025-12-12 -> : check the ranking (no choice is made on these days)
Because the entries are the same, we compare every rule to today's exit TRADE BY TRADE
(paired difference). This removes the noise of "which days had a trade".

Outputs: results/stops/*.csv and results/stops/summary.json.
Report:  python scripts/step13_stops_report.py
Run:     python scripts/step12_stops.py
"""
import itertools
import json
import os
import time

import numpy as np
import pandas as pd

import _paths  # noqa: F401  (puts pre_open_box/ on sys.path)
import config
from pre_open.data.merge import load_combined_bars
from pre_open.data.candles import build_time_candles, add_atr, value_at_time
from pre_open.strategy.sessions import SESSIONS, build_session_days, find_session_breakouts
from pre_open.execution.managed_stops import StopRule, simulate, REASON_NAMES
from pre_open.analysis.walk_forward import daily_stats

OUT = os.path.join(config.RESULTS_DIR, "stops")
SEED = 12
TARGETS = [2.0, 3.0, 4.0, 5.0, 8.0, 0.0]
MNQ_POINT_VALUE = 2.0
MNQ_COMMISSION_RT = 1.5
CHINA_WEIGHT = 0.5
PROP_ACCOUNT = (50000, 2000, 3000)      # EXAMPLE: start balance, trailing drawdown, profit target
PROP_MAX_TRADES = 400
PROP_PATHS = 4000

SETUPS = [
    {"key": "newyork", "name": "New York shorts", "tf": 5, "side": "short", "base_tp": 3.0, "risk_usd": 250.0},
    {"key": "china", "name": "China both sides", "tf": 2, "side": "both", "base_tp": 5.0, "risk_usd": 125.0},
]


# ------------------------------------------------------------------------------------------- rules
def build_stop_rules():
    """Every stop rule x every target. Rules whose stop can only move at or after the target are dropped
    (they never move, so they are the same trades as the fixed stop)."""
    stops = [StopRule("fixed")]
    for trigger in [0.5, 1.0, 1.5, 2.0]:
        stops.append(StopRule("breakeven", trigger_r=trigger))
    stops.append(StopRule("breakeven", trigger_r=1.0, lock_r=0.25))
    for step_r, lag in itertools.product([0.5, 1.0, 2.0], [1, 2]):
        stops.append(StopRule("step", step_r=step_r, lag=lag))
    for trigger, distance in itertools.product([0.0, 1.0, 2.0], [0.5, 1.0, 1.5, 2.0, 3.0]):
        stops.append(StopRule("trail_r", trigger_r=trigger, distance_r=distance))
    for trigger, mult in itertools.product([0.0, 1.0], [1.0, 2.0, 3.0, 4.0]):
        stops.append(StopRule("trail_pts", trigger_r=trigger, atr_mult=mult))
    for minutes, trigger in itertools.product([1, 2, 5, 15], [0.0, 1.0, 2.0]):
        stops.append(StopRule("candle", trigger_r=trigger, candle_min=minutes))

    rules = []
    for s in stops:
        for tp in TARGETS:
            rule = StopRule(s.kind, tp_r=tp, trigger_r=s.trigger_r, step_r=s.step_r, lag=s.lag,
                            distance_r=s.distance_r, atr_mult=s.atr_mult, lock_r=s.lock_r, candle_min=s.candle_min)
            first = rule.first_move_r()
            if first is not None and tp > 0 and first >= tp:
                continue
            rules.append(rule)
    return rules


def build_partials():
    """Half off at +T1 (limit order), the other half runs with a moved stop. Needs 2+ contracts."""
    out = []
    for t1 in [1.0, 2.0]:
        for runner_tp in [0.0, 5.0]:
            runners = [
                ("stop to breakeven", StopRule("breakeven", tp_r=runner_tp, trigger_r=t1)),
                ("step every 1R", StopRule("step", tp_r=runner_tp, step_r=1.0, lag=1)),
                ("trail 1R", StopRule("trail_r", tp_r=runner_tp, trigger_r=t1, distance_r=1.0)),
            ]
            for label, runner in runners:
                if runner_tp > 0:
                    tp_text = "rest target " + str(int(runner_tp)) + "R"
                else:
                    tp_text = "rest no target"
                name = "half off at +" + str(int(t1)) + "R, rest: " + label + " | " + tp_text
                out.append((name, t1, runner))
    return out


def family_of(name):
    if name.startswith("half off"):
        return "half off + runner"
    elif name.startswith("fixed"):
        return "fixed stop"
    elif name.startswith("breakeven"):
        return "breakeven"
    elif name.startswith("step"):
        return "step"
    elif "ATR" in name:
        return "trail k x ATR"
    elif "candle" in name:
        return "candle trail"
    else:
        return "trail in R"


# ------------------------------------------------------------------------------------------- data
class SessionTrades:
    """The final-rule entries of one session (identical for every stop rule)."""

    def __init__(self, setup, bars_np, c5, slip):
        sess = None
        for s in SESSIONS:
            if s.key == setup["key"]:
                sess = s
        ts, o, h, l, c = bars_np
        days = build_session_days(ts, sess, config.NYSE_HOLIDAYS)
        br = find_session_breakouts(ts, h, l, c, o, days, setup["tf"], slip)
        d = br["direction"]
        if setup["side"] == "short":
            keep = d < 0
        elif setup["side"] == "long":
            keep = d > 0
        else:
            keep = d != 0
        self.setup = setup
        self.direction = d[keep]
        self.entry_bar = br["entry_bar"][keep]
        self.entry_fill = br["entry_fill"][keep]
        box_high = br["box_high"][keep]
        box_low = br["box_low"][keep]
        risk = np.where(self.direction > 0, self.entry_fill - box_low, box_high - self.entry_fill)
        risk[~(risk > 0)] = np.nan
        self.risk = risk
        self.flat = days["i_flat_session"].values.astype(np.int64)[keep]
        self.last = days["i_last"].values.astype(np.int64)[keep]
        self.dates = pd.DatetimeIndex(days["local_date"].values[keep])
        sig_times = br["signal_end_ns"][keep].astype("datetime64[ns]")
        self.atr = value_at_time(c5, "atr14", sig_times)
        self.in_d = np.asarray(self.dates <= pd.Timestamp(config.DISCOVERY_END))
        self.all_dates = pd.DatetimeIndex(days["local_date"].values)


def run(st, rule, bars_np, cache, slip, comm_pts):
    ts, o, h, l, c = bars_np
    p, exit_bar, reason, mfe = simulate(rule, (o, h, l, c, ts), cache, st.entry_bar, st.flat, st.last,
                                        st.direction, st.entry_fill, st.risk, st.atr, slip)
    r = (p - comm_pts) / st.risk
    return {"r": r, "pts": p, "reason": reason, "mfe_r": mfe / st.risk}


def run_partial(st, t1, runner, bars_np, cache, slip, comm_pts):
    first = run(st, StopRule("fixed", tp_r=t1), bars_np, cache, slip, comm_pts)
    rest = run(st, runner, bars_np, cache, slip, comm_pts)
    return {"r": 0.5 * first["r"] + 0.5 * rest["r"], "pts": 0.5 * first["pts"] + 0.5 * rest["pts"],
            "reason": rest["reason"], "mfe_r": rest["mfe_r"]}


# ------------------------------------------------------------------------------------------- stats
def trade_stats(r):
    r = r[~np.isnan(r)]
    n = len(r)
    if n < 2:
        return {"trades": n}
    eq = np.cumsum(r)
    peak = np.maximum.accumulate(np.concatenate([[0.0], eq]))[1:]
    streak = 0
    worst = 0
    for x in r:
        if x <= 0:
            streak += 1
            if streak > worst:
                worst = streak
        else:
            streak = 0
    wins = r[r > 0]
    losses = r[r <= 0]
    if len(losses) > 0 and losses.sum() < 0:
        pf = wins.sum() / -losses.sum()
    else:
        pf = np.nan
    return {"trades": n, "mean R": r.mean(), "t": r.mean() / r.std(ddof=1) * np.sqrt(n), "total R": eq[-1],
            "win %": 100 * np.mean(r > 0), "avg win R": wins.mean() if len(wins) else np.nan,
            "avg loss R": losses.mean() if len(losses) else np.nan, "profit factor": pf,
            "max DD R": (eq - peak).min(), "worst losing streak": worst}


def paired(r, base):
    diff = r - base
    diff = diff[~np.isnan(diff)]
    if len(diff) < 2 or diff.std(ddof=1) == 0:
        return 0.0, 0.0
    return float(diff.mean()), float(diff.mean() / diff.std(ddof=1) * np.sqrt(len(diff)))


def reason_shares(reason):
    reason = reason[reason > 0]
    out = {}
    for code in [1, 2, 3, 4, 5]:
        out[REASON_NAMES[code] + " %"] = 100 * float(np.mean(reason == code))
    return out


# ------------------------------------------------------------------------------------------- money
def dollars(st, res, risk_usd):
    """MNQ, contracts = floor(risk $ / (risk pts x $2)), 0 = skipped (same rule as the bot today)."""
    contracts = np.floor(risk_usd / (st.risk * MNQ_POINT_VALUE))
    pnl = contracts * (res["pts"] * MNQ_POINT_VALUE - MNQ_COMMISSION_RT)
    return contracts, pnl


def prop_pass(pnls, rng, haircuts):
    """
    iid bootstrap over the combined trade list (NY and China are uncorrelated).
    Trailing max loss: highest balance - DD, capped at the start balance. Pass = start + target.
    """
    start, dd, target = PROP_ACCOUNT
    n = len(pnls)
    passed = 0
    failed = 0
    trades_to_pass = []
    pnl_adj = pnls - haircuts
    for _ in range(PROP_PATHS):
        idx = rng.integers(0, n, size=PROP_MAX_TRADES)
        bal = start
        peak = start
        for k in range(PROP_MAX_TRADES):
            bal += pnl_adj[idx[k]]
            if bal > peak:
                peak = bal
            if bal >= start + target:
                passed += 1
                trades_to_pass.append(k + 1)
                break
            if bal <= min(peak - dd, start):
                failed += 1
                break
    med = float(np.median(trades_to_pass)) if trades_to_pass else np.nan
    return passed / PROP_PATHS, failed / PROP_PATHS, med


def monthly_mc(daily, rng, n_paths=10000, months=12):
    s = pd.Series(daily.values, index=daily.index)
    blocks = [g.values for _, g in s.groupby(s.index.to_period("M"))]
    finals = np.empty(n_paths)
    dds = np.empty(n_paths)
    for p in range(n_paths):
        path = np.concatenate([blocks[i] for i in rng.integers(0, len(blocks), size=months)])
        eq = np.cumsum(path)
        peak = np.maximum.accumulate(np.concatenate([[0.0], eq]))[1:]
        finals[p] = eq[-1]
        dds[p] = (eq - peak).min()
    return finals, dds


# ------------------------------------------------------------------------------------------- main
def main():
    clock = time.time()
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
    comm = config.COMMISSION_PER_ROUND_TURN / config.POINT_VALUE
    cache = {}

    rules = build_stop_rules()
    partials = build_partials()
    print(str(len(rules)) + " stop/target rules + " + str(len(partials)) + " half-off rules per session")

    grid_rows = []
    keep = {}           # (session, name) -> result dict, for the final simulation
    mfe_rows = []
    why_rows = []
    for setup in SETUPS:
        st = SessionTrades(setup, bars_np, c5, slip)
        base_rule = StopRule("fixed", tp_r=setup["base_tp"])
        base = run(st, base_rule, bars_np, cache, slip, comm)
        print(setup["name"] + ": " + str(len(st.risk)) + " trades, base mean R " + "{:.4f}".format(np.nanmean(base["r"])))

        # how far do the trades go before they end? (today's exit, no target, to see the full run)
        free = run(st, StopRule("fixed", tp_r=0.0), bars_np, cache, slip, comm)
        full_losers = base["reason"] == 1
        for lvl in [0.5, 1.0, 1.5, 2.0, 3.0, 5.0]:
            mfe_rows.append({"session": setup["name"], "level R": lvl,
                             "trades that reach it %": 100 * np.mean(free["mfe_r"] >= lvl),
                             "full -1R losers that had reached it first %": 100 * np.mean(base["mfe_r"][full_losers] >= lvl)})

        # why the step stop wins or loses: compare it with today's exit trade by trade
        step = run(st, StopRule("step", tp_r=setup["base_tp"], step_r=1.0, lag=1), bars_np, cache, slip, comm)
        diff = step["r"] - base["r"]
        groups = [
            ("today: full stop (-1R), step: out at breakeven or better", (base["reason"] == 1) & (step["reason"] == 2)),
            ("today: target, step: stopped out earlier", (base["reason"] == 3) & (step["reason"] == 2)),
            ("today: time exit, step: stopped out earlier", (base["reason"] == 4) & (step["reason"] == 2)),
            ("same exit in both", np.abs(diff) < 1e-9),
        ]
        other = np.ones(len(diff), dtype=bool)
        for _, m in groups:
            other = other & ~m
        groups.append(("other", other))
        for label, m in groups:
            why_rows.append({"session": setup["name"], "case": label, "trades": int(m.sum()),
                             "R today": float(np.nansum(base["r"][m])), "R with step 1R": float(np.nansum(step["r"][m])),
                             "difference R": float(np.nansum(diff[m]))})

        jobs = []
        for rule in rules:
            jobs.append((rule.name, "rule", rule))
        for name, t1, runner in partials:
            jobs.append((name, "partial", (t1, runner)))
        for name, kind, obj in jobs:
            if kind == "rule":
                res = run(st, obj, bars_np, cache, slip, comm)
            else:
                res = run_partial(st, obj[0], obj[1], bars_np, cache, slip, comm)
            row = {"session": setup["name"], "rule": name, "family": family_of(name)}
            for per, mask in [("D", st.in_d), ("V", ~st.in_d), ("all", np.ones(len(st.in_d), dtype=bool))]:
                s = trade_stats(res["r"][mask])
                row[per + " mean R"] = s["mean R"]
                row[per + " t"] = s["t"]
                row[per + " total R"] = s["total R"]
                row[per + " max DD R"] = s["max DD R"]
                diff, tdiff = paired(res["r"][mask], base["r"][mask])
                row[per + " gain vs today R/trade"] = diff
                row[per + " gain t"] = tdiff
            s_all = trade_stats(res["r"])
            row["all win %"] = s_all["win %"]
            row["all worst losing streak"] = s_all["worst losing streak"]
            row["all profit factor"] = s_all["profit factor"]
            row.update({"all " + k: v for k, v in reason_shares(res["reason"]).items()})
            grid_rows.append(row)
            keep[(setup["key"], name)] = res
        keep[(setup["key"], "__trades__")] = st

    grid = pd.DataFrame(grid_rows)
    grid.to_csv(os.path.join(OUT, "grid.csv"), index=False, float_format="%.4f")
    pd.DataFrame(mfe_rows).to_csv(os.path.join(OUT, "how_far_trades_go.csv"), index=False, float_format="%.2f")
    why = pd.DataFrame(why_rows)
    why.to_csv(os.path.join(OUT, "why_step_1r.csv"), index=False, float_format="%.2f")

    # ---------------------------------------------------------------- robustness of the whole grid
    robust_rows = []
    for setup in SETUPS:
        g = grid[grid.session == setup["name"]]
        g = g[g.rule != StopRule("fixed", tp_r=setup["base_tp"]).name]
        corr = float(g["D gain vs today R/trade"].rank().corr(g["V gain vs today R/trade"].rank()))
        robust_rows.append({"session": setup["name"], "rules": len(g),
                            "better than today on D %": 100 * np.mean(g["D gain vs today R/trade"] > 0),
                            "better than today on V %": 100 * np.mean(g["V gain vs today R/trade"] > 0),
                            "better on both %": 100 * np.mean((g["D gain vs today R/trade"] > 0) & (g["V gain vs today R/trade"] > 0)),
                            "rank corr D->V of the gain": corr,
                            "best D gain t": g["D gain t"].max()})
    robust = pd.DataFrame(robust_rows)
    robust.to_csv(os.path.join(OUT, "robustness.csv"), index=False, float_format="%.3f")

    # family view: best rule of each family ON DISCOVERY, then its validation
    fam_rows = []
    for setup in SETUPS:
        g = grid[grid.session == setup["name"]]
        for fam, gf in g.groupby("family", sort=False):
            top = gf.sort_values("D mean R", ascending=False).iloc[0]
            fam_rows.append({"session": setup["name"], "family": fam, "best rule on D": top["rule"],
                             "D mean R": top["D mean R"], "D gain t": top["D gain t"],
                             "V mean R": top["V mean R"], "V gain vs today R/trade": top["V gain vs today R/trade"],
                             "V gain t": top["V gain t"], "all mean R": top["all mean R"],
                             "all max DD R": top["all max DD R"], "all win %": top["all win %"],
                             "family median D gain": gf["D gain vs today R/trade"].median(),
                             "family median V gain": gf["V gain vs today R/trade"].median()})
    families = pd.DataFrame(fam_rows)
    families.to_csv(os.path.join(OUT, "families.csv"), index=False, float_format="%.4f")

    # ---------------------------------------------------------------- the versions for the full simulation
    # Frozen choice rule (written before looking at validation):
    #   today | your idea (step every 1R, today's target and no target) | best on DISCOVERY mean R
    versions = {}
    for setup in SETUPS:
        g = grid[grid.session == setup["name"]]
        best_d = g.sort_values("D mean R", ascending=False).iloc[0]["rule"]
        versions[setup["key"]] = [
            ("today", StopRule("fixed", tp_r=setup["base_tp"]).name),
            ("step 1R, same target", StopRule("step", tp_r=setup["base_tp"], step_r=1.0, lag=1).name),
            ("step 1R, no target", StopRule("step", tp_r=0.0, step_r=1.0, lag=1).name),
            ("best on discovery", best_d),
        ]

    final_rows = []
    daily = {}
    money_rows = []
    for setup in SETUPS:
        st = keep[(setup["key"], "__trades__")]
        for label, name in versions[setup["key"]]:
            res = keep[(setup["key"], name)]
            for per, mask in [("discovery", st.in_d), ("validation", ~st.in_d), ("all", np.ones(len(st.in_d), dtype=bool))]:
                s = trade_stats(res["r"][mask])
                s.update({"session": setup["name"], "version": label, "rule": name, "period": per})
                final_rows.append(s)
            day_r = pd.Series(np.nan_to_num(res["r"]), index=st.dates).groupby(level=0).sum()
            daily[(setup["key"], label)] = day_r.reindex(st.all_dates, fill_value=0.0)
            contracts, pnl = dollars(st, res, setup["risk_usd"])
            traded = contracts > 0
            pnl_t = pnl[traded]
            eq = np.cumsum(pnl_t)
            peak = np.maximum.accumulate(np.concatenate([[0.0], eq]))[1:]
            money_rows.append({"session": setup["name"], "version": label, "risk per trade $": setup["risk_usd"],
                               "trades taken": int(traded.sum()), "trades skipped (box too big)": int((~traded).sum()),
                               "total $": eq[-1], "average $ per trade": pnl_t.mean(), "max drawdown $": (eq - peak).min(),
                               "worst trade $": pnl_t.min(), "best trade $": pnl_t.max()})
    for setup in SETUPS:
        per_day = pd.DataFrame({label: daily[(setup["key"], label)] for label, _ in versions[setup["key"]]})
        per_day.to_csv(os.path.join(OUT, "daily_" + setup["key"] + ".csv"), float_format="%.4f")
    final = pd.DataFrame(final_rows)
    cols = ["session", "version", "period", "trades", "mean R", "t", "total R", "win %", "avg win R", "avg loss R",
            "profit factor", "max DD R", "worst losing streak", "rule"]
    final = final[cols]
    final.to_csv(os.path.join(OUT, "final_versions.csv"), index=False, float_format="%.4f")
    money = pd.DataFrame(money_rows)
    money.to_csv(os.path.join(OUT, "final_versions_dollars.csv"), index=False, float_format="%.2f")

    # ---------------------------------------------------------------- portfolio NY + China (half risk), same version label
    port_rows = []
    port_daily = {}
    for label in ["today", "step 1R, same target", "step 1R, no target", "best on discovery"]:
        ny = daily[("newyork", label)]
        cn = daily[("china", label)]
        df = pd.concat([ny.rename("ny"), cn.rename("china")], axis=1, sort=True).fillna(0.0)
        x = df["ny"] + CHINA_WEIGHT * df["china"]
        port_daily[label] = x
        in_d = x.index <= pd.Timestamp(config.DISCOVERY_END)
        for per, mask in [("discovery", in_d), ("validation", ~in_d), ("all", np.ones(len(x), dtype=bool))]:
            s = daily_stats(x[mask].values, x[mask].index)
            port_rows.append({"version": label, "period": per, "total R": s["total_r"], "t (daily)": s["t_stat_daily"],
                              "Sharpe": s["sharpe_annual"], "max drawdown R": s["max_drawdown_r"],
                              "months positive": s["months_positive"], "worst month R": s["worst_month_r"]})
    port = pd.DataFrame(port_rows)
    port.to_csv(os.path.join(OUT, "portfolio.csv"), index=False, float_format="%.4f")
    pd.DataFrame(port_daily).to_csv(os.path.join(OUT, "portfolio_daily_r.csv"), float_format="%.4f")

    # 12-month Monte Carlo of the portfolio (whole months resampled)
    mc_rows = []
    for label, x in port_daily.items():
        finals, dds = monthly_mc(x, rng)
        mc_rows.append({"version": label, "median 12-month R": np.median(finals), "bad year (5%) R": np.percentile(finals, 5),
                        "chance of a losing year": np.mean(finals < 0), "median max DD R": np.median(dds),
                        "bad max DD (5%) R": np.percentile(dds, 5)})
    mc = pd.DataFrame(mc_rows)
    mc.to_csv(os.path.join(OUT, "portfolio_monte_carlo.csv"), index=False, float_format="%.4f")

    # prop firm example: NY $250 + China $125 per trade on MNQ
    prop_rows = []
    for label in ["today", "step 1R, same target", "step 1R, no target", "best on discovery"]:
        pnls = []
        cuts = []
        for setup in SETUPS:
            st = keep[(setup["key"], "__trades__")]
            name = dict(versions[setup["key"]])[label]
            res = keep[(setup["key"], name)]
            contracts, pnl = dollars(st, res, setup["risk_usd"])
            ok = contracts > 0
            pnls.append(pnl[ok])
            mean_r = float(np.nanmean(res["r"]))
            cuts.append(0.5 * mean_r * contracts[ok] * st.risk[ok] * MNQ_POINT_VALUE)
        pnls = np.concatenate(pnls)
        cuts = np.concatenate(cuts)
        for edge, h in [("historical", np.zeros(len(pnls))), ("half edge", cuts)]:
            p, f, med = prop_pass(pnls, rng, h)
            prop_rows.append({"version": label, "edge": edge, "pass": p, "fail": f, "median trades to pass": med})
    prop = pd.DataFrame(prop_rows)
    prop.to_csv(os.path.join(OUT, "prop_firm_example.csv"), index=False, float_format="%.3f")

    # ---------------------------------------------------------------- costs: more slippage, MNQ commission
    cost_rows = []
    for setup in SETUPS:
        st = keep[(setup["key"], "__trades__")]
        for label, name in versions[setup["key"]]:
            rule = None
            partial = None
            for r_ in rules:
                if r_.name == name:
                    rule = r_
            for pname, t1, runner in partials:
                if pname == name:
                    partial = (t1, runner)
            for ticks in [1, 2, 4]:
                for cname, cpts in [("NQ $4.5", comm), ("MNQ $1.5", MNQ_COMMISSION_RT / MNQ_POINT_VALUE)]:
                    sl = ticks * config.TICK_SIZE
                    if rule is not None:
                        res = run(st, rule, bars_np, cache, sl, cpts)
                    else:
                        res = run_partial(st, partial[0], partial[1], bars_np, cache, sl, cpts)
                    cost_rows.append({"session": setup["name"], "version": label, "slippage ticks": ticks,
                                      "commission": cname, "mean R": np.nanmean(res["r"]),
                                      "total R": np.nansum(res["r"])})
    costs = pd.DataFrame(cost_rows)
    costs.to_csv(os.path.join(OUT, "costs.csv"), index=False, float_format="%.4f")

    summary = {"versions": {k: v for k, v in versions.items()}, "n_rules": len(rules) + len(partials),
               "seconds": time.time() - clock}
    with open(os.path.join(OUT, "summary.json"), "w") as fh:
        json.dump(summary, fh, indent=1)

    pd.set_option("display.width", 250)
    pd.set_option("display.max_columns", 30)
    print(why.round(1).to_string(index=False))
    print(robust.round(3).to_string(index=False))
    print(families.drop(columns=["best rule on D"]).round(3).to_string(index=False))
    print(families[["session", "family", "best rule on D"]].to_string(index=False))
    print(final[final.period != "x"].drop(columns=["rule"]).round(3).to_string(index=False))
    print(money.round(0).to_string(index=False))
    print(port.round(3).to_string(index=False))
    print(mc.round(2).to_string(index=False))
    print(prop.round(3).to_string(index=False))
    print(costs.round(3).to_string(index=False))
    print("done in " + str(int(time.time() - clock)) + " s")


if __name__ == "__main__":
    main()
