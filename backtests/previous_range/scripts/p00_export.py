"""
Step p00 (runs on the Mac): slim copies of the bar files, one per asset.

Columns kept: ts (int64 ns, New York clock), o, h, l, c (int32, ticks). zstd compression.
The files are small enough to be copied to the cloud workspace (< 400 MB each).

    run:  python p00_export.py NQ ES GC BTC CL 6E RTY
          python p00_export.py split 4 NQ      (4 parts, for a file too big to be copied at once)
    out:  data_cache/bars_<asset>.parquet  (and bars_<asset>_p1.parquet ... _p4.parquet)
"""
import sys
import time

import pyarrow as pa
import pyarrow.parquet as pq

import _paths


def split(asset, n_parts):
    table = pq.read_table(_paths.bars_file(asset))
    size = (table.num_rows + n_parts - 1) // n_parts
    for i in range(n_parts):
        part = table.slice(i * size, size)
        pq.write_table(part, _paths.bars_file(asset).replace(".parquet", "_p%d.parquet" % (i + 1)),
                       compression="zstd", row_group_size=2_000_000)
    print(asset, "split in", n_parts, "parts of", size, "rows", flush=True)


def main():
    if sys.argv[1] == "split":
        n_parts = int(sys.argv[2])
        for asset in sys.argv[3:]:
            split(asset, n_parts)
        return
    for asset in sys.argv[1:]:
        t0 = time.time()
        src = _paths.SOURCES[asset]
        cols = {}
        for c in ["ts", "o", "h", "l", "c"]:
            cols[c] = pq.read_table(src, columns=[c]).column(c)
        table = pa.table(cols)
        pq.write_table(table, _paths.bars_file(asset), compression="zstd", row_group_size=2_000_000)
        print(asset, table.num_rows, "rows", round(time.time() - t0), "s", flush=True)
        del table, cols


if __name__ == "__main__":
    main()
