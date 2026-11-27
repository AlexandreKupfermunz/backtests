"""p00b: raw checks for the data inventory (time zone, days, rolls, ranges).

Prints tables. The file results/data_inventory.md is written
by hand from this output (p00 = human validation step).
"""
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from lib import bars
from lib import config

HYPOTHESES = ["Europe/Brussels", "UTC", "America/New_York", "America/Chicago"]
OPEN_NY = {"NQ": "09:30", "ES": "09:30", "GC": "08:20", "CL": "09:00", "NG": "09:00"}


def minute_frame(symbol):
    m = bars.build_1m(symbol)
    m = m.reset_index()
    m["file_dt"] = pd.to_datetime(m["minute"], unit="s")
    return m


def expected_file_minute(day, hhmm_ny, file_tz):
    stamp = pd.Timestamp("%s %s" % (day, hhmm_ny)).tz_localize("America/New_York")
    local = stamp.tz_convert(file_tz).tz_localize(None)
    return int(local.value // 1_000_000_000)


def open_spike_ratio(volume_by_minute, open_sec):
    after = 0
    before = 0
    for k in range(5):
        after = after + volume_by_minute.get(open_sec + 60 * k, 0)
    for k in range(1, 11):
        before = before + volume_by_minute.get(open_sec - 60 * k, 0)
    if before == 0:
        return np.nan
    return (after / 5.0) / (before / 10.0)


def timezone_test(symbol, m):
    volume = dict(zip(m["minute"].values, m["volume"].values))
    days = sorted(set(m["file_dt"].dt.date))
    weekdays = []
    for d in days:
        if pd.Timestamp(d).weekday() < 5:
            weekdays.append(d)
    rows = []
    for d in weekdays:
        ny = pd.Timestamp("%s 12:00" % d).tz_localize("America/New_York")
        br = ny.tz_convert("Europe/Brussels")
        offset_h = (br.tz_localize(None) - ny.tz_localize(None)).total_seconds() / 3600
        row = {"day": d, "mismatch": offset_h != 6.0}
        for tz in HYPOTHESES:
            sec = expected_file_minute(d, OPEN_NY[symbol], tz)
            row[tz] = open_spike_ratio(volume, sec)
        rows.append(row)
    t = pd.DataFrame(rows)
    print("\n== %s : volume ratio (5 min after / 10 min before the %s NY open)" % (symbol, OPEN_NY[symbol]))
    print("  all days (median):")
    print(t[HYPOTHESES].median().round(2).to_string())
    print("  days where the Brussels-NY gap is not 6 h (n=%d) (median):" % int(t["mismatch"].sum()))
    print(t.loc[t["mismatch"], HYPOTHESES].median().round(2).to_string())


def hourly_profile(symbol, m):
    hour = m["file_dt"].dt.hour
    share = m.groupby(hour)["volume"].sum()
    share = (100 * share / share.sum()).round(1)
    print("\n== %s : %% of the volume per hour (file time)" % symbol)
    print(" ".join("%02d:%s" % (h, share.get(h, 0)) for h in range(24)))


def calendar(symbol, m):
    dates = pd.Series(sorted(set(m["file_dt"].dt.date)))
    first = dates.iloc[0]
    last = dates.iloc[-1]
    business = pd.bdate_range(first, last).date
    present = set(dates)
    missing = []
    for d in business:
        if d not in present:
            missing.append(d)
    weekday_dates = [d for d in dates if pd.Timestamp(d).weekday() < 5]
    print("\n== %s : from %s to %s, %d dates (%d on weekdays), %d business days missing"
          % (symbol, first, last, len(dates), len(weekday_dates), len(missing)))
    print("  absents:", ", ".join(str(d) for d in missing))
    # short days (few minutes)
    count = m.groupby(m["file_dt"].dt.date).size()
    is_weekday = np.array([pd.Timestamp(d).weekday() < 5 for d in count.index])
    short = count[(count.values < 900) & is_weekday]
    print("  weekdays with < 900 minutes:", ", ".join("%s(%d)" % (d, n) for d, n in short.items()))


def jumps(symbol, m):
    tick = config.TICK_SIZE[symbol]
    prev_close = m["close"].shift(1)
    gap_sec = m["minute"].diff()
    jump_ticks = (m["open"] - prev_close).abs() / tick
    frame = pd.DataFrame({"file_dt": m["file_dt"], "gap_min": gap_sec / 60,
                          "jump_ticks": jump_ticks, "prev_close": prev_close, "open": m["open"]})
    top = frame.sort_values("jump_ticks", ascending=False).head(12)
    med = frame["jump_ticks"].median()
    print("\n== %s : biggest jumps open(t) - close(t-1) (median %.1f ticks)" % (symbol, med))
    print(top.to_string(index=False))


def session_ranges(symbol, m):
    tick = config.TICK_SIZE[symbol]
    pv = config.POINT_VALUE[symbol]
    utc = pd.DatetimeIndex(m["file_dt"]).tz_localize("Europe/Brussels", ambiguous="NaT", nonexistent="NaT")
    ny = utc.tz_convert("America/New_York")
    frame = pd.DataFrame({"high": m["high"].values, "low": m["low"].values}, index=ny)
    frame = frame[frame.index.notna()]
    hhmm = frame.index.strftime("%H:%M")
    start = OPEN_NY[symbol]
    inside = (hhmm >= start) & (hhmm < "15:55")
    sess = frame[inside]
    daily = sess.groupby(sess.index.date).agg({"high": "max", "low": "min"})
    last_min = pd.Series(sess.index.strftime("%H:%M"), index=sess.index).groupby(sess.index.date).max()
    early = last_min[last_min < "15:00"]
    print("  days with the %s NY session cut before 15:00 NY:" % start, ", ".join("%s(end %s)" % (d, t) for d, t in early.items()))
    rng = daily["high"] - daily["low"]
    print("\n== %s : range %s-15:55 NY : mean %.2f pts (%.0f $/contract), median %.2f pts, n=%d days"
          % (symbol, start, rng.mean(), rng.mean() * pv, rng.median(), len(rng)))
    if symbol == "NQ":
        sh = frame.copy()
        sh.index = sh.index.tz_convert("Asia/Shanghai")
        br = sh.index.tz_convert("Europe/Brussels")
        sh_hhmm = sh.index.strftime("%H:%M")
        br_hhmm = br.strftime("%H:%M")
        # China window: 09:30 Shanghai -> 08:45 Brussels (same UTC date)
        mask = (sh_hhmm >= "09:30") & (br_hhmm < "08:45") & (sh.index.weekday < 5)
        sub = sh[mask]
        d = sub.groupby(sub.index.date).agg({"high": "max", "low": "min"})
        r = d["high"] - d["low"]
        print("== NQ China : range 09:30 Shanghai - 08:45 Brussels : mean %.2f pts (%.0f $/contract), median %.2f, n=%d"
              % (r.mean(), r.mean() * pv, r.median(), len(r)))


def main():
    symbols = sys.argv[1:]
    if len(symbols) == 0:
        symbols = ["NQ", "ES", "GC", "CL", "NG"]
    for symbol in symbols:
        m = minute_frame(symbol)
        print("\n" + "#" * 70 + "\n# " + symbol)
        print("price: first row open=%.4f, last close=%.4f" % (m["open"].iloc[0], m["close"].iloc[-1]))
        timezone_test(symbol, m)
        hourly_profile(symbol, m)
        calendar(symbol, m)
        jumps(symbol, m)
        session_ranges(symbol, m)


if __name__ == "__main__":
    main()
