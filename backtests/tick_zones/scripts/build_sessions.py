"""Table of the sessions: RTH (09:30-16:00), overnight (18:00-09:30), RTH volume profile (POC, VAH, VAL 70 %)."""
import sys
import os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import *

Rs, Os, As = [], [], []
for k in range(1, 5):
    m = np.fromfile(os.path.join(DATA, "sec_%d.bin" % k), dtype=SEC_DT)
    t = m["t"].astype(np.int64)
    day = session_day(t)
    tod = (t + 6 * 3600) % 86400 - 6 * 3600   # seconds since midnight of the session day (negative = the evening before)
    rth = (tod >= 9 * 3600 + 1800) & (tod < 16 * 3600)
    on = tod < 9 * 3600 + 1800
    df = pd.DataFrame({"day": day, "h": m["h"], "l": m["l"], "o": m["o"], "c": m["c"], "vol": m["vol"]})
    del m, t, tod
    Rs.append(df[rth].groupby("day").agg(rth_high=("h", "max"), rth_low=("l", "min"), rth_close=("c", "last"),
                                         rth_open=("o", "first"), rth_vol=("vol", "sum")))
    Os.append(df[on].groupby("day").agg(on_high=("h", "max"), on_low=("l", "min")))
    As.append(df.groupby("day").agg(sess_high=("h", "max"), sess_low=("l", "min"), sess_vol=("vol", "sum")))
    del df
R = pd.concat(Rs).groupby(level=0).agg(rth_high=("rth_high", "max"), rth_low=("rth_low", "min"),
                                       rth_close=("rth_close", "last"), rth_open=("rth_open", "first"), rth_vol=("rth_vol", "sum"))
O = pd.concat(Os).groupby(level=0).agg(on_high=("on_high", "max"), on_low=("on_low", "min"))
A = pd.concat(As).groupby(level=0).agg(sess_high=("sess_high", "max"), sess_low=("sess_low", "min"), sess_vol=("sess_vol", "sum"))
S = A.join(R).join(O)

# RTH profile from the 1T footprint
prof = []
for k in range(1, 5):
    fp = np.fromfile(os.path.join(DATA, "fp_%d.bin" % k), dtype=FP_DT)
    tm = fp["minute"].astype(np.int64) * 60
    d = session_day(tm)
    td = (tm + 6 * 3600) % 86400 - 6 * 3600
    m = (td >= 9 * 3600 + 1800) & (td < 16 * 3600)
    x = pd.DataFrame({"day": d[m], "price": fp["price"][m], "v": fp["bidv"][m] + fp["askv"][m]})
    prof.append(x.groupby(["day", "price"]).v.sum())
    del fp, x, tm, d, td, m
P = pd.concat(prof).groupby(level=[0, 1]).sum()
rows = []
for dd, g in P.groupby(level=0):
    v = g.values; px = g.index.get_level_values(1).values
    i = int(np.argmax(v)); lo = i; hi = i; tot = v.sum(); acc = v[i]
    while acc < 0.7 * tot:
        up = v[hi + 1] if hi + 1 < len(v) else -1
        dn = v[lo - 1] if lo - 1 >= 0 else -1
        if up >= dn:
            hi += 1; acc += up
        else:
            lo -= 1; acc += dn
    rows.append((dd, px[i], px[hi], px[lo]))
V = pd.DataFrame(rows, columns=["day", "poc", "vah", "val"]).set_index("day")
S = S.join(V)
S["contract"] = contract_id(S.index.values)
S["period"] = period_of(S.index.values)
S["date"] = (BASE + pd.to_timedelta(S.index, unit="D")).date
S["ok"] = (S.rth_vol > 150000) & S.rth_high.notna()
S.to_csv(os.path.join(DATA, "sessions.csv"))
print(S.tail(3).T); print(S.period.value_counts(), S.ok.sum())
