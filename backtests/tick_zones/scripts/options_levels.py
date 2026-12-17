"""NQ options, March 2024: open interest levels (family 4).
For each session: latest OI published before 09:30, options that expire within 7 days.
kinds: 50 strike with the largest total OI, 51 top 3, 52 call wall (max call OI above the open),
53 put wall (max put OI below), 54 strike with max 0DTE OI. Placebos: +-17 and +-41 points (kind + 100).
Also: distance from the 16:00 close to the max 0DTE OI strike ("pin" effect)."""
import sys
import os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import *
from make_levels_static import LEVEL_DT
import databento as db

DB = DATABENTO_DIR
d = db.DBNStore.from_file(os.path.join(DB, "data", "definition_2024_03.dbn.zst")).to_df()
d = d[d.instrument_class.isin(["C", "P"])]
d = d.drop_duplicates("instrument_id", keep="last")[["instrument_id", "instrument_class", "strike_price", "expiration", "underlying", "raw_symbol"]]
d["expiration"] = pd.to_datetime(d.expiration).dt.tz_convert("America/New_York").dt.tz_localize(None)
st = pd.read_parquet(os.path.join(DB, "data_ny", "statistics_2024_03.parquet"))
st["heure_ny"] = st.heure_ny.dt.tz_localize(None)
st = st.merge(d, on="instrument_id")
S = pd.read_csv(os.path.join(DATA, "sessions.csv"), index_col=0)
S["date"] = pd.to_datetime(S.date)
out = []; pins = []; nid = 5000000
for day, r in S[(S.date >= "2024-03-04") & (S.date <= "2024-03-28") & S.ok].iterrows():
    t930 = r.date + pd.Timedelta(hours=9, minutes=30)
    x = st[st.heure_ny < t930].sort_values("heure_ny").groupby("instrument_id").tail(1)
    x = x[(x.expiration > t930) & (x.expiration <= t930 + pd.Timedelta(days=7))]
    if len(x) == 0:
        continue
    op = r.rth_open / 4
    tot = x.groupby("strike_price").open_interest.sum().sort_values(ascending=False)
    calls = x[(x.instrument_class == "C") & (x.strike_price > op)].groupby("strike_price").open_interest.sum()
    puts = x[(x.instrument_class == "P") & (x.strike_price < op)].groupby("strike_price").open_interest.sum()
    zd = x[x.expiration.dt.date == r.date.date()].groupby("strike_price").open_interest.sum()
    lv = {50: [tot.index[0]], 51: list(tot.index[:3])}
    if len(calls):
        lv[52] = [calls.idxmax()]
    if len(puts):
        lv[53] = [puts.idxmax()]
    if len(zd):
        lv[54] = [zd.idxmax()]
        k = zd.idxmax(); close = r.rth_close / 4
        strikes = np.array(sorted(zd.index)); near = strikes[np.abs(strikes - close) <= 300]
        pins.append((r.date.date(), k, close, abs(close - k), np.mean(np.abs(close - near)) if len(near) else np.nan, abs(op - k)))
    for kind, ks in lv.items():
        for k in ks:
            t0 = int(day) * 86400 + 9 * 3600 + 1800; t1 = int(day) * 86400 + 15 * 3600 + 1800
            out.append((day, int(round(k * 4)), t0, t1, 4, kind, 0, nid)); nid += 1
            for off in (-41, -17, 17, 41):
                out.append((day, int(round(k * 4)) + off * 4, t0, t1, 4, kind + 100, 0, nid)); nid += 1
arr = np.array(out, dtype=LEVEL_DT); arr.tofile(os.path.join(DATA, "levels_opt.bin"))
P = pd.DataFrame(pins, columns=["date", "maxoi_0dte", "close", "dist_close", "dist_moy_strikes", "dist_open"])
print(P.to_string(index=False))
print("mean distance close -> max 0DTE OI strike: %.1f pts ; -> any strike (+-300): %.1f ; open -> strike: %.1f" % (P.dist_close.mean(), P.dist_moy_strikes.mean(), P.dist_open.mean()))
