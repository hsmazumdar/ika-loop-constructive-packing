r"""A11-F0: frozen references for the FRESH test indices 1000-1049 (capped_nat only; std+hard x 4 test splits).
Same procedure as src/run_refs.py (not edited): uniform/hand/CEM-hand/beam64/rollout-beam; ref = max(beam seeds, rollout, hand_mean60).
Writes results/refs_fresh/refs_{variant}_capped_nat_{split}.csv with the same columns; index column is 1000..1049.
  python src\run_refs_fresh.py
"""
import os
for k in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS"):
    os.environ[k] = "1"
import sys, time, pathlib, csv
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import numpy as np
from multiprocessing import Pool
import variants as V, baselines as B
from env import Env
import run_refs as RR

ROOT = pathlib.Path(__file__).resolve().parents[1]
INDICES = list(range(1000, 1050))
COND = "capped_nat"


def unit(a):
    variant, split, j = a
    return RR.unit((variant, COND, split, j))


if __name__ == "__main__":
    outdir = ROOT / "results" / "refs_fresh"
    outdir.mkdir(parents=True, exist_ok=True)
    # verify CEM weights exist
    for v in V.VARIANTS:
        assert RR.cem_w(v, COND) is not None, v
    nw = int(os.environ.get("NW", "16"))
    groups = [(v, s) for v in V.VARIANTS for s in V.TEST_SPLITS]
    print(f"fresh refs: {len(groups)} groups x {len(INDICES)} problems; nw={nw}", flush=True)
    with Pool(nw) as pool:
        for v, s in groups:
            f = outdir / f"refs_{v}_{COND}_{s}.csv"
            if f.exists():
                print(f"exists {f.name}", flush=True); continue
            t = time.time()
            rows = pool.map(unit, [(v, s, j) for j in INDICES])
            with open(str(f) + ".tmp", "w", newline="") as fh:
                w = csv.writer(fh); w.writerow(RR.COLS); w.writerows(rows)
            os.replace(str(f) + ".tmp", f)
            print(f"{v} {COND} {s}: {len(rows)} problems {time.time()-t:.0f}s", flush=True)
    print("done", outdir)