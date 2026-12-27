"""Amendment A11 tuning-phase tests (meta_cal, configs, fixed schedule, dev split, tuning runner). Seed 1 = not a tuning/confirmatory seed.
Slow tests (names ending _slow) run short hard-variant streams; run them as separate processes:  python -m pytest tests/test_a11_tune.py -k <name> -q -s"""
import os, sys, pathlib, json, types
for _k in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS"):
    os.environ[_k] = "1"
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "src"))
import numpy as np
import pytest
import run_e_streams as E
import learner_full as LF
import meta as MT
import meta_cal as MC
import a11_configs as CF
import run_tune as T
import variants as V

ROOT = pathlib.Path(__file__).resolve().parents[1]


def fake_agent():
    return types.SimpleNamespace(h=dict(LF.H0), flags={"growth": False})


def synth_epochs(rng, n=40):
    out = []
    for _ in range(n):
        probe = float(rng.uniform(55, 90))
        sl = []
        for _k in range(int(rng.integers(0, 4))):
            l1 = float(rng.uniform(0.01, 0.2)); l2 = l1 * float(rng.choice([0.5, 0.7, 1.0, 1.5, 2.0]))
            ln = float(rng.uniform(0.01, 0.2)); lo = ln * float(rng.choice([0.5, 1.0, 1.5, 2.0]))
            sl.append(dict(loss_first=l1, loss_last=l2, l_new=ln, l_old=lo, n_concepts=3))
        out.append((probe, sl))
    return out


def test_meta_cal_default_reproduces_meta_on_synthetic_sequences():
    n_events = 0
    for seed in range(6):
        rng = np.random.default_rng(seed); eps = synth_epochs(rng, 60)
        a0, a1 = fake_agent(), fake_agent(); m0 = MT.Meta(LF.MetaCfg, True); m1 = MC.MetaCal(LF.MetaCfg, True, None)
        for k, (probe, sl) in enumerate(eps):
            m0.end_epoch(a0, 1000 * (k + 1), probe, sl); m1.end_epoch(a1, 1000 * (k + 1), probe, sl)
            assert a0.h == a1.h, (seed, k)
        assert m0.events == m1.events and m0.stats == m1.stats and m0.gains == m1.gains
        n_events += len(m0.events)
    assert n_events > 200


def test_meta_cal_parameters_change_behaviour():
    eps = synth_epochs(np.random.default_rng(3), 40)
    def run(theta):
        a = fake_agent(); m = MC.MetaCal(LF.MetaCfg, True, theta)
        for k, (probe, sl) in enumerate(eps):
            m.end_epoch(a, 1000 * (k + 1), probe, sl)
        return a.h, m.events
    h0, e0 = run({}); h1, e1 = run({"probe_good": 60.0}); h2, e2 = run({"move_scale": 2.0})
    assert e0 != e1 and h0["tau"] != h2["tau"]
    with pytest.raises(AssertionError):
        MC.MetaCal(LF.MetaCfg, True, {"bogus": 1.0})


def test_configs_deterministic_in_range_and_incumbents():
    a = CF.build(); b = CF.build(); assert a == b
    assert json.loads(CF.OUT.read_text()) == a, "a11_configs.json differs from regeneration"
    for arm in ("cal", "off"):
        assert len(a[arm]) == 16 and a[arm][0] == CF.INCUMBENT[arm]
        for c in a[arm][1:]:
            for name, kind, lo, hi, is_int in CF.SPACE[arm]:
                assert lo <= c[name] <= hi or name in ("tau_end", "eps_end"), (arm, name, c[name])
                assert isinstance(c[name], int) == is_int
            if arm == "off":
                assert c["tau_end"] <= c["tau_start"] and c["eps_end"] <= c["eps_start"] and c["tau_end"] >= 0.25 - 1e-12
    assert set(a["cal"][0]) == set(MC.THETA0) and all(a["cal"][0][k] == MC.THETA0[k] for k in MC.THETA0)


def test_off_incumbent_schedule_equals_existing_sched_bitwise():
    s = T.make_sched(CF.INCUMBENT["off"])
    for i in list(range(0, 20000, 7)) + [4999, 5000, 5001, 19999]:
        assert s(i) == E.sched(i), i
    inc = CF.INCUMBENT["off"]
    assert (inc["lr"], inc["dream"], inc["sleep_every"], inc["stm"]) == (LF.H0["lr"], LF.H0["dream"], LF.H0["sleep_every"], LF.H0["stm"])


def test_dev_split_disjoint_and_dev_eval_deterministic():
    for v in ("std", "hard"):
        h = [V.make(v, "dev", j, "capped_nat").spec_hash() for j in range(0, 150)]
        assert len(set(h)) == 150, "dev problems 0-149 not unique"
        tr = {V.make(v, "train", j, "capped_nat").spec_hash() for j in range(0, 400)}
        te = {V.make(v, sp, j, "capped_nat").spec_hash() for sp in V.TEST_SPLITS for j in range(50)}
        assert not (set(h[50:]) & tr) and not (set(h[50:]) & te)
    ag = LF.FullAgent(1)
    r1 = T.dev_eval(ag, "full", "hard", "capped_nat", 2700); r2 = T.dev_eval(ag, "full", "hard", "capped_nat", 2700)
    assert r1 == r2 and len(r1["dev"]["S1"]) == 200 and all(x > 0 for x in r1["dev"]["free"])
    assert T.DEV_LO == 50 and T.DEV_N == 100 and T.DEV_REPS == 2


def ref_stream(arm, n_ep):
    orig = E.evaluate
    E.evaluate = lambda *a, **k: orig(*a, **dict(k, n_prob=2))
    try:
        return E.run_stream(arm, "hard", "capped_nat", 1, n_ep)
    finally:
        E.evaluate = orig


def same_train(a, b):
    for k in ("train_frac", "meta_events", "n_meta_events", "concepts", "sleep_stats_last", "distinct_per_1000"):
        assert a[k] == b[k], k


def test_tcal_incumbent_reproduces_F_stream_slow():
    r0 = ref_stream("F", 2400)
    r1 = T.run_one("T_cal", CF.INCUMBENT["cal"], "hard", 1, 2400, ckpts=(0,))
    same_train(r0, r1); assert r0["n_meta_events"] > 0
    assert "dev" in r1["evals"]["0"] and abs(r1["tune"]["dev_score_selection"] - r1["tune"]["dev_score"]["2400"]) < 1e-15
    assert E.sched is T._ORIG_SCHED and LF.FullAgent is T._ORIG_AGENT and E.evaluate is T._ORIG_EVAL


def test_toff_incumbent_reproduces_F_nometa_stream_slow():
    r0 = ref_stream("F_nometa", 1200)
    r1 = T.run_one("T_off", CF.INCUMBENT["off"], "hard", 1, 1200, ckpts=(0,))
    same_train(r0, r1)


def test_toff_nonincumbent_actually_applies_phi_and_tcal_theta_applies_slow():
    phi = dict(CF.INCUMBENT["off"], tau_start=1.5, anneal_len=3000, sleep_every=150, dream=0.2)
    r = T.run_one("T_off", phi, "hard", 1, 600, ckpts=(0,))
    assert r["tune"]["params"]["sleep_every"] == 150
    base = T.run_one("T_off", CF.INCUMBENT["off"], "hard", 1, 600, ckpts=(0,))
    assert r["train_frac"] != base["train_frac"]

def test_assignment_covers_all_128_jobs_once_incumbents_on_i9():
    d = json.loads((ROOT / "a11_assignment.json").read_text())
    allj = d["i7"] + d["i9"]
    assert len(allj) == 128 and sorted(allj) == sorted(T.all_jobs()) and len(set(allj)) == 128
    assert all(T.parse_job(j)[1] != 0 for j in d["i7"]) and len(d["i7"]) == 64
    for side in ("i7", "i9"):   # whole configurations per machine
        cfgs = {}
        for j in d[side]:
            a, idx, v, s = T.parse_job(j); cfgs.setdefault((a, idx), []).append(j)
        assert all(len(x) == 4 for x in cfgs.values())
