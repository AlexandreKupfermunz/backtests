# nq_fresh: pre-registered test of the frozen rules on NQ_4R_1000D

**Short answer.** Pre-registered verdict: COMPATIBLE everywhere, but the new days go against the edge.
NY shorts -0.19R on 40 trades (the -6R kill switch after 40 trades would have fired), China longs -0.07R.
One alert came from bad data (December contract, Aug-Sep 2026, almost no volume).
Full report (French): `../../reports/REPORT_NQ_FRESH.md`.

Pre-registration: `results/nq_fresh/preregistration.json` (written before the data).

Run in order, from this folder:

| Script | Role |
|---|---|
| `n01_convert.py` | zip -> parquet (file time, prices in ticks), streamed |
| `n02_build_ny.py` | Brussels time -> New York time |
| `n03_timezone.py` | time zone check (18:00 NY reopen, volume jump at 09:30) |
| `n04_days_quality.py` | volume per session, holes, biggest jumps between two bars |
| `n05_compare_old_files.py` | same contract as the old files? same price level? |
| `n06_run_rules.py fresh` then `n06_run_rules.py old` | frozen rules (`run_rule` function of m04) |
| `n07_code_check.py` | days already seen: same trades as the old pipeline? |
| `n08_verdict.py` | pre-registered verdicts per block (B, C, D, A+B+D) |
| `n09_independent_check.py` | NY shorts recoded by hand, without the project code |

Big intermediate files (~1 GB) go to `data_cache/nq_fresh/` (or the folder given by `NQ_FRESH_WORK`).
Pre-registration rule: only one run per batch of data. Do not run `n08` again on this file to test a variant.
