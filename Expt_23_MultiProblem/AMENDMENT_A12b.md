# AMENDMENT_A12b.md - FINAL (stamped 2026-10-06 13:39 IST; appended to DESIGN.md before launch)

This file = the reconciliation (section 0) + the erratum note + Amendment A12b exactly as appended to DESIGN.md. The unstamped draft is kept as AMENDMENT_A12b_DRAFT.md for provenance. DESIGN.md backup before the append: DESIGN_pre_A12b.md.

## 0. Reconciliation of A10 and A12 (must be read first; it changes the rationale)

**What "replayed" means (code-exact).** In every replay arm the live controller is OFF (`meta=False`) and the arm starts from F_off. Each replayed knob takes the per-variant, per-1,000-episode-block MEAN value that the controller set in the F_on streams: tau/eps through a replaced `run_e_streams.sched` (applied every episode; A10 `F_expl`), lr/dream/sleep_every/stm written by a wrapper around `Meta.end_epoch` at the end of block b-1 for block b (A10 `F_rest`, A12 `F_sleep`, `F_rest3`). Knobs that are not replayed keep the F_off values (fixed anneal for tau/eps: 2.0->0.25 and 0.10->0.01 over 5,000 episodes; H0 constants lr 1e-3, dream 0.5, sleep_every 200, stm 1000; lam 1.0). So a replay arm is **"F_off with the controller's knob X put in"**. A12 realised fidelity was exact (max |realised - table| = 0 in all streams).

**How R is defined.** R_X = mean(F_X - F_on) / mean(F_off - F_on). R_X = 1 means F_X scores like F_off (putting the controller's X into F_off does NO harm); R_X = 0 means F_X scores like F_on (X alone reproduces the WHOLE controller deficit). The share of the gap that knob set X **reproduces (explains)** is therefore **E_X = 1 - R_X = (F_off - F_X) / (F_off - F_on)**.

**Consequence: the A10 operationalisation was inverted relative to its verbal hypothesis.** A10's H_M said the loss is caused by the exploration schedule (tau, eps kept high). If that is true, putting the controller's tau/eps into F_off should REPRODUCE the loss (F_expl near F_on, R_expl near 0, E_expl near 1), while putting the other knobs in should be harmless (R_rest near 1). A10 instead pre-registered C1 "F_expl above the midpoint" (R_expl >= 1/2) and C2 "F_rest below the quarter-point" (R_rest < 1/4), which is the prediction of the OPPOSITE hypothesis. The data:

| experiment (split) | arm (knobs put into F_off) | R std | R hard | E = 1 - R std | E hard |
|---|---|---|---|---|---|
| A10 (old 0-49, seeds 2500-2507, main2300 table) | F_expl (tau, eps) | +0.059 [+0.014, +0.103] | +0.002 [-0.043, +0.042] | 0.94 | 1.00 |
| A10 | F_rest (lr, dream, sleep_every, stm) | +0.807 [+0.740, +0.879] | +0.954 [+0.878, +1.032] | 0.19 | 0.05 |
| A12 (fresh 1000-1049, seeds 2800-2807, a10on2500 table) | F_sleep (sleep_every) | +0.895 [+0.846, +0.947] | +1.011 [+0.966, +1.059] | 0.10 | -0.01 |
| A12 | F_rest3 (lr, dream, stm) | +1.026 [+0.937, +1.121] | +1.026 [+0.983, +1.067] | -0.03 | -0.03 |

Read with the correct orientation, A10 and A12 tell one consistent story: **the controller's exploration schedule alone reproduces essentially all of the F_on deficit (E_expl 0.94 std / 1.00 hard), and none of the rest knobs, alone or together, reproduces more than a small part of it** (all four together 0.19 std / 0.05 hard; sleep_every alone ~0.10 std / ~0 hard; lr+dream+stm ~0). The A12 "recoveries sum to ~2" is therefore NOT an interaction signal: it is what two harmless subsets give (each R ~ 1). It does not call for an F_rest4 (= F_sleep + rest3) interaction arm, because A10 already ran exactly that combination (F_rest) and it was near F_off.

The top-choice agreement agrees: during training the sampled action equals the value-net top choice in 0.10 (std) / 0.15 (hard) of decisions under F_on (A12), versus 0.54-0.64 in F_off, F_sleep and F_rest3. In A10 at 20k it was 0.118 (F_on) and **0.087 (F_expl)** vs 0.708 (F_off) and 0.690 (F_rest) in std; hard 0.163 / **0.143** vs 0.805 / 0.810. Only the arms that carry the controller's tau/eps act far from greedy.

Mechanism in the code: tau stays high because the controller's cooling branch for strong probes needs probe >= PROBE_GOOD = 80, which is never reached, while the stagnation branch re-heats tau by x1.12 every other stagnating epoch. The a10on2500 table gives a block-19 tau of 0.84 (std) / 1.09 (hard) versus 0.25 under the anneal, and eps 0.053 / 0.074 versus 0.01. `h["tau"]` has two channels: acting in training episodes (`play(..., tau, eps)`) and dream continuations in `sleep()` (`play(..., max(h["tau"], 0.3) * 1.5, 0.15, ...)`, i.e. dream tau about 1.3-1.6 under F_on vs 0.45 under F_off).

**The pre-registered verdict labels stand as recorded**: A10 "H_M REFUTED" (as operationalised) and A12 "MIXED". They are correct statements about the contrasts that were pre-registered. What changes is the interpretation: the A10 contrasts tested the reverse of the verbal hypothesis. A12b fixes the orientation and tests the exploration explanation confirmatorily on new seeds. **Proposed erratum text for DESIGN.md (open decision A12b-O1):** "Erratum (A12b, [stamp]): In A10 the operational contrasts C1/C2 were oriented opposite to the verbal hypothesis H_M (a replay arm adds the controller's knobs to F_off, so a causal knob set gives R near 0, not R >= 1/2). The pre-registered verdict 'H_M REFUTED' is retained as a statement about C1/C2; substantively, the A10 data (R_expl 0.06/0.002, R_rest 0.81/0.95) match the prediction of H_M. A12 (H_R) was motivated by the inverted reading; its contrasts and verdict (MIXED) are retained; substantively they show that neither sleep_every nor lr/dream/stm reproduces the deficit."

**Lambda is a dead knob by construction, so an F_lambda arm cannot differ from F_off.** `learner_full.py` never reads `h["lam"]` (it appears only in H0); `meta.py` moves it only in the strong-probe plateau branch (unreachable, probe < 80) and the "loss rising inside sleeps" branch, and A10 recorded 0 lambda events. Replaying it would give a stream bit-identical to F_off. It is dropped and replaced by a pre-launch unit test (section 7).

**What the controller can reach.** The controller acts on the learner only through `agent.h` (tau, eps, lr, lam, dream, sleep_every, stm). Its other action, capacity growth, needs `flags["growth"]`, which is hard-coded False in `FullAgent`. So "all knobs" = tau, eps, lr, dream, sleep_every, stm (lam is never read).


## Erratum note to Amendments A10 and A12 (filed with A12b) - 2026-10-06 13:39 IST (i9 clock)
In A10 the operational contrasts C1/C2 were oriented opposite to the verbal hypothesis H_M. A replay arm adds the controller's knob(s) to F_off, so with R_X = mean(F_X - F_on)/mean(F_off - F_on) a CAUSAL knob set gives R near 0 (the arm reproduces the deficit), not R >= 1/2. The share of the gap reproduced by X is E_X = 1 - R_X. The pre-registered verdict 'H_M REFUTED' is retained as a statement about C1/C2. Substantively, the A10 data (R_expl 0.059 std / 0.002 hard, i.e. E_expl 0.94 / 1.00; R_rest 0.807 / 0.954, i.e. E_rest 0.19 / 0.05; old split, seeds 2500-2507) match the prediction of H_M: the controller's exploration schedule reproduces essentially the whole deficit. A12 (H_R) was motivated by the inverted reading. Its contrasts and verdict (MIXED) are retained; substantively they show that neither sleep_every (E 0.10 std / -0.01 hard) nor lr+dream+stm (E -0.03 / -0.03) reproduces the deficit (fresh split, seeds 2800-2807). 'Recoveries summing to ~2' reflects two harmless subsets, not an interaction. Top-choice agreement (A10 at 20k, std: F_on 0.118, F_expl 0.087, F_off 0.708, F_rest 0.690) agrees. Lambda is never read by learner_full.py (dead knob by construction). Full reconciliation: AMENDMENT_A12b.md section 0. No earlier text, table or result file is changed.
## Amendment A12b - 2026-10-06 13:39 IST (i9 clock; written BEFORE any A12b stream (seeds 2900-2907) was launched) - PRE-SPECIFIED CONFIRMATION AND SPLIT OF THE EXPLORATION CAUSE OF THE CONTROLLER DEFICIT (EXPERIMENT X)

### Status and disclosure
Written AFTER A10, A11 and A12 results. The hypothesis comes from re-reading those results with the correct orientation (erratum note above; AMENDMENT_A12b.md section 0), so it is post hoc. What is pre-specified is the test on NEW seeds 2900-2907 with the fresh test split. Does not change A1-A12 or their code. New files only; `run_e_streams.py` (2EF06B90126A), `meta.py` (645ADFBC9268), `learner_full.py` (5207BAE64E6C), `run_mech.py`, `run_final.py`, `run_a12.py` are not modified.

### Hypothesis H_X
H_X: the F_on deficit is caused by the exploration schedule the controller produces, and within it by the softmax temperature tau rather than by eps. Per variant, with E_X = (F_off - F_X)/(F_off - F_on):
* putting the controller's tau AND eps into F_off reproduces at least half of the gap (E_expl > 1/2);
* putting only its tau in (eps on the F_off anneal) reproduces at least half (E_tau > 1/2);
* putting only its eps in (tau on the F_off anneal) reproduces little, less than a quarter (E_eps < 1/4).
The fractions 1/2 and 1/4 are kept from A10/A12 and are fixed (decision A12b-O4).

### Design
Packing, capped_nat, std and hard, 20,000 episodes, checkpoints 0/1k/2k/5k/10k/20k, A1/A8 evaluation protocol with dual evaluation as A11/A12 (FRESH indices 1000-1049, refs `results/refs_fresh/`, **confirmatory**; OLD 0-49, refs `results/refs/`, sensitivity). Seeds **2900-2907** (8 per variant, paired by seed). Replay table: `replay_tables_a10on2500.json` **unchanged** (SHA-256 e55101ddaf87c5b8f3caef6be17f2fb71d59720759002599e21c682294b30738; A10 F_on 2500-2507, i9). It already contains tau and eps built with the same rule as A12. It is used because it was built on the same machine and code path as the A12 streams, and because the A10 effect was measured with a different table (main2300), so A12b also checks robustness to the table source.

| arm | tau (acting + dream via shared h[tau]) | eps | lr, dream, sleep_every, stm | lam | role |
|---|---|---|---|---|---|
| F_off | fixed anneal (2.0->0.25 over 5k) | fixed anneal (0.10->0.01 over 5k) | H0 | 1.0 | control (A8 F) |
| F_on | live controller | live | live | 1.0 | control (A9 Fon) |
| F_expl | REPLAY table | REPLAY table | H0 | 1.0 | replication of A10 F_expl: new seeds, fresh split, new table |
| F_tau | REPLAY table | fixed anneal | H0 | 1.0 | tau alone |
| F_eps | fixed anneal | REPLAY table | H0 | 1.0 | eps alone |

5 arms x 2 variants x 8 seeds = **80 streams**. All arms use `run_e_streams.run_stream` unchanged. Tau/eps replay is done through a per-arm `sched(i)` (`(table_tau[b] or anneal_tau(i), table_eps[b] or anneal_eps(i))`, b = i // 1000); for meta-off arms `run_stream` writes `h["tau"]`/`h["eps"]` from `sched(i)` every episode. As in A10, the dream-continuation tau follows `h["tau"]` and is part of "tau" (A10 O3). Table blocks 0-1 are tau 2.0 / eps 0.10 (the controller acts from box 2000), so the tau/eps replay arms differ from F_off from episode 1, as A10 F_expl did.

Arms considered and NOT included (reasons in the erratum note above and AMENDMENT_A12b.md section 0; decision A12b-O2):
* F_lambda: bit-identical to F_off by construction (lam never read); replaced by a unit test.
* F_sleep+rest3 (= A10 F_rest on new seeds): A10 already measured it (E 0.19 std / 0.05 hard) and A12's two halves are each near F_off, so the rest knobs cannot be the main source.
* F_all_replay (tau, eps, lr, dream, sleep_every, stm all replayed open-loop): asks "closed loop vs schedule". In A10, open-loop tau/eps replay already came within 0.0036 (std) / 0.0002 (hard) of F_on, so its expected added information is small. The closed-loop question is instead addressed by the secondary equivalence test S1 (F_expl vs F_on). It is the first candidate if the author prefers it to F_eps, or as a 6th arm (about +0.9 h).
* exploration-only re-run: kept, as F_expl (it is the confirmatory core under the corrected reading).

### Contrasts (per variant; paired by seed; d = per-seed difference, n = 8)
* G = F_off - F_on; predicted > 0.
* C_expl = F_expl - (F_on + F_off)/2; predicted < 0 (E_expl > 1/2).
* C_tau = F_tau - (F_on + F_off)/2; predicted < 0 (E_tau > 1/2).
* C_eps = F_eps - (0.25 F_on + 0.75 F_off); predicted > 0 (E_eps < 1/4: F_eps above the three-quarter point, i.e. close to F_off).
Score per stream = mean over the 4 test splits of mean(S1/ref) at 20,000 episodes, FRESH split.

### Statistics and multiplicity
As A9/A10/A12: paired t two-sided, **Holm over the 2 variants within each contrast**; exact Wilcoxon signed-rank and exact sign-flip permutation, each Holm over the 2 variants. "supported" = t-Holm < 0.05 AND perm-Holm < 0.10 AND Wilcoxon-Holm < 0.10 AND predicted sign; "opposite direction" = t-Holm < 0.05 with the wrong sign; "survives paired t only" / "not supported" as A9. Across contrasts: **fixed-sequence gatekeeping G -> C_expl -> C_tau -> C_eps** within each variant. A contrast is claimed only if every contrast before it is "supported" for that variant. Later contrasts are still computed and reported, labelled "not claimable (gate closed)". With Holm within each step, this keeps the family-wise error of the confirmatory claims at 0.05 per variant. (n = 8: the smallest exact two-sided p is 0.0078, or 0.0156 after Holm over 2.)

### Decision rule (per variant, then overall)
* **CONFIRMED** iff G, C_expl, C_tau and C_eps are all supported (exploration causes the deficit, carried by tau).
* **EXPLORATION CONFIRMED, SPLIT OTHER** iff G and C_expl are supported but C_tau or C_eps is not. The report names which one, and whether C_eps is "opposite direction" (eps alone reproduces >= 1/4) or C_tau is "opposite direction" (tau alone reproduces < 1/2).
* **REFUTED** iff G is supported and C_expl is "opposite direction" (the A10 finding does not replicate: tau/eps replay reproduces less than half).
* **MIXED** iff G is supported and none of the above.
* **UNINFORMATIVE** iff G is not supported.
Overall H_X: CONFIRMED iff CONFIRMED in both variants; "exploration confirmed" iff each variant is CONFIRMED or EXPLORATION CONFIRMED, SPLIT OTHER; REFUTED iff REFUTED in both; otherwise MIXED / INCONCLUSIVE. The verdict uses FRESH; OLD is reported as sensitivity, and any disagreement is stated.

### Secondary (pre-specified; reported, not part of the verdict)
* S1 closed loop vs schedule: TOST equivalence of F_expl - F_on within +/-0.010 (the A11 delta): both one-sided t tests, Holm over the 2 variants, < 0.05, AND the 90% percentile bootstrap CI inside +/-0.010.
* S2 additivity: E_tau + E_eps vs E_expl, with joint bootstrap CIs (10,000 resamples of seeds, all arms jointly). E_X and R_X are both reported for continuity with A10/A12.
* S3 top-choice agreement (passive counters, `run_mech.FullAgentDQ`): per-block agreement and mean p_top per arm. Predicted: blocks 10-19 mean agreement <= 0.25 in F_on, F_expl, F_tau and >= 0.45 in F_off, F_eps. Also reported: the within-variant correlation across all 40 streams between blocks 10-19 agreement and the 20k score (descriptive, not causal: agreement and score share a cause).
* S4 near-perfection check (the author's concern about gains only near the ceiling): (a) per arm, the share of problem-instances with S1/ref >= 1.0 and >= 0.98; (b) G and E_expl recomputed within tertiles of a learning-independent difficulty stratifier, the per-problem checkpoint-0 S1/ref, which is identical across arms for a seed (verified in A12: identical ep-0 scores in all arms). If the gap lives mainly in the top tertile / near ref, this is reported as a limitation.
* S5 checkpoint curves (FRESH), sleeps per arm (all non-F_on arms keep sleep_every 200, so 100 sleeps; F_on about 61), replay fidelity (realised tau/eps at each block end equals the table for replayed knobs, else `sched(1000b+999)`; rest knobs = H0), n_meta_events (0 in all non-F_on arms), and the implied dream tau per block.

### Caveats
(i) A mean open-loop schedule tests the schedule level, not per-stream adaptivity (as A10/A12). (ii) Tau acts through two channels (acting and dream continuations). A12b does not separate them; a later split (F_tau_act / F_tau_dream, via a `sleep()` wrapper that sets h["tau"] to the anneal value during dreams, in new code) is reserved as a possible A12c (decision A12b-O3). (iii) eps's replayed range (0.05-0.07 vs 0.01) is small, so the E_eps < 1/4 prediction is a weaker prior than the tau prediction. (iv) n = 8 per variant. (v) Organic-learner rule: A12b is a mechanism experiment (replaying recorded schedules), not a learner change. Any later remedy must come from the learner or controller adapting itself (A11-style recalibration), not from a hand-set tau schedule in the policy.

### Runtime (estimate; i9, 16 workers, below-normal)
MEASURED (A12, dual eval): mean stream runtime about 4,520 s std / 1,730 s hard (F_off/F_sleep/F_rest3; F_on 4,396 / 1,571 averaged over A10+A12). A10 F_expl runtime was about F_off's (4,313 / 1,528 s, single eval). A12's 64 streams took 3 h 30 min (final pass 07:06-10:36 IST). For 80 streams, total work is about 40 x 4,520 + 40 x 1,730 = 250,000 core-s, i.e. at least 4.3 h on 16 workers; longest-first list scheduling gives about 4.4 h. **Expected about 4.4-4.7 h** (ASSUMED: replay arms cost the same as F_off). A 6th arm (96 streams) would take about 5.3-5.5 h. Pre-launch tests take about 15-20 min (slow tests run in parallel).

### Decisions (author approved the draft defaults at 13:19 IST, 2026-10-06: "Go with the defaults, 5 arms")
A12b-O1 erratum filed as its own dated note (above), earlier text and verdicts unchanged; O2 five arms F_off, F_on, F_expl, F_tau, F_eps (no F_all_replay, F_rest4 or F_lambda); O3 tau acting-vs-dream split deferred to a possible A12c; O4 thresholds 1/2 (C_expl, C_tau) and 1/4 (C_eps); O5 directional eps prediction kept (weaker prior); O6 replay table `replay_tables_a10on2500.json` unchanged (SHA-256 e55101dd...b30738, checked by the runner at start); O7 seeds 2900-2907, i9Win10 only, 16 workers, below-normal; O8 S1 equivalence margin +-0.010.

### Pre-launch tests (all run on the i9 before this stamp; none used an A12b seed)
* Existing suites: 34 unit tests passed (test_expt23_core, test_cs23_envs, test_loop_toy, test_matched, test_diag_i9); A10 tests 6/6; A11 tests 9/9; A12 tests 13/13.
* `tests/test_a12b.py` 16/16 passed: table SHA unchanged and tau/eps columns recomputed independently from the 16 A10 F_on stream files; arm configs (meta off in all replay arms, F_on = F, 80 unique jobs, longest first); per-arm `sched` hook (5 arms: replayed knob = table block value, other knob = anneal, no end-of-block knob write, clean uninstall); F_expl sched identical to run_mech F_expl; lambda never read by `learner_full.py` (AST/source check) and an F_off run with h["lam"] = 0.7 bit-identical to F_off (1,200 episodes); old split of the dual evaluator = existing evaluate; F_off via run_a12b bit-identical to F_nometa with and without dual eval/counters (1,200); F_on bit-identical to F (2,400); F_expl via run_a12b bit-identical to A10 run_mech F_expl with the same table (3,000 episodes; train_frac, evals, meta events, sleep stats, realised h, counters); F_tau / F_eps replay accuracy over 4,000 episodes (realised tau/eps = table or anneal at every block, rest knobs + lam = H0, 0 meta events, 20 sleeps); F_tau, F_eps and F_expl with the replay lookup patched to return the anneal value bit-identical to F_off (1,500 episodes; implements the draft's "table equal to the anneal" check, which a per-block table cannot express exactly).
* `src/analyze_a12b.py --selftest` (synthetic data only): CONFIRMED, EXPLORATION CONFIRMED (split other, with gate closure on C_eps), REFUTED, and MIXED/INCONCLUSIVE (both variants UNINFORMATIVE) scenarios, S1 equivalence, and refusal of a partial folder: ALL OK.

### Implementation note (before launch)
`src/run_a12b.py` (new) imports `run_e_streams`, `learner_full`, `meta`, `run_mech` (FullAgentDQ, original hooks) and `run_final` (evaluate_range) unchanged. Per arm it replaces `run_e_streams.sched` with `(table_tau[min(i//1000,19)] or anneal_tau(i), table_eps[...] or anneal_eps(i))`; a `Meta.end_epoch` wrapper only records realised h, sleeps and counters (it writes no knob). Dual evaluation and stream format follow run_a12.py (key `A12b`). Launcher `scripts/run_a12b_i9.ps1` (relative paths, BelowNormal, up to 3 passes). Output `results_A12b/` (streams/, status.txt, progress.json, log.txt, run_log.txt, stdout.txt, stderr.txt, manifest.json, A12b_launch_record.json). Analysis `src/analyze_a12b.py` (written and self-tested BEFORE launch) is run once after all 80 streams are complete: `python src\analyze_a12b.py` -> `analysis_A12b/`. No interim look at results beyond status counts and log checkpoint lines; a failed stream is rerun with the same seed. Protected files unchanged: run_e_streams.py 2EF06B90126A, meta.py 645ADFBC9268, learner_full.py 5207BAE64E6C.