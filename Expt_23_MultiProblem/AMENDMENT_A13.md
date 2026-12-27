# Amendment A13 - PROPOSED 2026-12-27 (IST), written before any A13 stream (seeds 3000-3007) exists - REVERSE INTERVENTION ON THE LIVE CONTROLLER (EXPERIMENT Y)

Status: takes effect when the author launches it with RUN_A13_EXPERIMENT.bat. If it is changed before launch, the change is recorded here. Suggested by an outside read of the manuscript. Nothing earlier in this file is edited.

## What is already known
A replay arm puts controller knobs into the controller-OFF learner. A12b: tau alone reproduces 0.99 (std) / 1.04 (hard) of the deficit, eps alone 0.63 / 0.43. A10: the four other knobs together 0.19 / 0.05. These show sufficiency. No arm has yet corrected a knob inside the LIVE controller.

## Arms (4 arms x std, hard x 8 seeds = 64 streams of 20,000 episodes, capped_nat)
- F_off: fixed schedule, controller off. F_on: live controller, all knobs adaptive.
- F_on_tau: live controller; tau is overwritten by the fixed anneal (2.0 to 0.25 over 5,000 episodes) before every episode; eps and all other knobs stay adaptive. Dream continuations use the same overwritten tau.
- F_on_expl: as F_on_tau, with eps overwritten as well (0.10 to 0.01). Learning rate, dream ratio, sleep interval and buffer stay adaptive.

## Contrasts (paired by seed, n = 8; FRESH problems 1000-1049 confirmatory, OLD 0-49 sensitivity; all predicted positive)
- G = F_off - F_on. Gate: the deficit replicates.
- C_both = F_on_expl - midpoint(F_on, F_off): correcting tau and eps in the live controller recovers more than half. PRIMARY.
- C_tau = F_on_tau - F_on: correcting tau alone helps.
- C_eps = F_on_expl - F_on_tau: correcting eps as well helps further.
Orientation check (the A10 error must not recur): these arms START from F_on and REMOVE a suspected cause, so a causal knob set RAISES the arm towards F_off.

Expectation from A10 and A12b, not a test: F_on_tau recovers about 0.4 to 0.6 of the deficit, because the controller's eps remains; F_on_expl recovers about 0.8 to 0.95.

## Statistics and verdict
Two-sided paired t, exact sign-flip permutation and exact Wilcoxon, each Holm-adjusted over the two variants. "Supported": t < 0.05, permutation < 0.10, Wilcoxon < 0.10 and predicted sign. Verdict on FRESH: UNINFORMATIVE if G is not supported in both variants; otherwise REVERSAL CONFIRMED if C_both is supported in both, else REVERSAL NOT CONFIRMED. C_tau and C_eps are secondary. Recovered share P = (F_X - F_on)/(F_off - F_on) with a 95% joint bootstrap is descriptive.

## Rules
All arms run on one computer. The analysis script is fixed before launch, is run once after all 64 streams exist, and refuses a partial folder. No interim look beyond stream counts and log lines. A failed stream is rerun with the same seed. The result is reported whichever way it falls.

## Implementation
`src/run_a13.py`, `src/analyze_a13.py`, `tests/test_a13.py`. `run_e_streams.py`, `learner_full.py`, `meta.py`, `run_mech.py` and `run_final.py` are used unchanged. The agent is built with flags["meta"]=False, so run_stream writes h["tau"], h["eps"] = sched(i) before each episode, and agent.meta.enabled is then set True, so the controller stays live. Pre-launch check: with both knobs passed through, the stream is bit-identical to F_on.
