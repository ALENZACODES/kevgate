# Development captures: repeated runs on the QNX 8.0 VM

These 40 captures are the development set: the inversion rules were changed after they were taken, and checked on these same captures. The fresh validation set, captured with `kevgate run` after the policy was frozen, is in `traces/validation/VALIDATION.md`. Every capture, including the later failures, is listed in `traces/RESULTS.md`.

Verdict rules: in round 3 the inversion run `r3_inversion_3` passed (inversion failed 9 of 10). From round 4 on, any priority inversion finding failed the run, even when the budget set no inversion limit. Now the budget owns the verdict: a run fails only when a budget check fails. `budgets/rtbench.toml` sets `priority_inversion_max_us = 50` and `unboosted_blocks_max = 0`, so `r3_inversion_3` fails through those checks. The change from 9 of 10 to 10 of 10 inversion failures is therefore partly a change in the verdict rule, not only in detection.

Budget: `budgets/rtbench.toml`, the same for every run in this table, checked again with the current code. The wake check was changed from `wake_latency_p99_us = 250` to `wake_latency_p95_us = 250` after three later clean and recovery captures failed the p99 check (see `traces/RESULTS.md`). That change was made after seeing those failures, so it fits the data seen so far.

Budget file used for these rows: `budgets/rtbench.toml`. Each run is a fresh capture with `capture.sh` (wide events, 2,000 cycles requested at a 1 ms period, interferer burn 2,000 us). The JSON output of every run is in `traces/matrix/`, including the runs that did not give the expected result.

Budget sha256: `41e864c73058376ef600daba7581b09e008e4d78be033c7e04ac34fcb437b0b8`. Capture on the target: `./capture.sh MODE NAME 2000` (writes `/dev/shmem/NAME.kev`). Host: `traceprinter -f NAME.kev -o NAME.txt`, then `python3 tools/matrix_run.py traces/matrix budgets/rtbench.toml` and `python3 tools/matrix.py traces/matrix budgets/rtbench.toml`. The traces are committed gzipped in `traces/matrix/*.txt.gz`.

| Mode | Runs | PASS | FAIL | INVALID |
|---|---|---|---|---|
| clean | 10 | 10 | 0 | 0 |
| hog | 10 | 0 | 10 | 0 |
| inversion | 10 | 0 | 10 | 0 |
| recovery | 10 | 10 | 0 | 0 |

| Run | Result | Wake p99 (us) | Cycle elapsed p99 (us) | Longest mutex blocked (us) | Inversion findings | Holder at priority 40 | Priority inversion blocks | Longest priority inversion (us) | Failed checks |
|---|---|---|---|---|---|---|---|---|---|
| r3_clean_1 | PASS | 56.8 | 129.6 | 0.0 | 0 | - | 0 | 0.0 | - |
| r3_clean_2 | PASS | 48.1 | 161.8 | 0.0 | 0 | - | 0 | 0.0 | - |
| r3_clean_3 | PASS | 50.0 | 134.1 | 0.0 | 0 | - | 0 | 0.0 | - |
| r3_clean_4 | PASS | 91.7 | 153.4 | 0.0 | 0 | - | 0 | 0.0 | - |
| r3_clean_5 | PASS | 42.7 | 137.1 | 0.0 | 0 | - | 0 | 0.0 | - |
| r3_clean_6 | PASS | 54.6 | 155.3 | 0.0 | 0 | - | 0 | 0.0 | - |
| r3_clean_7 | PASS | 44.8 | 130.4 | 0.0 | 0 | - | 0 | 0.0 | - |
| r3_clean_8 | PASS | 41.1 | 114.6 | 0.0 | 0 | - | 0 | 0.0 | - |
| r3_clean_9 | PASS | 41.2 | 115.1 | 0.0 | 0 | - | 0 | 0.0 | - |
| r3_clean_10 | PASS | 57.0 | 154.3 | 0.0 | 0 | - | 0 | 0.0 | - |
| r3_hog_1 | FAIL | 446.5 | 127.3 | 0.0 | 0 | - | 0 | 0.0 | wake_latency_p95_us |
| r3_hog_2 | FAIL | 447.2 | 129.4 | 0.0 | 0 | - | 0 | 0.0 | wake_latency_p95_us |
| r3_hog_3 | FAIL | 450.0 | 157.9 | 0.0 | 0 | - | 0 | 0.0 | wake_latency_p95_us |
| r3_hog_4 | FAIL | 444.9 | 121.1 | 0.0 | 0 | - | 0 | 0.0 | wake_latency_p95_us |
| r3_hog_5 | FAIL | 446.3 | 137.0 | 0.0 | 0 | - | 0 | 0.0 | wake_latency_p95_us |
| r3_hog_6 | FAIL | 445.7 | 119.8 | 0.0 | 0 | - | 0 | 0.0 | wake_latency_p95_us |
| r3_hog_7 | FAIL | 483.5 | 179.8 | 0.0 | 0 | - | 0 | 0.0 | wake_latency_p95_us |
| r3_hog_8 | FAIL | 445.1 | 118.5 | 0.9 | 0 | 1 of 1 | 0 | 0.0 | wake_latency_p95_us |
| r3_hog_9 | FAIL | 446.2 | 123.3 | 0.0 | 0 | - | 0 | 0.0 | wake_latency_p95_us |
| r3_hog_10 | FAIL | 444.7 | 120.0 | 0.0 | 0 | - | 0 | 0.0 | wake_latency_p95_us |
| r3_inversion_1 | FAIL | 50.5 | 260.2 | 1010.0 | 36 | 0 of 46 | 36 | 908.7 | mutex_block_max_us, priority_inversion_max_us, unboosted_blocks_max |
| r3_inversion_2 | FAIL | 44.9 | 379.4 | 1038.0 | 37 | 0 of 46 | 37 | 936.6 | elapsed_p99_us, mutex_block_max_us, priority_inversion_max_us, unboosted_blocks_max |
| r3_inversion_3 | FAIL | 53.9 | 139.4 | 369.1 | 16 | 0 of 31 | 16 | 267.3 | priority_inversion_max_us, unboosted_blocks_max |
| r3_inversion_4 | FAIL | 46.0 | 228.9 | 959.3 | 32 | 0 of 42 | 32 | 858.5 | mutex_block_max_us, priority_inversion_max_us, unboosted_blocks_max |
| r3_inversion_5 | FAIL | 58.7 | 214.1 | 929.0 | 27 | 0 of 35 | 27 | 827.3 | mutex_block_max_us, priority_inversion_max_us, unboosted_blocks_max |
| r3_inversion_6 | FAIL | 42.8 | 219.5 | 1025.9 | 34 | 0 of 44 | 34 | 923.6 | mutex_block_max_us, priority_inversion_max_us, unboosted_blocks_max |
| r3_inversion_7 | FAIL | 52.8 | 262.6 | 1185.7 | 29 | 0 of 36 | 29 | 1082.5 | mutex_block_max_us, priority_inversion_max_us, unboosted_blocks_max |
| r3_inversion_8 | FAIL | 48.4 | 423.4 | 1451.0 | 47 | 0 of 50 | 47 | 1348.4 | elapsed_p99_us, mutex_block_max_us, priority_inversion_max_us, unboosted_blocks_max |
| r3_inversion_9 | FAIL | 47.1 | 187.1 | 814.8 | 15 | 0 of 32 | 15 | 713.9 | mutex_block_max_us, priority_inversion_max_us, unboosted_blocks_max |
| r3_inversion_10 | FAIL | 50.3 | 230.2 | 980.4 | 37 | 0 of 54 | 37 | 879.4 | mutex_block_max_us, priority_inversion_max_us, unboosted_blocks_max |
| r3_recovery_1 | PASS | 51.9 | 212.9 | 112.2 | 0 | 34 of 34 | 0 | 0.0 | - |
| r3_recovery_2 | PASS | 121.4 | 215.6 | 101.7 | 0 | 45 of 45 | 0 | 0.0 | - |
| r3_recovery_3 | PASS | 119.1 | 215.1 | 103.2 | 0 | 47 of 47 | 0 | 0.0 | - |
| r3_recovery_4 | PASS | 46.4 | 213.4 | 101.5 | 0 | 45 of 45 | 0 | 0.0 | - |
| r3_recovery_5 | PASS | 105.3 | 215.4 | 211.9 | 0 | 44 of 44 | 0 | 0.0 | - |
| r3_recovery_6 | PASS | 125.7 | 215.1 | 101.7 | 0 | 49 of 49 | 0 | 0.0 | - |
| r3_recovery_7 | PASS | 48.2 | 214.9 | 102.6 | 0 | 43 of 43 | 0 | 0.0 | - |
| r3_recovery_8 | PASS | 47.3 | 213.1 | 101.7 | 0 | 43 of 43 | 0 | 0.0 | - |
| r3_recovery_9 | PASS | 73.7 | 213.1 | 101.9 | 0 | 32 of 32 | 0 | 0.0 | - |
| r3_recovery_10 | PASS | 59.5 | 214.8 | 101.5 | 0 | 47 of 47 | 0 | 0.0 | - |
