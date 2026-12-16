"""Step j00: 24 h candles of 1 minute (for the higher time frame trend). Hold-out excluded."""
import os
import sys

import numpy as np

import _paths  # noqa: F401
import config
from lib import bars as B

for market in sys.argv[1:]:
    parts = []
    for b in B.iter_row_groups(market):
        key = b["ts"] // B.MIN_NS
        first = np.concatenate([[0], np.flatnonzero(np.diff(key)) + 1])
        last = np.concatenate([first[1:], [len(key)]]) - 1
        parts.append(np.column_stack([key[first], np.maximum.reduceat(b["h"], first),
                                      np.minimum.reduceat(b["l"], first), b["c"][last]]))
    a = np.concatenate(parts)
    a = a[np.argsort(a[:, 0], kind="stable")]
    first = np.concatenate([[0], np.flatnonzero(np.diff(a[:, 0])) + 1])
    last = np.concatenate([first[1:], [len(a)]]) - 1
    np.savez_compressed(os.path.join(config.WORK, "minutes_%s.npz" % market), start=a[first, 0] * B.MIN_NS,
                        h=np.maximum.reduceat(a[:, 1], first), l=np.minimum.reduceat(a[:, 2], first), c=a[last, 3])
    print(market, "minutes", len(first), "last", np.datetime64(int(a[-1, 0] * 60), "s"))
