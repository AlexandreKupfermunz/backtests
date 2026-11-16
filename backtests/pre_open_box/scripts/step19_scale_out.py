"""
Step 19: secure profit. Stops that lock profit in stages, and several contracts with different targets.

Entries are the bot's (same signal, same market entry, same first stop at the other side of the box).
Setups: New York shorts (5 min), China both sides (2 min), China longs only (2 min).
Costs: MNQ commission $1.50 per contract (0.75 point), 1 tick slippage on stops and time exits.
So "today" shows slightly less R than in the earlier steps (they used the NQ commission).

ONE CONTRACT (single leg), every stop rule x targets 1, 1.5, 2, 2.5, 3, 4, 5, 6, 8R, none:
    fixed                      today's stop
    lock T -> L                when the trade reaches +T R, the stop goes to +L R   (T 1..4, L 0..3, L <= T - 0.5)
    ladder T0, gap g, step s   at +T0 the stop goes to T0 - g, then every +s R it follows (T0 1..3, g 0.5..2, s 0.5 or 1)
SEVERAL CONTRACTS (legs see the same price; a leg's stop moves when an earlier leg's target is reached):
    2 legs: leg 1 target T1 (fixed stop); leg 2 target T2 or none, its stop after T1 is reached:
            unchanged / breakeven / +T1/2 / ladder from T1 (1R behind). Leg 1 weight 1/3, 1/2 or 2/3.
    3 legs (1/3 each): targets T1 < T2 < T3; policies: none / breakeven after T1 /
            breakeven after T1 and +T1 after T2 / +T1 after T2 only.
R of a structure = weighted average of its legs' R (fractional contracts: see the feasibility table).

PROTOCOL (written before running): DISCOVERY -> 2025-12-11 for every choice, VALIDATION after for checks.
Frozen candidates per setup:
    A today                     fixed stop, today's target (NY 3R, China 5R)
    B your idea                 lock +1R at +2R, today's target
    C your idea, ladder         at +2R lock +1R, then every +1R the stop follows 1R behind, no target
    D best 1 contract           best single-leg rule on discovery mean R
    E best 2 contracts          best 2-leg structure on discovery mean R
    F best 3 contracts          best 3-leg structure on discovery mean R
    G smoothest                 best discovery mean / standard deviation, among structures with a discovery mean R
                                at least 80% of today's
Outputs: results/scale_out/*.csv.  Report: python scripts/step20_scale_out_report.py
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
from pre_open.data.candles import build_time_candles, add_atr
from pre_open.execution.staged_stops import simulate_staged, stages, ladder
from step12_stops import SessionTrades, SETUPS
import step14_prop_firm as pf

OUT = os.path.join(config.RESULTS_DIR, "scale_out")
COMM_PTS = 1.50 / 2.0
TARGETS = [1.0, 1.5, 2.0, 2.5, 3.0, 4.0, 5.0, 6.0, 8.0, 0.0]
LABELS = ["A today", "B your idea (lock +1R at +2R)", "C your idea as a ladder, no target", "D best 1 contract",
          "E best 2 contracts", "F best 3 contracts", "G smoothest"]


def num(x):
    if float(x).is_integer():
        return str(int(x))
    return str(x)


def tp_text(tp):
    if tp > 0:
        return num(tp) + "R"
    return "none"


# ------------------------------------------------------------------------------------------- rules
def single_rules():
    """(name, stop pairs or ladder args) for one contract. Targets added later."""
    out = [("fixed", ("stages", ()))]
    for t in [1.0, 1.5, 2.0, 2.5, 3.0, 4.0]:
        for lk in [0.0, 0.25, 0.5, 1.0, 1.5, 2.0, 3.0]:
            if lk <= t - 0.5:
                out.append(("lock +" + num(lk) + "R at +" + num(t) + "R", ("stages", ((t, lk),))))
    for t0, g, s in itertools.product([1.0, 1.5, 2.0, 3.0], [0.5, 1.0, 1.5, 2.0], [0.5, 1.0]):
        if g <= t0:
            out.append(("ladder from +" + num(t0) + "R, " + num(g) + "R behind, every " + num(s) + "R", ("ladder", (t0, g, s))))
    return out


def first_trigger(spec):
    kind, args = spec
    if kind == "stages":
        if len(args) == 0:
            return None
        return min(a[0] for a in args)
    return args[0]


class Runner:
    """Runs and caches single legs for one setup."""

    def __init__(self, st, bars_np, slip):
        self.st = st
        self.bars = bars_np
        self.slip = slip
        self.cache = {}

    def leg(self, tp, spec):
        key = (tp, spec)
        if key in self.cache:
            return self.cache[key]
        kind, args = spec
        if kind == "stages":
            trig, lock = stages(list(args))
        else:
            trig, lock = ladder(args[0], args[1], args[2], 60.0)
        ts, o, h, l, c = self.bars
        st = self.st
        p, exit_bar, reason, best, worst = simulate_staged(o, h, l, c, st.entry_bar, st.flat, st.last, st.direction,
                                                           st.entry_fill, st.risk, float(tp), trig, lock, self.slip)
        r = (p - COMM_PTS) / st.risk
        w = (worst - COMM_PTS) / st.risk
        res = (r, w, reason, best / st.risk)
        self.cache[key] = res
        return res


def structures():
    """Every structure: (family, name, [(weight, tp, spec), ...])."""
    out = []
    for name, spec in single_rules():
        ft = first_trigger(spec)
        for tp in TARGETS:
            if ft is not None and tp > 0 and ft >= tp:
                continue
            out.append(("1 contract", name + " | target " + tp_text(tp), [(1.0, tp, spec)]))
    for t1, t2 in itertools.product([1.0, 1.5, 2.0, 3.0], [3.0, 4.0, 5.0, 8.0, 0.0]):
        if t2 > 0 and t2 <= t1:
            continue
        policies = [("rest stop unchanged", ("stages", ())), ("rest to breakeven at T1", ("stages", ((t1, 0.0),))),
                    ("rest to +" + num(t1 / 2) + "R at T1", ("stages", ((t1, t1 / 2),))),
                    ("rest ladder from T1, 1R behind", ("ladder", (t1, 1.0, 1.0)))]
        for pol_name, spec2 in policies:
            for w1 in [1.0 / 3, 0.5, 2.0 / 3]:
                wtxt = {1.0 / 3: "1/3", 0.5: "1/2", 2.0 / 3: "2/3"}[w1]
                name = (wtxt + " at " + num(t1) + "R, rest target " + tp_text(t2) + ", " + pol_name)
                out.append(("2 contracts", name, [(w1, t1, ("stages", ())), (1.0 - w1, t2, spec2)]))
    for t1, t2, t3 in itertools.product([1.0, 1.5, 2.0], [2.0, 3.0, 4.0], [4.0, 5.0, 8.0, 0.0]):
        if t2 <= t1 or (t3 > 0 and t3 <= t2):
            continue
        pols = [("no stop moves", ("stages", ()), ("stages", ())),
                ("breakeven after T1", ("stages", ((t1, 0.0),)), ("stages", ((t1, 0.0),))),
                ("breakeven after T1, +T1 after T2", ("stages", ((t1, 0.0),)), ("stages", ((t1, 0.0), (t2, t1)))),
                ("+T1 after T2 only", ("stages", ()), ("stages", ((t2, t1),)))]
        for pol_name, spec2, spec3 in pols:
            name = ("thirds at " + num(t1) + "R / " + num(t2) + "R / " + tp_text(t3) + ", " + pol_name)
            out.append(("3 contracts", name, [(1.0 / 3, t1, ("stages", ())), (1.0 / 3, t2, spec2), (1.0 / 3, t3, spec3)]))
    return out


def combine(runner, legs):
    r = np.zeros(len(runner.st.risk))
    w = np.zeros(len(runner.st.risk))
    for weight, tp, spec in legs:
        lr, lw, _, _ = runner.leg(tp, spec)
        r = r + weight * lr
        w = w + weight * lw
    return r, w


# ------------------------------------------------------------------------------------------- stats
def stats(x):
    x = x[~np.isnan(x)]
    n = len(x)
    if n < 3:
        return {"trades": n}
    eq = np.cumsum(x)
    peak = np.maximum.accumulate(np.concatenate([[0.0], eq]))[1:]
    sd = x.std(ddof=1)
    return {"trades": n, "mean R": x.mean(), "t": x.mean() / sd * np.sqrt(n), "total R": eq[-1],
            "max DD R": (eq - peak).min(), "win %": 100 * np.mean(x > 0.001), "sd R": sd, "mean/sd": x.mean() / sd,
            "full loss %": 100 * np.mean(x <= -0.999)}


def paired(x, base):
    d = x - base
    d = d[~np.isnan(d)]
    if len(d) < 3 or d.std(ddof=1) == 0:
        return 0.0, 0.0
    return float(d.mean()), float(d.mean() / d.std(ddof=1) * np.sqrt(len(d)))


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
    slip = config.SLIPPAGE_TICKS * config.TICK_SIZE

    setups = []
    for s in SETUPS:
        st = SessionTrades(s, bars_np, c5, slip)
        setups.append((s["name"], s["key"], s["base_tp"], st, None))
    china = [x for x in setups if x[1] == "china"][0]
    setups.append(("China longs only", "china", 5.0, china[3], 1))

    all_structs = structures()
    print(str(len(all_structs)) + " structures per setup")
    grid_rows = []
    picks = {}
    keep = {}
    why_rows = []
    reach_rows = []
    feas_rows = []
    for sname, key, base_tp, st, side in setups:
        runner = Runner(st, bars_np, slip)
        if side is None:
            m_side = np.ones(len(st.risk), dtype=bool)
        else:
            m_side = st.direction == side
        in_d = st.in_d & m_side
        in_v = (~st.in_d) & m_side
        base_r, base_w = combine(runner, [(1.0, base_tp, ("stages", ()))])
        rows = []
        for fam, name, legs in all_structs:
            r, w = combine(runner, legs)
            row = {"setup": sname, "family": fam, "structure": name}
            for per, m in [("D", in_d), ("V", in_v), ("all", m_side)]:
                s = stats(r[m])
                for k2, v in s.items():
                    row[per + " " + k2] = v
                g, gt = paired(r[m], base_r[m])
                row[per + " gain vs today"] = g
                row[per + " gain t"] = gt
            rows.append(row)
            keep[(sname, name)] = (r, w)
        g = pd.DataFrame(rows)
        grid_rows.append(g)

        # frozen picks
        today_name = "fixed | target " + tp_text(base_tp)
        idea_name = "lock +1R at +2R | target " + tp_text(base_tp)
        ladder_name = "ladder from +2R, 1R behind, every 1R | target none"
        d_today = float(g[g.structure == today_name]["D mean R"].iloc[0])
        smooth_pool = g[g["D mean R"] >= 0.8 * d_today]
        chosen = {
            LABELS[0]: today_name,
            LABELS[1]: idea_name,
            LABELS[2]: ladder_name,
            LABELS[3]: g[g.family == "1 contract"].sort_values("D mean R", ascending=False).iloc[0]["structure"],
            LABELS[4]: g[g.family == "2 contracts"].sort_values("D mean R", ascending=False).iloc[0]["structure"],
            LABELS[5]: g[g.family == "3 contracts"].sort_values("D mean R", ascending=False).iloc[0]["structure"],
            LABELS[6]: smooth_pool.sort_values("D mean/sd", ascending=False).iloc[0]["structure"],
        }
        picks[sname] = chosen

        # why: your idea vs today, trade by trade
        idea_r, _ = keep[(sname, idea_name)]
        _, _, base_reason, base_best = runner.leg(base_tp, ("stages", ()))
        diff = idea_r - base_r
        cases = [("today full loss (-1R), idea out at +1R", (base_reason == 1) & (diff > 0.5)),
                 ("today hit the target, idea out earlier at +1R", (base_reason == 3) & (diff < -0.5)),
                 ("today time exit, idea out earlier", (base_reason == 4) & (np.abs(diff) > 1e-9)),
                 ("same result", np.abs(diff) < 1e-9)]
        other = m_side.copy()
        for _, cm in cases:
            other = other & ~cm
        cases.append(("other", other))
        for label, cm in cases:
            cm = cm & m_side
            why_rows.append({"setup": sname, "case": label, "trades": int(cm.sum()),
                             "R today": float(np.nansum(base_r[cm])), "R your idea": float(np.nansum(idea_r[cm])),
                             "difference R": float(np.nansum(diff[cm]))})

        # how far trades go and how they end today
        for lvl in [1.0, 2.0, 3.0]:
            reached = (base_best >= lvl) & m_side
            if reached.sum() == 0:
                continue
            reach_rows.append({"setup": sname, "reached": "+" + num(lvl) + "R", "share of trades %": 100 * reached.sum() / m_side.sum(),
                               "then hit today's target %": 100 * np.mean(base_reason[reached] == 3),
                               "then full -1R loss %": 100 * np.mean(base_reason[reached] == 1),
                               "then time exit %": 100 * np.mean(base_reason[reached] == 4)})

        # can you split the position? contracts from the bot's sizing
        budget = 250.0 if key == "newyork" else 125.0
        for b in [budget, 2 * budget]:
            n = np.array([pf.contracts_for(b, rp, "bot", pf.MAX_LOSS_FACTOR * b) for rp in st.risk[m_side]])
            feas_rows.append({"setup": sname, "risk per trade $": b, "trades": int(len(n)),
                              "1 contract %": 100 * np.mean(n == 1), "2+ contracts %": 100 * np.mean(n >= 2),
                              "3+ contracts %": 100 * np.mean(n >= 3), "skipped %": 100 * np.mean(n == 0)})
        print(sname + " done, " + str(int(time.time() - clock)) + " s")

    grid = pd.concat(grid_rows, ignore_index=True)
    grid.to_csv(os.path.join(OUT, "grid.csv"), index=False, float_format="%.4f")
    pd.DataFrame(why_rows).to_csv(os.path.join(OUT, "why_your_idea.csv"), index=False, float_format="%.2f")
    pd.DataFrame(reach_rows).to_csv(os.path.join(OUT, "how_trades_end.csv"), index=False, float_format="%.1f")
    pd.DataFrame(feas_rows).to_csv(os.path.join(OUT, "contracts_feasibility.csv"), index=False, float_format="%.1f")

    # ---------------------------------------------------------------- candidates on validation
    cand_rows = []
    for sname in picks:
        g = grid[grid.setup == sname].set_index("structure")
        for label in LABELS:
            name = picks[sname][label]
            r = g.loc[name]
            cand_rows.append({"setup": sname, "candidate": label, "structure": name,
                              "D mean R": r["D mean R"], "D mean/sd": r["D mean/sd"], "D win %": r["D win %"],
                              "V mean R": r["V mean R"], "V t": r["V t"], "V gain vs today": r["V gain vs today"],
                              "V gain t": r["V gain t"], "V max DD R": r["V max DD R"],
                              "all mean R": r["all mean R"], "all win %": r["all win %"], "all full loss %": r["all full loss %"],
                              "all max DD R": r["all max DD R"], "all mean/sd": r["all mean/sd"]})
    cands = pd.DataFrame(cand_rows)
    cands.to_csv(os.path.join(OUT, "candidates_validation.csv"), index=False, float_format="%.4f")

    # ---------------------------------------------------------------- robustness
    rob_rows = []
    for sname in picks:
        g = grid[(grid.setup == sname)]
        for fam in ["1 contract", "2 contracts", "3 contracts", "all"]:
            if fam == "all":
                gf = g
            else:
                gf = g[g.family == fam]
            rob_rows.append({"setup": sname, "family": fam, "structures": len(gf),
                             "better than today on D %": 100 * np.mean(gf["D gain vs today"] > 0),
                             "better on V %": 100 * np.mean(gf["V gain vs today"] > 0),
                             "better on both %": 100 * np.mean((gf["D gain vs today"] > 0) & (gf["V gain vs today"] > 0)),
                             "median gain D": gf["D gain vs today"].median(), "median gain V": gf["V gain vs today"].median(),
                             "rank corr D->V": float(gf["D gain vs today"].rank().corr(gf["V gain vs today"].rank())),
                             "median win % (all)": gf["all win %"].median()})
    robust = pd.DataFrame(rob_rows)
    robust.to_csv(os.path.join(OUT, "robustness.csv"), index=False, float_format="%.3f")

    # ---------------------------------------------------------------- prop firm: NY shorts + China (both), Tradeify Select 50K
    # Ideal sizing (fractional contracts) so that structures can be compared: NY $200 and China $100 per trade
    # (about the real average risk with the bot's whole contracts at $250 / $125).
    trades_ny = [x for x in setups if x[0] == "New York shorts"][0][3]
    trades_cn = china[3]
    all_days = sorted(set(pd.DatetimeIndex(trades_ny.all_dates).tolist()) | set(pd.DatetimeIndex(trades_cn.all_dates).tolist()))
    days = pd.DatetimeIndex(all_days)
    pos = {d: i for i, d in enumerate(days)}
    rng = np.random.default_rng(19)
    paths = pf.block_paths(len(days), 6000, pf.HORIZON_DAYS, pf.BLOCK_DAYS, rng)
    prop_rows = []
    for label in LABELS:
        for edge, cut in [("historical", 0.0), ("half", 0.5)]:
            contracts = np.zeros((len(days), 2), dtype=np.int64)
            pnl = np.zeros((len(days), 2))
            low = np.zeros((len(days), 2))
            for slot, sname, st, risk_usd in [(1, "New York shorts", trades_ny, 200.0), (0, "China both sides", trades_cn, 100.0)]:
                r, w = keep[(sname, picks[sname][label])]
                mean_r = float(np.nanmean(r))
                for k in range(len(r)):
                    if np.isnan(r[k]):
                        continue
                    i = pos[st.dates[k]]
                    contracts[i, slot] = 1
                    pnl[i, slot] = (r[k] - cut * mean_r) * risk_usd
                    low[i, slot] = min(w[k] * risk_usd, pnl[i, slot])
            out = pf.run_program(contracts, pnl, low, paths, 2000.0, pf.MAX_ATTEMPTS)
            res, d_eval = pf.first_attempt_stats(contracts, pnl, low, paths)
            net = pf.SPLIT * out[5] - out[0]
            prop_rows.append({"candidate": label, "edge": edge,
                              "NY structure": picks["New York shorts"][label], "China structure": picks["China both sides"][label],
                              "pass 1st try": float(np.mean(res == 1)),
                              "months to pass (median, if passed)": float(np.median(d_eval[res == 1])) / 21.0,
                              "EV 12 months $": float(net.mean()), "median $": float(np.median(net)),
                              "chance to lose money": float(np.mean(net < 0))})
    prop = pd.DataFrame(prop_rows)
    prop.to_csv(os.path.join(OUT, "prop_firm.csv"), index=False, float_format="%.4f")

    # daily R of the candidates (report charts)
    daily = {}
    for sname, key, base_tp, st, side in setups:
        if side is None:
            m_side = np.ones(len(st.risk), dtype=bool)
        else:
            m_side = st.direction == side
        for label in LABELS:
            r, _ = keep[(sname, picks[sname][label])]
            s = pd.Series(np.where(m_side, np.nan_to_num(r), 0.0), index=st.dates)
            daily[sname + " | " + label] = s.groupby(level=0).sum()
    pd.DataFrame(daily).fillna(0.0).sort_index().to_csv(os.path.join(OUT, "daily_candidates.csv"), float_format="%.4f")
    with open(os.path.join(OUT, "picks.json"), "w") as fh:
        json.dump(picks, fh, indent=1)

    pd.set_option("display.width", 320)
    pd.set_option("display.max_columns", 40)
    pd.set_option("display.max_colwidth", 70)
    print(pd.DataFrame(reach_rows).round(1).to_string(index=False))
    print(pd.DataFrame(why_rows).round(1).to_string(index=False))
    print(pd.DataFrame(feas_rows).round(1).to_string(index=False))
    print(cands.round(3).to_string(index=False))
    print(robust.round(3).to_string(index=False))
    print(prop.drop(columns=["NY structure", "China structure"]).round(3).to_string(index=False))
    print("done in " + str(int(time.time() - clock)) + " s")


if __name__ == "__main__":
    main()
