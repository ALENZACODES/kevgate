# Strict deadline profile results

Budget: `budgets/deadline.toml`, a separate profile based on the earlier regression budget (it keeps `wake_latency_p99_us = 250`), plus `deadline_us = 1000`, `deadline_misses_max = 0` and `completion_misses_max = 0`. It is optional. The regression budget `budgets/rtbench.toml` does not limit late starts or completion misses.

A start miss is a cycle whose start lateness is at least 1000 us. A completion miss is a cycle whose end marker is more than 1000 us after the intended release (start marker minus start lateness). The max overrun is how far the latest completion went past 1000 us.

## Committed traces

| Trace | Result | Start misses | Completion misses | Response p99 (us) | Response max (us) | Max overrun (us) |
|---|---|---|---|---|---|---|
| `traces/clean.txt` | FAIL | 61 | 93 | 1533.2 | 4844.6 | 3844.6 |
| `traces/hog.txt` | FAIL | 984 | 1029 | 2156.6 | 2930.7 | 1930.7 |
| `traces/inversion.txt` | FAIL | 475 | 527 | 2283.2 | 2796.5 | 1796.5 |
| `traces/wide-clean.txt` | FAIL | 870 | 1039 | 2777.7 | 8657.7 | 7657.7 |
| `traces/wide-hog.txt` | FAIL | 29 | 61 | 1230.0 | 2061.6 | 1061.6 |
| `traces/wide-inversion.txt` | FAIL | 821 | 1091 | 2644.2 | 13515.9 | 12515.9 |
| `traces/wide-recovery.txt` | FAIL | 351 | 419 | 2073.8 | 2467.6 | 1467.6 |

## Repeated runs

| Run | Result | Start misses | Completion misses | Max overrun (us) |
|---|---|---|---|---|
| `r3_clean_1` | FAIL | 125 | 218 | 1122.6 |
| `r3_clean_2` | FAIL | 32 | 58 | 3521.5 |
| `r3_clean_3` | FAIL | 57 | 86 | 2845.5 |
| `r3_clean_4` | FAIL | 10 | 15 | 1667.5 |
| `r3_clean_5` | FAIL | 86 | 153 | 578.4 |
| `r3_clean_6` | FAIL | 590 | 606 | 2286.7 |
| `r3_clean_7` | FAIL | 162 | 239 | 1076.5 |
| `r3_clean_8` | FAIL | 420 | 728 | 1183.5 |
| `r3_clean_9` | FAIL | 1012 | 1027 | 3203.4 |
| `r3_clean_10` | FAIL | 85 | 129 | 1111.5 |
| `r3_hog_1` | FAIL | 181 | 454 | 974.6 |
| `r3_hog_2` | FAIL | 176 | 440 | 8996.6 |
| `r3_hog_3` | FAIL | 374 | 507 | 2474.6 |
| `r3_hog_4` | FAIL | 487 | 579 | 1253.5 |
| `r3_hog_5` | FAIL | 51 | 100 | 679.4 |
| `r3_hog_6` | FAIL | 77 | 136 | 1169.7 |
| `r3_hog_7` | FAIL | 14 | 31 | 950.5 |
| `r3_hog_8` | FAIL | 477 | 571 | 1968.5 |
| `r3_hog_9` | FAIL | 522 | 617 | 13793.7 |
| `r3_hog_10` | FAIL | 156 | 430 | 1261.5 |
| `r3_inversion_1` | FAIL | 698 | 776 | 1575.5 |
| `r3_inversion_2` | FAIL | 434 | 486 | 1544.6 |
| `r3_inversion_3` | FAIL | 821 | 1071 | 2612.5 |
| `r3_inversion_4` | FAIL | 797 | 891 | 2070.8 |
| `r3_inversion_5` | FAIL | 744 | 1038 | 1844.4 |
| `r3_inversion_6` | FAIL | 777 | 929 | 1824.6 |
| `r3_inversion_7` | FAIL | 677 | 748 | 1627.4 |
| `r3_inversion_8` | FAIL | 461 | 562 | 1643.2 |
| `r3_inversion_9` | FAIL | 999 | 1083 | 2579.5 |
| `r3_inversion_10` | FAIL | 778 | 887 | 3849.6 |
| `r3_recovery_1` | FAIL | 742 | 1061 | 2079.5 |
| `r3_recovery_2` | FAIL | 349 | 427 | 2576.5 |
| `r3_recovery_3` | FAIL | 364 | 435 | 2420.6 |
| `r3_recovery_4` | FAIL | 697 | 779 | 1697.6 |
| `r3_recovery_5` | FAIL | 579 | 703 | 2129.7 |
| `r3_recovery_6` | FAIL | 375 | 458 | 1723.6 |
| `r3_recovery_7` | FAIL | 673 | 740 | 1723.6 |
| `r3_recovery_8` | FAIL | 724 | 785 | 1785.6 |
| `r3_recovery_9` | FAIL | 1047 | 1093 | 2294.6 |
| `r3_recovery_10` | FAIL | 649 | 721 | 2279.6 |

Every trace fails the strict profile, clean runs included: clean 10 of 10 FAIL, hog 10 of 10 FAIL, inversion 10 of 10 FAIL, recovery 10 of 10 FAIL. On this VM cycles start and finish late even without a seeded fault (see `traces/CALIBRATION.md`).
