# Fresh validation captures with `kevgate run`

The verdict policy and `budgets/rtbench.toml` were frozen in commit 7bc6b9f before these captures. Every attempt is kept, including the failed ones.

Command on the Windows host, for each mode, five times: `py -m kevgate run --target kevgate --fault MODE --budget budgets/rtbench.toml --out runs/validation --burn-us 2000` (MODE is none, hog, inversion or recovery). Traces are stored gzipped; the manifest hashes are of the uncompressed files, so decompress before comparing.

## Attempts that failed before any capture

The first attempt and the next 20 attempts (5 per mode) failed at the capture step: `capture.sh` exited with status 1. The first attempt printed `./capture.sh[13]: set: -: unknown option`, which is what a CRLF line ending does. Two problems came together. The Windows checkout had converted `capture.sh` to CRLF line endings, and a line added for the timer option, `TARG=""; [ "$TIMER" = timer ] && TARG="-T timer"`, returned status 1 under `set -e` when the timer mode was sleep. `.gitattributes` now keeps shell scripts LF, and the line is an `if`. These 21 attempts produced no trace. They are kept here with their manifests.

| Attempt | Fault | Result | Cleanup |
|---|---|---|---|
| inversion-20261214T042426Z-81cd99 | inversion | ERROR, capture step exit 1 | removed |
| clean-20261214T042445Z-0d675f | none | ERROR, capture step exit 1 | removed |
| clean-20261214T042447Z-fd0eb6 | none | ERROR, capture step exit 1 | removed |
| clean-20261214T042450Z-5ecc98 | none | ERROR, capture step exit 1 | removed |
| clean-20261214T042453Z-5d5df1 | none | ERROR, capture step exit 1 | removed |
| clean-20261214T042455Z-2f0b89 | none | ERROR, capture step exit 1 | removed |
| hog-20261214T042458Z-49aca3 | hog | ERROR, capture step exit 1 | removed |
| hog-20261214T042501Z-e63ad2 | hog | ERROR, capture step exit 1 | removed |
| hog-20261214T042503Z-6405d3 | hog | ERROR, capture step exit 1 | removed |
| hog-20261214T042506Z-6ac60e | hog | ERROR, capture step exit 1 | removed |
| hog-20261214T042508Z-f15fca | hog | ERROR, capture step exit 1 | removed |
| inversion-20261214T042511Z-05d4df | inversion | ERROR, capture step exit 1 | removed |
| inversion-20261214T042514Z-c09eec | inversion | ERROR, capture step exit 1 | removed |
| inversion-20261214T042516Z-8e6a5f | inversion | ERROR, capture step exit 1 | removed |
| inversion-20261214T042519Z-ae7dcd | inversion | ERROR, capture step exit 1 | removed |
| inversion-20261214T042522Z-1485b5 | inversion | ERROR, capture step exit 1 | removed |
| recovery-20261214T042524Z-725d4c | recovery | ERROR, capture step exit 1 | removed |
| recovery-20261214T042527Z-de5eb5 | recovery | ERROR, capture step exit 1 | removed |
| recovery-20261214T042529Z-5249af | recovery | ERROR, capture step exit 1 | removed |
| recovery-20261214T042532Z-625d88 | recovery | ERROR, capture step exit 1 | removed |
| recovery-20261214T042535Z-ef9a24 | recovery | ERROR, capture step exit 1 | removed |

## Fresh captures


| Mode | Runs | PASS | FAIL | INVALID | Expected |
|---|---|---|---|---|---|
| clean | 5 | 5 | 0 | 0 | PASS |
| hog | 5 | 0 | 5 | 0 | FAIL |
| inversion | 5 | 0 | 5 | 0 | FAIL |
| recovery | 5 | 5 | 0 | 0 | PASS |

Every fresh capture gave the expected result under the frozen p99 budget. These 20 captures were taken after the policy was frozen, unlike the 40 development captures in `traces/MATRIX.md`.

| Run | Mode | Result | Failed checks | Longest priority inversion (us) | Priority inversion blocks | Cycles started without sleeping | Cleanup |
|---|---|---|---|---|---|---|---|
| clean-20261214T042614Z-d7a6c8 | clean | PASS | - | 0.0 | 0 | 103 | removed |
| clean-20261214T042620Z-985e2a | clean | PASS | - | 0.0 | 0 | 40 | removed |
| clean-20261214T042626Z-0383aa | clean | PASS | - | 0.0 | 0 | 21 | removed |
| clean-20261214T042632Z-0a0803 | clean | PASS | - | 0.0 | 0 | 218 | removed |
| clean-20261214T042638Z-412001 | clean | PASS | - | 0.0 | 0 | 1385 | removed |
| hog-20261214T042644Z-48f2e0 | hog | FAIL | wake_latency_p99_us | 0.0 | 0 | 1781 | removed |
| hog-20261214T042650Z-a0690a | hog | FAIL | wake_latency_p99_us | 0.0 | 0 | 1249 | removed |
| hog-20261214T042656Z-846bd7 | hog | FAIL | wake_latency_p99_us | 0.0 | 0 | 1996 | removed |
| hog-20261214T042703Z-ac8ba3 | hog | FAIL | wake_latency_p99_us | 0.0 | 0 | 1523 | removed |
| hog-20261214T042709Z-554b51 | hog | FAIL | wake_latency_p99_us | 0.0 | 0 | 68 | removed |
| inversion-20261214T042715Z-bbe8a3 | inversion | FAIL | elapsed_p99_us, mutex_block_max_us, priority_inversion_max_us, unboosted_blocks_max | 1236.2 | 40 | 1401 | removed |
| inversion-20261214T042721Z-c78ade | inversion | FAIL | wake_latency_p99_us, mutex_block_max_us, priority_inversion_max_us, unboosted_blocks_max | 916.8 | 22 | 1655 | removed |
| inversion-20261214T042727Z-345698 | inversion | FAIL | elapsed_p99_us, mutex_block_max_us, priority_inversion_max_us, unboosted_blocks_max | 1403.8 | 55 | 960 | removed |
| inversion-20261214T042733Z-a0a90f | inversion | FAIL | elapsed_p99_us, mutex_block_max_us, priority_inversion_max_us, unboosted_blocks_max | 941.8 | 37 | 1367 | removed |
| inversion-20261214T042739Z-971b02 | inversion | FAIL | elapsed_p99_us, mutex_block_max_us, priority_inversion_max_us, unboosted_blocks_max | 936.2 | 54 | 882 | removed |
| recovery-20261214T042745Z-3d92f7 | recovery | PASS | - | 0.0 | 0 | 1007 | removed |
| recovery-20261214T042752Z-63c7e6 | recovery | PASS | - | 0.0 | 0 | 913 | removed |
| recovery-20261214T042758Z-759fc9 | recovery | PASS | - | 0.0 | 0 | 1140 | removed |
| recovery-20261214T042804Z-e9d747 | recovery | PASS | - | 0.0 | 0 | 1065 | removed |
| recovery-20261214T042810Z-fb8f5d | recovery | PASS | - | 0.0 | 0 | 1033 | removed |

## What came after this set

Three minutes after the last run above, the timer experiment (`traces/timer-experiment/TIMER.md`) took nine more sleep-mode captures with the same command, commit and budget. Two of the three clean runs and one of the three recovery runs FAILED on `wake_latency_p99_us` (269.8, 268.1 and 305.2 us against 250). Counting them, the frozen p99 budget gave the expected result in 6 of 8 clean and 7 of 8 recovery sleep-mode captures after the freeze. The strict deadline profile attempt (`traces/timer-experiment/deadline-profile-attempt/`) added six more sleep-mode captures each for clean and recovery. With those, the frozen p99 budget gave the expected result in 11 of 14 clean and 11 of 14 recovery captures. The regression budget was then changed to `wake_latency_p95_us = 250`. That change was made after seeing these failures. `traces/RESULTS.md` lists every committed trace under both budgets.

## Manifest notes

- 20 of these 20 successful manifests, and 20 of the 21 failed attempts' manifests, record `"git_dirty": true`. The runner counted untracked files, and each run creates its own output folder under `runs/`, so the folder of the run itself made the tree look dirty. The flag did not record which files, if any, were modified. The runner now ignores untracked files, records the modified tracked files, and reads the state before it creates its output.
- These manifests record budget sha256 `9310f3f5…`, while `traces/MATRIX.md` recorded `b7fe84a1…` for the same budget at that commit. The first is the file with Windows CRLF line endings on the host that ran `kevgate run`; the second is the LF file. `.gitattributes` now checks out every text file with LF endings.
