"""
Step s02: common days, minute grid and second grid of both markets (pre-registration, data_fixes 4 to 6).

Last known price at time T = OPEN of the last range bar that started at T or before (ts = start of the bar).
Fill price at time T = OPEN of the first range bar that starts at T or after (a real trade after the order).

Minute grid: 1380 points per Globex day, 18:00 (evening before) -> 16:59.  index m = minutes since 18:00.
Second grid: 28 801 points per day, 08:00:00 -> 16:00:00.  index j = seconds since 08:00:00.
Prices are ADJUSTED ticks (int32). The true level is: adjusted points - offset of the day (s01).

Day kept if: business day, not an NYSE holiday, both markets have bars, bars before 08:00 and after the flat,
no gap > 60 min between bars from 08:00 to the flat (both markets).
night_ok: both markets have a bar by 18:15 the evening before (needed by the 'since 18:00' horizon).

Outputs (data_cache):
    minutes.npz          days, nq, es (n_days x 1380), open1800_nq / es, off_nq / off_es (points),
                         early, night_ok, es4r_share, flat_min, last_entry_min
    seconds_NQ.npz       last, next (n_days x 28801)
    seconds_ES.npz       last, next
    results/days_quality.csv
"""
import os

import numpy as np
import pandas as pd

import _paths
from common import SEC, MIN, HOUR, DAY, read_column, trade_date_ns, nyse_holidays, us_early_closes

N_MIN = 1380
N_SEC = 8 * 3600 + 1
MAX_GAP_NS = 60 * MIN


def day_bounds(ts, days_ns):
    """First and last bar index of each Globex day (18:00 the evening before -> 17:00). -1 if none."""
    start = np.searchsorted(ts, days_ns - 6 * HOUR, side="left")
    end = np.searchsorted(ts, days_ns + 17 * HOUR, side="left") - 1
    first = np.where(end >= start, start, -1)
    last = np.where(end >= start, end, -1)
    return first, last


def max_gap(ts, a_ns, b_ns):
    """Largest time between consecutive bars inside [a, b], counting the last bar before a."""
    i = max(int(np.searchsorted(ts, a_ns, side="right")) - 1, 0)
    j = int(np.searchsorted(ts, b_ns, side="right"))
    seg = ts[i:j]
    if len(seg) < 2:
        return np.iinfo(np.int64).max
    gap = int(np.max(np.diff(seg)))
    # time from the last bar to b
    tail = b_ns - int(seg[-1])
    if tail > gap:
        gap = tail
    return gap


def grid_prices(ts, o, times, first_idx_of_row, row_of_query):
    """last known (open of last bar <= T, in the same day) and next open (first bar >= T)."""
    i_last = np.searchsorted(ts, times, side="right") - 1
    ok = i_last >= first_idx_of_row[row_of_query]
    last = np.where(ok, o[np.maximum(i_last, 0)], -1).astype(np.int32)
    i_next = np.searchsorted(ts, times, side="left")
    ok_next = i_next < len(ts)
    nxt = np.where(ok_next, o[np.minimum(i_next, len(ts) - 1)], -1).astype(np.int32)
    return last, nxt


def main():
    markets = {}
    for key, path in [("NQ", _paths.NQ_FILE), ("ES", _paths.ES_FILE)]:
        ts = read_column(path, "ts", np.int64)
        td = trade_date_ns(ts[::200])
        markets[key] = {"days": np.unique(td)}
        del ts, td
    cand = np.intersect1d(markets["NQ"]["days"], markets["ES"]["days"])
    cand = cand[cand >= pd.Timestamp(_paths.FIRST_DAY).value]
    days = pd.DatetimeIndex(cand.astype("datetime64[ns]"))
    business = days.dayofweek < 5
    holiday = days.isin(nyse_holidays())
    days = days[business & (~holiday)]
    days_ns = days.values.astype("datetime64[ns]").astype(np.int64)
    n = len(days)
    early = np.asarray(days.isin(us_early_closes()))
    flat_min = np.where(early, 13 * 60 + 10, 15 * 60 + 55)        # minutes after midnight
    last_entry_min = np.where(early, 12 * 60 + 55, 15 * 60 + 30)
    print("candidate days", n, "early closes", int(early.sum()), flush=True)

    quality = pd.DataFrame({"trade_date": days.strftime("%Y-%m-%d"), "early_close": early})
    keep = np.ones(n, dtype=bool)
    night_ok = np.ones(n, dtype=bool)
    es4r_share = np.zeros(n)
    for key, path in [("NQ", _paths.NQ_FILE), ("ES", _paths.ES_FILE)]:
        ts = read_column(path, "ts", np.int64)
        first, last = day_bounds(ts, days_ns)
        has = first >= 0
        before_8 = np.zeros(n, dtype=bool)
        after_flat = np.zeros(n, dtype=bool)
        gaps = np.full(n, np.nan)
        first_bar = np.full(n, np.nan)
        for j in range(n):
            if not has[j]:
                continue
            t8 = days_ns[j] + 8 * HOUR
            tf = days_ns[j] + int(flat_min[j]) * MIN
            before_8[j] = ts[first[j]] < t8
            after_flat[j] = ts[last[j]] >= tf
            gaps[j] = max_gap(ts, t8, tf) / MIN
            first_bar[j] = (ts[first[j]] - (days_ns[j] - 6 * HOUR)) / MIN
        ok = has & before_8 & after_flat & (gaps <= MAX_GAP_NS / MIN)
        keep = keep & ok
        night_ok = night_ok & has & (first_bar <= 15)
        quality[key + "_bars_ok"] = has
        quality[key + "_max_gap_min_0800_flat"] = np.round(gaps, 2)
        quality[key + "_first_bar_min_after_1800"] = np.round(first_bar, 2)
        if key == "ES":
            src = read_column(path, "src", np.int8)
            a = np.searchsorted(ts, days_ns + 8 * HOUR)
            b = np.searchsorted(ts, days_ns + 16 * HOUR)
            for j in range(n):
                if b[j] > a[j]:
                    es4r_share[j] = float(np.mean(src[a[j]:b[j]] == 1))
            del src
        del ts
    quality["kept"] = keep
    quality["night_ok"] = night_ok & keep
    quality["es4r_share"] = np.round(es4r_share, 3)
    quality.to_csv(os.path.join(_paths.OUT, "days_quality.csv"), index=False)
    print("kept days", int(keep.sum()), "of", n, "| night ok", int((night_ok & keep).sum()), flush=True)

    days = days[keep]
    days_ns = days_ns[keep]
    early = early[keep]
    flat_min = flat_min[keep]
    last_entry_min = last_entry_min[keep]
    night_ok = night_ok[keep]
    es4r_share = es4r_share[keep]
    n = len(days)

    offsets = pd.read_csv(_paths.OFFSETS_FILE, index_col="trade_date")
    labels = days.strftime("%Y-%m-%d")
    off_nq = offsets.loc[labels, "off_nq_pts"].values.astype(np.float64)
    off_es = offsets.loc[labels, "off_es_pts"].values.astype(np.float64)

    out = {"days": days_ns, "early": early, "flat_min": flat_min, "last_entry_min": last_entry_min,
           "night_ok": night_ok, "es4r_share": es4r_share, "off_nq": off_nq, "off_es": off_es}
    minute_times = (days_ns[:, None] - 6 * HOUR) + np.arange(N_MIN, dtype=np.int64)[None, :] * MIN
    second_times = (days_ns[:, None] + 8 * HOUR) + np.arange(N_SEC, dtype=np.int64)[None, :] * SEC
    for key, path in [("NQ", _paths.NQ_FILE), ("ES", _paths.ES_FILE)]:
        ts = read_column(path, "ts", np.int64)
        o = read_column(path, "o", np.int32)
        first, last = day_bounds(ts, days_ns)
        out["open1800_" + key.lower()] = o[first].astype(np.int32)
        rows = np.repeat(np.arange(n), N_MIN)
        last_m, _ = grid_prices(ts, o, minute_times.ravel(), first, rows)
        out[key.lower()] = last_m.reshape(n, N_MIN)
        del rows, last_m
        sec_last = np.empty((n, N_SEC), dtype=np.int32)
        sec_next = np.empty((n, N_SEC), dtype=np.int32)
        step = 100
        for a in range(0, n, step):
            b = min(a + step, n)
            q = second_times[a:b].ravel()
            rows = np.repeat(np.arange(a, b), N_SEC)
            l, nx = grid_prices(ts, o, q, first, rows)
            sec_last[a:b] = l.reshape(b - a, N_SEC)
            sec_next[a:b] = nx.reshape(b - a, N_SEC)
            del q, rows, l, nx
        bad_last = int(np.sum(sec_last < 0))
        print(key, "missing last-known seconds:", bad_last, flush=True)
        np.savez(_paths.SECONDS_FILE[key], last=sec_last, next=sec_next)
        del ts, o, sec_last, sec_next
    np.savez(_paths.MINUTES_FILE, **out)
    print("saved", _paths.MINUTES_FILE, "days", n, days[0].date(), "->", days[-1].date(), flush=True)


if __name__ == "__main__":
    main()
