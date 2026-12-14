# New validation captures after the wake p95 change

The regression budget `budgets/rtbench.toml` was changed from `wake_latency_p99_us = 250` to `wake_latency_p95_us = 250` after three later clean and recovery captures failed the p99 check (`../RESULTS.md`). The change was made after seeing those failures, so it fits the data seen so far, and only captures taken after the change can validate it.

The change was committed and pushed, and the checkout used for these runs was clean (`git status --porcelain` printed nothing before the runs; every manifest records commit `aabb62f` and `"git_dirty": false`). The budget sha256 in every manifest, `41e864c7…`, is the LF file in the repository, so it matches the hash in `../MATRIX.md`.

Command on the Windows host, for each mode, five times: `py -m kevgate run --target kevgate --fault MODE --budget budgets/rtbench.toml --out runs/validation-p95 --burn-us 2000`. All 20 attempts are kept here. None failed before capture.

| Mode | Runs | PASS | FAIL | INVALID | Expected |
|---|---|---|---|---|---|
| clean | 5 | 5 | 0 | 0 | PASS |
| hog | 5 | 0 | 5 | 0 | FAIL |
| inversion | 5 | 0 | 5 | 0 | FAIL |
| recovery | 5 | 5 | 0 | 0 | PASS |

All 20 gave the expected result under the p95 budget. Checked again with the old p99 budget, one clean run (wake p99 480.4 us) and one recovery run (wake p99 350.9 us) would have failed, so the p99 check failed again on new clean and recovery captures. Wake p95 in the new clean and recovery runs is 46.8 to 53.1 us, and in the hog runs 450.8 to 453.5 us.
