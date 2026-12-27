r"""A11-F0: verify the fresh test indices 1000-1049 are spec-hash disjoint from old test 0-49, dev 0-149, and a sample of the train pool.
  python src\check_fresh_split.py
"""
import sys, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import numpy as np
import variants as V
import generator as G

FRESH = range(1000, 1050)
OLD = range(50)
DEV = range(150)
TRAIN_SAMPLE = 5000   # DESIGN says check against train pool used; sample + full unique check on first 20000 is expensive; we check 0..19999 hashes for capped_nat both variants


def hashes(variant, split, indices, cond="capped_nat"):
    return {V.make(variant, split, j, cond).spec_hash() for j in indices}


def main():
    report = []
    ok = True
    for v in ("std", "hard"):
        fr = {}
        for sp in V.TEST_SPLITS:
            fr[sp] = hashes(v, sp, FRESH)
            assert len(fr[sp]) == 50, (v, sp, len(fr[sp]))
        old = {sp: hashes(v, sp, OLD) for sp in V.TEST_SPLITS}
        dev = hashes(v, "dev", DEV)
        # train pool: all indices 0..19999 (TRAIN_POOL in run_e_streams)
        print(f"hashing train pool for {v}...", flush=True)
        tr = hashes(v, "train", range(20000))
        report.append(f"## {v}")
        report.append(f"train unique={len(tr)} (of 20000); dev unique={len(dev)}")
        for sp in V.TEST_SPLITS:
            o_ov = len(fr[sp] & old[sp]); t_ov = len(fr[sp] & tr); d_ov = len(fr[sp] & dev)
            cross = {sp2: len(fr[sp] & fr[sp2]) for sp2 in V.TEST_SPLITS if sp2 != sp}
            report.append(f"{sp}: fresh unique=50; overlap old={o_ov} train={t_ov} dev={d_ov}; cross-fresh={cross}")
            if o_ov or t_ov or d_ov:
                ok = False
        # also old vs train (sanity of existing split)
        for sp in V.TEST_SPLITS:
            report.append(f"  (sanity) old {sp} vs train overlap={len(old[sp] & tr)}")
    text = "\n".join(report)
    print(text)
    out = pathlib.Path(__file__).resolve().parents[1] / "analysis_A11" / "fresh_split_disjointness.md"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("# Fresh-split disjointness (A11-F0)\n\nIndices 1000-1049 vs old 0-49, dev 0-149, train 0-19999 (capped_nat).\n\n" + text + f"\n\n**Verdict: {'PASS' if ok else 'FAIL'}**\n", encoding="utf-8")
    if not ok:
        sys.exit(2)
    print("PASS", out)


if __name__ == "__main__":
    main()