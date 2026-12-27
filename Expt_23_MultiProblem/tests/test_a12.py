"""Amendment A12 tests: new replay table (A10 F_on 2500-2507), one-knob hooks, and that the A12 runner reproduces existing code paths
(short hard-variant runs, seed 1 = NOT an A12 seed). Evaluation reduced to 3 problems per split: reference runs patch run_e_streams.evaluate
(n_prob=3, as test_a10_mech.py), A12 runs patch run_a12.OLD_IDX=range(3) and FRESH_IDX=range(1000,1003).
Run the slow ones in parallel processes:  python -m pytest tests/test_a12.py -k <name> -q"""
import os
for _k in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS"):
    os.environ.setdefault(_k, "1")
import sys, pathlib, json, types
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "src"))
import numpy as np
import pytest
import run_e_streams as E
import learner_full as LF
import meta as MT
import run_mech as M
import run_final as FN
import run_a12 as A

ROOT = pathlib.Path(__file__).resolve().parents[1]
SEED = 1
REST = ("lr", "dream", "sleep_every", "stm")


@pytest.fixture(autouse=True)
def small_eval(monkeypatch):
    orig = E.evaluate
    def f(*a, **k):
        k["n_prob"] = 3
        return orig(*a, **k)
    monkeypatch.setattr(E, "evaluate", f)
    monkeypatch.setattr(A, "OLD_IDX", range(0, 3))
    monkeypatch.setattr(A, "FRESH_IDX", range(1000, 1003))
    yield
    A.uninstall(); M.uninstall()


def same(a, b, keys=("evals", "train_frac", "meta_events", "n_meta_events", "concepts", "sleep_stats_last", "distinct_per_1000", "n_ep")):
    for k in keys:
        assert a[k] == b[k], f"stream field {k} differs"


def ref(arm, n_ep):
    return E.run_stream(arm, "hard", "capped_nat", SEED, n_ep)


# ---------------- fast ----------------
def test_a12_table_independent_recompute():
    t = A.load_tables(); H0 = LF.H0
    for v in ("std", "hard"):
        files = [json.loads((ROOT / "results_A10" / "streams" / f"F_on_{v}_capped_nat_s{s}.json").read_text()) for s in range(2500, 2508)]
        for d in files:
            assert d["arm"] == "F_on" and d["n_meta_events"] == len(d["meta_events"])
        for k in REST:
            rows = []
            for d in files:
                evs = sorted([(e["box"], e["new"]) for e in d["meta_events"] if e["param"] == k])
                row = []
                for b in range(20):
                    cur = H0[k]
                    for box, new in evs:
                        if box <= b * 1000:
                            cur = new
                    row.append(cur)
                rows.append(row)
            m = np.mean(rows, axis=0)
            if k in ("sleep_every", "stm"):
                m = np.floor(m + 0.5)
            assert np.allclose(m, t[v][k], rtol=1e-11, atol=1e-15), (v, k)
            assert t[v][k][0] == H0[k] and t[v][k][1] == H0[k]
        assert all(isinstance(x, int) for x in t[v]["stm"] + t[v]["sleep_every"])
        assert max(t[v]["sleep_every"]) > 200       # the replayed knob actually moves
    assert t["seeds"] == list(range(2500, 2508)) and t["amendment"] == "A12"


def test_arm_definitions():
    assert A.ARMS == ("F_off", "F_on", "F_sleep", "F_rest3")
    assert A.REPLAY_KNOBS["F_sleep"] == ("sleep_every",) and set(A.REPLAY_KNOBS["F_rest3"]) == {"lr", "dream", "stm"}
    assert A.REPLAY_KNOBS["F_off"] == () and A.REPLAY_KNOBS["F_on"] == ()
    for a in ("F_off", "F_sleep", "F_rest3", "F_rest4"):
        assert E.ARMS[a] == ("full", dict(meta=False), False)
    assert E.ARMS["F_on"] == ("full", dict(), False) and E.ARMS["F_on"] == E.ARMS["F"]
    jobs = A.job_list(range(2800, 2808))
    assert len(jobs) == 64 and len(set(jobs)) == 64 and {j[3] for j in jobs} == set(range(2800, 2808))


@pytest.mark.parametrize("arm", ["F_off", "F_on", "F_sleep", "F_rest3", "F_rest4"])
def test_hook_touches_only_its_knobs(arm):
    t = A.load_tables()
    A.install(arm, "hard", t, dq=False)
    assert E.sched is A._ORIG_SCHED and E.evaluate is A.evaluate_a12
    for box in (1000, 3000, 9000, 19000, 20000):
        meta = MT.Meta(LF.MetaCfg, False)
        ag = types.SimpleNamespace(h=dict(LF.H0), sleeps=0, dq=[0, 0, 0.0])
        before = dict(ag.h)
        meta.end_epoch(ag, box, 70.0, [])
        b = box // 1000
        for k in A.ALL_KNOBS:
            if k in A.REPLAY_KNOBS[arm] and b < 20:
                assert ag.h[k] == t["hard"][k][b], (arm, k, b)
            else:
                assert ag.h[k] == before[k], (arm, k, b)      # F_off value (H0) kept
        assert A.STATE["realised"][-1]["block"] == b - 1
    A.uninstall()
    assert MT.Meta.end_epoch is M._ORIG_END and LF.FullAgent is M._ORIG_AGENT and E.sched is M._ORIG_SCHED
    assert E.evaluate is not A.evaluate_a12


def test_old_range_equals_existing_evaluate():
    # the old split of the dual evaluator is the existing evaluate (indices 0..n-1)
    ag = LF.FullAgent(SEED)
    a = E.evaluate(ag, "full", "hard", "capped_nat", SEED)           # patched: n_prob=3
    b = FN.evaluate_range(ag, "full", "hard", "capped_nat", SEED, range(0, 3))
    assert a == b


# ---------------- slow (separate processes) ----------------
def test_f_off_reproduces_f_nometa_and_dual_eval_does_not_perturb():
    r0 = ref("F_nometa", 1200)
    r1 = A.run_one("F_off", "hard", SEED, 1200, dq=True, dual=True)
    r2 = A.run_one("F_off", "hard", SEED, 1200, dq=False, dual=False)
    same(r0, r1); same(r0, r2)
    assert sorted(r1["evals_fresh"]) == sorted(r1["evals"]) and "evals_fresh" not in r2
    assert r1["evals_fresh"]["0"] != r1["evals"]["0"]
    assert r1["A12"]["replayed_knobs"] == [] and r1["A12"]["tables_sha256"] is None


def test_f_on_reproduces_f():
    r0 = ref("F", 2400)
    r1 = A.run_one("F_on", "hard", SEED, 2400, dq=True)
    same(r0, r1)
    assert r0["n_meta_events"] > 0


def test_one_knob_arms_realise_exactly_their_knob():
    t = A.load_tables(); n = 4000
    roff = A.run_one("F_off", "hard", SEED, n, dq=True)
    rs = A.run_one("F_sleep", "hard", SEED, n, dq=True)
    r3 = A.run_one("F_rest3", "hard", SEED, n, dq=True)
    th = t["hard"]
    for b in range(4):
        ho = roff["A12"]["realised_h_per_block"][b]; hs = rs["A12"]["realised_h_per_block"][b]; h3 = r3["A12"]["realised_h_per_block"][b]
        assert ho["block"] == hs["block"] == h3["block"] == b
        for k in A.ALL_KNOBS:
            fo = ho[k]
            assert hs[k] == (th[k][b] if k == "sleep_every" else fo), ("F_sleep", k, b)
            assert h3[k] == (th[k][b] if k in ("lr", "dream", "stm") else fo), ("F_rest3", k, b)
        assert ho["tau"] == E.sched(1000 * b + 999)[0] and ho["eps"] == E.sched(1000 * b + 999)[1]
        for k in REST + ("lam",):
            assert ho[k] == LF.H0[k]
    assert roff["n_meta_events"] == rs["n_meta_events"] == r3["n_meta_events"] == 0
    # blocks 0-1 of the table equal H0 -> identical to F_off for the first 2,000 episodes; differ afterwards
    assert rs["train_frac"][:2000] == roff["train_frac"][:2000] and r3["train_frac"][:2000] == roff["train_frac"][:2000]
    assert rs["train_frac"][2000:] != roff["train_frac"][2000:] and r3["train_frac"][2000:] != roff["train_frac"][2000:]
    assert rs["A12"]["tables_sha256"] == A.table_sha()


def test_f_rest4_bit_identical_to_a10_f_rest():
    tm = M.load_tables()       # A10 table replay_tables_main2300.json
    r0 = M.run_one("F_rest", "hard", SEED, 3000, tables=tm, dq=True)
    r1 = A.run_one("F_rest4", "hard", SEED, 3000, tables=tm, dq=True, dual=True)
    same(r0, r1)
    assert r0["A10"]["realised_h_per_block"] == r1["A12"]["realised_h_per_block"]
    assert r0["A10"]["dq_blocks"]["n_decisions_gt1"] == r1["A12"]["dq_blocks"]["n_decisions_gt1"]
    assert r0["A10"]["dq_blocks"]["n_sampled_eq_top"] == r1["A12"]["dq_blocks"]["n_sampled_eq_top"]
    assert r1["A12"]["realised_h_per_block"][2]["sleep_every"] == tm["hard"]["sleep_every"][2]

def test_constant_h0_table_f_sleep_and_f_rest3_equal_f_off():
    # draft pre-launch tests: F_sleep with constant-200 table = F_off; F_rest3 with H0 table = F_off (3,000 episodes so blocks >= 2 are replayed)
    const = {v: {k: [LF.H0[k]] * 20 for k in REST} for v in ("std", "hard")}
    r0 = A.run_one("F_off", "hard", SEED, 3000, dq=True)
    r1 = A.run_one("F_sleep", "hard", SEED, 3000, tables=const, dq=True)
    r2 = A.run_one("F_rest3", "hard", SEED, 3000, tables=const, dq=True)
    same(r0, r1); same(r0, r2)
    assert r0["evals_fresh"] == r1["evals_fresh"] == r2["evals_fresh"]