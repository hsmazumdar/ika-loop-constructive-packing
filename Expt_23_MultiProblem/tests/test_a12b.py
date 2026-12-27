"""Amendment A12b tests: arm configs, tau/eps replay hooks, lambda unused, and that the A12b runner reproduces existing code paths
(short hard-variant runs, seed 1 = NOT an A12b seed). Evaluation reduced to 3 problems per split: reference runs patch run_e_streams.evaluate
(n_prob=3), A12b runs patch run_a12b.OLD_IDX=range(3) and FRESH_IDX=range(1000,1003); run_mech reference runs use the patched E.evaluate.
Run the slow ones in parallel processes:  python -m pytest tests/test_a12b.py -k <name> -q"""
import os
for _k in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS"):
    os.environ.setdefault(_k, "1")
import sys, pathlib, json, types, ast
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "src"))
import numpy as np
import pytest
import run_e_streams as E
import learner_full as LF
import meta as MT
import run_mech as M
import run_final as FN
import run_a12b as B

ROOT = pathlib.Path(__file__).resolve().parents[1]
SEED = 1
REST = ("lr", "dream", "sleep_every", "stm", "lam")


@pytest.fixture(autouse=True)
def small_eval(monkeypatch):
    orig = E.evaluate
    def f(*a, **k):
        k["n_prob"] = 3
        return orig(*a, **k)
    monkeypatch.setattr(E, "evaluate", f)
    monkeypatch.setattr(B, "OLD_IDX", range(0, 3))
    monkeypatch.setattr(B, "FRESH_IDX", range(1000, 1003))
    yield
    B.uninstall(); M.uninstall()


def same(a, b, keys=("evals", "train_frac", "meta_events", "n_meta_events", "concepts", "sleep_stats_last", "distinct_per_1000", "n_ep")):
    for k in keys:
        assert a[k] == b[k], f"stream field {k} differs"


def ref(arm, n_ep):
    return E.run_stream(arm, "hard", "capped_nat", SEED, n_ep)


# ---------------- fast ----------------
def test_table_unchanged_and_tau_eps_recompute():
    assert B.table_sha() == B.TABLE_SHA256
    t = B.load_tables()
    for v in ("std", "hard"):
        files = [json.loads((ROOT / "results_A10" / "streams" / f"F_on_{v}_capped_nat_s{s}.json").read_text()) for s in range(2500, 2508)]
        for k in ("tau", "eps"):
            rows = []
            for d in files:
                evs = sorted([(e["box"], e["new"]) for e in d["meta_events"] if e.get("param") == k])
                row = []
                for b in range(20):
                    cur = LF.H0[k]
                    for box, new in evs:
                        if box <= b * 1000:
                            cur = new
                    row.append(cur)
                rows.append(row)
            assert np.allclose(np.mean(rows, axis=0), t[v][k], rtol=1e-11, atol=1e-15), (v, k)
        assert t[v]["tau"][19] > 0.5 and t[v]["eps"][19] > 0.02      # controller keeps exploration above the anneal end (0.25 / 0.01)


def test_arm_configs():
    assert B.ARMS == ("F_off", "F_on", "F_expl", "F_tau", "F_eps")
    assert B.REPLAY == {"F_off": (), "F_on": (), "F_expl": ("tau", "eps"), "F_tau": ("tau",), "F_eps": ("eps",)}
    for a in ("F_off", "F_expl", "F_tau", "F_eps"):
        assert E.ARMS[a] == ("full", dict(meta=False), False) == E.ARMS["F_nometa"]
    assert E.ARMS["F_on"] == E.ARMS["F"] == ("full", dict(), False)
    jobs = B.job_list(range(2900, 2908))
    assert len(jobs) == 80 and len(set(jobs)) == 80 and {j[3] for j in jobs} == set(range(2900, 2908))
    assert {j[0] for j in jobs} == set(B.ARMS) and {j[1] for j in jobs} == {"std", "hard"}
    assert jobs[0][1] == "std" and jobs[-1][1] == "hard"          # longest first


@pytest.mark.parametrize("arm", ["F_off", "F_on", "F_expl", "F_tau", "F_eps"])
def test_sched_hook_per_arm(arm):
    t = B.load_tables(); th = t["hard"]
    B.install(arm, "hard", t, dq=False)
    for i in (0, 999, 1000, 2500, 4999, 5000, 12345, 19999):
        a_tau, a_eps = M._ORIG_SCHED(i); b = min(i // 1000, 19)
        tau, eps = E.sched(i)
        assert tau == (th["tau"][b] if "tau" in B.REPLAY[arm] else a_tau), (arm, i)
        assert eps == (th["eps"][b] if "eps" in B.REPLAY[arm] else a_eps), (arm, i)
    # end-of-block hook writes NO knob in any arm (meta off: the original controller is disabled; F_on: original controller only)
    meta = MT.Meta(LF.MetaCfg, False)
    ag = types.SimpleNamespace(h=dict(LF.H0), sleeps=0, dq=[0, 0, 0.0]); before = dict(ag.h)
    meta.end_epoch(ag, 3000, 70.0, [])
    assert ag.h == before and B.STATE["realised"][-1]["block"] == 2
    B.uninstall()
    assert E.sched is M._ORIG_SCHED and MT.Meta.end_epoch is M._ORIG_END and LF.FullAgent is M._ORIG_AGENT and E.evaluate is not B.evaluate_a12b


def test_f_expl_sched_equals_run_mech_sched():
    t = B.load_tables()
    M.install("F_expl", "std", t, dq=False); s_mech = E.sched; M.uninstall()
    B.install("F_expl", "std", t, dq=False); s_b = E.sched; B.uninstall()
    assert all(s_mech(i) == s_b(i) for i in range(0, 20000, 7))


def test_lambda_never_read_by_learner():
    src = (ROOT / "src" / "learner_full.py").read_text()
    tree = ast.parse(src)
    reads = [n for n in ast.walk(tree) if isinstance(n, ast.Subscript) and isinstance(n.slice, ast.Constant) and n.slice.value == "lam"]
    assert reads == [], "learner_full.py indexes h['lam']"
    assert src.count('"lam"') + src.count("'lam'") == 0 and src.count("lam=1.0") == 1   # appears only in H0
    for f in ("run_e_streams.py", "run_mech.py", "run_final.py", "run_a12b.py"):
        s = (ROOT / "src" / f).read_text()
        assert "h[\"lam\"]" not in s and "h['lam']" not in s, f


def test_old_range_equals_existing_evaluate():
    ag = LF.FullAgent(SEED)
    assert E.evaluate(ag, "full", "hard", "capped_nat", SEED) == FN.evaluate_range(ag, "full", "hard", "capped_nat", SEED, range(0, 3))


# ---------------- slow (separate processes) ----------------
def test_lambda_value_has_no_effect():
    r0 = ref("F_nometa", 1200)
    orig_init = LF.FullAgent.__init__
    def init(self, *a, **k):
        orig_init(self, *a, **k); self.h["lam"] = 0.7
    LF.FullAgent.__init__ = init
    try:
        r1 = ref("F_nometa", 1200)
    finally:
        LF.FullAgent.__init__ = orig_init
    same(r0, r1)


def test_f_off_and_dual_eval_reproduce_f_nometa():
    r0 = ref("F_nometa", 1200)
    r1 = B.run_one("F_off", "hard", SEED, 1200, dq=True, dual=True)
    r2 = B.run_one("F_off", "hard", SEED, 1200, dq=False, dual=False)
    same(r0, r1); same(r0, r2)
    assert sorted(r1["evals_fresh"]) == sorted(r1["evals"]) and "evals_fresh" not in r2 and r1["A12b"]["tables_sha256"] is None


def test_f_on_reproduces_f():
    r0 = ref("F", 2400)
    r1 = B.run_one("F_on", "hard", SEED, 2400, dq=True)
    same(r0, r1)
    assert r0["n_meta_events"] > 0


def test_f_expl_bit_identical_to_run_mech_f_expl():
    t = B.load_tables()
    r0 = M.run_one("F_expl", "hard", SEED, 3000, tables=t, dq=True)
    r1 = B.run_one("F_expl", "hard", SEED, 3000, dq=True, dual=True)
    same(r0, r1)
    assert r0["A10"]["realised_h_per_block"] == r1["A12b"]["realised_h_per_block"]
    assert r0["A10"]["dq_blocks"]["n_sampled_eq_top"] == r1["A12b"]["dq_blocks"]["n_sampled_eq_top"]
    assert r1["A12b"]["tables_sha256"] == B.TABLE_SHA256


def test_f_tau_f_eps_replay_accuracy():
    t = B.load_tables(); th = t["hard"]; n = 4000
    roff = B.run_one("F_off", "hard", SEED, n, dq=True)
    rt = B.run_one("F_tau", "hard", SEED, n, dq=True)
    re_ = B.run_one("F_eps", "hard", SEED, n, dq=True)
    for b in range(4):
        a_tau, a_eps = M._ORIG_SCHED(1000 * b + 999)
        ho, ht, he = (r["A12b"]["realised_h_per_block"][b] for r in (roff, rt, re_))
        assert ho["block"] == ht["block"] == he["block"] == b
        assert (ho["tau"], ho["eps"]) == (a_tau, a_eps)
        assert (ht["tau"], ht["eps"]) == (th["tau"][b], a_eps), ("F_tau", b)
        assert (he["tau"], he["eps"]) == (a_tau, th["eps"][b]), ("F_eps", b)
        for k in REST:
            assert ho[k] == ht[k] == he[k] == LF.H0[k], (k, b)
    assert roff["n_meta_events"] == rt["n_meta_events"] == re_["n_meta_events"] == 0
    assert rt["train_frac"] != roff["train_frac"] and re_["train_frac"] != roff["train_frac"] and rt["train_frac"] != re_["train_frac"]
    for r in (roff, rt, re_):
        assert r["A12b"]["realised_h_per_block"][-1]["sleeps"] == 20      # sleep_every 200 -> 20 sleeps in 4,000 episodes


def test_f_tau_f_eps_with_anneal_lookup_equal_f_off(monkeypatch):
    # replay lookup patched to return the F_off anneal value -> the arms must be bit-identical to F_off (no other side effect)
    r0 = B.run_one("F_off", "hard", SEED, 1500, dq=True)
    t = B.load_tables()
    for arm in ("F_tau", "F_eps", "F_expl"):
        def fake(col, i, _t=t):
            k = "tau" if col is _t["hard"]["tau"] else "eps"
            return M._ORIG_SCHED(i)[0 if k == "tau" else 1]
        monkeypatch.setattr(B, "replay_value", fake)
        r1 = B.run_one(arm, "hard", SEED, 1500, tables=t, dq=True)
        same(r0, r1)
        assert r0["evals_fresh"] == r1["evals_fresh"] and r0["A12b"]["realised_h_per_block"] == r1["A12b"]["realised_h_per_block"]