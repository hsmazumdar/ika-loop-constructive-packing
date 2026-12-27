r"""Analysis of the A10 mechanism decomposition (DESIGN.md Amendment A10). Reads results_A10/streams (64 streams).
Per-stream value = mean over the 4 test splits of mean(S1/ref) at a checkpoint (same scoring as analyze_ctrlon.py / analyze_ctrloff.py).
Contrasts per variant (std and hard co-primary), paired by seed 2500-2507 (n=8):
  G  : d = F_off - F_on;                   predicted mean > 0  (gap replicates)
  C1 : d = F_expl - (F_on + F_off)/2;       predicted mean > 0  (F_expl above the midpoint: recovers at least half)
  C2 : d = F_rest - (0.75*F_on + 0.25*F_off); predicted mean < 0 (F_rest below the quarter-point: recovers little)
Test: paired t (two-sided), Holm over the 2 variants within each contrast; sensitivities: exact two-sided Wilcoxon signed-rank
and exact paired sign-flip permutation, each Holm over the 2 variants.
'supported' = paired-t-Holm < 0.05 AND perm-Holm < 0.10 AND Wilcoxon-Holm < 0.10 AND mean(d) has the predicted sign;
'opposite direction' = same significance with the opposite sign; 'survives paired t only' / 'not supported' as in A9.
Per-variant: CONFIRMED iff G, C1 and C2 all supported; REFUTED iff G supported and C1 opposite; MIXED iff G supported and neither;
UNINFORMATIVE iff G not supported. Overall: H_M confirmed iff CONFIRMED in BOTH variants; partially confirmed iff in one;
refuted iff REFUTED in both; otherwise mixed/inconclusive.
Descriptive: recovery fractions R_expl = mean(F_expl-F_on)/mean(F_off-F_on) and R_rest likewise, with 95% percentile bootstrap over the
8 seeds (resampling all four arms jointly, 10,000 resamples); checkpoint curves; agreement fraction (dq_blocks); lambda events.
  python src\analyze_mech.py
  python src\analyze_mech.py --selftest
"""
import sys, pathlib, csv, glob, json, argparse, itertools, tempfile, shutil
import numpy as np
from scipy import stats
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import analyze_baselines as AB

ROOT = AB.ROOT
SPLITS = AB.SPLITS
VARIANTS = ("std", "hard")
ARMS = ("F_off", "F_on", "F_expl", "F_rest")
SEEDS = list(range(2500, 2508))
CK = ("0", "1000", "2000", "5000", "10000", "20000")
RNG = np.random.default_rng(20261005)
CONTRASTS = (
    ("G",  "F_off - F_on (gap replicates)",              +1, lambda o, n, e, r: o - n),
    ("C1", "F_expl - midpoint(F_on, F_off) (recovers >= 1/2)", +1, lambda o, n, e, r: e - 0.5 * (n + o)),
    ("C2", "F_rest - quarter-point (recovers < 1/4)",    -1, lambda o, n, e, r: r - (0.75 * n + 0.25 * o)),
)


def load_streams(folder, refs):
    out = {}
    for f in sorted(glob.glob(str(pathlib.Path(folder) / "*_capped_nat_s*.json"))):
        j = json.load(open(f))
        if j.get("arm") not in ARMS:
            continue
        sc = {}
        for ck, ev in j["evals"].items():
            per = []
            for sp in SPLITS:
                S1 = np.array(ev[sp]["S1"], float).reshape(50, 3)
                ref = np.array([float(refs[(j["variant"], j["cond"], sp, k)]["ref"]) for k in range(50)])
                per.append(float((S1 / ref[:, None]).mean()))
            sc[ck] = float(np.mean(per))
        out[(j["arm"], j["variant"], j["seed"])] = dict(score=sc, j=j)
    return out


def paired_perm_p(d):
    d = np.asarray(d, float); obs = abs(d.mean()); c = n = 0
    for s in itertools.product((-1, 1), repeat=len(d)):
        c += abs((np.array(s) * d).mean()) >= obs - 1e-12; n += 1
    return c / n


def boot_mean(d, n=10000):
    d = np.asarray(d, float); b = [RNG.choice(d, len(d)).mean() for _ in range(n)]
    return float(np.percentile(b, 2.5)), float(np.percentile(b, 97.5))


def boot_recovery(off, on, arm, n=10000):
    """Joint bootstrap of R = mean(arm-on)/mean(off-on) over the 8 seeds."""
    off, on, arm = map(np.asarray, (off, on, arm)); m = len(off); rs = []
    for _ in range(n):
        i = RNG.integers(0, m, m); den = (off[i] - on[i]).mean()
        rs.append(((arm[i] - on[i]).mean() / den) if abs(den) > 1e-15 else float("nan"))
    rs = np.array(rs, float); rs = rs[np.isfinite(rs)]
    return float(np.percentile(rs, 2.5)), float(np.percentile(rs, 97.5))


def holm(ps):
    return AB.holm(np.array(ps, float))


def verdict(ht, hp, hw, dmean, pred):
    """pred = +1 if predicted mean(d) > 0, -1 if predicted mean(d) < 0."""
    if ht < 0.05 and hp < 0.10 and hw < 0.10 and (dmean * pred) > 0:
        return "supported"
    if ht < 0.05 and (dmean * pred) < 0:
        return "opposite direction"
    if ht < 0.05 and (dmean * pred) > 0:
        return "survives paired t only"
    return "not supported"


def scores(dct, arm, v, ck="20000"):
    return np.array([dct[(arm, v, s)]["score"][ck] for s in SEEDS])


def integrity(dct):
    miss = [(a, v, s) for a in ARMS for v in VARIANTS for s in SEEDS if (a, v, s) not in dct]
    bad = []
    for (a, v, s), rec in dct.items():
        j = rec["j"]
        if j.get("n_ep") != 20000 or set(j["evals"]) != set(CK):
            bad.append((a, v, s, "evals/n_ep"))
        if "A10" not in j or "dq_blocks" not in j["A10"] or "realised_h_per_block" not in j["A10"]:
            bad.append((a, v, s, "A10 keys"))
        elif len(j["A10"]["realised_h_per_block"]) != 20:
            bad.append((a, v, s, "realised len"))
        if a == "F_on" and j.get("n_meta_events", 0) == 0:
            bad.append((a, v, s, "F_on no meta events"))
        if a != "F_on" and j.get("n_meta_events", 0) != 0:
            bad.append((a, v, s, "non-F_on has meta events"))
    return miss, bad


def analyse(folder, outdir, allow_partial=False):
    refs = AB.load_refs()
    dct = load_streams(folder, refs)
    miss, bad = integrity(dct)
    if (miss or bad) and not allow_partial:
        print(f"A10 analysis refused: missing {len(miss)} streams, integrity issues {len(bad)}."); print(miss[:5], bad[:5]); sys.exit(2)
    n = len(dct)
    md = [f"# A10: mechanism decomposition (generated by analyze_mech.py)\n",
          f"Streams: {n}/64 in `{folder}`. Paired by seed 2500-2507; n = 8 pairs per variant. "
          f"Score = fraction of reference at 20,000 episodes, mean over the 4 test splits (same as A8/A9).\n",
          f"Hypothesis H_M: the controller loss is caused by the exploration schedule (tau/eps). "
          f"Operationally: F_expl recovers at least half of (F_off - F_on), F_rest recovers little (< quarter).\n"]
    if bad:
        md.append(f"Integrity notes (allowed under --allow-partial): {bad}\n")

    # ---- arm means ----
    md.append("\n## Per-arm means at 20,000 episodes\n\n| variant | F_off | F_on | F_expl | F_rest | gap (off-on) |\n|---|---|---|---|---|---|")
    means = {}
    for v in VARIANTS:
        m = {a: scores(dct, a, v) for a in ARMS}
        means[v] = m
        md.append(f"| {v} | {m['F_off'].mean():.4f} | {m['F_on'].mean():.4f} | {m['F_expl'].mean():.4f} | {m['F_rest'].mean():.4f} | {(m['F_off']-m['F_on']).mean():+.4f} |")

    # ---- contrasts ----
    rows_csv = []; per_var_verdict = {}
    for cid, clabel, pred, fn in CONTRASTS:
        rows = []
        for v in VARIANTS:
            o, n_, e, r = means[v]["F_off"], means[v]["F_on"], means[v]["F_expl"], means[v]["F_rest"]
            d = fn(o, n_, e, r)
            pt = stats.ttest_rel(d + 0, np.zeros(len(d))).pvalue   # one-sample = paired against 0
            # equivalent: ttest_rel of left vs right constructed below for clarity of reporting
            if cid == "G":
                left, right = o, n_
            elif cid == "C1":
                left, right = e, 0.5 * (n_ + o)
            else:
                left, right = r, 0.75 * n_ + 0.25 * o
            pt = stats.ttest_rel(left, right).pvalue
            pw = stats.wilcoxon(d, method="exact", alternative="two-sided").pvalue
            pp = paired_perm_p(d)
            rows.append((v, left, right, d, pt, pp, pw))
        ht = holm([r[4] for r in rows]); hp = holm([r[5] for r in rows]); hw = holm([r[6] for r in rows])
        md.append(f"\n## Contrast {cid}: {clabel}\n\n"
                  f"| variant | n | left mean | right mean | mean d | 95% boot CI | SD of d | d_z | paired t p | Holm(t) | perm p | Holm(perm) | Wilcoxon p | Holm(W) | verdict |\n"
                  f"|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|")
        for (v, left, right, d, pt, pp, pw), a1, a2, a3 in zip(rows, ht, hp, hw):
            lo, hi = boot_mean(d); sd = d.std(ddof=1); dz = d.mean() / sd if sd > 0 else float("nan")
            ver = verdict(a1, a2, a3, d.mean(), pred)
            md.append(f"| {v} | {len(d)} | {left.mean():.4f} | {right.mean():.4f} | {d.mean():+.4f} | [{lo:+.4f}, {hi:+.4f}] | {sd:.4f} | {dz:.2f} | {pt:.4g} | {a1:.4g} | {pp:.4g} | {a2:.4g} | {pw:.4g} | {a3:.4g} | {ver} |")
            md.append("Per-seed d (" + v + "): " + ", ".join(f"s{s}: {di:+.4f}" for s, di in zip(SEEDS, d)))
            rows_csv.append(dict(contrast=cid, variant=v, n=len(d), left_mean=left.mean(), right_mean=right.mean(),
                                 d_mean=d.mean(), ci_lo=lo, ci_hi=hi, sd_d=sd, dz=dz, p_t=pt, p_holm_t=a1,
                                 p_perm=pp, p_holm_perm=a2, p_wilcoxon=pw, p_holm_wilcoxon=a3, verdict=ver, predicted_sign=pred))
            per_var_verdict.setdefault(v, {})[cid] = ver

    # ---- recovery fractions (descriptive) ----
    md.append("\n## Recovery fractions (descriptive; no verdict)\n\n"
              "R_expl = mean(F_expl - F_on) / mean(F_off - F_on); R_rest likewise. "
              "95% percentile bootstrap over the 8 seeds, resampling all four arms jointly (10,000 resamples).\n\n"
              "| variant | R_expl | 95% boot CI | R_rest | 95% boot CI | R_expl + R_rest |\n|---|---|---|---|---|---|")
    for v in VARIANTS:
        o, n_, e, r = means[v]["F_off"], means[v]["F_on"], means[v]["F_expl"], means[v]["F_rest"]
        gap = (o - n_).mean()
        re_ = (e - n_).mean() / gap; rr = (r - n_).mean() / gap
        loe, hie = boot_recovery(o, n_, e); lor, hir = boot_recovery(o, n_, r)
        md.append(f"| {v} | {re_:+.3f} | [{loe:+.3f}, {hie:+.3f}] | {rr:+.3f} | [{lor:+.3f}, {hir:+.3f}] | {re_+rr:+.3f} |")
        rows_csv.append(dict(contrast="R_expl", variant=v, d_mean=re_, ci_lo=loe, ci_hi=hie, verdict="descriptive"))
        rows_csv.append(dict(contrast="R_rest", variant=v, d_mean=rr, ci_lo=lor, ci_hi=hir, verdict="descriptive"))

    # ---- per-variant and overall H_M ----
    md.append("\n## Pre-specified verdict on H_M\n")
    md.append("Decision rule (DESIGN.md Amendment A10): per variant, CONFIRMED iff G, C1 and C2 are all 'supported'; "
              "REFUTED iff G is 'supported' and C1 is 'opposite direction'; MIXED iff G is 'supported' and neither; "
              "UNINFORMATIVE iff G is not 'supported'. Overall: H_M confirmed iff CONFIRMED in BOTH variants; "
              "partially confirmed iff in one; refuted iff REFUTED in both; otherwise mixed/inconclusive.\n")
    overall = []
    for v in VARIANTS:
        g, c1, c2 = per_var_verdict[v]["G"], per_var_verdict[v]["C1"], per_var_verdict[v]["C2"]
        if g == "supported" and c1 == "supported" and c2 == "supported":
            vv = "CONFIRMED"
        elif g == "supported" and c1 == "opposite direction":
            vv = "REFUTED"
        elif g == "supported":
            vv = f"MIXED (G supported; C1={c1}; C2={c2})"
        else:
            vv = f"UNINFORMATIVE (G={g})"
        overall.append(vv)
        md.append(f"* **{v}:** {vv}  (G={g}; C1={c1}; C2={c2})")
    if all(x == "CONFIRMED" for x in overall):
        hm = "CONFIRMED"
    elif all(x == "REFUTED" for x in overall):
        hm = "REFUTED"
    elif any(x == "CONFIRMED" for x in overall) and not any(x.startswith("REFUTED") for x in overall):
        hm = "PARTIALLY CONFIRMED"
    else:
        hm = "MIXED / INCONCLUSIVE"
    md.append(f"\n**Overall H_M (exploration is the cause): {hm}.**\n")

    # ---- checkpoints ----
    md.append("\n## Score by checkpoint (mean over streams)\n\n| variant | arm | " + " | ".join(CK) + " |\n|---|---|" + "---|" * len(CK))
    for v in VARIANTS:
        for a in ARMS:
            vals = [np.mean([dct[(a, v, s)]["score"][c] for s in SEEDS]) for c in CK]
            md.append(f"| {v} | {a} | " + " | ".join(f"{u:.4f}" for u in vals) + " |")

    # ---- agreement fraction ----
    md.append("\n## Top-choice agreement (descriptive; acting decisions with n>1; mean over streams)\n\n"
              "| variant | arm | frac agree @1k / 5k / 10k / 20k | mean p_top @1k / 5k / 10k / 20k |\n|---|---|---|---|")
    for v in VARIANTS:
        for a in ARMS:
            fr, pt = [], []
            for s in SEEDS:
                dq = dct[(a, v, s)]["j"]["A10"]["dq_blocks"]
                nd = np.array(dq["n_decisions_gt1"], float); na = np.array(dq["n_sampled_eq_top"], float); sp = np.array(dq["sum_top_prob"], float)
                fr.append(na / np.maximum(nd, 1)); pt.append(sp / np.maximum(nd, 1))
            fr, pt = np.array(fr), np.array(pt)
            idxs = [0, 4, 9, 19]
            md.append(f"| {v} | {a} | " + " / ".join(f"{fr[:, i].mean():.3f}" for i in idxs) + " | " + " / ".join(f"{pt[:, i].mean():.3f}" for i in idxs) + " |")

    # ---- lambda / surprises ----
    n_lam = 0
    for s in SEEDS:
        for v in VARIANTS:
            j = dct[("F_on", v, s)]["j"]
            n_lam += sum(1 for e in j["meta_events"] if e.get("param") == "lam")
    md.append(f"\n## Surprises / checks\n\n* Lambda events in all 16 F_on streams: **{n_lam}** (dead knob; still never moves).\n")
    # realised fidelity for F_expl / F_rest
    tab = json.loads((ROOT / "replay_tables_main2300.json").read_text())
    max_abs = {"F_expl": {}, "F_rest": {}}
    for a, knobs in (("F_expl", ("tau", "eps")), ("F_rest", ("lr", "dream", "sleep_every", "stm"))):
        for v in VARIANTS:
            diffs = []
            for s in SEEDS:
                real = dct[(a, v, s)]["j"]["A10"]["realised_h_per_block"]
                for b, rec in enumerate(real):
                    for k in knobs:
                        diffs.append(abs(rec[k] - tab[v][k][b]))
            max_abs[a][v] = max(diffs) if diffs else float("nan")
        md.append(f"* Replay fidelity {a}: max |realised - table| over streams/blocks/knobs = "
                  + ", ".join(f"{v} {max_abs[a][v]:.3e}" for v in VARIANTS) + ".\n")
    # F_off / F_on meta events
    for a, expect in (("F_off", 0), ("F_expl", 0), ("F_rest", 0)):
        ns = [dct[(a, v, s)]["j"]["n_meta_events"] for v in VARIANTS for s in SEEDS]
        md.append(f"* {a} n_meta_events: min {min(ns)} max {max(ns)} (expected {expect}).\n")
    ns = [dct[("F_on", v, s)]["j"]["n_meta_events"] for v in VARIANTS for s in SEEDS]
    md.append(f"* F_on n_meta_events: mean {np.mean(ns):.1f} range {min(ns)}-{max(ns)}.\n")

    odir = pathlib.Path(outdir) if pathlib.Path(outdir).is_absolute() else ROOT / outdir
    odir.mkdir(parents=True, exist_ok=True)
    (odir / "mech_summary.md").write_text("\n".join(md) + "\n", encoding="utf-8")
    # compact table for the paper
    tab_md = ["# A10 mechanism table\n",
              "Score = S1/ref at 20k, mean over 4 test splits. n = 8 seeds (2500-2507). "
              "G = F_off - F_on; C1 = F_expl - midpoint; C2 = F_rest - quarter-point. "
              "Verdict rule = A9 paired Holm/Wilcoxon/permutation with the sign predicted by H_M.\n"]
    for v in VARIANTS:
        m = means[v]
        gap = (m["F_off"] - m["F_on"]).mean()
        re_ = (m["F_expl"] - m["F_on"]).mean() / gap; rr = (m["F_rest"] - m["F_on"]).mean() / gap
        tab_md.append(f"\n## {v}\n\n| arm | mean score | vs F_on | recovery of gap |\n|---|---|---|---|")
        tab_md.append(f"| F_off | {m['F_off'].mean():.4f} | {(m['F_off']-m['F_on']).mean():+.4f} | 1.000 (by definition) |")
        tab_md.append(f"| F_on  | {m['F_on'].mean():.4f} | 0 | 0 |")
        tab_md.append(f"| F_expl | {m['F_expl'].mean():.4f} | {(m['F_expl']-m['F_on']).mean():+.4f} | {re_:+.3f} |")
        tab_md.append(f"| F_rest | {m['F_rest'].mean():.4f} | {(m['F_rest']-m['F_on']).mean():+.4f} | {rr:+.3f} |")
        tab_md.append(f"\nContrasts: G={per_var_verdict[v]['G']}; C1={per_var_verdict[v]['C1']}; C2={per_var_verdict[v]['C2']}. "
                      f"Variant verdict: {overall[VARIANTS.index(v)]}.\n")
    tab_md.append(f"\n**Overall H_M: {hm}.**\n")
    (odir / "mech_table.md").write_text("\n".join(tab_md) + "\n", encoding="utf-8")
    # csv
    keys = sorted({k for r in rows_csv for k in r})
    with open(odir / "mech_summary.csv", "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, keys); w.writeheader(); w.writerows(rows_csv)
    print("\n".join(md)); print(f"\nwritten to {odir}")
    return hm, overall, means


def make_synthetic(tmp, refs):
    rng = np.random.default_rng(1)
    def write(arm, v, seed, level):
        evals = {}
        for ck in CK:
            ev = {}
            for sp in SPLITS:
                ref = np.array([float(refs[(v, "capped_nat", sp, k)]["ref"]) for k in range(50)])
                ev[sp] = {"S1": (ref[:, None] * (level + rng.normal(0, 0.005, (50, 3)))).ravel().tolist(), "free": [100] * 150}
            evals[ck] = ev
        a10 = {"dq_blocks": {"n_decisions_gt1": [1000]*20, "n_sampled_eq_top": [100]*20, "sum_top_prob": [80.0]*20, "note": "synth"},
               "realised_h_per_block": [{"tau": 2.0, "eps": 0.1, "lr": 1e-3, "lam": 1.0, "dream": 0.5, "sleep_every": 200, "stm": 1000, "block": b, "sleeps": 0} for b in range(20)],
               "tables_sha256": None}
        j = dict(arm=arm, variant=v, cond="capped_nat", seed=seed, n_ep=20000, train_frac=[0.7]*20000, evals=evals, runtime_s=1.0,
                 meta_events=[], n_meta_events=0, A10=a10)
        if arm == "F_on":
            j["meta_events"] = [dict(box=2000, epoch=2, kind="hyper", param="tau", old=2.0, new=1.8, probe_at_change=70.0)]
            j["n_meta_events"] = 1
        p = pathlib.Path(tmp) / "streams"; p.mkdir(parents=True, exist_ok=True)
        (p / f"{arm}_{v}_capped_nat_s{seed}.json").write_text(json.dumps(j))
    # synthetic: F_off 0.90, F_on 0.84, F_expl 0.88 (recovers 2/3), F_rest 0.85 (recovers 1/6) -> should CONFIRM
    for v in VARIANTS:
        for s in SEEDS:
            write("F_off", v, s, 0.90); write("F_on", v, s, 0.84); write("F_expl", v, s, 0.88); write("F_rest", v, s, 0.85)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--streams", default="results_A10/streams")
    ap.add_argument("--out", default="analysis_A10")
    ap.add_argument("--allow-partial", action="store_true")
    ap.add_argument("--selftest", action="store_true")
    a = ap.parse_args()
    if a.selftest:
        tmp = tempfile.mkdtemp(prefix="a10_selftest_"); refs = AB.load_refs(); make_synthetic(tmp, refs)
        print("SELFTEST on SYNTHETIC data only (random numbers, no real result)\n")
        analyse(str(pathlib.Path(tmp) / "streams"), str(pathlib.Path(tmp) / "out"), allow_partial=True)
        shutil.rmtree(tmp, ignore_errors=True); return
    analyse(a.streams, a.out, a.allow_partial)


if __name__ == "__main__":
    main()