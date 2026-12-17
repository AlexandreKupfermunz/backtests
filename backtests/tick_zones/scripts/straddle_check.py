"""March 2024: a 0DTE straddle at the nearest strike, bought at 10:00, 11:00, ..., 15:00 (price paid = ask),
held until expiry (16:00, value = |future - strike|). Compared with the move predicted by our model."""
import sys, glob
import os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import *
import databento as db
import lightgbm as lgb

DB = DATABENTO_DIR
d = db.DBNStore.from_file(os.path.join(DB, "data", "definition_2024_03.dbn.zst")).to_df()
d = d[d.instrument_class.isin(["C", "P"])].drop_duplicates("instrument_id", keep="last")
d["exp"] = pd.to_datetime(d.expiration).dt.tz_convert("America/New_York").dt.tz_localize(None)
d = d[["instrument_id", "instrument_class", "strike_price", "exp", "underlying"]]
M = pd.read_parquet(os.path.join(DATA, "minutes.parquet"))
px = (M.c / 4.0); px.index = BASE + pd.to_timedelta(px.index.values * 60, unit="s")
# size model until the close: we reuse the 30 min range as the indicator (rank)
F = pd.read_parquet(os.path.join(DATA, "features.parquet"))
rows = []
for f in sorted(glob.glob(os.path.join(DB, "data_ny", "options_bbo_2024-03-*_0.parquet"))):
    o = pd.read_parquet(f); o["t"] = o.heure_ny.dt.tz_localize(None)
    o = o.merge(d, on="instrument_id")
    date = o.t.max().normalize()
    o = o[o.exp.dt.normalize() == date]       # 0DTE
    if len(o) == 0:
        continue
    exp_t = o.exp.iloc[0]
    for hh in (10, 11, 12, 13, 14, 15):
        T = date + pd.Timedelta(hours=hh)
        q = o[(o.t <= T) & (o.t > T - pd.Timedelta(minutes=2))].sort_values("t").groupby("instrument_id").tail(1)
        if len(q) == 0:
            continue
        F0 = px[:T].iloc[-1]
        K = q.strike_price.iloc[(q.strike_price - F0).abs().argsort().iloc[0]]
        c = q[(q.strike_price == K) & (q.instrument_class == "C")]
        p = q[(q.strike_price == K) & (q.instrument_class == "P")]
        if len(c) == 0 or len(p) == 0:
            continue
        ask = c.ask_px_00.iloc[0] + p.ask_px_00.iloc[0]
        mid = (c.ask_px_00.iloc[0] + c.bid_px_00.iloc[0] + p.ask_px_00.iloc[0] + p.bid_px_00.iloc[0]) / 2
        Fe = px[:exp_t].iloc[-1]
        rows.append((date.date(), hh, F0, K, mid, ask, abs(Fe - K)))
R = pd.DataFrame(rows, columns=["date", "hour", "F", "K", "straddle_mid", "straddle_ask", "payoff"])
R["pnl_ask"] = R.payoff - R.straddle_ask; R["pnl_mid"] = R.payoff - R.straddle_mid
R["ratio"] = R.payoff / R.straddle_mid
print("0DTE expiry found for", R.date.nunique(), "days;", len(R), "straddles")
print(R.groupby("hour")[["straddle_mid", "payoff", "pnl_mid", "pnl_ask"]].mean().round(1).to_string())
print("\ntotal: realized move / straddle price (mid) = %.2f ; mean P&L %.1f pts at mid, %.1f pts at ask ; winning share %.0f %%" % (
    R.payoff.sum() / R.straddle_mid.sum(), R.pnl_mid.mean(), R.pnl_ask.mean(), 100 * (R.pnl_ask > 0).mean()))
print("std of P&L per straddle: %.1f pts -> number of straddles needed to detect a 5 pts edge (t = 2): ~%d" % (R.pnl_mid.std(), (2 * R.pnl_mid.std() / 5) ** 2))
R.to_csv(os.path.join(ROOT, "results", "straddle_0dte_march2024.csv"), index=False)
