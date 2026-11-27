"""p00a: converts the 1 second zip to parquet (only once, cached)."""
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from lib import data_loader


def main():
    symbols = sys.argv[1:]
    if len(symbols) == 0:
        symbols = ["NG", "CL", "GC", "ES", "NQ"]
    for symbol in symbols:
        start = time.time()
        path = data_loader.build_1s_parquet(symbol)
        size_mb = path.stat().st_size / 1e6
        print("%s -> %s (%.0f MB, %.0f s)" % (symbol, path.name, size_mb, time.time() - start))


if __name__ == "__main__":
    main()
