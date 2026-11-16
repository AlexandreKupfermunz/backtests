"""
Step m00: read every text export once and save it as parquet (data_cache/multi/raw_*.parquet).

Timestamps keep the clock of the file. The time zone of each file is checked in m01_timezones.py.
Run:  python multi/m00_convert_data.py [name ...]
"""
import json
import os
import sys
import time

import _paths  # noqa: F401
from pre_open.multi.markets import MARKETS
from pre_open.multi.raw_files import SOURCES, RAW_DIR, convert


def main():
    names = sys.argv[1:]
    if len(names) == 0:
        names = list(SOURCES.keys())
    os.makedirs(RAW_DIR, exist_ok=True)
    info_file = os.path.join(RAW_DIR, "convert_info.json")
    info = {}
    if os.path.exists(info_file):
        with open(info_file) as fh:
            info = json.load(fh)
    for name in names:
        t0 = time.time()
        market = MARKETS[SOURCES[name][2]]
        res = convert(name, market.tick, rebuild=True)
        res["seconds"] = round(time.time() - t0, 1)
        info[name] = res
        print(res, flush=True)
        with open(info_file, "w") as fh:
            json.dump(info, fh, indent=1)


if __name__ == "__main__":
    main()
