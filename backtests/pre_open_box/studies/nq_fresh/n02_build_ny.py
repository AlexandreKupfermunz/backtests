"""
Step n02: file clock (Brussels, see n03) -> New York clock, row group by row group (low memory).

The 3 small time inversions of the export (a few seconds, June 2026) are sorted inside their row group.
Output: WORK/NQ1000D_ny.parquet (ts in ns New York, o h l c in ticks, v)
"""
import numpy as np
import pyarrow as pa
import pyarrow.parquet as pq

import _paths
from pre_open.multi.data import file_clock_to_ny


def main():
    pf = pq.ParquetFile(_paths.RAW_FILE)
    writer = None
    n_rows = 0
    dropped = 0
    order_breaks = 0
    last = -1
    for g in range(pf.num_row_groups):
        table = pf.read_row_group(g, columns=["ts", "o", "h", "l", "c", "v"])
        ts = table.column("ts").to_numpy().astype(np.int64)
        order = np.argsort(ts, kind="stable")
        ts = ts[order]
        ny = file_clock_to_ny(ts, _paths.FILE_TIMEZONE)
        keep = ny >= 0
        dropped += int(np.sum(~keep))
        out = {"ts": ny[keep]}
        for col in ["o", "h", "l", "c", "v"]:
            out[col] = table.column(col).to_numpy()[order][keep]
        if len(out["ts"]) > 0:
            if out["ts"][0] < last:
                order_breaks += 1
            last = out["ts"][-1]
        new_table = pa.table(out)
        if writer is None:
            writer = pq.ParquetWriter(_paths.NY_FILE, new_table.schema, compression="zstd")
        writer.write_table(new_table)
        n_rows += len(out["ts"])
        del table, ts, ny, out, new_table
    writer.close()
    print("rows", n_rows, "| dropped (hour that does not exist)", dropped,
          "| order breaks between row groups", order_breaks)


if __name__ == "__main__":
    main()
