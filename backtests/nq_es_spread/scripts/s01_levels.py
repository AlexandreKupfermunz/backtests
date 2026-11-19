"""
Step s01: true price level of NQ and ES (pre-registration, data_fixes 1 and 2).

Both files are continuous contracts ADJUSTED by adding a constant that changes at each roll.
Point changes are right, but a % computed with the adjusted price is wrong (up to ~15 % relative in 2024).

NQ: offset of a Globex day = median of (NQ adjusted - NQ_1min NON adjusted) between 08:00 and 16:00 NY,
    snapped to the value of its roll period. NQ_1min has a hole (2026-04-11 -> 2026-09-11): the two rolls
    of 2026 (June, September) share the 590 points with the same gap fraction.
ES: there is no non-adjusted ES file. Gap of a roll = true ES price x (NQ gap fraction at that roll - delta).
    delta (dividend difference S&P 500 vs Nasdaq 100 over one quarter) is fitted on 3 known S&P 500 closes,
    plus the carry of the front contract until its expiry.

Also checked here: ES has no roll jump (adjusted), and ES_1R and ES_4R have the same adjustment.

Outputs:
    data_cache/day_offsets.csv   trade_date, off_nq_pts, off_es_pts
    results/levels_rolls.csv     one row per roll: dates, NQ gap, NQ fraction, ES gap
    results/levels_check.json    anchors, residuals, ES_1R / ES_4R comparison, roll jump check
"""
import json
import os

import numpy as np
import pandas as pd

import _paths
from common import TICK, MIN, HOUR, DAY, read_column, trade_date_ns
from pre_open.multi.data import file_clock_to_ny

STEP_PTS = 20.0          # a change of the daily offset larger than this = a roll of the non adjusted file
# hole of NQ_1min: dates of the two 2026 rolls (Monday of the expiry week, as all other NQ_1min rolls)
ROLL_JUN_2026 = "2026-06-15"
ROLL_SEP_2026 = "2026-09-14"

# Known S&P 500 cash closes (AP / Briefing.com) and expiry of the ES front contract on that day
ANCHORS = [
    {"date": "2024-02-26", "spx_close": 5069.53, "front_expiry": "2024-03-15"},
    {"date": "2024-12-31", "spx_close": 5881.63, "front_expiry": "2025-03-21"},
    {"date": "2025-06-30", "spx_close": 6204.95, "front_expiry": "2025-09-19"},
]
QUARTER_DAYS = 91.0


def last_price_at(ts, price, times):
    """Price of the last bar that started strictly before each time (-1 if none)."""
    i = np.searchsorted(ts, times, side="left") - 1
    out = np.where(i >= 0, price[np.maximum(i, 0)], -1)
    return out


def nq_daily_diff():
    """Median (adjusted - non adjusted) per Globex day, minutes 08:00-16:00 NY."""
    ts1 = read_column(_paths.NQ_1MIN_RAW, "ts", np.int64)
    c1 = read_column(_paths.NQ_1MIN_RAW, "c")
    ts1 = file_clock_to_ny(ts1, "Europe/Brussels")
    keep = ts1 >= 0
    t_end = ts1[keep] + MIN            # a 1 min bar is known at the end of its minute
    c1 = c1[keep].astype(np.int64)
    tod = (t_end - (t_end // DAY) * DAY)
    rth = (tod >= 8 * HOUR + MIN) & (tod <= 16 * HOUR)
    t_end = t_end[rth]
    c1 = c1[rth]
    ts = read_column(_paths.NQ_FILE, "ts", np.int64)
    c = read_column(_paths.NQ_FILE, "c")
    adj = last_price_at(ts, c, t_end).astype(np.int64)
    ok = (adj > 0) & (t_end <= ts[-1])
    diff = (adj[ok] - c1[ok]) * TICK
    days = trade_date_ns(t_end[ok])
    del ts, c, adj
    df = pd.DataFrame({"day": days, "diff": diff})
    daily = df.groupby("day")["diff"].agg(["median", "count"])
    daily.index = pd.to_datetime(daily.index)
    return daily


def nq_periods(daily):
    """Roll periods of NQ_1min: list of (first day, value)."""
    med = daily["median"].values
    days = daily.index
    starts = [0]
    for j in range(1, len(med)):
        if abs(med[j] - med[j - 1]) > STEP_PTS:
            starts.append(j)
    periods = []
    for p, a in enumerate(starts):
        if p + 1 < len(starts):
            b = starts[p + 1]
        else:
            b = len(med)
        value = float(np.median(med[a:b]))
        value = round(value / TICK) * TICK
        periods.append({"first_day": days[a], "last_day": days[b - 1], "offset": value, "days": b - a})
    return periods


def adjusted_close_before(ts, price, day):
    """Adjusted price at 16:00 NY of the last trading day before `day` (Globex date)."""
    t = pd.Timestamp(day).value - DAY + 16 * HOUR
    # walk back over week-ends / holidays
    for back in range(0, 12):
        tt = t - back * DAY
        i = np.searchsorted(ts, tt, side="left") - 1
        if i >= 0 and tt - ts[i] < 30 * MIN:
            return float(price[i]) * TICK
    raise RuntimeError("no close before " + str(day))


def split_2026(total, a_jun, a_sep):
    """Gaps of the June and September 2026 rolls with the same fraction f, summing to `total`."""
    lo = 0.0
    hi = 0.05
    for _ in range(100):
        f = 0.5 * (lo + hi)
        g_sep = a_sep * f / (1.0 + f)
        g_jun = (a_jun - g_sep) * f / (1.0 + f)
        if g_jun + g_sep > total:
            hi = f
        else:
            lo = f
    return g_jun, g_sep, f


def es_offsets_for_delta(rolls, es_close, delta):
    """Walk the rolls from the most recent one back in time. Returns ES gaps and offsets before each roll."""
    n = len(rolls)
    gaps = np.zeros(n)
    off_after = 0.0
    for k in range(n - 1, -1, -1):
        f = rolls[k]["nq_fraction"] - delta
        b = es_close[k]
        g = (b - off_after) * f / (1.0 + f)
        gaps[k] = g
        off_after = off_after + g
    return gaps


def offset_on(day, roll_days, offsets_before, last_offset):
    """Offset of a Globex day given the roll start days (sorted) and the offset before each roll."""
    k = np.searchsorted(roll_days, day, side="right")
    if k < len(roll_days):
        return offsets_before[k]
    return last_offset


def es_roll_jumps():
    """Largest ES moves across the 17:00-18:00 break compared with NQ (adjusted file test)."""
    out = {}
    for key, path in [("ES", _paths.ES_FILE), ("NQ", _paths.NQ_FILE)]:
        ts = read_column(path, "ts", np.int64)
        o = read_column(path, "o", np.int64)
        c = read_column(path, "c", np.int64)
        g = np.flatnonzero(np.diff(ts) > 30 * MIN)
        frame = pd.DataFrame({"after": pd.to_datetime(ts[g + 1]).floor("h"),
                              "p_before": c[g] * TICK, "p_after": o[g + 1] * TICK})
        out[key] = frame.drop_duplicates("after", keep="last").set_index("after")
        del ts, o, c
    m = out["ES"].join(out["NQ"], lsuffix="_es", rsuffix="_nq", how="inner")
    m["ret_es_pct"] = (m["p_after_es"] / m["p_before_es"] - 1) * 100
    m["ret_nq_pct"] = (m["p_after_nq"] / m["p_before_nq"] - 1) * 100
    m["es_minus_nq_over_1.25"] = m["ret_es_pct"] - m["ret_nq_pct"] / 1.25
    m = m.reindex(m["es_minus_nq_over_1.25"].abs().sort_values(ascending=False).index)
    return m


def es_files_compare():
    """ES_1R (Brussels clock) vs ES_4R (New York clock): same adjustment? Price at each full minute."""
    res = {}
    t1 = read_column(_paths.ES_1R_RAW, "ts", np.int64)
    c1 = read_column(_paths.ES_1R_RAW, "c", np.int64)
    t1 = file_clock_to_ny(t1, "Europe/Brussels")
    keep = t1 >= 0
    t1 = t1[keep]
    c1 = c1[keep]
    t4 = read_column(_paths.ES_4R_RAW, "ts", np.int64)
    c4 = read_column(_paths.ES_4R_RAW, "c", np.int64)
    start = max(t1[0], t4[0])
    end = min(t1[-1], t4[-1])
    grid = np.arange((start // MIN + 1) * MIN, end, 15 * MIN)
    p1 = last_price_at(t1, c1, grid)
    p4 = last_price_at(t4, c4, grid)
    # only where both files traded in the 2 minutes before the grid time
    i1 = np.searchsorted(t1, grid) - 1
    i4 = np.searchsorted(t4, grid) - 1
    fresh = (grid - t1[np.maximum(i1, 0)] < 2 * MIN) & (grid - t4[np.maximum(i4, 0)] < 2 * MIN)
    d = (p1[fresh] - p4[fresh]) * TICK
    months = pd.to_datetime(grid[fresh]).to_period("M").astype(str)
    frame = pd.DataFrame({"month": months, "diff": d})
    by_month = frame.groupby("month")["diff"].agg(["median", "count", lambda x: np.mean(np.abs(x) <= 1.0)])
    by_month.columns = ["median_diff_pts", "n", "share_within_1pt"]
    res["by_month"] = by_month
    return res


def main():
    os.makedirs(_paths.OUT, exist_ok=True)
    check = {}

    # ---------------- NQ
    daily = nq_daily_diff()
    periods = nq_periods(daily)
    print("NQ_1min roll periods:")
    for p in periods:
        print("  ", p["first_day"].date(), "->", p["last_day"].date(), "offset", p["offset"], "days", p["days"])

    ts_nq = read_column(_paths.NQ_FILE, "ts", np.int64)
    c_nq = read_column(_paths.NQ_FILE, "c")
    rolls = []
    for p in range(1, len(periods)):
        rolls.append({"roll_day": periods[p]["first_day"], "nq_gap": periods[p - 1]["offset"] - periods[p]["offset"],
                      "off_before": periods[p - 1]["offset"], "off_after": periods[p]["offset"]})
    # the last NQ_1min step (590 -> 0) hides two rolls (hole of the file)
    last = rolls[-1]
    if last["off_after"] == 0.0 and last["nq_gap"] > 400:
        a_jun = adjusted_close_before(ts_nq, c_nq, ROLL_JUN_2026)
        a_sep = adjusted_close_before(ts_nq, c_nq, ROLL_SEP_2026)
        g_jun, g_sep, f = split_2026(last["nq_gap"], a_jun, a_sep)
        g_jun = round(g_jun / TICK) * TICK
        g_sep = last["nq_gap"] - g_jun
        rolls = rolls[:-1]
        rolls.append({"roll_day": pd.Timestamp(ROLL_JUN_2026), "nq_gap": g_jun, "off_before": last["off_before"],
                      "off_after": g_sep, "estimated": True})
        rolls.append({"roll_day": pd.Timestamp(ROLL_SEP_2026), "nq_gap": g_sep, "off_before": g_sep,
                      "off_after": 0.0, "estimated": True})
    for r in rolls:
        a = adjusted_close_before(ts_nq, c_nq, r["roll_day"])
        r["nq_adj_close_before"] = a
        r["nq_true_close_before"] = a - r["off_before"]
        r["nq_fraction"] = r["nq_gap"] / r["nq_true_close_before"]
        if "estimated" not in r:
            r["estimated"] = False
    del ts_nq, c_nq

    # ---------------- ES
    ts_es = read_column(_paths.ES_FILE, "ts", np.int64)
    c_es = read_column(_paths.ES_FILE, "c")
    es_close = np.array([adjusted_close_before(ts_es, c_es, r["roll_day"]) for r in rolls])
    roll_days = np.array([r["roll_day"].value for r in rolls], dtype=np.int64)
    anchors = []
    for a in ANCHORS:
        t = pd.Timestamp(a["date"]).value + 16 * HOUR
        i = np.searchsorted(ts_es, t, side="left") - 1
        es_adj = float(c_es[i]) * TICK
        tau = (pd.Timestamp(a["front_expiry"]) - pd.Timestamp(a["date"])).days
        k_next = int(np.searchsorted(roll_days, pd.Timestamp(a["date"]).value, side="right"))
        anchors.append({"date": a["date"], "spx_close": a["spx_close"], "es_adj_1600": es_adj, "tau_days": tau,
                        "next_roll": k_next})
    del ts_es, c_es

    def anchor_errors(delta):
        gaps = es_offsets_for_delta(rolls, es_close, delta)
        off_before = np.cumsum(gaps[::-1])[::-1]
        errs = []
        for a in anchors:
            day = pd.Timestamp(a["date"]).value
            off = offset_on(day, roll_days, off_before, 0.0)
            es_true = a["es_adj_1600"] - off
            carry = (rolls[a["next_roll"]]["nq_fraction"] - delta) * a["tau_days"] / QUARTER_DAYS
            target = a["spx_close"] * (1.0 + carry)
            errs.append(es_true - target)
        return np.array(errs), gaps, off_before

    best = None
    for delta in np.arange(-0.004, 0.008, 0.00001):
        errs, gaps, off_before = anchor_errors(delta)
        sse = float(np.sum(errs ** 2))
        if best is None or sse < best[0]:
            best = (sse, float(delta), errs, gaps, off_before)
    sse, delta, errs, gaps, off_before_es = best
    print("ES delta per quarter %.5f (%.2f %% per year) | anchor errors (pts):" % (delta, delta * 400), np.round(errs, 1))
    for k, r in enumerate(rolls):
        r["es_adj_close_before"] = es_close[k]
        r["es_gap"] = gaps[k]
        r["es_off_before"] = off_before_es[k]
        if k + 1 < len(rolls):
            r["es_off_after"] = off_before_es[k + 1]
        else:
            r["es_off_after"] = 0.0
        r["es_true_close_before"] = es_close[k] - off_before_es[k]
        r["es_fraction"] = r["es_gap"] / r["es_true_close_before"]
    check["es_delta_per_quarter"] = delta
    check["anchors"] = []
    for a, e in zip(anchors, errs):
        check["anchors"].append({"date": a["date"], "spx_close": a["spx_close"], "es_adj_1600": a["es_adj_1600"],
                                 "error_pts": float(e)})

    # ---------------- daily offsets for every Globex day of the study
    first = pd.Timestamp("2024-02-01")
    last_day = pd.Timestamp("2026-11-30")
    days = pd.date_range(first, last_day, freq="D")
    nq_before = np.array([r["off_before"] for r in rolls])
    off_nq = np.array([offset_on(d.value, roll_days, nq_before, 0.0) for d in days])
    off_es = np.array([offset_on(d.value, roll_days, off_before_es, 0.0) for d in days])
    frame = pd.DataFrame({"trade_date": days.strftime("%Y-%m-%d"), "off_nq_pts": off_nq, "off_es_pts": off_es})
    frame.to_csv(_paths.OFFSETS_FILE, index=False)

    # measured NQ offsets vs the period values (check)
    measured = daily["median"].reindex(days)
    used = pd.Series(off_nq, index=days)
    both = measured.notna()
    dev = (measured[both] - used[both]).abs()
    check["nq_days_with_reference"] = int(both.sum())
    check["nq_days_offset_within_1pt"] = float(np.mean(dev <= 1.0))
    check["nq_days_offset_off_by_more_than_20pts"] = [str(d.date()) for d in dev[dev > 20].index]

    roll_table = pd.DataFrame(rolls)
    roll_table["roll_day"] = roll_table["roll_day"].dt.strftime("%Y-%m-%d")
    roll_table.to_csv(os.path.join(_paths.OUT, "levels_rolls.csv"), index=False, float_format="%.5f")
    print(roll_table[["roll_day", "nq_gap", "nq_fraction", "es_gap", "es_fraction", "es_off_before", "estimated"]]
          .round(4).to_string(index=False))

    # ---------------- adjusted-file checks for ES
    jumps = es_roll_jumps()
    check["es_reopen_jumps_top10"] = []
    for idx, row in jumps.head(10).iterrows():
        check["es_reopen_jumps_top10"].append({"reopen": str(idx), "es_pct": round(float(row["ret_es_pct"]), 3),
                                               "nq_pct": round(float(row["ret_nq_pct"]), 3),
                                               "es_minus_nq_over_1.25": round(float(row["es_minus_nq_over_1.25"]), 3)})
    cmp = es_files_compare()
    cmp["by_month"].to_csv(os.path.join(_paths.OUT, "levels_es1r_vs_es4r.csv"), float_format="%.3f")
    check["es1r_vs_es4r_median_abs_diff_pts"] = float(cmp["by_month"]["median_diff_pts"].abs().median())
    check["es1r_vs_es4r_share_within_1pt"] = float(np.average(cmp["by_month"]["share_within_1pt"],
                                                              weights=cmp["by_month"]["n"]))
    with open(os.path.join(_paths.OUT, "levels_check.json"), "w") as fh:
        json.dump(check, fh, indent=1, default=str)
    print(json.dumps({k: v for k, v in check.items() if k != "es_reopen_jumps_top10"}, indent=1, default=str))


if __name__ == "__main__":
    main()
