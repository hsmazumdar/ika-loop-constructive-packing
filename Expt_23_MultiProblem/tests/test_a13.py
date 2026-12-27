"""Tests for Amendment A13 (live-controller overrides). None uses an A13 seed."""
import sys, pathlib
import pytest
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "src"))
import run_a13 as A

N = 3100


@pytest.fixture(scope="module")
def runs():
    return {a: A.run_one(a, "hard", 77, N, dual=False) for a in ("F_on", "F_on_pass", "F_on_tau", "F_on_expl")}


def test_pass_through_is_bit_identical_to_f_on(runs):
    a, b = runs["F_on"], runs["F_on_pass"]
    assert a["train_frac"] == b["train_frac"] and a["evals"] == b["evals"]
    assert a["meta_events"] == b["meta_events"] and a["A13"] == {**b["A13"], "fixed_knobs": []}


@pytest.mark.parametrize("arm", ["F_on_tau", "F_on_expl"])
def test_override_touches_only_its_knobs(runs, arm):
    r = runs[arm]; ev = r["meta_events"]
    assert ev, "the controller must stay live"
    for e in ev:                                   # tau (and eps) moves always start from the anneal value of the last episode of the epoch
        t, ep = A._ORIG_SCHED(e["box"] - 1)
        if e["param"] == "tau": assert e["old"] == t
        if e["param"] == "eps" and arm == "F_on_expl": assert e["old"] == ep
    assert any(e["param"] not in ("tau", "eps") for e in ev), "other knobs must stay adaptive"
    if arm == "F_on_tau":                          # eps must follow the controller's own chain of moves
        chain = [e for e in ev if e["param"] == "eps"]; cur = 0.10
        assert chain
        for e in chain:
            assert e["old"] == cur; cur = e["new"]


def test_arms_and_seeds():
    assert A.ARMS == ("F_off", "F_on", "F_on_tau", "F_on_expl") and A.parse_seeds(A.SEEDS_DEFAULT) == list(range(3000, 3008))
