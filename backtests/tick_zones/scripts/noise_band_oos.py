"""Out-of-sample test of the trend + noise band strategy (original code, frozen rules)."""
import sys
import os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import *
TNB = os.path.join(BACKTESTS, "trend_noise_band")
sys.path.insert(0, TNB)
import config
from lib import engine
from lib.indicators import compute_all
from lib.stats import summarize

OUT = os.path.join(ROOT, "results", "noise_band_oos")
M = pd.read_parquet(os.path.join(DATA, "minutes.parquet"))
t = M.index.values.astype(np.int64) * 60
for c in ["o", "h", "l", "c"]:
    M[c] = M[c] / 4.0
# back-adjustment at the rolls: jump between the last minute before 18:00 and the first minute of the roll session
day = session_day(t)
M["day"] = day
adj = np.zeros(len(M))
first_idx = pd.Series(np.arange(len(M))).groupby(day).first()
for r in roll_sessions():
    k = (r - BASE).days
    if k in first_idx.index:
        i = first_idx[k]
        gap = M.o.iat[i] - M.c.iat[i - 1]
        adj[:i] += gap
for c in ["o", "h", "l", "c"]:
    M[c] = M[c] + adj
ts = BASE + pd.to_timedelta(t, unit="s")
key = ts.floor("5min")
bars = M.groupby(key.values).agg(open=("o", "first"), high=("h", "max"), low=("l", "min"), close=("c", "last"), volume=("vol", "sum"))
bars.index.name = "start"
bars.to_pickle(os.path.join(OUT, "NQ_5m_new.pkl"))

base = dict(config.BASE_PARAMS)
market = config.MARKETS["NQ"]
ind = compute_all(bars, base)
bd = engine.BarData(bars, ind["atr"])
cand = bd.entry_candidates(base["first_entry"], base["last_entry"])
table = engine.outcome_table(bd, cand, base, market)
lookup = engine.table_lookup(table)
sig = engine.signal_directions(bars, ind, base, len(bars))
trades = engine.sequence_trades(sig, cand, table, lookup)
trades["entry_time"] = bars.index[trades["entry_bar"].to_numpy()]
trades.to_csv(os.path.join(OUT, "trades_all.csv"), index=False)
hm = trades.entry_time.dt.strftime("%H:%M")
trades["early"] = (hm >= "09:40") & (hm <= "09:55")
fresh = trades[(trades.entry_time >= "2023-09-05") & (trades.entry_time < "2024-03-02")]
old = trades[(trades.entry_time >= "2024-03-04") & (trades.entry_time < "2026-11-28")]
rng = np.random.default_rng(1)


def rand_dir(x):
    rl = np.array([table["R"].iat[lookup[(e, 1)]] for e in x.entry_bar])
    rs = np.array([table["R"].iat[lookup[(e, -1)]] for e in x.entry_bar])
    tot = np.array([np.where(rng.random(len(x)) < .5, rl, rs).sum() for _ in range(2000)])
    return float((tot >= x.R.sum()).mean())


ref = {"all": (0.323, 1.771), "early": (0.734, 2.282)}
print("first bar:", bars.index[0], " first trade:", trades.entry_time.iloc[0])
for name, x in [("controle mars 2024 -> nov 2026", old), ("NEUF sept 2023 -> fev 2024", fresh)]:
    print("==", name)
    for sub, y in [("all", x), ("early", x[x.early]), ("10:00-15:00", x[~x.early])]:
        n = len(y)
        if n == 0:
            continue
        m = y.R.mean(); tt = m / (y.R.std() / np.sqrt(n))
        line = "  %-12s %4d trades  total %+7.1fR  mean %+.3fR  t %+.2f  longs %+.1fR  shorts %+.1fR  random direction p=%.3f" % (
            sub, n, y.R.sum(), m, tt, y[y.direction == 1].R.sum(), y[y.direction == -1].R.sum(), rand_dir(y))
        if sub in ref and "NEUF" in name:
            r0, sd = ref[sub]; lim = r0 - 2 * sd / np.sqrt(n)
            verdict = "COMPATIBLE"
            if m < lim:
                verdict = "INCOMPATIBLE"
            line += "  | limite %+.3f -> %s" % (lim, verdict)
        print(line)
fresh.to_csv(os.path.join(OUT, "trades_fresh.csv"), index=False)
print(fresh.assign(month=fresh.entry_time.dt.to_period("M")).groupby("month").R.agg(["count", "sum"]).round(2).T.to_string())
