"""
Step 16: limit-order entries and separate targets for longs and shorts.

Same signal as the bot (first candle that closes outside the 30 min box; NY 5 min candles, China 2 min).
Same stop (other side of the box), same time exit. What changes:
  1. ENTRY: market (today: next bar open + 1 tick slippage) or a LIMIT order on a pullback.
     Limit levels (placed when the signal candle closes; "extension" = distance from the signal close
     back to the broken box edge; R0 = distance from the signal close to the stop):
        ext25 / ext50 / ext75 / edge : 25%, 50%, 75%, 100% of the way back to the broken box edge
        in10 / in25                  : inside the box, 10% or 25% of the box size beyond the edge
        r10 / r20 / r30 / r50        : 0.1, 0.2, 0.3, 0.5 x R0 back from the signal close
     Cancel after 15, 30, 60 min, or at the last signal time (NY 15:00, China 14:00 Beijing).
     Fill only if price trades 1 tick THROUGH the limit (see pre_open/execution/limit_entry.py).
  2. TARGET per side: 1, 1.5, 2, 2.5, 3, 4, 5, 8R or none. Longs and shorts are separate.

Score of a config = R per SIGNAL (a missed trade counts 0R), so a limit order is not rewarded for
skipping trades. t-stat on R per signal.

PROTOCOL (written before running):
  DISCOVERY  -> 2025-12-11 : all choices.   VALIDATION 2025-12-12 -> 2026-11-13 : only checks.
  Frozen candidates per session and side:
    A "today"                : market entry, today's target (NY 3R, China 5R)
    B "best target, market"  : market entry, target with the best discovery t
    C "best limit"           : best limit config by discovery t (needs >= 60 discovery fills)
    D "limit at box edge"    : edge, cancel at last signal time, today's target   (pre-specified)
    E "limit 50% back"       : ext50, cancel after 30 min, today's target         (pre-specified)
  NY longs are added to the bot only if their best discovery config has t >= 2.0 on discovery.
  Paired comparisons use the same signal days (gain = R_config - R_today, missed = 0).

Outputs: results/limits/*.csv.   Report: python scripts/step17_limit_report.py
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
from pre_open.strategy.sessions import SESSIONS, build_session_days, find_session_breakouts
from pre_open.execution.managed_stops import StopRule, simulate
from pre_open.execution.limit_entry import simulate_limit, round_to_tick

OUT = os.path.join(config.RESULTS_DIR, "limits")
MINUTE_NS = 60 * 1_000_000_000
TARGETS = [1.0, 1.5, 2.0, 2.5, 3.0, 4.0, 5.0, 8.0, 0.0]
LEVELS = ["ext25", "ext50", "ext75", "edge", "in10", "in25", "r10", "r20", "r30", "r50"]
CANCELS = [15, 30, 60, 0]          # minutes; 0 = at the last signal time
MIN_FILLS_D = 60
LONG_NY_MIN_T = 2.0
SESSION_SETUPS = [("newyork", "New York", 5, 3.0), ("china", "China", 2, 5.0)]


def tp_text(tp):
    if tp > 0:
        if float(tp).is_integer():
            return str(int(tp)) + "R"
        return str(tp) + "R"
    return "no target"


def entry_name(level, cancel):
    if level == "market":
        return "market"
    if cancel == 0:
        c = "until last signal"
    else:
        c = str(cancel) + " min"
    return "limit " + level + ", " + c


class Signals:
    def __init__(self, key, tf, bars_np, slip):
        sess = [s for s in SESSIONS if s.key == key][0]
        ts, o, h, l, c = bars_np
        days = build_session_days(ts, sess, config.NYSE_HOLIDAYS)
        br = find_session_breakouts(ts, h, l, c, o, days, tf, slip)
        d = br["direction"]
        keep = d != 0
        self.direction = d[keep]
        self.entry_bar = br["entry_bar"][keep].astype(np.int64)
        self.entry_fill = br["entry_fill"][keep]
        self.box_high = br["box_high"][keep]
        self.box_low = br["box_low"][keep]
        self.box = self.box_high - self.box_low
        self.signal_close = c[self.entry_bar - 1]
        self.signal_end = br["signal_end_ns"][keep].astype(np.int64)
        self.flat = days["i_flat_session"].values.astype(np.int64)[keep]
        self.last = days["i_last"].values.astype(np.int64)[keep]
        self.last_signal_bar = days["i_last_signal"].values.astype(np.int64)[keep]
        self.dates = pd.DatetimeIndex(days["local_date"].values[keep])
        self.in_d = np.asarray(self.dates <= pd.Timestamp(config.DISCOVERY_END))
        long_ = self.direction > 0
        self.stop = np.where(long_, self.box_low, self.box_high)
        self.edge = np.where(long_, self.box_high, self.box_low)
        self.extension = np.abs(self.signal_close - self.edge)
        self.r0 = np.abs(self.stop - self.signal_close)
        self.market_risk = np.abs(self.stop - self.entry_fill)
        self.ts = ts

    def limit_price(self, level):
        d = self.direction
        if level.startswith("ext") or level == "edge":
            if level == "edge":
                f = 1.0
            else:
                f = int(level[3:]) / 100.0
            price = self.signal_close - d * f * self.extension
        elif level.startswith("in"):
            g = int(level[2:]) / 100.0
            price = self.edge - d * g * self.box
        else:
            x = int(level[1:]) / 100.0
            price = self.signal_close - d * x * self.r0
        price = round_to_tick(price)
        # never at or beyond the stop
        bad = np.where(d > 0, price <= self.stop, price >= self.stop)
        price = np.where(bad, np.nan, price)
        return price

    def cancel_bar(self, minutes):
        if minutes == 0:
            cb = self.last_signal_bar - 1
        else:
            cb = np.searchsorted(self.ts, self.signal_end + minutes * MINUTE_NS, side="left") - 1
        return np.minimum(cb, self.flat - 1).astype(np.int64)


def run_market(sig, tp, bars_np, slip, comm):
    ts, o, h, l, c = bars_np
    rule = StopRule("fixed", tp_r=tp)
    p, exit_bar, reason, mfe = simulate(rule, (o, h, l, c, ts), {}, sig.entry_bar, sig.flat, sig.last,
                                        sig.direction, sig.entry_fill, sig.market_risk, np.zeros(len(sig.direction)), slip)
    r = (p - comm) / sig.market_risk
    return r, np.ones(len(r), dtype=bool), sig.market_risk


def run_limit(sig, level, cancel, tp, bars_np, slip, comm):
    ts, o, h, l, c = bars_np
    price = sig.limit_price(level)
    start = np.where(np.isnan(price), -1, sig.entry_bar).astype(np.int64)
    price = np.nan_to_num(price)
    p, exit_bar, reason, fill_bar, risk = simulate_limit(o, h, l, c, start, sig.cancel_bar(cancel), sig.flat, sig.last,
                                                         sig.direction, price, sig.stop.astype(np.float64), float(tp),
                                                         float(slip), float(config.TICK_SIZE))
    filled = ~np.isnan(p)
    r = np.where(filled, (p - comm) / risk, np.nan)
    return r, filled, risk


def per_signal_stats(r, filled, mask):
    x = np.where(filled[mask], r[mask], 0.0)
    x = np.nan_to_num(x)
    n = len(x)
    out = {"signals": n, "fills": int(filled[mask].sum())}
    if n < 2:
        return out
    out["fill %"] = 100.0 * out["fills"] / n
    sd = x.std(ddof=1)
    out["R per signal"] = x.mean()
    if sd > 0:
        out["t"] = x.mean() / sd * np.sqrt(n)
    else:
        out["t"] = 0.0
    out["total R"] = x.sum()
    eq = np.cumsum(x)
    peak = np.maximum.accumulate(np.concatenate([[0.0], eq]))[1:]
    out["max DD R"] = (eq - peak).min()
    rf = r[mask][filled[mask]]
    if len(rf) > 0:
        out["R per fill"] = rf.mean()
        out["win % of fills"] = 100.0 * np.mean(rf > 0)
    return out


def paired(x, base, mask):
    a = np.nan_to_num(x[mask])
    b = np.nan_to_num(base[mask])
    dlt = a - b
    if len(dlt) < 2 or dlt.std(ddof=1) == 0:
        return 0.0, 0.0
    return float(dlt.mean()), float(dlt.mean() / dlt.std(ddof=1) * np.sqrt(len(dlt)))


def main():
    clock = time.time()
    os.makedirs(OUT, exist_ok=True)
    bars = load_combined_bars()
    ts = bars["ts_ny"].values.astype("datetime64[ns]").astype(np.int64)
    bars_np = (ts, bars["open"].values.astype(np.float64), bars["high"].values.astype(np.float64),
               bars["low"].values.astype(np.float64), bars["close"].values.astype(np.float64))
    del bars
    slip = config.SLIPPAGE_TICKS * config.TICK_SIZE
    comm = config.COMMISSION_PER_ROUND_TURN / config.POINT_VALUE

    grid_rows = []
    keep = {}
    ext_rows = []
    for key, sname, tf, base_tp in SESSION_SETUPS:
        sig = Signals(key, tf, bars_np, slip)
        for side, side_name in [(-1, "shorts"), (1, "longs")]:
            m_side = sig.direction == side
            ext_rows.append({"session": sname, "side": side_name, "signals": int(m_side.sum()),
                             "median box pts": float(np.median(sig.box[m_side])),
                             "median extension pts (close beyond the box)": float(np.median(sig.extension[m_side])),
                             "extension 75th pct pts": float(np.percentile(sig.extension[m_side], 75)),
                             "extension 90th pct pts": float(np.percentile(sig.extension[m_side], 90)),
                             "median extension as share of risk %": float(100 * np.median(sig.extension[m_side] / sig.r0[m_side]))})
        results = {}
        for tp in TARGETS:
            results[("market", 0, tp)] = run_market(sig, tp, bars_np, slip, comm)
            for level, cancel in itertools.product(LEVELS, CANCELS):
                results[(level, cancel, tp)] = run_limit(sig, level, cancel, tp, bars_np, slip, comm)
        base = results[("market", 0, base_tp)]
        base_r = np.where(base[1], base[0], 0.0)
        for (level, cancel, tp), (r, filled, risk) in results.items():
            r_sig = np.where(filled, r, 0.0)
            twin = results[("market", 0, tp)]
            twin_r = np.where(twin[1], twin[0], 0.0)
            for side, side_name in [(-1, "shorts"), (1, "longs")]:
                m_side = sig.direction == side
                row = {"session": sname, "side": side_name, "entry": entry_name(level, cancel), "level": level,
                       "cancel min": cancel, "target": tp_text(tp), "tp": tp}
                for per, pm in [("D", sig.in_d), ("V", ~sig.in_d), ("all", np.ones(len(sig.in_d), dtype=bool))]:
                    mask = m_side & pm
                    st = per_signal_stats(r, filled, mask)
                    for k2, v in st.items():
                        row[per + " " + k2] = v
                    g, gt = paired(r_sig, base_r, mask)
                    row[per + " gain vs today"] = g
                    row[per + " gain t"] = gt
                    g2, gt2 = paired(r_sig, twin_r, mask)
                    row[per + " gain vs market same target"] = g2
                    row[per + " gain vs market t"] = gt2
                grid_rows.append(row)
            keep[(key, level, cancel, tp)] = (r, filled, risk)
        keep[(key, "__sig__")] = sig
        print(sname + " done, " + str(int(time.time() - clock)) + " s")

    grid = pd.DataFrame(grid_rows)
    grid.to_csv(os.path.join(OUT, "grid.csv"), index=False, float_format="%.4f")
    pd.DataFrame(ext_rows).to_csv(os.path.join(OUT, "extension.csv"), index=False, float_format="%.2f")

    # ---------------------------------------------------------------- frozen candidates and validation
    cand_rows = []
    chosen = {}
    for key, sname, tf, base_tp in SESSION_SETUPS:
        for side_name in ["shorts", "longs"]:
            g = grid[(grid.session == sname) & (grid.side == side_name)]
            mkt = g[g.level == "market"]
            lim = g[(g.level != "market") & (g["D fills"] >= MIN_FILLS_D)]
            picks = [
                ("A today", g[(g.level == "market") & (g.tp == base_tp)].iloc[0]),
                ("B best target, market", mkt.sort_values("D t", ascending=False).iloc[0]),
                ("C best limit", lim.sort_values("D t", ascending=False).iloc[0]),
                ("D limit at box edge", g[(g.level == "edge") & (g["cancel min"] == 0) & (g.tp == base_tp)].iloc[0]),
                ("E limit 50% back", g[(g.level == "ext50") & (g["cancel min"] == 30) & (g.tp == base_tp)].iloc[0]),
            ]
            for label, row in picks:
                cand_rows.append({"session": sname, "side": side_name, "candidate": label, "entry": row["entry"],
                                  "target": row["target"],
                                  "D signals": row["D signals"], "D fill %": row["D fill %"], "D R per signal": row["D R per signal"],
                                  "D t": row["D t"], "D gain vs today": row["D gain vs today"],
                                  "V signals": row["V signals"], "V fill %": row["V fill %"], "V R per signal": row["V R per signal"],
                                  "V t": row["V t"], "V gain vs today": row["V gain vs today"], "V gain t": row["V gain t"],
                                  "V total R": row["V total R"], "V max DD R": row["V max DD R"],
                                  "all R per signal": row["all R per signal"], "all t": row["all t"], "all total R": row["all total R"],
                                  "all max DD R": row["all max DD R"], "all R per fill": row.get("all R per fill", np.nan)})
                chosen[(sname, side_name, label)] = (row["level"], int(row["cancel min"]), float(row["tp"]))
    cands = pd.DataFrame(cand_rows)
    cands.to_csv(os.path.join(OUT, "candidates_validation.csv"), index=False, float_format="%.4f")

    # ---------------------------------------------------------------- robustness of the limit idea
    rob_rows = []
    for key, sname, tf, base_tp in SESSION_SETUPS:
        for side_name in ["shorts", "longs"]:
            g = grid[(grid.session == sname) & (grid.side == side_name) & (grid.level != "market")]
            ok = g[["D gain vs market same target", "V gain vs market same target"]].dropna()
            corr = float(ok["D gain vs market same target"].rank().corr(ok["V gain vs market same target"].rank()))
            rob_rows.append({"session": sname, "side": side_name, "limit configs": len(g),
                             "better than market (same target) on D %": 100 * np.mean(g["D gain vs market same target"] > 0),
                             "better on V %": 100 * np.mean(g["V gain vs market same target"] > 0),
                             "better on both %": 100 * np.mean((g["D gain vs market same target"] > 0) & (g["V gain vs market same target"] > 0)),
                             "rank corr D->V": corr,
                             "median fill % (all)": float(g["all fill %"].median())})
    robust = pd.DataFrame(rob_rows)
    robust.to_csv(os.path.join(OUT, "robustness.csv"), index=False, float_format="%.3f")

    # by level: average over cancels and targets, gain vs market with the same target
    lvl = grid[grid.level != "market"].groupby(["session", "side", "level"]).agg(
        fill_all=("all fill %", "median"), gain_D=("D gain vs market same target", "median"),
        gain_V=("V gain vs market same target", "median")).reset_index()
    lvl.columns = ["session", "side", "limit level", "median fill %", "median gain on D (R per signal)", "median gain on V"]
    lvl.to_csv(os.path.join(OUT, "by_level.csv"), index=False, float_format="%.4f")

    # ---------------------------------------------------------------- adverse selection: which market trades does a limit miss?
    adv_rows = []
    for key, sname, tf, base_tp in SESSION_SETUPS:
        sig = keep[(key, "__sig__")]
        r_mkt, f_mkt, _ = keep[(key, "market", 0, base_tp)]
        for level, cancel in [("edge", 0), ("ext50", 30), ("ext50", 0), ("r20", 0)]:
            r_l, f_l, risk_l = keep[(key, level, cancel, base_tp)]
            for side, side_name in [(-1, "shorts"), (1, "longs")]:
                m = sig.direction == side
                fill_m = m & f_l
                miss_m = m & ~f_l
                adv_rows.append({"session": sname, "side": side_name, "limit": entry_name(level, cancel),
                                 "target": tp_text(base_tp), "fill %": 100 * fill_m.sum() / m.sum(),
                                 "market R on days the limit fills": float(np.nanmean(r_mkt[fill_m])),
                                 "market R on days the limit misses": float(np.nanmean(r_mkt[miss_m])),
                                 "limit R when filled": float(np.nanmean(r_l[fill_m])),
                                 "risk vs market risk % (filled)": float(100 * np.nanmedian(risk_l[fill_m] / sig.market_risk[fill_m])),
                                 "share of market +target winners missed %": float(100 * np.sum(miss_m & (r_mkt > 1.0)) / max(1, np.sum(m & (r_mkt > 1.0))))})
    adv = pd.DataFrame(adv_rows)
    adv.to_csv(os.path.join(OUT, "adverse_selection.csv"), index=False, float_format="%.3f")

    # ---------------------------------------------------------------- are far-extended signals worse? (market entry, today's target)
    ext_r_rows = []
    for key, sname, tf, base_tp in SESSION_SETUPS:
        sig = keep[(key, "__sig__")]
        r_mkt, f_mkt, _ = keep[(key, "market", 0, base_tp)]
        for side, side_name in [(-1, "shorts"), (1, "longs")]:
            m = sig.direction == side
            share = sig.extension / sig.r0
            cuts = np.nanpercentile(share[m], [33.33, 66.67])
            groups = [("small (lowest third)", share <= cuts[0]), ("middle third", (share > cuts[0]) & (share <= cuts[1])),
                      ("large (highest third)", share > cuts[1])]
            for label, gm in groups:
                row = {"session": sname, "side": side_name, "extension": label,
                       "extension as % of risk, range": "{:.0f}-{:.0f}%".format(100 * np.nanmin(share[m & gm]), 100 * np.nanmax(share[m & gm]))}
                for per, pm in [("D", sig.in_d), ("V", ~sig.in_d), ("all", np.ones(len(sig.in_d), dtype=bool))]:
                    mm = m & gm & pm
                    row[per + " trades"] = int(mm.sum())
                    row[per + " mean R"] = float(np.nanmean(r_mkt[mm]))
                ext_r_rows.append(row)
    ext_r = pd.DataFrame(ext_r_rows)
    ext_r.to_csv(os.path.join(OUT, "r_by_extension.csv"), index=False, float_format="%.3f")
    print(ext_r.round(3).to_string(index=False))

    # ---------------------------------------------------------------- daily series of the frozen candidates (for the report)
    daily = {}
    for key, sname, tf, base_tp in SESSION_SETUPS:
        sig = keep[(key, "__sig__")]
        for side, side_name in [(-1, "shorts"), (1, "longs")]:
            for label in ["A today", "B best target, market", "C best limit", "D limit at box edge", "E limit 50% back"]:
                level, cancel, tp = chosen[(sname, side_name, label)]
                r, f, _ = keep[(key, level, cancel, tp)]
                m = sig.direction == side
                s = pd.Series(np.where(m & f, r, 0.0), index=sig.dates)
                daily[sname + " | " + side_name + " | " + label] = s.groupby(level=0).sum()
    pd.DataFrame(daily).fillna(0.0).sort_index().to_csv(os.path.join(OUT, "daily_candidates.csv"), float_format="%.4f")

    decision = {}
    ny_long_best = cands[(cands.session == "New York") & (cands.side == "longs")]
    best_t = float(ny_long_best[ny_long_best.candidate.isin(["B best target, market", "C best limit"])]["D t"].max())
    decision["NY longs best discovery t"] = best_t
    decision["NY longs pass the t >= 2 rule"] = bool(best_t >= LONG_NY_MIN_T)
    decision["seconds"] = time.time() - clock
    with open(os.path.join(OUT, "summary.json"), "w") as fh:
        json.dump(decision, fh, indent=1)

    pd.set_option("display.width", 320)
    pd.set_option("display.max_columns", 40)
    print(pd.DataFrame(ext_rows).round(2).to_string(index=False))
    print(cands.round(3).to_string(index=False))
    print(robust.round(3).to_string(index=False))
    print(adv.round(3).to_string(index=False))
    print(json.dumps(decision))


if __name__ == "__main__":
    main()
