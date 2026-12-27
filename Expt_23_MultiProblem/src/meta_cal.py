r"""Amendment A11 (tuning phase): PARAMETERISED COPY of the meta-controller. Same rules as src/meta.py (not edited); every hand-set threshold of
`end_epoch` is a field of `theta`; THETA0 = the current hand-set values, and with theta = THETA0 the behaviour is identical to meta.py
(tests/test_a11_tune.py compares events and knob values on synthetic and real streams). This is the object of a META-PARAMETER SEARCH:
only numeric constants of the existing controller are varied; no rule is added and no task heuristic enters the policy.

theta fields: stag_gain 0.08 (EMA gain below which an epoch is stagnating), improve_gain 0.25 (gain above which progress is steady),
probe_good 80 (probe level above which exploration is cooled, not re-heated), move_scale 1.0 (exponent applied to every multiplicative step
factor), loss_rise 1.3 / loss_fall 0.8 (sleep-loss ratios for lr x0.6 / lr up), forget_ratio 1.6 (old/new loss -> larger STM),
surprise_ratio 1.4 (new/old loss -> sleep sooner). Knob BOUNDS and additive lam steps are unchanged.
"""
from __future__ import annotations

import numpy as np

from meta import Meta

THETA0 = dict(stag_gain=0.08, improve_gain=0.25, probe_good=80.0, move_scale=1.0, loss_rise=1.3, loss_fall=0.8,
              forget_ratio=1.6, surprise_ratio=1.4)


class MetaCal(Meta):
    def __init__(self, cfg, enabled: bool, theta: dict | None = None) -> None:
        super().__init__(cfg, enabled)
        self.theta = dict(THETA0)
        self.theta.update(theta or {})
        assert set(self.theta) == set(THETA0), set(self.theta) ^ set(THETA0)

    def end_epoch(self, agent, box: int, probe: float, sleeps: list[dict]) -> None:
        th = self.theta; ms = th["move_scale"]
        self.epoch += 1
        prev = self.ema
        self.ema = probe if prev is None else 0.5 * prev + 0.5 * probe
        gain = 0.0 if prev is None else self.ema - prev
        self.gains.append(gain)
        ls = [s for s in sleeps if s]
        rec = {"box": box, "probe": probe, "ema": self.ema, "gain": gain}
        if ls:
            l1 = np.mean([s["loss_first"] for s in ls]); l2 = np.mean([s["loss_last"] for s in ls])
            ln = np.mean([s["l_new"] for s in ls]); lo = np.mean([s["l_old"] for s in ls])
            rec.update(loss_first=l1, loss_last=l2, l_new=ln, l_old=lo, n_concepts=ls[-1]["n_concepts"])
        self.stats.append(rec)
        if not self.enabled or self.epoch < 2:
            return
        h = agent.h
        g3 = float(np.mean(self.gains[-3:])) if len(self.gains) >= 3 else gain
        stagnating = len(self.gains) >= 3 and g3 < th["stag_gain"]
        improving = g3 > th["improve_gain"]
        strong = probe >= th["probe_good"]
        if stagnating:
            self.stag += 1
        else:
            self.stag = 0
        if stagnating and self.stag % 2 == 1 and not strong:
            self._set(h, "tau", h["tau"] * 1.12 ** ms, f"stagnation (3-epoch gain {g3:+.2f}): mild re-explore", box, probe)
            self._set(h, "eps", h["eps"] * 1.2 ** ms, "stagnation: mild re-explore", box, probe)
            self._set(h, "dream", max(h["dream"], 0.1) * 1.25 ** ms, "stagnation: more dreaming", box, probe)
            self._set(h, "lr", h["lr"] * 0.85 ** ms, "stagnation: smaller steps", box, probe)
        elif stagnating and strong:
            self._set(h, "tau", h["tau"] * 0.92 ** ms, f"plateau at strong probe {probe:.1f}: cool", box, probe)
            self._set(h, "eps", h["eps"] * 0.9 ** ms, "plateau at strong probe: cool", box, probe)
            self._set(h, "lr", h["lr"] * 0.9 ** ms, "plateau: smaller steps", box, probe)
            self._set(h, "lam", min(1.0, h["lam"] + 0.02), "plateau: lean toward MC returns", box, probe)
        elif improving:
            self._set(h, "tau", h["tau"] * 0.88 ** ms, f"steady progress (3-epoch gain {g3:+.2f}): cool exploration", box, probe)
            self._set(h, "eps", h["eps"] * 0.88 ** ms, "steady progress: cool exploration", box, probe)
        else:
            self._set(h, "tau", h["tau"] * 0.97 ** ms, "slow progress: mild cooling", box, probe)
            self._set(h, "eps", h["eps"] * 0.97 ** ms, "slow progress: mild cooling", box, probe)
        if ls:
            if l2 > th["loss_rise"] * l1:
                self._set(h, "lr", h["lr"] * 0.6 ** ms, f"loss rising inside sleeps ({l1:.3f}->{l2:.3f})", box, probe)
                self._set(h, "lam", h["lam"] + 0.05, "unstable bootstrap: lean on returns", box, probe)
            elif l2 < th["loss_fall"] * l1 and not stagnating:
                self._set(h, "lr", h["lr"] * 1.12 ** ms, f"loss falling smoothly ({l1:.3f}->{l2:.3f})", box, probe)
            if lo > th["forget_ratio"] * ln:
                self._set(h, "stm", h["stm"] * 1.3 ** ms, f"old-episode loss {lo:.3f} >> new {ln:.3f}: forgetting", box, probe)
            elif ln > th["surprise_ratio"] * lo:
                self._set(h, "sleep_every", h["sleep_every"] * 0.8 ** ms, f"new-episode loss {ln:.3f} >> old {lo:.3f}: sleep sooner", box, probe)
            else:
                self._set(h, "sleep_every", h["sleep_every"] * 1.1 ** ms, "replay balanced: sleep less often", box, probe)
            if improving:
                self._set(h, "dream", h["dream"] * 0.93 ** ms, "progress without extra dreams: fewer dreams", box, probe)
        if agent.flags.get("growth") and box >= self.cfg.grow_min_box and self.epoch % self.cfg.grow_every_epochs == 0 and g3 < 0.2:
            res = agent.capacity_test()
            if res.get("tested"):
                self.events.append({"box": box, "epoch": self.epoch, "kind": "capacity_test", **res, "probe_at_change": probe,
                                    "reason": "widening beats same-width control on held-out replay" if res["grow"]
                                    else "capacity NOT the bottleneck (widening does not beat control)"})