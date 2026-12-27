r"""Amendment A10: build the REPLAY TABLES for the mechanism decomposition (Experiment M) from the main-run controller-ON streams.

Source (fixed by A10): results/e_streams/F_<variant>_capped_nat_s2300..2307.json (main run, controller ON, Vivobook).
Rule: the value in force during 1,000-episode block b (episodes 1000b..1000b+999) is the H0 value updated by every controller event with
box <= 1000b (an event at box 1000k applies from block k onward, because the controller runs after episode 1000k, before episode 1000k+1).
Table = ARITHMETIC mean over the 8 streams of the same variant (per variant, not pooled); sleep_every and stm rounded half-up to integers.
lam is never moved and is never read by the learner (A10 section 1.1): not replayed.
Output: replay_tables_main2300.json in the Expt_23_MultiProblem folder (SHA-256 printed; stamp it in the amendment).
  python src\make_replay_tables.py          # build (refuses to overwrite a different existing file unless --force)
  python src\make_replay_tables.py --check  # recompute and compare with the saved file
"""
import sys, json, pathlib, hashlib
import numpy as np

ROOT = pathlib.Path(__file__).resolve().parents[1]
SRC_DIR = ROOT / "results" / "e_streams"
SEEDS = list(range(2300, 2308))
VARIANTS = ("std", "hard")
NB = 20
H0 = dict(tau=2.0, eps=0.10, lr=1e-3, dream=0.5, sleep_every=200, stm=1000, lam=1.0)
KNOBS = ("tau", "eps", "lr", "dream", "sleep_every", "stm")
OUT = ROOT / "replay_tables_main2300.json"


def block_values(d):
    ev = d["meta_events"]
    assert d["n_meta_events"] == len(ev), "meta_events truncated"
    for e in ev:
        assert e.get("kind", "hyper") == "hyper" and e["box"] % 1000 == 0 and 0 < e["box"] <= 20000, e
    ev = sorted(ev, key=lambda e: e["box"])
    cur = dict(H0); out = {k: [] for k in H0}
    for b in range(NB):
        for e in ev:
            if e["box"] == b * 1000:
                old = cur[e["param"]]
                assert abs(old - e["old"]) <= 1e-9 * max(1.0, abs(old)), ("event chain broken", e, old)
                cur[e["param"]] = e["new"]
        for k in H0:
            out[k].append(cur[k])
    return out


def build():
    tab = {"amendment": "A10", "source": "results/e_streams F_<variant>_capped_nat_s2300..2307 (main run, controller ON)",
           "rule": "arithmetic mean over 8 streams of the value in force per 1,000-episode block; event at box 1000k applies from block k; sleep_every/stm rounded half-up; per variant",
           "blocks": NB, "seeds": SEEDS, "input_sha256": {}}
    for v in VARIANTS:
        vals = {k: [] for k in H0}
        for s in SEEDS:
            p = SRC_DIR / f"F_{v}_capped_nat_s{s}.json"
            raw = p.read_bytes(); tab["input_sha256"][p.name] = hashlib.sha256(raw).hexdigest()[:16]
            bv = block_values(json.loads(raw))
            for k in H0:
                vals[k].append(bv[k])
        t = {}
        for k in KNOBS:
            m = np.mean(np.array(vals[k], float), axis=0)
            arr = np.array(vals[k], float)
            same = np.all(arr == arr[0], axis=0)   # blocks where all 8 streams agree keep the exact value (no float-mean noise)
            m = np.where(same, arr[0], np.array([float(f"{x:.12g}") for x in m]))
            t[k] = [int(np.floor(x + 0.5)) for x in m] if k in ("sleep_every", "stm") else [float(x) for x in m]
        assert vals["lam"] and all(x == 1.0 for row in vals["lam"] for x in row), "lambda moved?"
        tab[v] = t
    return tab


def sha(p):
    return hashlib.sha256(pathlib.Path(p).read_bytes()).hexdigest()


if __name__ == "__main__":
    tab = build(); txt = json.dumps(tab, indent=1)
    if "--check" in sys.argv:
        saved = json.loads(OUT.read_text())
        assert saved == tab, "saved table differs from recomputation"
        print("CHECK OK", sha(OUT))
    else:
        if OUT.exists() and OUT.read_text() != txt and "--force" not in sys.argv:
            sys.exit("exists and differs; use --force")
        OUT.write_text(txt)
        print("written", OUT, "SHA-256", sha(OUT))