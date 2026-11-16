"""
Step 15: does more risk per trade pass the Tradeify evaluation and reach a payout faster?
And micros (MNQ, $2 per point) or minis (NQ, $20 per point)?

Same rules, trades and bootstrap as step 14 (Tradeify Select 50K -> Select Flex).
China risk = half the New York risk, like the bot defaults.

Sizing like the bot (min 1 contract, max loss = 1.6 x risk, max 10 contracts), for micros and minis.
Minis: 1 contract = $20 per point.
Tradeify caps: evaluation 4 minis; funded 2, 3 from +$1,500, 4 from +$2,000.
One mini is handled as 10 micros, so the same caps apply. Commission $3.50 per mini round turn.

Run:  python scripts/step15_risk_size.py      Output: results/prop_firm/risk_size.csv
"""
import os
import time

import numpy as np
import pandas as pd

import _paths  # noqa: F401  (puts pre_open_box/ on sys.path)
import config
from pre_open.data.merge import load_combined_bars
from pre_open.data.candles import build_time_candles, add_atr
import step14_prop_firm as pf

OUT = os.path.join(config.RESULTS_DIR, "prop_firm")
N_PATHS = 6000
TRADING_DAYS_PER_MONTH = 21.0
MINI_COMMISSION_RT = 3.50
CUSHIONS = [0.0, 1000.0, 2000.0, 3000.0]


def mini_arrays(trades, days, risk_ny, risk_cn, haircut):
    """Same layout as pf.day_arrays, but sized in minis (1 mini = 10 micro slots)."""
    n = len(days)
    pos = {d: i for i, d in enumerate(days)}
    contracts = np.zeros((n, 2), dtype=np.int64)
    pnl_pc = np.zeros((n, 2))
    low_pc = np.zeros((n, 2))
    mean_r = trades.groupby("session")["r"].mean().to_dict()
    for row in trades.itertuples(index=False):
        if row.session == "china":
            slot = 0
            risk_usd = risk_cn
        else:
            slot = 1
            risk_usd = risk_ny
        if risk_usd <= 0:
            continue
        i = pos[row.day]
        n_minis = pf.contracts_for(risk_usd, row.risk_pts, "bot", pf.MAX_LOSS_FACTOR * risk_usd, point_value=20.0)
        per_micro_comm = MINI_COMMISSION_RT / 10.0
        cut = haircut * mean_r[row.session] * row.risk_pts * pf.MNQ_POINT_VALUE
        contracts[i, slot] = 10 * n_minis
        pnl_pc[i, slot] = row.pts * pf.MNQ_POINT_VALUE - per_micro_comm - cut
        low_pc[i, slot] = min(row.worst_pts * pf.MNQ_POINT_VALUE - per_micro_comm, pnl_pc[i, slot])
    return contracts, pnl_pc, low_pc


def timing(arrs, paths, cushion):
    """First attempt pass rate and speed, and time from purchase to the first payout (resets allowed)."""
    c, p, l = arrs
    first_res = np.zeros(len(paths), dtype=np.int64)
    first_days = np.zeros(len(paths), dtype=np.int64)
    funded_day = np.full(len(paths), -1, dtype=np.int64)
    pay_day = np.full(len(paths), -1, dtype=np.int64)
    for k in range(len(paths)):
        t = 0
        attempt = 0
        while attempt < pf.MAX_ATTEMPTS and t < paths.shape[1]:
            attempt += 1
            res, t = pf.run_evaluation(c, p, l, paths[k], t)
            if attempt == 1:
                first_res[k] = res
                first_days[k] = t
            if res == 1:
                funded_day[k] = t
                break
            if res == 0:
                break
        if funded_day[k] >= 0:
            g, m, b, dd, fp = pf.run_funded(c, p, l, paths[k], funded_day[k], cushion)
            if fp >= 0:
                pay_day[k] = funded_day[k] + fp
    return first_res, first_days, funded_day, pay_day


def row_for(label, kind, risk_ny, risk_cn, edge, arrs, paths):
    c = arrs[0]
    traded_ny = int(np.sum(c[:, 1] > 0))
    traded_cn = int(np.sum(c[:, 0] > 0))
    first_res, first_days, funded_day, pay_day = timing(arrs, paths, 2000.0)
    passed = first_res == 1
    best_ev = -1e18
    best_cushion = np.nan
    for cushion in CUSHIONS:
        out = pf.run_program(arrs[0], arrs[1], arrs[2], paths, cushion, pf.MAX_ATTEMPTS)
        ev = float(np.mean(pf.SPLIT * out[5] - out[0]))
        if ev > best_ev:
            best_ev = ev
            best_cushion = cushion
            fees = float(np.mean(out[0]))
    has_pay = pay_day >= 0
    return {"contract": kind, "setting": label, "NY risk $": risk_ny, "China risk $": risk_cn, "edge": edge,
            "NY trades taken": traded_ny, "China trades taken": traded_cn,
            "pass 1st try": float(np.mean(passed)),
            "months to pass (median, if passed)": float(np.median(first_days[passed])) / TRADING_DAYS_PER_MONTH if passed.any() else np.nan,
            "months to fail (median, if failed)": float(np.median(first_days[first_res == -1])) / TRADING_DAYS_PER_MONTH if (first_res == -1).any() else np.nan,
            "funded within 12 months": float(np.mean(funded_day >= 0)),
            "payout within 6 months": float(np.mean(has_pay & (pay_day <= 126))),
            "payout within 12 months": float(np.mean(has_pay)),
            "months to 1st payout (median, if paid)": float(np.median(pay_day[has_pay])) / TRADING_DAYS_PER_MONTH if has_pay.any() else np.nan,
            "avg fees $": fees, "EV 12 months $ (best payout rule)": best_ev, "keep after payout $": best_cushion}


def main():
    clock = time.time()
    rng = np.random.default_rng(pf.SEED)
    bars = load_combined_bars()
    ts = bars["ts_ny"].values.astype("datetime64[ns]").astype(np.int64)
    bars_np = (ts, bars["open"].values.astype(np.float64), bars["high"].values.astype(np.float64),
               bars["low"].values.astype(np.float64), bars["close"].values.astype(np.float64))
    c5 = build_time_candles(bars, 5)
    add_atr(c5, 14, "atr14")
    c5 = c5[["end", "atr14"]]
    del bars
    trades, days = pf.build_trade_table(bars_np, c5, config.SLIPPAGE_TICKS * config.TICK_SIZE)
    paths = pf.block_paths(len(days), N_PATHS, pf.HORIZON_DAYS, pf.BLOCK_DAYS, rng)

    rows = []
    for edge, cut in [("historical", 0.0), ("half", 0.5)]:
        for rny in [150.0, 200.0, 250.0, 300.0, 400.0, 500.0, 750.0, 1000.0]:
            arrs = pf.day_arrays(trades, days, rny, rny / 2.0, cut)
            rows.append(row_for("MNQ, NY $" + str(int(rny)), "micro", rny, rny / 2.0, edge, arrs, paths))
        for rny in [750.0, 1000.0, 1500.0, 2000.0]:
            arrs = mini_arrays(trades, days, rny, rny / 2.0, cut)
            rows.append(row_for("NQ, NY budget $" + str(int(rny)), "mini", rny, rny / 2.0, edge, arrs, paths))
        print(edge + " done, " + str(int(time.time() - clock)) + " s")
    table = pd.DataFrame(rows)
    table.to_csv(os.path.join(OUT, "risk_size.csv"), index=False, float_format="%.4f")
    pd.set_option("display.width", 300)
    pd.set_option("display.max_columns", 30)
    print(table.round(3).to_string(index=False))


if __name__ == "__main__":
    main()
