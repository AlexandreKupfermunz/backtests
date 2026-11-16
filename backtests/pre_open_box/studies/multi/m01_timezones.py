"""
Step m01 (part of test 0): in which time zone is each file?

Two independent checks, for every file:

1. CME daily halt. All these markets stop at 17:00 and reopen at 18:00 NEW YORK time
   (also on Sunday evening and after holidays). For each reopen (first bar after a gap of 40+ min)
   we convert the file clock to New York time under each candidate zone and count how often the
   reopen lands at 18:00 NY (+-3 min). The right zone gives ~100 %. The US / EU clock changes are on
   different dates (2-3 weeks in March, 1 week in Oct/Nov): only real zone rules pass in those weeks.
2. Open jump. Volume in the 5 min after a known open divided by the 5 min before, per day,
   at the clock time the zone predicts (US cash open 09:30 NY for the indices and BTC, 08:20 NY for gold,
   09:00 NY for oil, 08:30 NY for the euro).

Output: results/multi/test0_timezones.csv
"""
import os

import numpy as np
import pandas as pd

import _paths  # noqa: F401
from pre_open.multi.raw_files import SOURCES, load_raw

CANDIDATES = ["Europe/Brussels", "America/New_York", "UTC", "America/Chicago", "Europe/London"]
OUT_DIR = os.path.join(_paths.PROJECT_DIR, "results", "multi")
MIN = 60 * 1_000_000_000

OPEN_CHECK = {"NQ": "09:30", "ES": "09:30", "RTY": "09:30", "BTC": "09:30", "GC": "08:20", "CL": "09:00", "6E": "08:30"}

# Weeks where the New York / Brussels offset is 5 h instead of 6 h.
MISMATCH = [("2024-03-10", "2024-03-31"), ("2024-10-27", "2024-11-03"), ("2025-03-09", "2025-03-30"),
            ("2025-10-26", "2025-11-02"), ("2026-03-08", "2026-03-29"), ("2026-10-25", "2026-11-01")]


def to_ny(ts_ns, tz):
    local = pd.DatetimeIndex(ts_ns.astype("datetime64[ns]"))
    aware = local.tz_localize(tz, ambiguous="NaT", nonexistent="NaT")
    return aware.tz_convert("America/New_York").tz_localize(None)


def in_mismatch(ts_ns):
    d = pd.DatetimeIndex(ts_ns.astype("datetime64[ns]")).normalize()
    m = np.zeros(len(d), dtype=bool)
    for a, b in MISMATCH:
        m = m | ((d >= pd.Timestamp(a)) & (d < pd.Timestamp(b)))
    return m


def reopen_check(ts):
    gap = np.diff(ts)
    reopen = ts[1:][gap >= 40 * MIN]
    rows = {}
    mism = in_mismatch(reopen)
    for tz in CANDIDATES:
        ny = to_ny(reopen, tz)
        minute = ny.hour * 60 + ny.minute + ny.second / 60.0
        ok = np.abs(np.asarray(minute) - 18 * 60) <= 3
        rows[tz] = (float(np.mean(ok)), float(np.mean(ok[mism])) if mism.any() else np.nan)
    return len(reopen), int(mism.sum()), rows


def open_jump(ts, v, tz, hhmm):
    ny = to_ny(ts, tz)
    good = ~pd.isna(ny)
    ny_ns = ny[good].values.astype(np.int64)
    vol = v[good].astype(np.float64)
    day = pd.DatetimeIndex(ny[good]).normalize()
    days = pd.DatetimeIndex(np.unique(day.values))
    days = days[days.dayofweek < 5]
    h, m = [int(x) for x in hhmm.split(":")]
    t_open = (days + pd.Timedelta(hours=h, minutes=m)).values.astype(np.int64)
    cum = np.concatenate([[0.0], np.cumsum(vol)])
    i0 = np.searchsorted(ny_ns, t_open - 5 * MIN)
    i1 = np.searchsorted(ny_ns, t_open)
    i2 = np.searchsorted(ny_ns, t_open + 5 * MIN)
    before = cum[i1] - cum[i0]
    after = cum[i2] - cum[i1]
    ok = (before + after) > 0
    ratio = after[ok] / np.maximum(before[ok], 1.0)
    return int(ok.sum()), float(np.median(ratio)), float(np.mean(ratio > 1.5))


def main():
    os.makedirs(OUT_DIR, exist_ok=True)
    rows = []
    for name, (_, member, market) in SOURCES.items():
        raw = load_raw(name, ["ts", "v"])
        ts = raw["ts"].values.astype(np.int64)
        v = raw["v"].values
        n_reopen, n_mism, share = reopen_check(ts)
        best = max(CANDIDATES, key=lambda z: share[z][0])
        row = {"file": member, "market": market, "rows": len(ts),
               "first (file clock)": str(pd.Timestamp(ts[0])), "last (file clock)": str(pd.Timestamp(ts[-1])),
               "reopens": n_reopen, "reopens in mismatch weeks": n_mism, "detected zone": best}
        for tz in CANDIDATES:
            row["18:00 NY share | " + tz] = share[tz][0]
            row["mismatch weeks | " + tz] = share[tz][1]
        hhmm = OPEN_CHECK[market]
        for tz in ["Europe/Brussels", "America/New_York"]:
            n, med, frac = open_jump(ts, v, tz, hhmm)
            row["open " + hhmm + " NY jump, median ratio | " + tz] = med
            row["open " + hhmm + " NY jump, share days > 1.5 | " + tz] = frac
        rows.append(row)
        print(name, best, {z: round(share[z][0], 3) for z in CANDIDATES}, flush=True)
    out = pd.DataFrame(rows)
    out.to_csv(os.path.join(OUT_DIR, "test0_timezones.csv"), index=False, float_format="%.3f")
    pd.set_option("display.width", 250)
    print(out.T.to_string())


if __name__ == "__main__":
    main()
