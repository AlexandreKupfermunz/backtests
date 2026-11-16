"""
Bars of the new file in New York time, with the same interface as pre_open.multi.data.MarketArrays.

key = "NQ_fresh": the BAD_INTERVALS of the OLD files (Aug-Sep 2026 December contract, roll of 2024-12-16
in NQ_1min) are NOT applied, because they describe errors of the old files, not of this one.
Columns are read one by one (low memory: 38 million bars).
"""
import gc

import numpy as np
import pyarrow.parquet as pq

import _paths


class FreshArrays:

    def __init__(self, path=_paths.NY_FILE):
        self.key = "NQ_fresh"
        self.ts = pq.read_table(path, columns=["ts"]).column("ts").to_numpy().astype(np.int64)
        gc.collect()
        for col in ["o", "h", "l", "c"]:
            values = pq.read_table(path, columns=[col]).column(col).to_numpy().astype(np.float32)
            setattr(self, col, values)
            gc.collect()
        self.v = pq.read_table(path, columns=["v"]).column("v").to_numpy().astype(np.int32)
        self.src = np.zeros(len(self.ts), dtype=np.int8)
