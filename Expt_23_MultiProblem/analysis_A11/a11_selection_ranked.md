# A11 tuning selection (A11-P2)

Generated 2026-10-05 16:05:06 IST by `src/select_a11.py`. Final confirmatory streams are **NOT launched** by this script.

Selection rule (DESIGN.md Amendment A11 (3.4); draft defaults, author changed none): configuration score = mean over 2 seeds (2700, 2701) x 2 variants (std, hard) of the 20,000-episode DEV score (S1/free on dev indices 50-149, 2 reps). Highest score wins; ties to the lower index; no human override; one pooled configuration per arm.

Configs file: `a11_configs.json` SHA-256 `b776de1b712119f46fa326b4cc8b20e819595c43877400467734aa24eb104def`. Assignment: `a11_assignment.json` SHA-256 `1fae28e7531efcbff61859cf9a28d0f54e508c111bf533942bfe23522e524382`.

Sanity: 128/128 unique jobs present; 0 missing; 0 placeholder files skipped (i7 JOB_MOVES placeholders).


## Ranked table: T_cal (controller ON, theta)

| rank | idx | mean dev@20k | SD (4 streams) | min | max | vs incumbent | machine(s) | source folder(s) |
|-|-|-|-|-|-|-|-|-|
| 1 | 05 | 0.7776 | 0.0439 | 0.7200 | 0.8147 | +0.0347 | i7Win11B | results_A11_tune_i7_import\streams |
| 2 | 04 | 0.7776 | 0.0135 | 0.7609 | 0.7930 | +0.0347 | i9Win10 | results_A11_tune_i9\streams |
| 3 | 14 | 0.7613 | 0.0515 | 0.7103 | 0.8079 | +0.0185 | i9Win10 | results_A11_tune_i9\streams |
| 4 | 01 | 0.7570 | 0.0289 | 0.7297 | 0.7868 | +0.0141 | i7Win11B | results_A11_tune_i7_import\streams |
| 5 | 06 | 0.7554 | 0.0315 | 0.7261 | 0.7862 | +0.0125 | i9Win10 | results_A11_tune_i9\streams |
| 6 | 13 | 0.7517 | 0.0315 | 0.7079 | 0.7791 | +0.0089 | i7Win11B, i9Win10 | results_A11_tune_i7_import\streams, results_A11_tune_i9_takeover\streams |
| 7 | 15 | 0.7479 | 0.0407 | 0.7103 | 0.7911 | +0.0050 | i7Win11B, i9Win10 | results_A11_tune_i7_import\streams, results_A11_tune_i9_takeover\streams |
| 8 | 09 | 0.7459 | 0.0346 | 0.7144 | 0.7771 | +0.0031 | i7Win11B, i9Win10 | results_A11_tune_i7_import\streams, results_A11_tune_i9_takeover\streams |
| 9 | 08 | 0.7454 | 0.0359 | 0.7140 | 0.7777 | +0.0026 | i9Win10 | results_A11_tune_i9\streams |
| 10 | 07 | 0.7450 | 0.0381 | 0.7101 | 0.7809 | +0.0021 | i7Win11B, i9Win10 | results_A11_tune_i7_import\streams, results_A11_tune_i9_takeover\streams |
| 11 | 10 | 0.7440 | 0.0371 | 0.7085 | 0.7774 | +0.0011 | i9Win10 | results_A11_tune_i9\streams |
| 12 | 02 | 0.7429 | 0.0342 | 0.7132 | 0.7765 | +0.0001 | i9Win10 | results_A11_tune_i9\streams |
| 13 | 00 * | 0.7428 | 0.0390 | 0.7086 | 0.7815 | +0.0000 | i9Win10 | results_A11_tune_i9\streams |
| 14 | 11 | 0.7423 | 0.0334 | 0.7104 | 0.7735 | -0.0006 | i7Win11B, i9Win10 | results_A11_tune_i7_import\streams, results_A11_tune_i9_takeover\streams |
| 15 | 03 | 0.7422 | 0.0345 | 0.7120 | 0.7749 | -0.0007 | i7Win11B | results_A11_tune_i7_import\streams |
| 16 | 12 | 0.7411 | 0.0365 | 0.7079 | 0.7744 | -0.0017 | i9Win10 | results_A11_tune_i9\streams |

Per-stream scores (std/2700, std/2701, hard/2700, hard/2701) for each idx, in rank order:

* idx 05 (rank 1): 0.8087 / 0.8147 / 0.7200 / 0.7668
* idx 04 (rank 2): 0.7930 / 0.7821 / 0.7742 / 0.7609
* idx 14 (rank 3): 0.8079 / 0.8035 / 0.7103 / 0.7236
* idx 01 (rank 4): 0.7765 / 0.7868 / 0.7297 / 0.7349
* idx 06 (rank 5): 0.7788 / 0.7862 / 0.7261 / 0.7304
* idx 13 (rank 6): 0.7692 / 0.7791 / 0.7079 / 0.7507
* idx 15 (rank 7): 0.7739 / 0.7911 / 0.7103 / 0.7162
* idx 09 (rank 8): 0.7746 / 0.7771 / 0.7175 / 0.7144
* idx 08 (rank 9): 0.7777 / 0.7753 / 0.7146 / 0.7140
* idx 07 (rank 10): 0.7749 / 0.7809 / 0.7141 / 0.7101
* idx 10 (rank 11): 0.7747 / 0.7774 / 0.7085 / 0.7154
* idx 02 (rank 12): 0.7765 / 0.7682 / 0.7137 / 0.7132
* idx 00 (rank 13): 0.7714 / 0.7815 / 0.7086 / 0.7099
* idx 11 (rank 14): 0.7735 / 0.7687 / 0.7104 / 0.7166
* idx 03 (rank 15): 0.7749 / 0.7691 / 0.7120 / 0.7128
* idx 12 (rank 16): 0.7744 / 0.7709 / 0.7112 / 0.7079


## Ranked table: T_off / F_off_tuned (controller OFF, fixed schedule phi)

| rank | idx | mean dev@20k | SD (4 streams) | min | max | vs incumbent | machine(s) | source folder(s) |
|-|-|-|-|-|-|-|-|-|
| 1 | 00 * | 0.8047 | 0.0251 | 0.7794 | 0.8303 | +0.0000 | i9Win10 | results_A11_tune_i9\streams |
| 2 | 13 | 0.7999 | 0.0277 | 0.7715 | 0.8246 | -0.0048 | i9Win10 | results_A11_tune_i9\streams |
| 3 | 08 | 0.7874 | 0.0177 | 0.7695 | 0.8035 | -0.0173 | i7Win11B, i9Win10 | results_A11_tune_i7_import\streams, results_A11_tune_i9_takeover\streams |
| 4 | 01 | 0.7864 | 0.0246 | 0.7573 | 0.8097 | -0.0184 | i9Win10 | results_A11_tune_i9\streams |
| 5 | 09 | 0.7855 | 0.0181 | 0.7675 | 0.8028 | -0.0192 | i9Win10 | results_A11_tune_i9\streams |
| 6 | 04 | 0.7790 | 0.0130 | 0.7652 | 0.7911 | -0.0257 | i7Win11B | results_A11_tune_i7_import\streams |
| 7 | 11 | 0.7653 | 0.0229 | 0.7437 | 0.7876 | -0.0394 | i9Win10 | results_A11_tune_i9\streams |
| 8 | 10 | 0.7648 | 0.0299 | 0.7287 | 0.7896 | -0.0399 | i7Win11B, i9Win10 | results_A11_tune_i7_import\streams, results_A11_tune_i9_takeover\streams |
| 9 | 07 | 0.7644 | 0.0189 | 0.7475 | 0.7811 | -0.0404 | i9Win10 | results_A11_tune_i9\streams |
| 10 | 14 | 0.7597 | 0.0302 | 0.7292 | 0.7859 | -0.0450 | i7Win11B, i9Win10 | results_A11_tune_i7_import\streams, results_A11_tune_i9_takeover\streams |
| 11 | 15 | 0.7508 | 0.0335 | 0.7179 | 0.7815 | -0.0539 | i7Win11B, i9Win10 | results_A11_tune_i7_import\streams, results_A11_tune_i9_takeover\streams |
| 12 | 02 | 0.7450 | 0.0370 | 0.7103 | 0.7778 | -0.0597 | i7Win11B | results_A11_tune_i7_import\streams |
| 13 | 05 | 0.7436 | 0.0329 | 0.7116 | 0.7724 | -0.0611 | i9Win10 | results_A11_tune_i9\streams |
| 14 | 06 | 0.7412 | 0.0360 | 0.7058 | 0.7737 | -0.0635 | i7Win11B, i9Win10 | results_A11_tune_i7_import\streams, results_A11_tune_i9_takeover\streams |
| 15 | 03 | 0.7383 | 0.0383 | 0.7043 | 0.7731 | -0.0664 | i9Win10 | results_A11_tune_i9\streams |
| 16 | 12 | 0.7371 | 0.0389 | 0.6971 | 0.7730 | -0.0676 | i7Win11B, i9Win10 | results_A11_tune_i7_import\streams, results_A11_tune_i9_takeover\streams |

Per-stream scores (std/2700, std/2701, hard/2700, hard/2701) for each idx, in rank order:

* idx 00 (rank 1): 0.8218 / 0.8303 / 0.7874 / 0.7794
* idx 13 (rank 2): 0.8226 / 0.8246 / 0.7808 / 0.7715
* idx 08 (rank 3): 0.8035 / 0.8017 / 0.7750 / 0.7695
* idx 01 (rank 4): 0.8036 / 0.8097 / 0.7749 / 0.7573
* idx 09 (rank 5): 0.7992 / 0.8028 / 0.7726 / 0.7675
* idx 04 (rank 6): 0.7911 / 0.7890 / 0.7707 / 0.7652
* idx 11 (rank 7): 0.7824 / 0.7876 / 0.7477 / 0.7437
* idx 10 (rank 8): 0.7896 / 0.7891 / 0.7520 / 0.7287
* idx 07 (rank 9): 0.7804 / 0.7811 / 0.7484 / 0.7475
* idx 14 (rank 10): 0.7859 / 0.7854 / 0.7292 / 0.7383
* idx 15 (rank 11): 0.7777 / 0.7815 / 0.7179 / 0.7260
* idx 02 (rank 12): 0.7761 / 0.7778 / 0.7157 / 0.7103
* idx 05 (rank 13): 0.7716 / 0.7724 / 0.7189 / 0.7116
* idx 06 (rank 14): 0.7737 / 0.7708 / 0.7145 / 0.7058
* idx 03 (rank 15): 0.7731 / 0.7698 / 0.7062 / 0.7043
* idx 12 (rank 16): 0.7730 / 0.7678 / 0.7104 / 0.6971


## Winners

### theta_cal (F_cal)

* **Selected idx: 05** (rank 1). Incumbent: no.
* Mean dev@20k: **0.777566** (SD 0.0439 over 4 streams; range 0.7200-0.8147).
* Per-stream: std/2700=0.8087, std/2701=0.8147, hard/2700=0.7200, hard/2701=0.7668
* Full knobs: `stag_gain=0.0903, improve_gain=0.1130, probe_good=69.8965, move_scale=1.1951, loss_rise=1.2704, loss_fall=0.7303, forget_ratio=2.3269, surprise_ratio=1.2973`
* Machines: i7Win11B. Sources: results_A11_tune_i7_import\streams.
* Runner-up: idx 04, mean 0.777560 (delta vs winner -0.0000).
* vs incumbent (idx 00, mean 0.742847): +0.0347.

### phi_off (F_off_tuned)

* **Selected idx: 00** (rank 1). Incumbent: YES - no improvement within the budget.
* Mean dev@20k: **0.804726** (SD 0.0251 over 4 streams; range 0.7794-0.8303).
* Per-stream: std/2700=0.8218, std/2701=0.8303, hard/2700=0.7874, hard/2701=0.7794
* Full knobs: `tau_start=2.0000, tau_end=0.2500, eps_start=0.1000, eps_end=0.0100, anneal_len=5000, lr=0.001, dream=0.5000, sleep_every=200, stm=1000`
* Machines: i9Win10. Sources: results_A11_tune_i9\streams.
* Runner-up: idx 13, mean 0.799883 (delta vs winner -0.0048).
* vs incumbent (idx 00, mean 0.804726): +0.0000.


## JOB_MOVES

```
2026-10-05 13:33:09 IST: 22 not-yet-started i7 hard jobs moved to i9Win10 (timing; DESIGN.md allows moving not-yet-started jobs, log in A11-P2 selection note). Placeholder JSON files (placeholder=true) written here so this runner skips them; real results produced on i9 in results_A11_tune_i9_takeover. Jobs: off:06:hard:2700, off:06:hard:2701, cal:07:hard:2700, cal:07:hard:2701, off:08:hard:2700, off:08:hard:2701, cal:09:hard:2700, cal:09:hard:2701, off:10:hard:2700, off:10:hard:2701, cal:11:hard:2700, cal:11:hard:2701, off:12:hard:2700, off:12:hard:2701, cal:13:hard:2700, cal:13:hard:2701, off:14:hard:2700, off:14:hard:2701, cal:15:hard:2700, cal:15:hard:2701, off:15:hard:2700, off:15:hard:2701
```

Placeholders skipped by this script: 0 files under `results_A11_tune_i7_import/streams` (real results taken from `results_A11_tune_i9_takeover/streams`).


## Optimistic bias (stated in advance)

Best-of-16 on a noisy score (2 seeds x 2 variants) is optimistically biased (winner's curse). DESIGN.md (3.4) flagged this; the fresh test split of the confirmatory phase exists to expose it. The selected configs' fresh-test values will be reported alongside their (optimistic) dev scores. Machine is confounded with configuration by design (not estimable).


## Final runs

**NOT LAUNCHED.** This note only records the selection. The confirmatory phase (fresh test split, seeds 2600-2607, arms F_cal / F_off_tuned / F_on / F_off / N) needs a separate go-ahead and a separately stamped launch time (A11-F0 / A11-P3).

## Near-tie note (cal)

cal idx 05 (winner) and idx 04 (runner-up) differ by only 6.3e-6 in mean DEV score (0.77756584 vs 0.77755951). Under the pre-specified rule (highest mean; ties to lower index) idx 05 wins because its mean is strictly higher; had the means been equal, idx 04 would have won. With only 4 noisy stream scores this gap is far smaller than the stream-level SD (~0.01-0.04) and should be treated as effectively a coin flip. Both configs beat the cal incumbent (idx 00, mean 0.7428) by about +0.035. The confirmatory fresh-test contrast will decide whether either helps.

## Placeholder clarification

JOB_MOVES.txt records 22 not-yet-started i7 hard jobs moved to the i9 (results in `results_A11_tune_i9_takeover`). The `results_A11_tune_i7_import/streams` folder as collected on the i9 contains 42 real completed i7 streams and 0 placeholder files (placeholders either stayed on the i7 or were not copied). Selection used: 64 (i9) + 22 (takeover) + 42 (i7 import) = 128 unique real streams.
