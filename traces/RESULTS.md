# Every capture, in one place

This file is written by `python3 tools/results.py`. It lists every trace committed in this repository: the reference traces, the earlier run in `runs/` and the hand-run timer captures, the 40 development captures, the 20 fresh validation captures, the 21 attempts that failed before any capture, the timer experiment and the strict deadline runs. Each row gives the result recorded when the capture was committed (under the budget in force then) and the result when the same trace is checked again now, both with the old p99 budget (`budgets/rtbench-p99.toml`, the `budgets/rtbench.toml` frozen at 7bc6b9f) and with the current `budgets/rtbench.toml`.

Current budget sha256: `41e864c73058376ef600daba7581b09e008e4d78be033c7e04ac34fcb437b0b8`. Expected results: clean PASS, hog FAIL, inversion FAIL, recovery PASS.

## Reference traces

| Trace | Rechecked, p99 budget | Rechecked, current budget | Wake p95 (us) | Wake p99 (us) |
|---|---|---|---|---|
| traces/clean.txt | INVALID | INVALID | 50.8 | 122.1 |
| traces/hog.txt | INVALID | INVALID | 418.4 | 447.9 |
| traces/inversion.txt | INVALID | INVALID | 44.6 | 90.9 |
| traces/wide-clean.txt | PASS | PASS | 45.1 | 103.1 |
| traces/wide-hog.txt | FAIL | FAIL | 446.5 | 490.6 |
| traces/wide-inversion.txt | FAIL | FAIL | 43.2 | 66.8 |
| traces/wide-recovery.txt | PASS | PASS | 46.5 | 125.4 |

## Development captures (40)

| Run | Mode | Timer | Recorded at capture | Rechecked, p99 budget | Rechecked, current budget | Wake p95 (us) | Wake p99 (us) | Failed checks, current budget |
|---|---|---|---|---|---|---|---|---|
| r3_clean_1 | clean | sleep | - | PASS | PASS | 47.3 | 56.8 | - |
| r3_clean_10 | clean | sleep | - | PASS | PASS | 40.9 | 57.0 | - |
| r3_clean_2 | clean | sleep | - | PASS | PASS | 40.8 | 48.1 | - |
| r3_clean_3 | clean | sleep | - | PASS | PASS | 40.9 | 50.0 | - |
| r3_clean_4 | clean | sleep | - | PASS | PASS | 42.2 | 91.7 | - |
| r3_clean_5 | clean | sleep | - | PASS | PASS | 40.5 | 42.7 | - |
| r3_clean_6 | clean | sleep | - | PASS | PASS | 41.2 | 54.6 | - |
| r3_clean_7 | clean | sleep | - | PASS | PASS | 40.8 | 44.8 | - |
| r3_clean_8 | clean | sleep | - | PASS | PASS | 15.7 | 41.1 | - |
| r3_clean_9 | clean | sleep | - | PASS | PASS | 17.7 | 41.2 | - |
| r3_hog_1 | hog | sleep | - | FAIL | FAIL | 418.0 | 446.5 | wake_latency_p95_us |
| r3_hog_10 | hog | sleep | - | FAIL | FAIL | 418.1 | 444.7 | wake_latency_p95_us |
| r3_hog_2 | hog | sleep | - | FAIL | FAIL | 418.2 | 447.2 | wake_latency_p95_us |
| r3_hog_3 | hog | sleep | - | FAIL | FAIL | 443.9 | 450.0 | wake_latency_p95_us |
| r3_hog_4 | hog | sleep | - | FAIL | FAIL | 418.0 | 444.9 | wake_latency_p95_us |
| r3_hog_5 | hog | sleep | - | FAIL | FAIL | 432.7 | 446.3 | wake_latency_p95_us |
| r3_hog_6 | hog | sleep | - | FAIL | FAIL | 417.7 | 445.7 | wake_latency_p95_us |
| r3_hog_7 | hog | sleep | - | FAIL | FAIL | 445.3 | 483.5 | wake_latency_p95_us |
| r3_hog_8 | hog | sleep | - | FAIL | FAIL | 418.6 | 445.1 | wake_latency_p95_us |
| r3_hog_9 | hog | sleep | - | FAIL | FAIL | 418.6 | 446.2 | wake_latency_p95_us |
| r3_inversion_1 | inversion | sleep | - | FAIL | FAIL | 41.2 | 50.5 | mutex_block_max_us, priority_inversion_max_us, unboosted_blocks_max |
| r3_inversion_10 | inversion | sleep | - | FAIL | FAIL | 40.9 | 50.3 | mutex_block_max_us, priority_inversion_max_us, unboosted_blocks_max |
| r3_inversion_2 | inversion | sleep | - | FAIL | FAIL | 40.5 | 44.9 | elapsed_p99_us, mutex_block_max_us, priority_inversion_max_us, unboosted_blocks_max |
| r3_inversion_3 | inversion | sleep | - | FAIL | FAIL | 40.9 | 53.9 | priority_inversion_max_us, unboosted_blocks_max |
| r3_inversion_4 | inversion | sleep | - | FAIL | FAIL | 40.0 | 46.0 | mutex_block_max_us, priority_inversion_max_us, unboosted_blocks_max |
| r3_inversion_5 | inversion | sleep | - | FAIL | FAIL | 40.8 | 58.7 | mutex_block_max_us, priority_inversion_max_us, unboosted_blocks_max |
| r3_inversion_6 | inversion | sleep | - | FAIL | FAIL | 40.6 | 42.8 | mutex_block_max_us, priority_inversion_max_us, unboosted_blocks_max |
| r3_inversion_7 | inversion | sleep | - | FAIL | FAIL | 41.6 | 52.8 | mutex_block_max_us, priority_inversion_max_us, unboosted_blocks_max |
| r3_inversion_8 | inversion | sleep | - | FAIL | FAIL | 40.7 | 48.4 | elapsed_p99_us, mutex_block_max_us, priority_inversion_max_us, unboosted_blocks_max |
| r3_inversion_9 | inversion | sleep | - | FAIL | FAIL | 41.0 | 47.1 | mutex_block_max_us, priority_inversion_max_us, unboosted_blocks_max |
| r3_recovery_1 | recovery | sleep | - | PASS | PASS | 40.6 | 51.9 | - |
| r3_recovery_10 | recovery | sleep | - | PASS | PASS | 41.4 | 59.5 | - |
| r3_recovery_2 | recovery | sleep | - | PASS | PASS | 116.5 | 121.4 | - |
| r3_recovery_3 | recovery | sleep | - | PASS | PASS | 44.6 | 119.1 | - |
| r3_recovery_4 | recovery | sleep | - | PASS | PASS | 41.2 | 46.4 | - |
| r3_recovery_5 | recovery | sleep | - | PASS | PASS | 42.5 | 105.3 | - |
| r3_recovery_6 | recovery | sleep | - | PASS | PASS | 43.8 | 125.7 | - |
| r3_recovery_7 | recovery | sleep | - | PASS | PASS | 41.0 | 48.2 | - |
| r3_recovery_8 | recovery | sleep | - | PASS | PASS | 40.8 | 47.3 | - |
| r3_recovery_9 | recovery | sleep | - | PASS | PASS | 41.2 | 73.7 | - |

## Fresh validation captures (20), frozen p99 policy at 7bc6b9f

| Run | Mode | Timer | Recorded at capture | Rechecked, p99 budget | Rechecked, current budget | Wake p95 (us) | Wake p99 (us) | Failed checks, current budget |
|---|---|---|---|---|---|---|---|---|
| clean-20261214T042614Z-d7a6c8 | clean | sleep | PASS | PASS | PASS | 49.6 | 126.5 | - |
| clean-20261214T042620Z-985e2a | clean | sleep | PASS | PASS | PASS | 49.7 | 137.2 | - |
| clean-20261214T042626Z-0383aa | clean | sleep | PASS | PASS | PASS | 51.0 | 139.1 | - |
| clean-20261214T042632Z-0a0803 | clean | sleep | PASS | PASS | PASS | 50.6 | 132.8 | - |
| clean-20261214T042638Z-412001 | clean | sleep | PASS | PASS | PASS | 50.4 | 164.1 | - |
| hog-20261214T042644Z-48f2e0 | hog | sleep | FAIL | FAIL | FAIL | 460.7 | 630.5 | wake_latency_p95_us |
| hog-20261214T042650Z-a0690a | hog | sleep | FAIL | FAIL | FAIL | 459.8 | 624.8 | wake_latency_p95_us |
| hog-20261214T042656Z-846bd7 | hog | sleep | FAIL | FAIL | FAIL | 496.9 | 808.1 | wake_latency_p95_us |
| hog-20261214T042703Z-ac8ba3 | hog | sleep | FAIL | FAIL | FAIL | 494.9 | 912.9 | wake_latency_p95_us |
| hog-20261214T042709Z-554b51 | hog | sleep | FAIL | FAIL | FAIL | 457.0 | 520.2 | wake_latency_p95_us |
| inversion-20261214T042715Z-bbe8a3 | inversion | sleep | FAIL | FAIL | FAIL | 95.7 | 212.9 | elapsed_p99_us, mutex_block_max_us, priority_inversion_max_us, unboosted_blocks_max |
| inversion-20261214T042721Z-c78ade | inversion | sleep | FAIL | FAIL | FAIL | 51.4 | 271.5 | mutex_block_max_us, priority_inversion_max_us, unboosted_blocks_max |
| inversion-20261214T042727Z-345698 | inversion | sleep | FAIL | FAIL | FAIL | 59.1 | 163.5 | elapsed_p99_us, mutex_block_max_us, priority_inversion_max_us, unboosted_blocks_max |
| inversion-20261214T042733Z-a0a90f | inversion | sleep | FAIL | FAIL | FAIL | 65.0 | 133.8 | elapsed_p99_us, mutex_block_max_us, priority_inversion_max_us, unboosted_blocks_max |
| inversion-20261214T042739Z-971b02 | inversion | sleep | FAIL | FAIL | FAIL | 119.7 | 202.5 | elapsed_p99_us, mutex_block_max_us, priority_inversion_max_us, unboosted_blocks_max |
| recovery-20261214T042745Z-3d92f7 | recovery | sleep | PASS | PASS | PASS | 57.1 | 153.7 | - |
| recovery-20261214T042752Z-63c7e6 | recovery | sleep | PASS | PASS | PASS | 117.5 | 177.4 | - |
| recovery-20261214T042758Z-759fc9 | recovery | sleep | PASS | PASS | PASS | 53.6 | 167.4 | - |
| recovery-20261214T042804Z-e9d747 | recovery | sleep | PASS | PASS | PASS | 64.2 | 158.8 | - |
| recovery-20261214T042810Z-fb8f5d | recovery | sleep | PASS | PASS | PASS | 53.5 | 133.5 | - |

## Attempts that failed before any capture (21)

These are not trace verdicts. Each failed at the capture step and produced no trace; see `traces/validation/VALIDATION.md` for the cause.

| Attempt | Mode | Result | Cleanup |
|---|---|---|---|
| clean-20261214T042445Z-0d675f | clean | ERROR (no trace) | removed |
| clean-20261214T042447Z-fd0eb6 | clean | ERROR (no trace) | removed |
| clean-20261214T042450Z-5ecc98 | clean | ERROR (no trace) | removed |
| clean-20261214T042453Z-5d5df1 | clean | ERROR (no trace) | removed |
| clean-20261214T042455Z-2f0b89 | clean | ERROR (no trace) | removed |
| hog-20261214T042458Z-49aca3 | hog | ERROR (no trace) | removed |
| hog-20261214T042501Z-e63ad2 | hog | ERROR (no trace) | removed |
| hog-20261214T042503Z-6405d3 | hog | ERROR (no trace) | removed |
| hog-20261214T042506Z-6ac60e | hog | ERROR (no trace) | removed |
| hog-20261214T042508Z-f15fca | hog | ERROR (no trace) | removed |
| inversion-20261214T042426Z-81cd99 | inversion | ERROR (no trace) | removed |
| inversion-20261214T042511Z-05d4df | inversion | ERROR (no trace) | removed |
| inversion-20261214T042514Z-c09eec | inversion | ERROR (no trace) | removed |
| inversion-20261214T042516Z-8e6a5f | inversion | ERROR (no trace) | removed |
| inversion-20261214T042519Z-ae7dcd | inversion | ERROR (no trace) | removed |
| inversion-20261214T042522Z-1485b5 | inversion | ERROR (no trace) | removed |
| recovery-20261214T042524Z-725d4c | recovery | ERROR (no trace) | removed |
| recovery-20261214T042527Z-de5eb5 | recovery | ERROR (no trace) | removed |
| recovery-20261214T042529Z-5249af | recovery | ERROR (no trace) | removed |
| recovery-20261214T042532Z-625d88 | recovery | ERROR (no trace) | removed |
| recovery-20261214T042535Z-ef9a24 | recovery | ERROR (no trace) | removed |

## Timer experiment (18 captures, taken after the fresh validation)

| Run | Mode | Timer | Recorded at capture | Rechecked, p99 budget | Rechecked, current budget | Wake p95 (us) | Wake p99 (us) | Failed checks, current budget |
|---|---|---|---|---|---|---|---|---|
| clean-20261214T043126Z-7349cc | clean | sleep | FAIL | FAIL | PASS | 54.6 | 269.8 | - |
| clean-20261214T043132Z-33c033 | clean | sleep | FAIL | FAIL | PASS | 53.8 | 268.1 | - |
| clean-20261214T043138Z-1ed8b2 | clean | sleep | PASS | PASS | PASS | 54.8 | 121.3 | - |
| clean-20261214T043225Z-32dda5 | clean | timer | PASS | PASS | PASS | 58.3 | 129.6 | - |
| clean-20261214T043232Z-4c2b20 | clean | timer | PASS | PASS | PASS | 51.3 | 148.8 | - |
| clean-20261214T043239Z-93b062 | clean | timer | PASS | PASS | PASS | 53.7 | 139.1 | - |
| inversion-20261214T043144Z-7b478d | inversion | sleep | FAIL | FAIL | FAIL | 52.2 | 132.1 | elapsed_p99_us, mutex_block_max_us, priority_inversion_max_us, unboosted_blocks_max |
| inversion-20261214T043151Z-8bcaed | inversion | sleep | FAIL | FAIL | FAIL | 94.3 | 483.4 | mutex_block_max_us, priority_inversion_max_us, unboosted_blocks_max |
| inversion-20261214T043158Z-4e8882 | inversion | sleep | FAIL | FAIL | FAIL | 77.0 | 209.4 | elapsed_p99_us, mutex_block_max_us, priority_inversion_max_us, unboosted_blocks_max |
| inversion-20261214T043246Z-4af07f | inversion | timer | INVALID | INVALID | INVALID | 65.8 | 224.2 | elapsed_p99_us, mutex_block_max_us, priority_inversion_max_us, unboosted_blocks_max |
| inversion-20261214T043254Z-34e9be | inversion | timer | INVALID | INVALID | INVALID | 81.8 | 260.0 | elapsed_p99_us, mutex_block_max_us, priority_inversion_max_us, unboosted_blocks_max |
| inversion-20261214T043301Z-71c07e | inversion | timer | INVALID | INVALID | INVALID | 55.1 | 175.5 | elapsed_p99_us, mutex_block_max_us, priority_inversion_max_us, unboosted_blocks_max |
| recovery-20261214T043205Z-7d84da | recovery | sleep | PASS | PASS | PASS | 54.6 | 153.2 | - |
| recovery-20261214T043211Z-81a0bc | recovery | sleep | FAIL | FAIL | PASS | 56.3 | 305.2 | - |
| recovery-20261214T043218Z-1b777e | recovery | sleep | PASS | PASS | PASS | 79.8 | 180.0 | - |
| recovery-20261214T043307Z-49aadb | recovery | timer | INVALID | INVALID | INVALID | 59.1 | 161.8 | - |
| recovery-20261214T043314Z-a1dd0f | recovery | timer | INVALID | INVALID | INVALID | 54.9 | 199.7 | - |
| recovery-20261214T043320Z-7eff1c | recovery | timer | INVALID | INVALID | INVALID | 58.3 | 201.3 | - |

## Strict deadline profile runs (18 captures)

These runs were captured with `budgets/deadline.toml` and every one failed that strict profile. The columns below check the same traces with the regression budgets.

| Run | Mode | Timer | Recorded at capture | Rechecked, p99 budget | Rechecked, current budget | Wake p95 (us) | Wake p99 (us) | Failed checks, current budget |
|---|---|---|---|---|---|---|---|---|
| clean-20261214T042822Z-5250d9 | clean | sleep | FAIL | PASS | PASS | 50.7 | 147.3 | - |
| clean-20261214T042828Z-3ec6fb | clean | sleep | FAIL | PASS | PASS | 52.6 | 145.4 | - |
| clean-20261214T042834Z-328b97 | clean | sleep | FAIL | FAIL | PASS | 92.1 | 950.1 | - |
| clean-20261214T042917Z-e4f2b4 | clean | sleep | FAIL | PASS | PASS | 62.1 | 148.3 | - |
| clean-20261214T042924Z-f5cf63 | clean | sleep | FAIL | PASS | PASS | 65.8 | 153.5 | - |
| clean-20261214T042931Z-4cbb08 | clean | sleep | FAIL | PASS | PASS | 70.7 | 160.2 | - |
| inversion-20261214T042840Z-f43a49 | inversion | sleep | FAIL | FAIL | FAIL | 54.6 | 165.2 | elapsed_p99_us, mutex_block_max_us, priority_inversion_max_us, unboosted_blocks_max |
| inversion-20261214T042846Z-306d4e | inversion | sleep | FAIL | FAIL | FAIL | 54.4 | 148.2 | elapsed_p99_us, mutex_block_max_us, priority_inversion_max_us, unboosted_blocks_max |
| inversion-20261214T042852Z-75f9b3 | inversion | sleep | FAIL | FAIL | FAIL | 59.9 | 161.8 | elapsed_p99_us, mutex_block_max_us, priority_inversion_max_us, unboosted_blocks_max |
| inversion-20261214T042937Z-6f5b7e | inversion | sleep | FAIL | FAIL | FAIL | 104.9 | 314.6 | mutex_block_max_us, priority_inversion_max_us, unboosted_blocks_max |
| inversion-20261214T042945Z-0651d9 | inversion | sleep | FAIL | FAIL | FAIL | 69.9 | 182.1 | elapsed_p99_us, mutex_block_max_us, priority_inversion_max_us, unboosted_blocks_max |
| inversion-20261214T042952Z-08d450 | inversion | sleep | FAIL | FAIL | FAIL | 117.4 | 153.0 | elapsed_p99_us, mutex_block_max_us, priority_inversion_max_us, unboosted_blocks_max |
| recovery-20261214T042858Z-4b29c7 | recovery | sleep | FAIL | FAIL | PASS | 90.8 | 336.4 | - |
| recovery-20261214T042904Z-826b5f | recovery | sleep | FAIL | PASS | PASS | 58.9 | 161.8 | - |
| recovery-20261214T042911Z-961b0c | recovery | sleep | FAIL | PASS | PASS | 54.3 | 158.7 | - |
| recovery-20261214T042959Z-8caf4c | recovery | sleep | FAIL | PASS | PASS | 54.1 | 140.0 | - |
| recovery-20261214T043010Z-12856d | recovery | sleep | FAIL | PASS | PASS | 51.4 | 136.9 | - |
| recovery-20261214T043021Z-5eed0b | recovery | sleep | FAIL | FAIL | FAIL | 118.7 | 163.0 | mutex_block_max_us |

## New validation captures after the p95 change (20 attempts)

| Run | Mode | Timer | Recorded at capture | Rechecked, p99 budget | Rechecked, current budget | Wake p95 (us) | Wake p99 (us) | Failed checks, current budget |
|---|---|---|---|---|---|---|---|---|
| clean-20261214T054050Z-ceccd5 | clean | sleep | PASS (p95 budget) | PASS | PASS | 46.8 | 126.5 | - |
| clean-20261214T054056Z-3e1d31 | clean | sleep | PASS (p95 budget) | PASS | PASS | 47.7 | 129.1 | - |
| clean-20261214T054102Z-4f1658 | clean | sleep | PASS (p95 budget) | PASS | PASS | 47.5 | 119.8 | - |
| clean-20261214T054108Z-dac470 | clean | sleep | PASS (p95 budget) | PASS | PASS | 48.7 | 129.0 | - |
| clean-20261214T054114Z-a0e375 | clean | sleep | PASS (p95 budget) | FAIL | PASS | 53.1 | 480.4 | - |
| hog-20261214T054120Z-dbe75e | hog | sleep | FAIL (p95 budget) | FAIL | FAIL | 452.6 | 517.8 | wake_latency_p95_us |
| hog-20261214T054126Z-1f5145 | hog | sleep | FAIL (p95 budget) | FAIL | FAIL | 450.8 | 496.6 | wake_latency_p95_us |
| hog-20261214T054132Z-eeacf6 | hog | sleep | FAIL (p95 budget) | FAIL | FAIL | 453.5 | 535.7 | wake_latency_p95_us |
| hog-20261214T054139Z-4bdfb0 | hog | sleep | FAIL (p95 budget) | FAIL | FAIL | 453.3 | 513.8 | wake_latency_p95_us |
| hog-20261214T054145Z-0052a8 | hog | sleep | FAIL (p95 budget) | FAIL | FAIL | 451.6 | 506.8 | wake_latency_p95_us |
| inversion-20261214T054151Z-e11a86 | inversion | sleep | FAIL (p95 budget) | FAIL | FAIL | 118.0 | 134.6 | elapsed_p99_us, mutex_block_max_us, priority_inversion_max_us, unboosted_blocks_max |
| inversion-20261214T054157Z-b7ca7d | inversion | sleep | FAIL (p95 budget) | FAIL | FAIL | 52.4 | 144.0 | elapsed_p99_us, mutex_block_max_us, priority_inversion_max_us, unboosted_blocks_max |
| inversion-20261214T054203Z-032959 | inversion | sleep | FAIL (p95 budget) | FAIL | FAIL | 49.7 | 113.9 | elapsed_p99_us, mutex_block_max_us, priority_inversion_max_us, unboosted_blocks_max |
| inversion-20261214T054209Z-6869cd | inversion | sleep | FAIL (p95 budget) | FAIL | FAIL | 52.6 | 282.4 | mutex_block_max_us, priority_inversion_max_us, unboosted_blocks_max |
| inversion-20261214T054215Z-1f68b3 | inversion | sleep | FAIL (p95 budget) | FAIL | FAIL | 50.0 | 146.8 | elapsed_p99_us, mutex_block_max_us, priority_inversion_max_us, unboosted_blocks_max |
| recovery-20261214T054222Z-e0db85 | recovery | sleep | PASS (p95 budget) | PASS | PASS | 49.4 | 131.0 | - |
| recovery-20261214T054228Z-3ced1f | recovery | sleep | PASS (p95 budget) | FAIL | PASS | 52.1 | 350.9 | - |
| recovery-20261214T054234Z-d0620f | recovery | sleep | PASS (p95 budget) | PASS | PASS | 53.1 | 159.7 | - |
| recovery-20261214T054240Z-842e1f | recovery | sleep | PASS (p95 budget) | PASS | PASS | 51.6 | 141.0 | - |
| recovery-20261214T054246Z-bc870f | recovery | sleep | PASS (p95 budget) | PASS | PASS | 50.3 | 128.1 | - |

## Other committed traces (5)

These traces are committed but are not part of the sets above, so they are not counted in the totals. The timer captures are rtbench runs made with the periodic timer clock, not with nanosleep.

| Trace | Mode | Rechecked, p99 budget | Rechecked, current budget | What it is |
|---|---|---|---|---|
| runs/inversion-20261214T034111Z-c79eb8 | inversion | FAIL | FAIL | earlier `kevgate run` capture, kept in `runs/` |
| traces/timer-experiment/deadline-profile-attempt/recovery-20261214T042911Z-961b0c | recovery | INVALID INPUT | INVALID INPUT | timer capture run by hand over ssh |
| traces/timer-experiment/deadline-profile-attempt/recovery-20261214T042959Z-8caf4c | recovery | INVALID | INVALID | timer capture run by hand over ssh |
| traces/timer-experiment/deadline-profile-attempt/recovery-20261214T043010Z-12856d | recovery | INVALID | INVALID | timer capture run by hand over ssh |
| traces/timer-experiment/deadline-profile-attempt/recovery-20261214T043021Z-5eed0b | recovery | INVALID | INVALID | timer capture run by hand over ssh |

## Totals: captures giving the expected result

| Set | Budget | clean | hog | inversion | recovery | Total |
|---|---|---|---|---|---|---|
| Development captures | p99 (old) | 10 of 10 | 10 of 10 | 10 of 10 | 10 of 10 | 40 of 40 |
| Development captures | current | 10 of 10 | 10 of 10 | 10 of 10 | 10 of 10 | 40 of 40 |
| Fresh validation captures | p99 (old) | 5 of 5 | 5 of 5 | 5 of 5 | 5 of 5 | 20 of 20 |
| Fresh validation captures | current | 5 of 5 | 5 of 5 | 5 of 5 | 5 of 5 | 20 of 20 |
| Timer experiment, sleep mode | p99 (old) | 1 of 3 | - | 3 of 3 | 2 of 3 | 6 of 9 |
| Timer experiment, sleep mode | current | 3 of 3 | - | 3 of 3 | 3 of 3 | 9 of 9 |
| Timer experiment, periodic timer | p99 (old) | 3 of 3 | - | 0 of 3 | 0 of 3 | 3 of 9 |
| Timer experiment, periodic timer | current | 3 of 3 | - | 0 of 3 | 0 of 3 | 3 of 9 |
| Strict deadline profile runs | p99 (old) | 5 of 6 | - | 6 of 6 | 4 of 6 | 15 of 18 |
| Strict deadline profile runs | current | 6 of 6 | - | 6 of 6 | 5 of 6 | 17 of 18 |
| New validation captures (p95 budget) | p99 (old) | 4 of 5 | 5 of 5 | 5 of 5 | 4 of 5 | 18 of 20 |
| New validation captures (p95 budget) | current | 5 of 5 | 5 of 5 | 5 of 5 | 5 of 5 | 20 of 20 |

Capture-step errors with no trace: 21.

## Captured run files and the name change

Commit feb6e4c changed 154 captured run files: 77 HTML reports and 77 manifest.json files. In the HTML reports only the author name text changed. In the manifests the only other change is the sha256 recorded for those HTML reports, which was updated so each manifest still matches its report. No trace or event data changed: every .kev.gz and .txt.gz file is byte-identical to 83c9187, and `python3 tools/check_trace_data.py 83c9187` checks this in CI. The `git_commit`, budget and source hashes in the manifests still name the commit that made each capture (aabb62f for the new validation set, earlier commits for older runs), not feb6e4c or later commits.

