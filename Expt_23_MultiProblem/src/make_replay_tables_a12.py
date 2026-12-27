r"""Amendment A12 (A12-O5 default): replay tables from the A10 F_on streams (controller ON, seeds 2500-2507, i9; results_A10/streams).
Same rule as src/make_replay_tables.py (reused: block_values): value in force per 1,000-episode block (an event at box 1000k applies from
block k), ARITHMETIC mean over the 8 streams of the same variant, blocks where all 8 agree keep the exact value, other means rounded to 12
significant digits; sleep_every and stm rounded half-up to integers. Output: replay_tables_a10on2500.json (SHA-256 printed).
  python src\make_replay_tables_a12.py           # build (refuses to overwrite a different file)
  python src\make_replay_tables_a12.py --check
"""
import sys, json, pathlib, hashlib
import numpy as np
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import make_replay_tables as MRT

ROOT = MRT.ROOT
SRC_DIR = ROOT / "results_A10" / "streams"
SEEDS = list(range(2500, 2508))
OUT = ROOT / "replay_tables_a10on2500.json"


def build():
    tab = {"amendment": "A12", "source": "results_A10/streams F_on_<variant>_capped_nat_s2500..2507 (A10 controller ON, i9)",
           "rule": MRT.build.__doc__ or "as make_replay_tables.py: arithmetic mean per block; event at box 1000k applies from block k; exact value where all agree; sleep_every/stm half-up ints; per variant",
           "blocks": MRT.NB, "seeds": SEEDS, "input_sha256": {}}
    tab["rule"] = "arithmetic mean over 8 streams of the value in force per 1,000-episode block; event at box 1000k applies from block k; exact value where all 8 agree, else 12 significant digits; sleep_every/stm rounded half-up; per variant"
    for v in MRT.VARIANTS:
        vals = {k: [] for k in MRT.H0}
        for s in SEEDS:
            p = SRC_DIR / f"F_on_{v}_capped_nat_s{s}.json"
            raw = p.read_bytes(); tab["input_sha256"][p.name] = hashlib.sha256(raw).hexdigest()[:16]
            bv = MRT.block_values(json.loads(raw))
            for k in MRT.H0:
                vals[k].append(bv[k])
        t = {}
        for k in MRT.KNOBS:
            arr = np.array(vals[k], float)
            m = arr.mean(axis=0)
            same = np.all(arr == arr[0], axis=0)
            m = np.where(same, arr[0], np.array([float(f"{x:.12g}") for x in m]))
            t[k] = [int(np.floor(x + 0.5)) for x in m] if k in ("sleep_every", "stm") else [float(x) for x in m]
        assert all(x == 1.0 for row in vals["lam"] for x in row), "lambda moved?"
        tab[v] = t
    return tab


def sha(p):
    return hashlib.sha256(pathlib.Path(p).read_bytes()).hexdigest()


if __name__ == "__main__":
    tab = build(); txt = json.dumps(tab, indent=1)
    if "--check" in sys.argv:
        assert json.loads(OUT.read_text()) == tab, "saved table differs from recomputation"
        print("CHECK OK", sha(OUT))
    else:
        if OUT.exists() and OUT.read_text() != txt:
            sys.exit("exists and differs")
        OUT.write_text(txt); print("written", OUT, "SHA-256", sha(OUT))