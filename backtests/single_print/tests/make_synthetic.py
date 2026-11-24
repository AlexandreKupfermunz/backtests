"""
Creates a fake NQ file (Sierra export format, Brussels time)
to test the code without the real data.
Random walk + sudden accelerations (which create single prints).

    python tests/make_synthetic.py tests/synthetic_NQ.txt 40
"""
import sys
from pathlib import Path

import numpy as np
import pandas as pd


def range_bars(ticks, times, size, rng):
    rows = []
    o = h = l = ticks[0]
    t0 = times[0]
    last = ticks[0]
    for x, t in zip(ticks[1:], times[1:]):
        nh = max(h, x)
        nl = min(l, x)
        if nh - nl > size:
            vol = int(rng.integers(5, 25))
            ask = int(rng.integers(0, vol + 1))
            rows.append((t0, o, h, l, last, vol, ask, vol - ask))
            o = h = l = x
            t0 = t
        else:
            h = nh
            l = nl
        last = x
    return rows


def main(path, n_sessions, ticks_per_min=12, seed=1):
    rng = np.random.default_rng(seed)
    price = 80000          # 20000 points in ticks
    all_rows = []
    day = pd.Timestamp("2024-03-03")   # a Sunday
    made = 0
    while made < n_sessions:
        start = pd.Timestamp(day.date()).tz_localize("America/New_York") + pd.Timedelta(hours=18)
        if start.weekday() == 4 or start.weekday() == 5:   # Friday evening, Saturday: no session
            day = day + pd.Timedelta(days=1)
            continue
        n_min = 23 * 60
        n_ticks = n_min * ticks_per_min
        steps = rng.choice([-1, 1], size=n_ticks)
        # 3 accelerations per session: 120 ticks in the same direction in 2 minutes
        for _ in range(3):
            pos = int(rng.integers(0, n_ticks - 200))
            sgn = rng.choice([-1, 1])
            steps[pos:pos + 24] = sgn
            steps[pos + 24:pos + 200] = rng.choice([-1, 1], size=176)
            steps[pos:pos + 24] = sgn
        # make the walk a bit "sticky" (mean reversion to the local mean)
        ticks = price + np.cumsum(steps)
        secs = np.sort(rng.uniform(0, n_min * 60, size=n_ticks))
        times = start + pd.to_timedelta(secs, unit="s")
        all_rows += range_bars(ticks, list(times), 4, rng)
        price = int(ticks[-1])
        made += 1
        day = day + pd.Timedelta(days=1)

    df = pd.DataFrame(all_rows, columns=["ts", "o", "h", "l", "c", "vol", "ask", "bid"])
    local = pd.to_datetime(df["ts"]).dt.tz_convert("Europe/Brussels").dt.tz_localize(None)
    out = pd.DataFrame({
        "Date": local.dt.strftime("%Y/%m/%d"),
        " Time": local.dt.strftime("%H:%M:%S.%f").str[:-3],
        " Open": df["o"] * 0.25,
        " High": df["h"] * 0.25,
        " Low": df["l"] * 0.25,
        " Last": df["c"] * 0.25,
        " Volume": df["vol"],
        " NumberOfTrades": df["vol"],
        " BidVolume": df["bid"],
        " AskVolume": df["ask"],
    })
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    out.to_csv(path, index=False)
    print("wrote", path, len(out), "bars")


if __name__ == "__main__":
    tpm = 12
    if len(sys.argv) > 3:
        tpm = int(sys.argv[3])
    main(sys.argv[1], int(sys.argv[2]), tpm)
