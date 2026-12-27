r"""Analysis of A12b (Experiment X, DESIGN.md Amendment A12b). Reads results_A12b/streams (80 streams: F_off, F_on, F_expl, F_tau, F_eps
x std/hard x seeds 2900-2907). Per-stream value = mean over the 4 test splits of mean(S1/ref) at 20,000 episodes.
  FRESH (confirmatory): evals_fresh, indices 1000-1049, refs results/refs_fresh;  OLD (sensitivity): evals, indices 0-49, refs results/refs.
A replay arm is F_off with the controller's knob(s) put in. E_X = (F_off - F_X)/(F_off - F_on) = share of the gap REPRODUCED by X; R_X = 1 - E_X.
Contrasts per variant (paired by seed, n=8), in this fixed gatekeeping order:
  G      = F_off - F_on;                          predicted > 0
  C_expl = F_expl - (F_on + F_off)/2;             predicted < 0  (E_expl > 1/2)
  C_tau  = F_tau  - (F_on + F_off)/2;             predicted < 0  (E_tau  > 1/2)
  C_eps  = F_eps  - (0.25*F_on + 0.75*F_off);     predicted > 0  (E_eps  < 1/4)
Stats (A9/A10/A12): paired t two-sided, Holm over the 2 variants within each contrast; exact Wilcoxon and exact sign-flip permutation, each Holm.
'supported' = t-Holm < 0.05 AND perm-Holm < 0.10 AND W-Holm < 0.10 AND predicted sign; 'opposite direction' = t-Holm < 0.05, wrong sign.
Gatekeeping within a variant: a contrast is claimable only if all earlier contrasts are supported (later ones still reported).
Per variant: CONFIRMED iff all four supported; EXPLORATION CONFIRMED (split other) iff G and C_expl supported but not both C_tau and C_eps;
REFUTED iff G supported and C_expl opposite; MIXED iff G supported otherwise; UNINFORMATIVE iff G not supported.
Overall H_X: CONFIRMED iff CONFIRMED in both; EXPLORATION CONFIRMED iff each variant CONFIRMED or EXPLORATION CONFIRMED (split other);
REFUTED iff REFUTED in both; else MIXED / INCONCLUSIVE. Verdict on FRESH; OLD = sensitivity.
Secondary: S1 TOST F_expl - F_on within +-0.010; S2 additivity E_tau + E_eps vs E_expl; S3 top-choice agreement (blocks 10-19);
S4 near-perfection (share of instances at/near ref; G and E_expl by tertile of checkpoint-0 per-problem S1/ref); S5 curves, sleeps, fidelity.
  python src\analyze_a12b.py                # refuses unless all 80 streams are complete
  python src\analyze_a12b.py --selftest     # synthetic data only
"""
import sys, pathlib, csv, glob, json, argparse, tempfile, shutil
import numpy as np
from scipy import stats
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import analyze_baselines as AB
import analyze_cal as AC      # score_evals, load_refs_fresh, paired_perm_p, verdict (reused unchanged)

ROOT = AB.ROOT
SPLITS = AB.SPLITS
VARIANTS = ("std", "hard")
ARMS = ("F_off", "F_on", "F_expl", "F_tau", "F_eps")
SEEDS = list(range(2900, 2908))
CK = ("0", "1000", "2000", "5000", "10000", "20000")
TABLE = ROOT / "replay_tables_a10on2500.json"
REPLAY = {"F_off": (), "F_on": (), "F_expl": ("tau", "eps"), "F_tau": ("tau",), "F_eps": ("eps",)}
H0 = {"lr": 1e-3, "dream": 0.5, "sleep_every": 200, "stm": 1000, "lam": 1.0}
DELTA = 0.010
RNG = np.random.default_rng(20261006)
ORDER = ("G", "C_expl", "C_tau", "C_eps")
CONTRASTS = {
    "G": ("F_off - F_on (gap replicates)", +1, lambda m: (m["F_off"], m["F_on"])),
    "C_expl": ("F_expl - midpoint(F_on, F_off) (E_expl > 1/2)", -1, lambda m: (m["F_expl"], 0.5 * (m["F_on"] + m["F_off"]))),
    "C_tau": ("F_tau - midpoint(F_on, F_off) (E_tau > 1/2)", -1, lambda m: (m["F_tau"], 0.5 * (m["F_on"] + m["F_off"]))),
    "C_eps": ("F_eps - three-quarter point 0.25 F_on + 0.75 F_off (E_eps < 1/4)", +1, lambda m: (m["F_eps"], 0.25 * m["F_on"] + 0.75 * m["F_off"])),
}


def anneal(i):
    f = min(1.0, i / 5000)
    return 2.0 + (0.25 - 2.0) * f, 0.10 + (0.01 - 0.10) * f


def boot_mean(d, n=10000, lo=2.5, hi=97.5):
    d = np.asarray(d, float); b = [RNG.choice(d, len(d)).mean() for _ in range(n)]
    return float(np.percentile(b, lo)), float(np.percentile(b, hi))


def boot_E(off, on, arm, n=10000):
    off, on, arm = map(np.asarray, (off, on, arm)); m = len(off); es = []
    for _ in range(n):
        i = RNG.integers(0, m, m); den = (off[i] - on[i]).mean()
        es.append(((off[i] - arm[i]).mean() / den) if abs(den) > 1e-15 else float("nan"))
    es = np.array(es, float); es = es[np.isfinite(es)]
    return float(np.percentile(es, 2.5)), float(np.percentile(es, 97.5))


def boot_additivity(off, on, ex, ta, ep, n=10000):
    off, on, ex, ta, ep = map(np.asarray, (off, on, ex, ta, ep)); m = len(off); out = []
    for _ in range(n):
        i = RNG.integers(0, m, m); den = (off[i] - on[i]).mean()
        if abs(den) > 1e-15:
            out.append(((off[i] - ta[i]).mean() + (off[i] - ep[i]).mean() - (off[i] - ex[i]).mean()) / den)
    return float(np.percentile(out, 2.5)), float(np.percentile(out, 97.5))


def holm(ps):
    return AB.holm(np.array(ps, float))


def per_problem(ev, refs, variant, cond, indices):
    """(n_splits*n_idx, 3) matrix of S1/ref per problem and rep, splits in SPLITS order."""
    rows = []
    for sp in SPLITS:
        S1 = np.array(ev[sp]["S1"], float).reshape(len(indices), 3)
        ref = np.array([float(refs[(variant, cond, sp, k)]["ref"]) for k in indices])
        rows.append(S1 / ref[:, None])
    return np.vstack(rows)


def load_streams(folder, refs_old, refs_fresh):
    out = {}
    for f in sorted(glob.glob(str(pathlib.Path(folder) / "*_capped_nat_s*.json"))):
        j = json.load(open(f))
        if j.get("arm") not in ARMS or j.get("seed") not in SEEDS:
            continue
        so = {ck: AC.score_evals(ev, refs_old, j["variant"], j["cond"], range(50)) for ck, ev in j["evals"].items()}
        ef = j.get("evals_fresh", {})
        sf = {ck: AC.score_evals(ev, refs_fresh, j["variant"], j["cond"], range(1000, 1050)) for ck, ev in ef.items()}
        pp = {ck: per_problem(ef[ck], refs_fresh, j["variant"], j["cond"], range(1000, 1050)) for ck in ("0", "20000") if ck in ef}
        j.pop("train_frac", None)
        out[(j["arm"], j["variant"], j["seed"])] = dict(score_old=so, score_fresh=sf, pp_fresh=pp, j=j)
    return out


def integrity(dct):
    miss = [(a, v, s) for a in ARMS for v in VARIANTS for s in SEEDS if (a, v, s) not in dct]
    bad = []
    for (a, v, s), rec in dct.items():
        j = rec["j"]
        if j.get("n_ep") != 20000 or set(j["evals"]) != set(CK) or set(j.get("evals_fresh", {})) != set(CK):
            bad.append((a, v, s, "evals")); continue
        x = j.get("A12b")
        if not x or len(x.get("realised_h_per_block", [])) != 20 or "dq_blocks" not in x:
            bad.append((a, v, s, "A12b block"))
        elif list(x["replayed_knobs"]) != list(REPLAY[a]):
            bad.append((a, v, s, "replayed_knobs"))
    return miss, bad


def scores(dct, arm, v, which, ck="20000"):
    key = "score_fresh" if which == "fresh" else "score_old"
    return np.array([dct[(arm, v, s)][key][ck] for s in SEEDS])


def variant_verdict(p):
    g, ce, ct, cp = (p[c] for c in ORDER)
    if g != "supported":
        return f"UNINFORMATIVE (G={g})"
    if ce == "supported" and ct == "supported" and cp == "supported":
        return "CONFIRMED"
    if ce == "supported":
        return f"EXPLORATION CONFIRMED (split other: C_tau={ct}; C_eps={cp})"
    if ce == "opposite direction":
        return "REFUTED"
    return f"MIXED (C_expl={ce}; C_tau={ct}; C_eps={cp})"


def overall_verdict(vs):
    if all(x == "CONFIRMED" for x in vs):
        return "CONFIRMED"
    if all(x == "CONFIRMED" or x.startswith("EXPLORATION CONFIRMED") for x in vs):
        return "EXPLORATION CONFIRMED"
    if all(x == "REFUTED" for x in vs):
        return "REFUTED"
    return "MIXED / INCONCLUSIVE"


def analyse_split(dct, which, md, rows_csv):
    label = "FRESH (confirmatory)" if which == "fresh" else "OLD (sensitivity)"
    md.append(f"\n## {label}: scores at 20,000 episodes (mean over 8 seeds)\n\n| variant | " + " | ".join(ARMS) + " |\n|---|" + "---|" * len(ARMS))
    means = {}
    for v in VARIANTS:
        means[v] = {a: scores(dct, a, v, which) for a in ARMS}
        md.append(f"| {v} | " + " | ".join(f"{means[v][a].mean():.4f}" for a in ARMS) + " |")
    per = {v: {} for v in VARIANTS}
    for cid in ORDER:
        clabel, pred, fn = CONTRASTS[cid]
        rows = []
        for v in VARIANTS:
            left, right = fn(means[v]); d = left - right
            pt = stats.ttest_rel(left, right).pvalue
            pw = stats.wilcoxon(d, method="exact", alternative="two-sided").pvalue if np.any(d != 0) else 1.0
            rows.append((v, left, right, d, pt, AC.paired_perm_p(d), pw))
        ht = holm([r[4] for r in rows]); hp = holm([r[5] for r in rows]); hw = holm([r[6] for r in rows])
        md.append(f"\n### {cid}: {clabel}; predicted sign {'+' if pred > 0 else '-'}\n\n"
                  "| variant | n | left | right | mean d | 95% boot CI | SD | d_z | t p | Holm(t) | perm p | Holm(perm) | W p | Holm(W) | verdict | claimable |\n"
                  "|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|")
        for (v, left, right, d, pt, pp, pw), a1, a2, a3 in zip(rows, ht, hp, hw):
            lo, hi = boot_mean(d); sd = d.std(ddof=1); dz = d.mean() / sd if sd > 0 else float("nan")
            ver = AC.verdict(a1, a2, a3, d.mean(), pred)
            gate = all(per[v][c] == "supported" for c in ORDER[:ORDER.index(cid)])
            per[v][cid] = ver
            claim = ("yes" if ver == "supported" else "no") if gate else "not claimable (gate closed)"
            md.append(f"| {v} | {len(d)} | {left.mean():.4f} | {right.mean():.4f} | {d.mean():+.4f} | [{lo:+.4f}, {hi:+.4f}] | {sd:.4f} | {dz:.2f} | "
                      f"{pt:.4g} | {a1:.4g} | {pp:.4g} | {a2:.4g} | {pw:.4g} | {a3:.4g} | {ver} | {claim} |")
            md.append(f"\nPer-seed d ({v}): " + ", ".join(f"s{s}: {x:+.4f}" for s, x in zip(SEEDS, d)) + "\n")
            rows_csv.append(dict(split=which, contrast=cid, variant=v, n=len(d), left_mean=left.mean(), right_mean=right.mean(), d_mean=d.mean(),
                                 ci_lo=lo, ci_hi=hi, sd_d=sd, dz=dz, p_t=pt, p_holm_t=a1, p_perm=pp, p_holm_perm=a2, p_wilcoxon=pw,
                                 p_holm_wilcoxon=a3, verdict=ver, claimable=claim))
    md.append("\n### Share of the gap reproduced, E_X = (F_off - F_X)/(F_off - F_on) (R_X = 1 - E_X); 95% joint bootstrap (10,000)\n\n"
              "| variant | F_off - F_on | E_expl [CI] | E_tau [CI] | E_eps [CI] | R_expl | R_tau | R_eps |\n|---|---|---|---|---|---|---|---|")
    E = {}
    for v in VARIANTS:
        m = means[v]; gap = (m["F_off"] - m["F_on"]).mean(); E[v] = {}
        cells = []
        for a in ("F_expl", "F_tau", "F_eps"):
            e = (m["F_off"] - m[a]).mean() / gap if abs(gap) > 1e-15 else float("nan")
            lo, hi = boot_E(m["F_off"], m["F_on"], m[a]); E[v][a] = e
            cells.append(f"{e:+.3f} [{lo:+.3f}, {hi:+.3f}]")
            rows_csv.append(dict(split=which, contrast="E_" + a[2:], variant=v, d_mean=e, ci_lo=lo, ci_hi=hi, verdict="descriptive"))
        md.append(f"| {v} | {gap:+.4f} | " + " | ".join(cells) + " | " + " | ".join(f"{1 - E[v][a]:+.3f}" for a in ("F_expl", "F_tau", "F_eps")) + " |")
    md.append("\nE_expl > 3/4 (descriptive): " + "; ".join(f"{v} {'yes' if E[v]['F_expl'] > 0.75 else 'no'} ({E[v]['F_expl']:+.3f})" for v in VARIANTS) + "\n")
    # S1 TOST
    md.append(f"\n### S1 (secondary): closed loop vs schedule - TOST equivalence of F_expl - F_on within +-{DELTA}\n\n"
              "| variant | mean d | p (d > -delta) | Holm | p (d < +delta) | Holm | 90% boot CI | equivalent? |\n|---|---|---|---|---|---|---|---|")
    p_lo = [stats.ttest_1samp(means[v]["F_expl"] - means[v]["F_on"], -DELTA, alternative="greater").pvalue for v in VARIANTS]
    p_hi = [stats.ttest_1samp(means[v]["F_expl"] - means[v]["F_on"], DELTA, alternative="less").pvalue for v in VARIANTS]
    h_lo, h_hi = holm(p_lo), holm(p_hi); s1 = {}
    for i, v in enumerate(VARIANTS):
        d = means[v]["F_expl"] - means[v]["F_on"]; lo, hi = boot_mean(d, lo=5, hi=95)
        eq = bool(h_lo[i] < 0.05 and h_hi[i] < 0.05 and lo > -DELTA and hi < DELTA); s1[v] = eq
        md.append(f"| {v} | {d.mean():+.4f} | {p_lo[i]:.4g} | {h_lo[i]:.4g} | {p_hi[i]:.4g} | {h_hi[i]:.4g} | [{lo:+.4f}, {hi:+.4f}] | {'yes' if eq else 'no'} |")
        rows_csv.append(dict(split=which, contrast="S1_TOST_expl_on", variant=v, d_mean=d.mean(), ci_lo=lo, ci_hi=hi, verdict=("equivalent" if eq else "not shown")))
    # S2 additivity
    md.append("\n### S2 (secondary): additivity E_tau + E_eps - E_expl (0 = additive)\n\n| variant | E_tau + E_eps | E_expl | difference | 95% joint boot CI |\n|---|---|---|---|---|")
    for v in VARIANTS:
        m = means[v]; lo, hi = boot_additivity(m["F_off"], m["F_on"], m["F_expl"], m["F_tau"], m["F_eps"])
        md.append(f"| {v} | {E[v]['F_tau'] + E[v]['F_eps']:+.3f} | {E[v]['F_expl']:+.3f} | {E[v]['F_tau'] + E[v]['F_eps'] - E[v]['F_expl']:+.3f} | [{lo:+.3f}, {hi:+.3f}] |")
    vv = {v: variant_verdict(per[v]) for v in VARIANTS}
    ov = overall_verdict(list(vv.values()))
    md.append(f"\n### Decision ({label})\n")
    for v in VARIANTS:
        md.append(f"* {v}: **{vv[v]}**")
    md.append(f"\n**H_X on this split: {ov}.**\n")
    return dict(means=means, per=per, vv=vv, overall=ov, E=E, s1=s1)


def checks(dct, md):
    md.append("\n## Checks and secondary diagnostics (S3-S5)\n")
    tab = json.loads(TABLE.read_text())
    for a in ARMS:
        if a == "F_on":
            continue
        dmax = 0.0; rmax = 0.0
        for v in VARIANTS:
            for s in SEEDS:
                for b, r in enumerate(dct[(a, v, s)]["j"]["A12b"]["realised_h_per_block"]):
                    at, ae = anneal(1000 * b + 999)
                    dmax = max(dmax, abs(r["tau"] - (tab[v]["tau"][b] if "tau" in REPLAY[a] else at)),
                               abs(r["eps"] - (tab[v]["eps"][b] if "eps" in REPLAY[a] else ae)))
                    rmax = max(rmax, max(abs(r[k] - H0[k]) for k in H0))
        md.append(f"* {a}: max |realised tau/eps - expected (table or anneal)| = {dmax:.3e}; max |rest knobs + lam - H0| = {rmax:.3e}.")
    for a in ARMS:
        ns = [dct[(a, v, s)]["j"].get("n_meta_events", 0) for v in VARIANTS for s in SEEDS]
        md.append(f"* {a} n_meta_events: min {min(ns)} max {max(ns)}" + (" (expected 0)" if a != "F_on" else ""))
    md.append("\n### Sleeps per stream at 20k (non-F_on arms keep sleep_every 200 -> 100)\n\n| variant | " + " | ".join(ARMS) + " |\n|---|" + "---|" * len(ARMS))
    for v in VARIANTS:
        md.append(f"| {v} | " + " | ".join(
            (lambda sl: f"{np.mean(sl):.1f} ({min(sl)}-{max(sl)})")([dct[(a, v, s)]["j"]["A12b"]["realised_h_per_block"][-1]["sleeps"] for s in SEEDS])
            for a in ARMS) + " |")
    md.append("\n### Implied dream-continuation tau at block 19, max(tau, 0.3) * 1.5 (mean over seeds)\n\n| variant | " + " | ".join(ARMS) + " |\n|---|" + "---|" * len(ARMS))
    for v in VARIANTS:
        md.append(f"| {v} | " + " | ".join(f"{np.mean([max(dct[(a, v, s)]['j']['A12b']['realised_h_per_block'][19]['tau'], 0.3) * 1.5 for s in SEEDS]):.3f}" for a in ARMS) + " |")
    # S3 agreement
    md.append("\n### S3 top-choice agreement, blocks 10-19 (sampled == greedy top; training decisions with >1 candidate)\n\n"
              "Pre-specified expectation: <= 0.25 for F_on, F_expl, F_tau; >= 0.45 for F_off, F_eps.\n\n| variant | " + " | ".join(ARMS) + " | as expected? | r(agreement, fresh score), 40 streams |\n|---|" + "---|" * (len(ARMS) + 2))
    for v in VARIANTS:
        ag = {}; xs, ys = [], []
        for a in ARMS:
            vals = []
            for s in SEEDS:
                dq = dct[(a, v, s)]["j"]["A12b"]["dq_blocks"]
                nd = np.array(dq["n_decisions_gt1"][10:20], float); na = np.array(dq["n_sampled_eq_top"][10:20], float)
                x = na.sum() / nd.sum() if nd.sum() > 0 else float("nan"); vals.append(x)
                xs.append(x); ys.append(dct[(a, v, s)]["score_fresh"]["20000"])
            ag[a] = float(np.nanmean(vals))
        ok = all(ag[a] <= 0.25 for a in ("F_on", "F_expl", "F_tau")) and all(ag[a] >= 0.45 for a in ("F_off", "F_eps"))
        r = float(np.corrcoef(xs, ys)[0, 1]) if np.std(xs) > 0 and np.std(ys) > 0 else float("nan")
        md.append(f"| {v} | " + " | ".join(f"{ag[a]:.3f}" for a in ARMS) + f" | {'yes' if ok else 'no'} | {r:+.3f} |")
    md.append("\n(Correlation is descriptive only: agreement and score share a cause.)\n")
    # S4 near-perfection
    md.append("\n### S4 near-perfection check (FRESH, 20k)\n\nShare of problem-instances (problem x rep) with S1/ref >= 1.0 and >= 0.98:\n\n| variant | " + " | ".join(ARMS) + " |\n|---|" + "---|" * len(ARMS))
    for v in VARIANTS:
        md.append(f"| {v} | " + " | ".join(
            (lambda q: f"{(q >= 1.0).mean():.3f} / {(q >= 0.98).mean():.3f}")(np.concatenate([dct[(a, v, s)]["pp_fresh"]["20000"].ravel() for s in SEEDS]))
            for a in ARMS) + " |")
    md.append("\nG and E_expl by tertile of the per-problem checkpoint-0 S1/ref (learning-independent; tertiles formed within each seed):\n\n"
              "| variant | max ck-0 diff across arms | tertile | F_off | F_on | F_expl | G | E_expl |\n|---|---|---|---|---|---|---|---|")
    for v in VARIANTS:
        dif = max(float(np.max(np.abs(dct[(a, v, s)]["pp_fresh"]["0"] - dct[("F_off", v, s)]["pp_fresh"]["0"]))) for a in ARMS for s in SEEDS)
        tert = {t: {a: [] for a in ("F_off", "F_on", "F_expl")} for t in range(3)}
        for s in SEEDS:
            q0 = dct[("F_off", v, s)]["pp_fresh"]["0"].mean(axis=1)
            rank = np.argsort(np.argsort(q0, kind="stable"), kind="stable"); tt = (3 * rank) // len(q0)
            for a in ("F_off", "F_on", "F_expl"):
                q20 = dct[(a, v, s)]["pp_fresh"]["20000"].mean(axis=1)
                for t in range(3):
                    tert[t][a].append(q20[tt == t].mean())
        for t, name in enumerate(("low", "mid", "high")):
            o, n, e = (np.array(tert[t][a]) for a in ("F_off", "F_on", "F_expl"))
            g = (o - n).mean(); ee = (o - e).mean() / g if abs(g) > 1e-15 else float("nan")
            md.append(f"| {v} | {dif:.2e} | {name} | {o.mean():.4f} | {n.mean():.4f} | {e.mean():.4f} | {g:+.4f} | {ee:+.3f} |")


def analyse(folder, outdir, allow_partial=False):
    refs_old = AB.load_refs(); refs_fresh = AC.load_refs_fresh()
    dct = load_streams(folder, refs_old, refs_fresh)
    miss, bad = integrity(dct)
    if (miss or bad) and not allow_partial:
        print(f"A12b analysis refused: missing {len(miss)} bad {len(bad)}", miss[:3], bad[:3]); sys.exit(2)
    md = ["# A12b (Experiment X): exploration cause of the controller deficit - analysis (generated by analyze_a12b.py)\n",
          f"Streams: {len(dct)}/80 in `{folder}`. Seeds 2900-2907, n=8 pairs per variant. Score = S1/ref, 4-split mean, at 20k. "
          "Replay table replay_tables_a10on2500.json. A replay arm = F_off + the controller's knob(s); E_X = share of the gap reproduced. "
          "Verdict on FRESH (1000-1049); OLD (0-49) is sensitivity.\n"]
    rows = []
    fresh = analyse_split(dct, "fresh", md, rows)
    old = analyse_split(dct, "old", md, rows)
    md.append(f"\n## Experiment X verdict (FRESH): H_X {fresh['overall']}\n")
    md.append(f"Old-split sensitivity: {old['overall']}" + (" (agrees)." if old["overall"] == fresh["overall"] else " (DIFFERS; the fresh verdict stands).") + "\n")
    if not (miss or bad):
        checks(dct, md)
    md.append("\n## Score by checkpoint (FRESH; mean over seeds)\n\n| variant | arm | " + " | ".join(CK) + " |\n|---|---|" + "---|" * len(CK))
    for v in VARIANTS:
        for a in ARMS:
            ks = [(a, v, s) for s in SEEDS if (a, v, s) in dct]
            if ks:
                md.append(f"| {v} | {a} | " + " | ".join(f"{np.mean([dct[k]['score_fresh'][c] for k in ks]):.4f}" for c in CK) + " |")
    odir = pathlib.Path(outdir) if pathlib.Path(outdir).is_absolute() else ROOT / outdir
    odir.mkdir(parents=True, exist_ok=True)
    (odir / "a12b_summary.md").write_text("\n".join(md) + "\n", encoding="utf-8")
    tab = ["# A12b Experiment X - table\n", "Score = S1/ref @ 20k, 4-split mean, n=8 seeds (2900-2907). FRESH = confirmatory. E = share of gap reproduced.\n"]
    for which, res in (("FRESH (confirmatory)", fresh), ("OLD (sensitivity)", old)):
        tab.append(f"\n## {which}\n")
        for v in VARIANTS:
            m = res["means"][v]; gap = (m["F_off"] - m["F_on"]).mean()
            tab.append(f"\n### {v}\n\n| arm | mean | vs F_off | E (share of gap reproduced) |\n|---|---|---|---|")
            for a in ARMS:
                dd = (m[a] - m["F_off"]).mean()
                tab.append(f"| {a} | {m[a].mean():.4f} | {dd:+.4f} | {-dd / gap if abs(gap) > 1e-15 else float('nan'):+.3f} |")
            tab.append("\n" + "; ".join(f"{c}={res['per'][v][c]}" for c in ORDER) + f" -> **{res['vv'][v]}**; S1 equivalence F_expl~F_on: {'yes' if res['s1'][v] else 'no'}\n")
        tab.append(f"\n**H_X: {res['overall']}**\n")
    (odir / "a12b_table.md").write_text("\n".join(tab) + "\n", encoding="utf-8")
    keys = sorted({k for r in rows for k in r})
    with open(odir / "a12b_summary.csv", "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, keys); w.writeheader(); w.writerows(rows)
    print("\n".join(md).encode("ascii", "replace").decode("ascii")); print(f"\nwritten to {odir}")
    return fresh, old


def make_synthetic(tmp, refs_old, refs_fresh, levels, seed=1):
    rng = np.random.default_rng(seed)
    tab = json.loads(TABLE.read_text())
    p = pathlib.Path(tmp) / "streams"; p.mkdir(parents=True, exist_ok=True)
    def ev(indices, refs, v, lvl, r):
        out = {}
        for sp in SPLITS:
            ref = np.array([float(refs[(v, "capped_nat", sp, k)]["ref"]) for k in indices])
            out[sp] = {"S1": (ref[:, None] * (lvl + r.normal(0, 0.003, (len(indices), 3)))).ravel().tolist(), "free": [100] * (3 * len(indices))}
        return out
    for vi, v in enumerate(VARIANTS):
        for s in SEEDS:
            ck0_old = ev(range(50), refs_old, v, 0.75, np.random.default_rng((vi, s, 0)))
            ck0_fr = ev(range(1000, 1050), refs_fresh, v, 0.75, np.random.default_rng((vi, s, 1)))
            for a in ARMS:
                lvl = levels[v][a] + rng.normal(0, 0.003)
                evals = {ck: (ck0_old if ck == "0" else ev(range(50), refs_old, v, lvl, rng)) for ck in CK}
                evf = {ck: (ck0_fr if ck == "0" else ev(range(1000, 1050), refs_fresh, v, lvl, rng)) for ck in CK}
                real = []
                for b in range(20):
                    at, ae = anneal(1000 * b + 999)
                    r = {"tau": tab[v]["tau"][b] if "tau" in REPLAY[a] else (1.0 if a == "F_on" else at),
                         "eps": tab[v]["eps"][b] if "eps" in REPLAY[a] else (0.05 if a == "F_on" else ae), "block": b,
                         "sleeps": (3 if a == "F_on" else 5) * (b + 1)}
                    r.update(H0)
                    real.append(r)
                agree = 15 if a in ("F_on", "F_expl", "F_tau") else 60
                j = dict(arm=a, variant=v, cond="capped_nat", seed=s, n_ep=20000, evals=evals, evals_fresh=evf, meta_events=[],
                         n_meta_events=(60 if a == "F_on" else 0),
                         A12b={"replayed_knobs": list(REPLAY[a]), "realised_h_per_block": real,
                               "dq_blocks": {"n_decisions_gt1": [100] * 20, "n_sampled_eq_top": [agree] * 20, "sum_top_prob": [agree * 0.9] * 20}})
                (p / f"{a}_{v}_capped_nat_s{s}.json").write_text(json.dumps(j))
    return str(p)


def selftest():
    refs_old, refs_fresh = AB.load_refs(), AC.load_refs_fresh()
    lv = lambda off, on, ex, ta, ep: {v: {"F_off": off, "F_on": on, "F_expl": ex, "F_tau": ta, "F_eps": ep} for v in VARIANTS}
    scen = [
        ("CONFIRMED", lv(0.90, 0.84, 0.841, 0.85, 0.895), lambda vv: all(x == "CONFIRMED" for x in vv.values())),
        ("EXPLORATION CONFIRMED", lv(0.90, 0.84, 0.845, 0.88, 0.895), lambda vv: all(x.startswith("EXPLORATION CONFIRMED") for x in vv.values())),
        ("REFUTED", lv(0.90, 0.84, 0.89, 0.89, 0.895), lambda vv: all(x == "REFUTED" for x in vv.values())),
        ("MIXED / INCONCLUSIVE", lv(0.86, 0.86, 0.86, 0.86, 0.86), lambda vv: all(x.startswith("UNINFORMATIVE") for x in vv.values())),
    ]
    for want, levels, vcheck in scen:
        tmp = tempfile.mkdtemp(prefix="a12b_selftest_")
        try:
            folder = make_synthetic(tmp, refs_old, refs_fresh, levels)
            fresh, old = analyse(folder, str(pathlib.Path(tmp) / "out"))
            assert fresh["overall"] == want and old["overall"] == want, (want, fresh["overall"], old["overall"], fresh["vv"])
            assert vcheck(fresh["vv"]), fresh["vv"]
            if want == "CONFIRMED":
                for v in VARIANTS:
                    assert abs(fresh["E"][v]["F_expl"] - 59 / 60) < 0.08 and abs(fresh["E"][v]["F_eps"] - 5 / 60) < 0.08
                    assert fresh["s1"][v] is True                 # F_expl - F_on = +0.001, well inside 0.010
            if want == "EXPLORATION CONFIRMED":
                txt = (pathlib.Path(tmp) / "out" / "a12b_summary.md").read_text(encoding="utf-8")
                assert "not claimable (gate closed)" in txt       # C_eps after failed C_tau
                assert all(fresh["per"][v]["C_tau"] == "opposite direction" for v in VARIANTS)
            txt = (pathlib.Path(tmp) / "out" / "a12b_summary.md").read_text(encoding="utf-8")
            assert "S3 top-choice agreement" in txt and "S4 near-perfection" in txt and "max |realised tau/eps" in txt
            for f in ("a12b_summary.md", "a12b_table.md", "a12b_summary.csv"):
                assert (pathlib.Path(tmp) / "out" / f).exists()
        finally:
            shutil.rmtree(tmp, ignore_errors=True)
        print(f"SELFTEST scenario {want}: OK")
    tmp = tempfile.mkdtemp(prefix="a12b_selftest_")
    try:
        folder = make_synthetic(tmp, refs_old, refs_fresh, scen[0][1])  # partial
        pathlib.Path(folder, "F_tau_hard_capped_nat_s2903.json").unlink()
        try:
            analyse(folder, str(pathlib.Path(tmp) / "out")); raise AssertionError("partial not refused")
        except SystemExit as e:
            assert e.code == 2
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    print("SELFTEST partial-refusal: OK\nSELFTEST ALL OK")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--streams", default="results_A12b/streams"); ap.add_argument("--out", default="analysis_A12b")
    ap.add_argument("--allow-partial", action="store_true"); ap.add_argument("--selftest", action="store_true")
    a = ap.parse_args()
    if a.selftest:
        selftest(); return
    analyse(a.streams, a.out, a.allow_partial)


if __name__ == "__main__":
    main()