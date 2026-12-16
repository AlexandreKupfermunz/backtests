"""Step j11: trades per day of every definition in discovery. NO PnL is read or printed."""
import os

import pandas as pd

import _paths  # noqa: F401
import config
from lib import bars as B
from lib import engine as E
from lib import round2 as R2

d = R2.load("NQ")
days = sum(1 for x in d["days"] if B.period_of(int(x)) == 0)
x = E.EXITS.index("leg_high")
out = []
for tf in config.TIMEFRAMES:
    for k in config.K_LIST:
        for entry in ["mid", "react"]:
            for trend in R2.TRENDS:
                for area in R2.AREAS:
                    n = len(R2.rows_of(d, tf, k, area, trend, entry, x, 0))
                    out.append({"tf": tf, "k": k, "entry": entry, "trend": trend, "area": area, "par_jour": n / days})
f = pd.DataFrame(out)
f.to_csv(os.path.join(config.OUT, "round2_frequency.csv"), index=False)
print(f.pivot_table(index=["tf", "k", "entry", "trend"], columns="area", values="par_jour")[R2.AREAS].round(2).to_string())
