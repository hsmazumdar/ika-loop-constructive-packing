"""Amendment A10 tests: replay tables, replay hooks, and that the A10 runner reproduces the existing code path (short hard-variant runs,
seed 1 = NOT an A10 seed; evaluation reduced to 3 problems per split by patching run_e_streams.evaluate identically for reference and test).
Run the slow ones in parallel processes:  python -m pytest tests/test_a10_mech.py -k <name> -q"""
import sys, pathlib, json, types, copy
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "src"))
import numpy as np
import pytest
import run_e_streams as E
import learner_full as LF
import meta as MT
import run_mech as M

ROOT = pathlib.Path(__file__).resolve().parents[1]
SEED = 1


@pytest.fixture(autouse=True)
def small_eval(monkeypatch):
    orig = E.evaluate
    def f(*a, **k):
        k["n_prob"] = 3
        return orig(*a, **k)
    monkeypatch.setattr(E, "evaluate", f)
    yield
    M.uninstall()


def same(a, b):
    for k in ("evals", "train_frac", "meta_events", "n_meta_events", "concepts", "sleep_stats_last", "distinct_per_1000", "n_ep", "arm"):
        if k == "arm":
            continue
        assert a[k] == b[k], f"stream field {k} differs"


def ref(arm, n_ep):
    return E.run_stream(arm, "hard", "capped_nat", SEED, n_ep)


def test_tables_independent_recompute():
    t = M.load_tables(); H0 = LF.H0
    for v in ("std", "hard"):
        files = [json.loads((ROOT / "results" / "e_streams" / f"F_{v}_capped_nat_s{s}.json").read_text()) for s in range(2300, 2308)]
        for k in M.EXPL_KNOBS + M.REST_KNOBS:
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
            assert np.allclose(m, t[v][k], rtol=0, atol=1e-9), (v, k)
        assert t[v]["tau"][0] == 2.0 and t[v]["tau"][1] == 2.0 and t[v]["sleep_every"][0] == 200
    assert abs(t["std"]["tau"][2] - 1.7825) < 1e-4 and abs(t["hard"]["tau"][19] - 1.2005) < 1e-4 and t["std"]["sleep_every"][9] == 399
    assert all(isinstance(x, int) for x in t["hard"]["stm"] + t["std"]["sleep_every"])


def test_replay_hooks_unit():
    t = M.load_tables()
    M.install("F_expl", "std", t, dq=False)
    assert E.sched(0) == (2.0, 0.1) and E.sched(2500) == (t["std"]["tau"][2], t["std"]["eps"][2]) and E.sched(19999) == (t["std"]["tau"][19], t["std"]["eps"][19])
    M.uninstall()
    assert E.sched(0) == (2.0, 0.1) and abs(E.sched(5000)[0] - 0.25) < 1e-12 and E.sched is M._ORIG_SCHED
    M.install("F_rest", "hard", t, dq=False)
    assert E.sched is M._ORIG_SCHED
    meta = MT.Meta(LF.MetaCfg, False)
    ag = types.SimpleNamespace(h=dict(LF.H0), sleeps=0, dq=[0, 0, 0.0])
    meta.end_epoch(ag, 3000, 70.0, [])
    for k in M.REST_KNOBS:
        assert ag.h[k] == t["hard"][k][3], k
    assert ag.h["tau"] == LF.H0["tau"] and ag.h["eps"] == LF.H0["eps"] and ag.h["lam"] == 1.0   # tau/eps/lam untouched in F_rest hook
    assert M.STATE["realised"][-1]["block"] == 2
    M.uninstall(); assert MT.Meta.end_epoch is M._ORIG_END and LF.FullAgent is M._ORIG_AGENT


def test_f_off_reproduces_existing_and_dq_logging_is_bit_identical():
    r0 = ref("F_nometa", 1200)
    r1 = M.run_one("F_off", "hard", SEED, 1200, dq=True)
    r2 = M.run_one("F_off", "hard", SEED, 1200, dq=False)
    same(r0, r1); same(r0, r2)
    dq = r1["A10"]["dq_blocks"]
    assert len(dq["n_decisions_gt1"]) == 1 and dq["n_decisions_gt1"][0] > 1000
    frac = dq["n_sampled_eq_top"][0] / dq["n_decisions_gt1"][0]
    assert 0.0 < frac < 1.0 and 0.0 < dq["sum_top_prob"][0] / dq["n_decisions_gt1"][0] < 1.0
    assert len(r1["A10"]["realised_h_per_block"]) == 1 and "dq_blocks" not in r2["A10"]
    print("agreement fraction block0", frac)


def test_f_on_reproduces_existing():
    r0 = ref("F", 2400)
    r1 = M.run_one("F_on", "hard", SEED, 2400, dq=True)
    same(r0, r1)
    assert r0["n_meta_events"] > 0
    assert [x["tau"] for x in r1["A10"]["realised_h_per_block"]][:2] == [2.0, 2.0]   # blocks 0-1 (controller acts from block 2)


def test_f_rest_with_constant_h0_table_equals_f_off():
    r0 = ref("F_nometa", 1200)
    const = {v: {k: [LF.H0[k]] * 20 for k in M.EXPL_KNOBS + M.REST_KNOBS} for v in ("std", "hard")}
    r1 = M.run_one("F_rest", "hard", SEED, 1200, tables=const, dq=True)
    same(r0, r1)


def test_f_expl_and_f_rest_replay_realised_values():
    t = M.load_tables()
    r0 = ref("F_nometa", 1200)
    re_ = M.run_one("F_expl", "hard", SEED, 3000, tables=t, dq=True)
    rr = M.run_one("F_rest", "hard", SEED, 3000, tables=t, dq=True)
    for b in range(3):
        he = re_["A10"]["realised_h_per_block"][b]; hr = rr["A10"]["realised_h_per_block"][b]
        assert he["block"] == b and he["tau"] == t["hard"]["tau"][b] and he["eps"] == t["hard"]["eps"][b]
        for k in ("lr", "dream", "sleep_every", "stm"):
            assert he[k] == LF.H0[k], (k, b)            # F_expl: all other knobs stay at H0
            assert hr[k] == t["hard"][k][b], (k, b)     # F_rest: replayed
        assert hr["tau"] == E.sched(1000 * b + 999)[0] and hr["eps"] == E.sched(1000 * b + 999)[1]   # F_rest: fixed anneal
    assert re_["n_meta_events"] == 0 and rr["n_meta_events"] == 0
    assert re_["train_frac"][1000:1200] != r0["train_frac"][1000:1200]   # F_expl is NOT F_off once the anneal and the table differ
