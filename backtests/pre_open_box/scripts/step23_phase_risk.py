"""
Step 23: should the risk per trade be different during the evaluation and once funded?

Same trades, sizing, rules and bootstrap as step 22 (12 months per path, all fees, up to 5 evaluation attempts).
New York shorts and China longs only, with the same $ risk on both opens (the step 22 recommendation).
The evaluation uses risk E, the funded account uses risk F, every pair of E and F from $150 to $500.
Accounts: Tradeify Select 50K -> Select Flex (best of 3 payout rules), Bulenox 50K Option 2 -> Master.

Run:  python scripts/step23_phase_risk.py      Outputs: results/prop_risk/phase_*.csv
"""
import os
import time

import numpy as np
import pandas as pd
from numba import njit

import _paths  # noqa: F401  (puts pre_open_box/ on sys.path)
import config
from pre_open.data.merge import load_combined_bars
from pre_open.data.candles import build_time_candles, add_atr
from pre_open.analysis import prop_rules as br
import step14_prop_firm as pf
from step22_prop_risk import build, arrays, BUL_FEE, BUL_ACTIVATION, TRADEIFY_CUSHIONS

OUT = os.path.join(config.RESULTS_DIR, "prop_risk")
RISKS = [150.0, 200.0, 250.0, 300.0, 350.0, 400.0, 500.0]
N_PATHS = 4000
SEED = 23


@njit(cache=True)
def tradeify_two_phase(ce, pe, le, cf, pfu, lf, paths, cushion, max_attempts):
    n = paths.shape[0]
    fees = np.zeros(n)
    passed = np.zeros(n, dtype=np.int64)
    first_try = np.zeros(n, dtype=np.int64)
    paid = np.zeros(n)
    first_pay = np.full(n, -1, dtype=np.int64)
    for p in range(n):
        t = 0
        k = 0
        while k < max_attempts and t < paths.shape[1]:
            if k == 0:
                fees[p] += pf.EVAL_PRICE
            else:
                fees[p] += pf.RESET_PRICE
            k += 1
            res, t = pf.run_evaluation(ce, pe, le, paths[p], t)
            if res == 1:
                passed[p] = 1
                if k == 1:
                    first_try[p] = 1
                break
            if res == 0:
                break
        if passed[p] == 1:
            g, m, b, dd, fp = pf.run_funded(cf, pfu, lf, paths[p], t, cushion)
            paid[p] = g
            if fp >= 0:
                first_pay[p] = t + fp
    return fees, passed, first_try, pf.SPLIT * paid, first_pay


@njit(cache=True)
def bulenox_two_phase(ce, pe, le, oe, ne, ape, cf, pfu, lf, of, nf, apf, paths, monthly_fee, activation, max_attempts):
    n = paths.shape[0]
    fees = np.zeros(n)
    passed = np.zeros(n, dtype=np.int64)
    first_try = np.zeros(n, dtype=np.int64)
    received = np.zeros(n)
    first_pay = np.full(n, -1, dtype=np.int64)
    for p in range(n):
        t = 0
        k = 0
        while k < max_attempts and t < paths.shape[1]:
            k += 1
            res, t2, used = br.bulenox_eval(2, ce, pe, le, oe, ne, ape, paths[p], t)
            months = (used + 20) // 21
            if months < 1:
                months = 1
            fees[p] += months * monthly_fee
            t = t2
            if res == 1:
                passed[p] = 1
                if k == 1:
                    first_try[p] = 1
                break
            if res == 0:
                break
        if passed[p] == 1:
            fees[p] += activation
            g, m, b, fp = br.bulenox_master(2, cf, pfu, lf, of, nf, apf, paths[p], t, 0.0)
            first_pay[p] = fp
            if g <= 10000.0:
                received[p] = g
            else:
                received[p] = 10000.0 + 0.9 * (g - 10000.0)
    return fees, passed, first_try, received, first_pay


def row(account, e, f, edge, fees, passed, first_try, received, first_pay, extra):
    net = received - fees
    out = {"account": account, "evaluation risk $": e, "funded risk $": f, "edge": edge,
           "pass 1st try": float(np.mean(first_try)), "funded within 12 months": float(np.mean(passed)),
           "payout within 12 months": float(np.mean(first_pay >= 0)),
           "EV 12 months $": float(np.mean(net)), "median $": float(np.median(net)),
           "chance to lose money": float(np.mean(net < 0))}
    out.update(extra)
    return out


def main():
    clock = time.time()
    bars = load_combined_bars()
    ts = bars["ts_ny"].values.astype("datetime64[ns]").astype(np.int64)
    bars_np = (ts, bars["open"].values.astype(np.float64), bars["high"].values.astype(np.float64),
               bars["low"].values.astype(np.float64), bars["close"].values.astype(np.float64))
    c5 = build_time_candles(bars, 5)
    add_atr(c5, 14, "atr14")
    c5 = c5[["end", "atr14"]]
    del bars
    trades, paths_list, days = build(bars_np, c5, config.SLIPPAGE_TICKS * config.TICK_SIZE)
    rng = np.random.default_rng(SEED)
    sim_paths = pf.block_paths(len(days), N_PATHS, pf.HORIZON_DAYS, pf.BLOCK_DAYS, rng)

    rows = []
    for edge, cut in [("historical", 0.0), ("half", 0.5)]:
        arr = {}
        for r in RISKS:
            arr[r] = arrays(trades, paths_list, days, r, r, "long", cut)
        for e in RISKS:
            for f in RISKS:
                a = arr[e]
                b = arr[f]
                best = None
                for cushion in TRADEIFY_CUSHIONS:
                    out = tradeify_two_phase(a[0], a[1], a[2], b[0], b[1], b[2], sim_paths, cushion, pf.MAX_ATTEMPTS)
                    ev = float(np.mean(out[3] - out[0]))
                    if best is None or ev > best[0]:
                        best = (ev, cushion, out)
                fees, passed, first_try, received, first_pay = best[2]
                rows.append(row("Tradeify Select 50K", e, f, edge, fees, passed, first_try, received, first_pay,
                                {"keep after payout $": best[1]}))
                out = bulenox_two_phase(a[0], a[1], a[2], a[3], a[4], a[5], b[0], b[1], b[2], b[3], b[4], b[5],
                                        sim_paths, BUL_FEE[2], BUL_ACTIVATION, pf.MAX_ATTEMPTS)
                fees, passed, first_try, received, first_pay = out
                rows.append(row("Bulenox 50K Option 2", e, f, edge, fees, passed, first_try, received, first_pay, {}))
        print(edge + " done, " + str(int(time.time() - clock)) + " s")
    table = pd.DataFrame(rows)
    table.to_csv(os.path.join(OUT, "phase_grid.csv"), index=False, float_format="%.4f")

    pd.set_option("display.width", 300)
    for acc in table.account.unique():
        for edge in ["historical", "half"]:
            x = table[(table.account == acc) & (table.edge == edge)]
            for v in ["EV 12 months $", "median $", "chance to lose money"]:
                print("\n" + acc + " | " + edge + " | " + v + "  (rows = evaluation risk, columns = funded risk)")
                print(x.pivot_table(index="evaluation risk $", columns="funded risk $", values=v).round(2).to_string())
    print("done in " + str(int(time.time() - clock)) + " s")


if __name__ == "__main__":
    main()
