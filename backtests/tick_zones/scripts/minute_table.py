"""Table per minute (all sessions) built from the 1T seconds."""
import sys
import os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import *

parts = []
for k in range(1, 5):
    m = np.fromfile(os.path.join(DATA, "sec_%d.bin" % k), dtype=SEC_DT)
    df = pd.DataFrame({f: m[f] for f in SEC_DT.names})
    del m
    df["minute"] = df.t // 60
    df["maxsec"] = df.vol
    g = df.groupby("minute").agg(o=("o", "first"), h=("h", "max"), l=("l", "min"), c=("c", "last"),
                                 vol=("vol", "sum"), bidv=("bidv", "sum"), askv=("askv", "sum"),
                                 norders=("norders", "sum"), maxorder=("maxorder", "max"),
                                 big_b=("big_b", "sum"), big_a=("big_a", "sum"),
                                 sweep_b=("sweep_b", "sum"), sweep_a=("sweep_a", "sum"), maxsec=("maxsec", "max"))
    parts.append(g)
    del df
M = pd.concat(parts)
M = M.groupby(level=0).agg({"o": "first", "h": "max", "l": "min", "c": "last", "vol": "sum", "bidv": "sum",
                            "askv": "sum", "norders": "sum", "maxorder": "max", "big_b": "sum", "big_a": "sum",
                            "sweep_b": "sum", "sweep_a": "sum", "maxsec": "max"})
M.to_parquet(os.path.join(DATA, "minutes.parquet"))
print(len(M)); print(M.describe().T[["mean", "50%", "max"]])
