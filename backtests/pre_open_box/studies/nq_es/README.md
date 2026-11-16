# nq_es: does one market help to trade the other? (NQ / ES, New York open)

**Short answer.** No. 12 480 cross strategies, then 28 224 "leader" strategies: nothing beats chance
(p = 0.13 and 0.29). The lead of one market over the other lasts about 1 second, in both directions.
"The other one follows 62 % of the time" is the geometry of a random walk. The 1:1 rule (target at the edge of
the follower's box) is REJECTED in validation. Full report (French): `../../reports/REPORT_NQ_ES.md`.

Pre-registration: `results/nq_es/preregistration.json` (written before any result, 2 dated amendments).
Data: NQ = `NQ_4R_1000D` (through `studies/nq_fresh/`, run n01 and n02 first), ES = `data_cache/multi/ES_ny.parquet`.

| Script | Role |
|---|---|
| `core.py` | common days, breakouts of both markets, entries of each variant, risk per stop, simulation (numba engine of `pre_open/multi/engine.py`) |
| `e01_descriptive.py` | correlations, lead-lag (1 s, 5 s, 1 min), who breaks first, relative strength (discovery only) |
| `e02_simulate.py` | the whole grid on discovery + validation (the hold-out is not computed) |
| `e03_discovery.py` | discovery stats, random test (2000 draws), Benjamini-Hochberg, frozen selection |
| `e04_validation.py` | validation of the frozen settings (information only: no cell passed BH) |
| `e05_independent_check.py` | one cross setting recoded by hand, compared day by day |
| `leader.py` | leader study: signal, filters, stops, exit "the leader goes back into its box", simulation |
| `l01_simulate.py` | leader grid (28 224 settings) + descriptive numbers |
| `l02_discovery.py` | discovery, random test, Benjamini-Hochberg, frozen selection |
| `l03_validation.py` | validation (information) of the 3 best cells and of the simple idea |
| `l04_independent_check.py` | the best leader setting recoded by hand |
| `r01_room_tp.py` | 1:1 rule: target at the edge of the follower's box, stop at the same distance |

Big intermediate files: `data_cache/nq_es/` (or the `NQ_ES_WORK` variable).
The hold-out (2026-06-24 ->) was never computed or looked at.
