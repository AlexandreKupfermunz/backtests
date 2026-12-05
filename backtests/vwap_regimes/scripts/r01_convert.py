# r01: converts the NQ 1 s bars (Brussels time) to New York time,
# keeps 08:00-16:00 NY, prices in ticks (0.25), and saves a .npz file.
import sys
import numpy as np
import pandas as pd

SRC = sys.argv[1]
DST = sys.argv[2]
parts = []
reader = pd.read_csv(SRC, skipinitialspace=True, chunksize=2_000_000,
                     usecols=[0, 1, 3, 4, 5, 8, 9])
for i, df in enumerate(reader):
    df.columns = ["Date", "Time", "High", "Low", "Last", "BidVolume", "AskVolume"]
    ts = pd.to_datetime(df["Date"].str.strip() + " " + df["Time"].str.strip(),
                        format="%Y/%m/%d %H:%M:%S")
    ts = ts.dt.tz_localize("Europe/Brussels", ambiguous="NaT", nonexistent="NaT")
    ts = ts.dt.tz_convert("America/New_York")
    ok = ts.notna()
    df = df[ok]
    ts = ts[ok]
    sec = (ts.dt.hour * 3600 + ts.dt.minute * 60 + ts.dt.second).to_numpy()
    keep = (sec >= 8 * 3600) & (sec < 16 * 3600) & (ts.dt.dayofweek.to_numpy() < 5)
    day = (ts.dt.year * 10000 + ts.dt.month * 100 + ts.dt.day).to_numpy()
    out = pd.DataFrame({
        "day": day[keep].astype(np.int32),
        "sec": sec[keep].astype(np.int32),
        "h": np.round(df["High"].to_numpy()[keep] * 4).astype(np.int32),
        "l": np.round(df["Low"].to_numpy()[keep] * 4).astype(np.int32),
        "c": np.round(df["Last"].to_numpy()[keep] * 4).astype(np.int32),
        "bv": df["BidVolume"].to_numpy()[keep].astype(np.int32),
        "av": df["AskVolume"].to_numpy()[keep].astype(np.int32),
    })
    parts.append(out)
    print("chunk", i, len(out), flush=True)
all_ = pd.concat(parts, ignore_index=True)
np.savez_compressed(DST, **{k: all_[k].to_numpy() for k in all_.columns})
print("done", len(all_), all_["day"].nunique(), flush=True)
