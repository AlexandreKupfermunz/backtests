# nq_imbalance: NQ_4R_1000D with bid / ask volume

`i01_convert.py` converts `Quant/Data/NQ_4R_1000D.zip` into `data_cache/nq_imbalance/` (New York clock, prices in ticks,
bid and ask volume, files `part0.parquet` and `part1.parquet`). These files are the input of `single_print`.
Periods and costs of the planned imbalance study are in `_paths.py`.
