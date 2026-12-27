"""Analysis of the same-seed controller on/off contrast (DESIGN.md Amendment A9). Written BEFORE any A9 stream existed; tested only on synthetic data (--selftest).
Per-stream value = mean over the 4 test splits of mean(S1/ref) at a checkpoint (same scoring as analyze_ctrloff.py / analyze_e.py; frozen refs).
PRIMARY (per variant, std and hard co-primary): paired by seed, d_s = score(F controller OFF, i9 streams) - score(Fon, controller ON), seeds 2400-2407 (n=8).
  paired t (two-sided), Holm over the 2 variants; sensitivities: exact two-sided Wilcoxon signed-rank and exact paired sign-flip permutation, each Holm over the 2 variants.
  'supported' = paired-t-Holm < 0.05 AND perm-Holm < 0.10 AND Wilcoxon-Holm < 0.10 AND mean(d) > 0; 'survives paired t only' = paired-t-Holm < 0.05 and mean(d) > 0 only;
  paired-t-Holm < 0.05 with mean(d) < 0 = 'opposite direction (controller ON higher)'; else 'not supported'.  Claim confirmed only if supported in BOTH variants.
  Controller-off F streams: results_ctrloff_i9 (seeds 2400-2405) then results_ctrloff_i9b (2406-2407), so that both members of every pair were run on the i9.
  Sensitivity: same contrast with the i7 streams (results_ctrloff_i7, the A8 primary data) for seeds 2406-2407.
SECONDARY (exploratory): (a) Fon vs A8 N (Welch / permutation / MWU, Holm over the 2 variants, same verdict rule with Fon as 'F');
  (b) descriptive: Fon vs main-run F (controller on, seeds 2300-2307; results/e_streams): difference + bootstrap CI, no verdict;
  (c) descriptive: tau / eps / sleep-interval trajectories of Fon, counts of controller changes, score by checkpoint for Fon / F(off) / N, generated-data quality.
The script refuses to analyse a partial set (needs all 16 Fon streams) unless --allow-partial (reserved for the synthetic self-test).
Usage: python src\analyze_ctrlon.py [--out analysis_ctrlon]      |      python src\analyze_ctrlon.py --selftest"""
import sys, pathlib, csv, glob, json, argparse, itertools, tempfile, shutil
import numpy as np
from scipy import stats
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import analyze_baselines as AB
ROOT = AB.ROOT; SPLITS = AB.SPLITS; VARIANTS = ("std", "hard"); SEEDS = list(range(2400, 2408)); RNG = np.random.default_rng(20261003)
CK = ("0", "1000", "2000", "5000", "10000", "20000")


def load_dir(d, refs, arm):
    """-> {(variant, seed): dict(score per ckpt, json)} for stream files of this arm in folder d (relative to ROOT or absolute)."""
    out = {}
    for f in sorted(glob.glob(str(ROOT / d / f"{arm}_*_capped_nat_s*.json"))):
        j = json.load(open(f)); sc = {}
        if j.get("arm") != arm: continue
        for ck, ev in j["evals"].items():
            per = []
            for sp in SPLITS:
                S1 = np.array(ev[sp]["S1"], float).reshape(50, 3)
                ref = np.array([float(refs[(j["variant"], j["cond"], sp, k)]["ref"]) for k in range(50)])
                per.append(float((S1 / ref[:, None]).mean()))
            sc[ck] = float(np.mean(per))
        out[(j["variant"], j["seed"])] = dict(score=sc, j=j, folder=d)
    return out


def merge_first_wins(dirs, refs, arm):
    out = {}
    for d in dirs:
        for k, v in load_dir(d, refs, arm).items():
            out.setdefault(k, v)
    return out


def paired_perm_p(d):
    d = np.asarray(d, float); obs = abs(d.mean()); c = 0; n = 0
    for s in itertools.product((-1, 1), repeat=len(d)):
        c += abs((np.array(s) * d).mean()) >= obs - 1e-12; n += 1
    return c / n


def welch_perm_mwu(x, y):
    return (stats.ttest_ind(x, y, equal_var=False).pvalue, AB.perm_p(x, y), stats.mannwhitneyu(x, y, alternative="two-sided").pvalue)


def boot_mean(d, n=10000):
    d = np.asarray(d, float); b = [RNG.choice(d, len(d)).mean() for _ in range(n)]
    return float(np.percentile(b, 2.5)), float(np.percentile(b, 97.5))


def boot_diff(a, b, n=10000):
    bs = [RNG.choice(a, len(a)).mean() - RNG.choice(b, len(b)).mean() for _ in range(n)]
    return float(np.percentile(bs, 2.5)), float(np.percentile(bs, 97.5))


def verdict_paired(ht, hp, hw, d):
    if ht < 0.05 and d < 0:
        return "opposite direction (controller ON higher), paired-t-Holm < 0.05"
    if ht < 0.05 and hp < 0.10 and hw < 0.10 and d > 0:
        return "supported"
    return "survives paired t only" if (ht < 0.05 and d > 0) else "not supported"


def verdict_unpaired(hw, hp, hm, d):
    if hw < 0.05 and d < 0:
        return "opposite direction (Fon lower), Welch-Holm < 0.05"
    if hw < 0.05 and hp < 0.10 and hm < 0.10:
        return "supported (Fon higher)"
    return "survives Welch only" if hw < 0.05 else "not supported"


def scores(dct, v, seeds=SEEDS, ck="20000"):
    return np.array([dct[(v, s)]["score"][ck] for s in seeds if (v, s) in dct])


def trajectories(dct, v):
    """per 1,000-episode controller epoch: tau, eps, sleep_every in force for each stream (events apply from their 'box')."""
    res = {"tau": [], "eps": [], "sleep_every": []}; nev = []
    for s in SEEDS:
        if (v, s) not in dct: continue
        j = dct[(v, s)]["j"]; h = dict(tau=2.0, eps=0.10, sleep_every=200)
        ev = sorted([e for e in j["meta_events"] if e["kind"] == "hyper" and e["param"] in h], key=lambda e: e["box"])
        nev.append(j.get("n_meta_events", len(j["meta_events"])))
        traj = {k: [] for k in h}
        for box in range(1000, 20001, 1000):
            for e in ev:
                if e["box"] <= box: h[e["param"]] = e["new"]
            ev = [e for e in ev if e["box"] > box]
            for k in h: traj[k].append(h[k])
        for k in h: res[k].append(traj[k])
    return {k: np.array(v_) for k, v_ in res.items()}, nev


def quality(dct, v):
    q = []
    for s in SEEDS:
        if (v, s) in dct:
            tf = np.array(dct[(v, s)]["j"]["train_frac"], float); q.append(tf.reshape(-1, 1000).mean(1))
    return np.array(q)


def holm(ps):
    return AB.holm(np.array(ps, float))


def analyse(a):
    refs = AB.load_refs()
    on = load_dir(a.on, refs, "Fon")
    n_on = len(on)
    if n_on != 16 and not a.allow_partial:
        print(f"A9 analysis refused: {n_on}/16 Fon streams present in {a.on}. Run it once, after all 16 streams are done."); sys.exit(2)
    off = merge_first_wins(a.off_i9, refs, "F")
    off7 = merge_first_wins(a.off_i7_first, refs, "F")        # sensitivity: i7 first for seeds 2406-2407 (A8 primary data)
    nn = merge_first_wins(a.n_primary, refs, "N")
    main = merge_first_wins([a.main], refs, "F") if a.main else {}
    md = [f"# A9: same-seed controller ON vs OFF (generated by analyze_ctrlon.py)\n",
          f"Fon streams: {n_on}/16 in `{a.on}`. Controller-off F (i9): {', '.join(a.off_i9)} (first folder wins). Paired by seed 2400-2407; n = 8 pairs per variant. Scores = fraction of reference at 20,000 episodes, mean over the 4 test splits.\n"]
    out = []
    # ---------------- PRIMARY ----------------
    def primary(off_dct, label):
        rows = []
        for v in VARIANTS:
            seeds = [s for s in SEEDS if (v, s) in on and (v, s) in off_dct]
            x = np.array([off_dct[(v, s)]["score"]["20000"] for s in seeds]); y = np.array([on[(v, s)]["score"]["20000"] for s in seeds]); d = x - y
            if len(d) < 2: continue
            pt = stats.ttest_rel(x, y).pvalue; pw = stats.wilcoxon(d, method="exact", alternative="two-sided").pvalue; pp = paired_perm_p(d)
            rows.append((v, seeds, x, y, d, pt, pp, pw))
        if not rows: return []
        ht = holm([r[5] for r in rows]); hp = holm([r[6] for r in rows]); hw = holm([r[7] for r in rows])
        md.append(f"\n## {label}\n\n| variant | n pairs | F off mean | F on mean | mean diff (off - on) | 95% boot CI (pairs) | SD of diffs | d_z | paired t p | Holm(t) | perm p | Holm(perm) | Wilcoxon p | Holm(W) | verdict |\n|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|")
        res = []; extra = []
        for (v, seeds, x, y, d, pt, pp, pw), a1, a2, a3 in zip(rows, ht, hp, hw):
            lo, hi = boot_mean(d); sd = d.std(ddof=1); dz = d.mean() / sd if sd > 0 else float("nan"); ver = verdict_paired(a1, a2, a3, d.mean())
            md.append(f"| {v} | {len(d)} | {x.mean():.4f} | {y.mean():.4f} | {d.mean():+.4f} | [{lo:+.4f}, {hi:+.4f}] | {sd:.4f} | {dz:.2f} | {pt:.4g} | {a1:.4g} | {pp:.4g} | {a2:.4g} | {pw:.4g} | {a3:.4g} | {ver} |")
            res.append(dict(set=label, variant=v, n=len(d), off_mean=x.mean(), on_mean=y.mean(), diff=d.mean(), ci_lo=lo, ci_hi=hi, sd_diff=sd, dz=dz, p_t=pt, p_holm_t=a1, p_perm=pp, p_holm_perm=a2, p_wilcoxon=pw, p_holm_wilcoxon=a3, verdict=ver))
            extra.append(f"Per-seed differences ({v}, off - on): " + ", ".join(f"s{s}: {di:+.4f}" for s, di in zip(seeds, d)))
        md.append(""); md.extend(e + "\n" for e in extra)
        v_ok = [r["verdict"] == "supported" for r in res]
        md.append(f"\n**Claim 'switching the controller off improves F on the same seeds':** " + ("CONFIRMED (supported in both variants)" if len(v_ok) == 2 and all(v_ok) else "PARTIALLY confirmed (one variant)" if any(v_ok) else "NOT confirmed") + f" ({label}).")
        return res
    out += primary(off, "PRIMARY: paired, F off from i9 streams (seeds 2400-2405 results_ctrloff_i9, 2406-2407 results_ctrloff_i9b)")
    out += primary(off7, "Sensitivity: paired, F off from the A8 primary streams (2406-2407 from the i7)")
    # ---------------- SECONDARY ----------------
    items = []
    for v in VARIANTS:
        x = scores(on, v); y = scores(nn, v)
        if len(x) > 1 and len(y) > 1: items.append((v, x, y, *welch_perm_mwu(x, y)))
    if items:
        hw = holm([i[3] for i in items]); hp = holm([i[4] for i in items]); hm = holm([i[5] for i in items])
        md.append("\n## Secondary (a): Fon (controller ON) vs A8 N (controller off, plain learner); Welch / permutation / MWU, Holm over the 2 variants (exploratory)\n\n| variant | n | Fon mean | N mean | diff (Fon - N) | 95% boot CI | Holm(Welch) | Holm(perm) | Holm(MWU) | verdict |\n|---|---|---|---|---|---|---|---|---|---|")
        for (v, x, y, pw_, pp_, pm_), a1, a2, a3 in zip(items, hw, hp, hm):
            lo, hi = boot_diff(x, y); ver = verdict_unpaired(a1, a2, a3, x.mean() - y.mean())
            md.append(f"| {v} | {len(x)} v {len(y)} | {x.mean():.4f} | {y.mean():.4f} | {x.mean()-y.mean():+.4f} | [{lo:+.4f}, {hi:+.4f}] | {a1:.4g} | {a2:.4g} | {a3:.4g} | {ver} |")
            out.append(dict(set="secondary a: Fon vs N", variant=v, n=len(x), diff=x.mean() - y.mean(), ci_lo=lo, ci_hi=hi, p_holm_welch=a1, p_holm_perm=a2, p_holm_mwu=a3, verdict=ver))
    if main:
        md.append("\n## Secondary (b), descriptive: Fon (seeds 2400-2407) vs main-run F (controller ON, seeds 2300-2307); no verdict\n\n| variant | n | Fon mean | main-run F mean | diff | 95% boot CI |\n|---|---|---|---|---|---|")
        for v in VARIANTS:
            x = scores(on, v); y = scores(main, v, seeds=range(2300, 2308))
            if len(x) > 1 and len(y) > 1:
                lo, hi = boot_diff(x, y); md.append(f"| {v} | {len(x)} v {len(y)} | {x.mean():.4f} | {y.mean():.4f} | {x.mean()-y.mean():+.4f} | [{lo:+.4f}, {hi:+.4f}] |")
    md.append("\n## Secondary (c), descriptive\n\n**Score by checkpoint (mean over streams)**\n\n| variant | arm | " + " | ".join(CK) + " |\n|---|---|" + "---|" * len(CK))
    for v in VARIANTS:
        for name, dct in (("Fon (ctrl ON)", on), ("F (ctrl off, i9)", off), ("N (ctrl off)", nn)):
            vals = [np.mean([dct[(v, s)]["score"][c] for s in SEEDS if (v, s) in dct]) if any((v, s) in dct for s in SEEDS) else float("nan") for c in CK]
            md.append(f"| {v} | {name} | " + " | ".join(f"{u:.4f}" for u in vals) + " |")
    md.append("\n**Controller trajectories of Fon** (value in force at the end of each 1,000-episode epoch; mean [min-max] over streams). Fixed schedule of the controller-off arm: tau 2.0 -> 0.25 and eps 0.10 -> 0.01 linearly to episode 5,000, sleep interval 200.\n")
    for v in VARIANTS:
        tr, nev = trajectories(on, v)
        if tr["tau"].size == 0: continue
        md.append(f"*{v}* (controller changes per stream: mean {np.mean(nev):.1f}, range {min(nev)}-{max(nev)})\n\n| episodes | tau | eps | sleep interval |\n|---|---|---|---|")
        for i, e in enumerate(range(1000, 20001, 1000)):
            if e in (1000, 2000, 5000, 10000, 15000, 20000):
                f = lambda k, fmt: f"{tr[k][:, i].mean():{fmt}} [{tr[k][:, i].min():{fmt}}-{tr[k][:, i].max():{fmt}}]"
                md.append(f"| {e} | {f('tau', '.2f')} | {f('eps', '.3f')} | {f('sleep_every', '.0f')} |")
        md.append("")
    md.append("**Generated-data quality** (mean training S1/free per 1,000 episodes, mean over streams; first, middle and last round)\n\n| variant | arm | rounds 1 / 10 / 20 |\n|---|---|---|")
    for v in VARIANTS:
        for name, dct in (("Fon", on), ("F off (i9)", off), ("N", nn)):
            q = quality(dct, v)
            if q.size: md.append(f"| {v} | {name} | {q[:, 0].mean():.3f} / {q[:, 9].mean():.3f} / {q[:, 19].mean():.3f} |")
    odir = pathlib.Path(a.out) if pathlib.Path(a.out).is_absolute() else ROOT / a.out
    odir.mkdir(parents=True, exist_ok=True)
    (odir / "ctrlon_summary.md").write_text("\n".join(md) + "\n", encoding="utf-8")
    if out:
        keys = sorted({k for r in out for k in r}); w = csv.DictWriter(open(odir / "ctrlon_summary.csv", "w", newline=""), keys); w.writeheader(); w.writerows(out)
    print("\n".join(md)); print(f"\nwritten to {odir}")


def make_synthetic(tmp, refs):
    """Synthetic streams (random numbers, NOT real results) in the A9/A8 folder layout, to test this script only."""
    rng = np.random.default_rng(1)
    def write(folder, arm, v, seed, level, meta):
        evals = {}
        for ck in CK:
            ev = {}
            for sp in SPLITS:
                ref = np.array([float(refs[(v, "capped_nat", sp, k)]["ref"]) for k in range(50)])
                ev[sp] = {"S1": (ref[:, None] * (level + rng.normal(0, 0.02, (50, 3)))).ravel().tolist(), "free": [100] * 150}
            evals[ck] = ev
        j = dict(arm=arm, variant=v, cond="capped_nat", seed=seed, n_ep=20000, train_frac=rng.uniform(0.6, 0.8, 20000).tolist(), evals=evals, runtime_s=1.0,
                 meta_events=[], n_meta_events=0)
        if meta:
            ev = [dict(box=b, epoch=b // 1000, kind="hyper", param="tau", old=2.0, new=max(0.3, 2.0 - b / 12000.0), probe_at_change=70.0) for b in range(2000, 20001, 1000)]
            j["meta_events"] = ev; j["n_meta_events"] = len(ev)
        p = pathlib.Path(tmp) / folder / "streams"; p.mkdir(parents=True, exist_ok=True)
        (p / f"{arm}_{v}_capped_nat_s{seed}.json").write_text(json.dumps(j))
    for v in VARIANTS:
        for s in SEEDS:
            write("on", "Fon", v, s, 0.80, True)
            write("off_i9", "F", v, s, 0.86 + rng.normal(0, 0.003), False)
            write("off_i7", "F", v, s, 0.86, False)
            write("n_i9", "N", v, s, 0.84, False)
        for s in range(2300, 2308):
            write("main", "F", v, s, 0.80, True)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--on", default="results_ctrlon_i9/streams")
    ap.add_argument("--off-i9", nargs="+", default=["results_ctrloff_i9/streams", "results_ctrloff_i9b/streams"])
    ap.add_argument("--off-i7-first", nargs="+", default=["results_ctrloff_i9/streams", "results_ctrloff_i7/streams", "results_ctrloff_i9b/streams"])
    ap.add_argument("--n-primary", nargs="+", default=["results_ctrloff_i9/streams", "results_ctrloff_i7/streams", "results_ctrloff_i9b/streams"])
    ap.add_argument("--main", default="results/e_streams")
    ap.add_argument("--out", default="analysis_ctrlon"); ap.add_argument("--allow-partial", action="store_true"); ap.add_argument("--selftest", action="store_true")
    a = ap.parse_args()
    if a.selftest:
        tmp = tempfile.mkdtemp(prefix="a9_selftest_"); refs = AB.load_refs(); make_synthetic(tmp, refs)
        t = pathlib.Path(tmp); a.on = str(t / "on" / "streams"); a.off_i9 = [str(t / "off_i9" / "streams")]; a.off_i7_first = [str(t / "off_i7" / "streams")]
        a.n_primary = [str(t / "n_i9" / "streams")]; a.main = str(t / "main" / "streams"); a.out = str(t / "out")
        print("SELFTEST on SYNTHETIC data only (random numbers, no real result)\n")
        analyse(a); shutil.rmtree(tmp, ignore_errors=True); return
    analyse(a)


if __name__ == "__main__":
    main()
