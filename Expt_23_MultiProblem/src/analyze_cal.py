r"""Analysis of A11 FINAL confirmatory streams (DESIGN.md Amendment A11). Reads results_A11_final/streams (80 streams).
Per-stream value = mean over the 4 test splits of mean(S1/ref) at a checkpoint.
  OLD (sensitivity): evals, indices 0-49, refs from results/refs
  FRESH (confirmatory): evals_fresh, indices 1000-1049, refs from results/refs_fresh
Contrasts per variant (std and hard co-primary), paired by seed 2600-2607 (n=8):
  D1 = F_cal - F_off_tuned; predicted > 0 for O-1
  D2 = F_off_tuned - F_on;   predicted > 0 (precondition for O-3)
  D3 = F_cal - (0.75*F_on + 0.25*F_off_tuned); predicted < 0 for O-3
Stats: paired t (two-sided), Holm over 2 variants within each contrast; exact Wilcoxon and exact sign-flip permutation, each Holm.
'supported' = paired-t-Holm < 0.05 AND perm-Holm < 0.10 AND Wilcoxon-Holm < 0.10 AND mean(d) has predicted sign.
delta = 0.010; rho = 1/4 of gap (used via D3 quarter-point).
Outcomes per variant (evaluated in order):
  O-1: D1 supported (F_cal higher). If also 95% boot CI of D1 inside +-delta: 'O-1, but by less than the margin'.
  O-2: not O-1, and TOST equivalence of mean(D1) to 0 within delta (both one-sided t vs -delta and +delta, each Holm over 2 variants < 0.05)
       AND 90% percentile bootstrap CI of mean(D1) inside (-delta, +delta).
  O-3: D2 supported AND D3 supported.
  O-0: none of the above.
Overall experiment outcome: same outcome in BOTH variants (else 'mixed'). Confirmatory claims use FRESH; OLD is sensitivity.
Claims (3.7): recovery CONFIRMED if (O-1 or O-2) in both variants on fresh AND F_cal-F_on supported in both;
  controller better than tuned schedule: O-1 both; design-not-thresholds: O-3 both.
  python src\analyze_cal.py
  python src\analyze_cal.py --selftest
"""
import sys, pathlib, csv, glob, json, argparse, itertools, tempfile, shutil
import numpy as np
from scipy import stats
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import analyze_baselines as AB

ROOT = AB.ROOT
SPLITS = AB.SPLITS
VARIANTS = ("std", "hard")
ARMS = ("F_cal", "F_off_tuned", "F_on", "F_off", "N")
SEEDS = list(range(2600, 2608))
CK = ("0", "1000", "2000", "5000", "10000", "20000")
DELTA = 0.010
RNG = np.random.default_rng(20261005)
CONTRASTS = (
    ("D1", "F_cal - F_off_tuned", +1, lambda c, t, o, f, n: c - t),
    ("D2", "F_off_tuned - F_on", +1, lambda c, t, o, f, n: t - o),
    ("D3", "F_cal - quarter-point(F_on, F_off_tuned)", -1, lambda c, t, o, f, n: c - (0.75 * o + 0.25 * t)),
)


def load_refs_fresh():
    refs = {}
    for f in glob.glob(str(ROOT / "results" / "refs_fresh" / "refs_*.csv")):
        for r in csv.DictReader(open(f)):
            refs[(r["variant"], r["cond"], r["split"], int(r["index"]))] = r
    return refs


def score_evals(ev, refs, variant, cond, indices):
    per = []
    for sp in SPLITS:
        S1 = np.array(ev[sp]["S1"], float).reshape(len(indices), 3)
        ref = np.array([float(refs[(variant, cond, sp, k)]["ref"]) for k in indices])
        per.append(float((S1 / ref[:, None]).mean()))
    return float(np.mean(per))


def load_streams(folder, refs_old, refs_fresh):
    out = {}
    for f in sorted(glob.glob(str(pathlib.Path(folder) / "*_capped_nat_s*.json"))):
        j = json.load(open(f))
        if j.get("arm") not in ARMS:
            continue
        sc_old, sc_fr = {}, {}
        for ck, ev in j["evals"].items():
            sc_old[ck] = score_evals(ev, refs_old, j["variant"], j["cond"], range(50))
        for ck, ev in j["evals_fresh"].items():
            sc_fr[ck] = score_evals(ev, refs_fresh, j["variant"], j["cond"], range(1000, 1050))
        out[(j["arm"], j["variant"], j["seed"])] = dict(score_old=sc_old, score_fresh=sc_fr, j=j)
    return out


def paired_perm_p(d):
    d = np.asarray(d, float); obs = abs(d.mean()); c = n = 0
    for s in itertools.product((-1, 1), repeat=len(d)):
        c += abs((np.array(s) * d).mean()) >= obs - 1e-12; n += 1
    return c / n


def boot_mean(d, n=10000, lo=2.5, hi=97.5):
    d = np.asarray(d, float); b = [RNG.choice(d, len(d)).mean() for _ in range(n)]
    return float(np.percentile(b, lo)), float(np.percentile(b, hi))


def holm(ps):
    return AB.holm(np.array(ps, float))


def verdict(ht, hp, hw, dmean, pred):
    if ht < 0.05 and hp < 0.10 and hw < 0.10 and (dmean * pred) > 0:
        return "supported"
    if ht < 0.05 and (dmean * pred) < 0:
        return "opposite direction"
    if ht < 0.05 and (dmean * pred) > 0:
        return "survives paired t only"
    return "not supported"


def scores(dct, arm, v, which="fresh", ck="20000"):
    key = "score_fresh" if which == "fresh" else "score_old"
    return np.array([dct[(arm, v, s)][key][ck] for s in SEEDS])


def integrity(dct):
    miss = [(a, v, s) for a in ARMS for v in VARIANTS for s in SEEDS if (a, v, s) not in dct]
    bad = []
    for (a, v, s), rec in dct.items():
        j = rec["j"]
        if j.get("n_ep") != 20000 or set(j["evals"]) != set(CK) or set(j.get("evals_fresh", {})) != set(CK):
            bad.append((a, v, s, "evals"))
        if "A11" not in j:
            bad.append((a, v, s, "A11"))
    return miss, bad


def run_contrasts(means, md, rows_csv, label):
    """means[v][arm] = array of 8 scores. Append contrast tables; return per_var verdicts for D1/D2/D3 and d1 arrays."""
    per = {}; d1 = {}
    for cid, clabel, pred, fn in CONTRASTS:
        rows = []
        for v in VARIANTS:
            c, t, o = means[v]["F_cal"], means[v]["F_off_tuned"], means[v]["F_on"]
            f, n = means[v]["F_off"], means[v]["N"]
            d = fn(c, t, o, f, n)
            if cid == "D1":
                left, right = c, t
            elif cid == "D2":
                left, right = t, o
            else:
                left, right = c, 0.75 * o + 0.25 * t
            pt = stats.ttest_rel(left, right).pvalue
            pw = stats.wilcoxon(d, method="exact", alternative="two-sided").pvalue
            pp = paired_perm_p(d)
            rows.append((v, left, right, d, pt, pp, pw))
            if cid == "D1":
                d1[v] = d
        ht = holm([r[4] for r in rows]); hp = holm([r[5] for r in rows]); hw = holm([r[6] for r in rows])
        md.append(f"\n### Contrast {cid}: {clabel}\n\n"
                  f"| variant | n | left | right | mean d | 95% boot CI | SD | d_z | t p | Holm(t) | perm | Holm(p) | W | Holm(W) | verdict |\n"
                  f"|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|")
        for (v, left, right, d, pt, pp, pw), a1, a2, a3 in zip(rows, ht, hp, hw):
            lo, hi = boot_mean(d); sd = d.std(ddof=1); dz = d.mean() / sd if sd > 0 else float("nan")
            ver = verdict(a1, a2, a3, d.mean(), pred)
            md.append(f"| {v} | {len(d)} | {left.mean():.4f} | {right.mean():.4f} | {d.mean():+.4f} | [{lo:+.4f}, {hi:+.4f}] | {sd:.4f} | {dz:.2f} | {pt:.4g} | {a1:.4g} | {pp:.4g} | {a2:.4g} | {pw:.4g} | {a3:.4g} | {ver} |")
            md.append("Per-seed d (" + v + "): " + ", ".join(f"s{s}: {di:+.4f}" for s, di in zip(SEEDS, d)))
            rows_csv.append(dict(split=label, contrast=cid, variant=v, n=len(d), left_mean=left.mean(), right_mean=right.mean(),
                                 d_mean=d.mean(), ci_lo=lo, ci_hi=hi, sd_d=sd, dz=dz, p_t=pt, p_holm_t=a1,
                                 p_perm=pp, p_holm_perm=a2, p_wilcoxon=pw, p_holm_wilcoxon=a3, verdict=ver))
            per.setdefault(v, {})[cid] = ver
    return per, d1


def tost_equivalence(d1_by_v):
    """Return per-variant (p_lo_holm, p_hi_holm, ci90_lo, ci90_hi, equiv_bool)."""
    p_lo, p_hi = [], []
    for v in VARIANTS:
        d = d1_by_v[v]
        p_lo.append(stats.ttest_1samp(d, -DELTA, alternative="greater").pvalue)
        p_hi.append(stats.ttest_1samp(d, DELTA, alternative="less").pvalue)
    h_lo, h_hi = holm(p_lo), holm(p_hi)
    out = {}
    for i, v in enumerate(VARIANTS):
        lo90, hi90 = boot_mean(d1_by_v[v], lo=5, hi=95)  # 90% CI
        equiv = (h_lo[i] < 0.05 and h_hi[i] < 0.05 and lo90 > -DELTA and hi90 < DELTA)
        out[v] = dict(p_lo=p_lo[i], p_hi=p_hi[i], h_lo=h_lo[i], h_hi=h_hi[i], ci90_lo=lo90, ci90_hi=hi90, equiv=equiv)
    return out


def outcome_for_variant(per, d1, tost, v):
    d1v = per[v]["D1"]; d2v = per[v]["D2"]; d3v = per[v]["D3"]
    lo95, hi95 = boot_mean(d1[v])
    if d1v == "supported":
        if -DELTA <= lo95 and hi95 <= DELTA:
            return "O-1, but by less than the margin", d1v, d2v, d3v
        return "O-1", d1v, d2v, d3v
    if tost[v]["equiv"]:
        return "O-2", d1v, d2v, d3v
    if d2v == "supported" and d3v == "supported":
        return "O-3", d1v, d2v, d3v
    return "O-0", d1v, d2v, d3v


def analyse_split(dct, which, md, rows_csv):
    label = "FRESH (confirmatory)" if which == "fresh" else "OLD (sensitivity)"
    md.append(f"\n## {label} - scores at 20,000 episodes\n")
    md.append("| variant | F_cal | F_off_tuned | F_on | F_off | N |\n|---|---|---|---|---|---|")
    means = {}
    for v in VARIANTS:
        m = {a: scores(dct, a, v, which) for a in ARMS}
        means[v] = m
        md.append(f"| {v} | {m['F_cal'].mean():.4f} | {m['F_off_tuned'].mean():.4f} | {m['F_on'].mean():.4f} | {m['F_off'].mean():.4f} | {m['N'].mean():.4f} |")
    # F_off_tuned vs F_off identity check
    md.append("\nF_off_tuned vs F_off (should be near-identical; off idx 00 = incumbent alias):\n")
    for v in VARIANTS:
        d = means[v]["F_off_tuned"] - means[v]["F_off"]
        md.append(f"* {v}: mean diff {d.mean():+.6f}, max |d| {np.max(np.abs(d)):.6f}")
    per, d1 = run_contrasts(means, md, rows_csv, which)
    tost = tost_equivalence(d1)
    md.append(f"\n### TOST equivalence of D1 to 0 within delta={DELTA} (for O-2)\n\n"
              f"| variant | p (>/−δ) | Holm | p (</+δ) | Holm | 90% boot CI | equiv? |\n|---|---|---|---|---|---|---|")
    for v in VARIANTS:
        t = tost[v]
        md.append(f"| {v} | {t['p_lo']:.4g} | {t['h_lo']:.4g} | {t['p_hi']:.4g} | {t['h_hi']:.4g} | [{t['ci90_lo']:+.4f}, {t['ci90_hi']:+.4f}] | {t['equiv']} |")
    md.append("\n### Pre-specified outcomes\n")
    outcomes = {}
    for v in VARIANTS:
        out, d1v, d2v, d3v = outcome_for_variant(per, d1, tost, v)
        outcomes[v] = out
        md.append(f"* **{v}: {out}** (D1={d1v}; D2={d2v}; D3={d3v})")
    uniq = set(outcomes.values())
    # treat 'O-1, but by less than the margin' as O-1 family for overall matching
    def fam(o):
        return "O-1" if o.startswith("O-1") else o
    fams = {fam(outcomes[v]) for v in VARIANTS}
    overall = outcomes[VARIANTS[0]] if len(fams) == 1 else "mixed (" + "; ".join(f"{v}={outcomes[v]}" for v in VARIANTS) + ")"
    md.append(f"\n**Overall on this split: {overall}.**\n")
    # descriptive
    md.append("\n### Descriptive paired diffs (no verdict; mean [95% boot CI])\n\n| variant | F_cal−F_on | F_cal−F_off | F_cal−N | F_off_tuned−F_off | F_off_tuned−N |\n|---|---|---|---|---|---|")
    for v in VARIANTS:
        def row(a, b):
            d = means[v][a] - means[v][b]; lo, hi = boot_mean(d); return f"{d.mean():+.4f} [{lo:+.4f}, {hi:+.4f}]"
        md.append(f"| {v} | {row('F_cal','F_on')} | {row('F_cal','F_off')} | {row('F_cal','N')} | {row('F_off_tuned','F_off')} | {row('F_off_tuned','N')} |")
    # F_cal - F_on support (for claim 3.7 recovery)
    rows = []
    for v in VARIANTS:
        d = means[v]["F_cal"] - means[v]["F_on"]
        pt = stats.ttest_rel(means[v]["F_cal"], means[v]["F_on"]).pvalue
        pw = stats.wilcoxon(d, method="exact", alternative="two-sided").pvalue
        pp = paired_perm_p(d)
        rows.append((v, d, pt, pp, pw))
    ht, hp, hw = holm([r[2] for r in rows]), holm([r[3] for r in rows]), holm([r[4] for r in rows])
    cal_on = {}
    md.append("\n### F_cal − F_on (needed for 'recovers the loss' claim)\n\n| variant | mean d | 95% CI | Holm(t) | Holm(perm) | Holm(W) | verdict |\n|---|---|---|---|---|---|---|")
    for (v, d, pt, pp, pw), a1, a2, a3 in zip(rows, ht, hp, hw):
        lo, hi = boot_mean(d); ver = verdict(a1, a2, a3, d.mean(), +1)
        cal_on[v] = ver
        md.append(f"| {v} | {d.mean():+.4f} | [{lo:+.4f}, {hi:+.4f}] | {a1:.4g} | {a2:.4g} | {a3:.4g} | {ver} |")
    return dict(overall=overall, outcomes=outcomes, cal_on=cal_on, means=means, per=per, d1=d1, tost=tost)


def analyse(folder, outdir, allow_partial=False):
    refs_old = AB.load_refs(); refs_fresh = load_refs_fresh()
    assert len(refs_fresh) >= 400, len(refs_fresh)
    dct = load_streams(folder, refs_old, refs_fresh)
    miss, bad = integrity(dct)
    if (miss or bad) and not allow_partial:
        print(f"A11 analysis refused: miss={len(miss)} bad={len(bad)}"); print(miss[:3], bad[:3]); sys.exit(2)
    md = ["# A11: calibration confirmatory analysis (generated by analyze_cal.py)\n",
          f"Streams: {len(dct)}/80 in `{folder}`. Seeds 2600-2607; n=8 pairs/variant. "
          f"Score = S1/ref mean over 4 test splits at 20k. delta={DELTA}. "
          f"F_cal = theta idx 05; F_off_tuned = off idx 00 (incumbent alias of F_off).\n",
          "Confirmatory claims use the **FRESH** split (indices 1000-1049); **OLD** (0-49) is sensitivity.\n"]
    rows_csv = []
    fresh = analyse_split(dct, "fresh", md, rows_csv)
    old = analyse_split(dct, "old", md, rows_csv)

    # claims on fresh
    md.append("\n## Claims (DESIGN.md 3.7) — evaluated on FRESH\n")
    o = fresh["outcomes"]; cal_on = fresh["cal_on"]
    def both(pred):
        return all(pred(o[v]) for v in VARIANTS)
    recover = both(lambda x: x.startswith("O-1") or x == "O-2") and all(cal_on[v] == "supported" for v in VARIANTS)
    better = both(lambda x: x.startswith("O-1"))
    design = both(lambda x: x == "O-3")
    md.append(f"* Recalibrating recovers the loss (O-1|O-2 both + F_cal>F_on supported both): **{'CONFIRMED' if recover else 'NOT confirmed'}**")
    md.append(f"* Controller better than tuned fixed schedule (O-1 both): **{'CONFIRMED' if better else 'NOT confirmed'}**")
    md.append(f"* Loss is property of controller design not thresholds (O-3 both): **{'SUPPORTED' if design else 'NOT supported'}**")
    md.append(f"\n**Experiment C overall outcome (fresh): {fresh['overall']}.**\n")
    if fam_mismatch := (set(fresh["outcomes"].values()) != set(old["outcomes"].values()) or fresh["overall"] != old["overall"]):
        md.append(f"Sensitivity (old split overall: {old['overall']}). Fresh-split verdict stands when they differ.\n")
    else:
        md.append(f"Old-split overall agrees: {old['overall']}.\n")

    # surprises / trajectories
    md.append("\n## Surprises / checks\n")
    # cooling branch: probe_good for F_cal is ~69.9; check if any probe_at_change >= probe_good
    n_cool = 0; n_events = 0; probes = []
    for v in VARIANTS:
        for s in SEEDS:
            j = dct[("F_cal", v, s)]["j"]; pg = j["A11"]["theta"]["probe_good"]
            for e in j["meta_events"]:
                n_events += 1; probes.append(e.get("probe_at_change", 0))
                if e.get("probe_at_change", 0) >= pg and "cool" in e.get("reason", ""):
                    n_cool += 1
                elif e.get("probe_at_change", 0) >= pg:
                    n_cool += 1  # plateau branch
    if probes:
        md.append(f"* F_cal controller events: {n_events}; probe_at_change range {min(probes):.1f}-{max(probes):.1f} (median {np.median(probes):.1f}); "
                  f"events with probe >= probe_good (~69.9): {sum(1 for p in probes if p >= 69.8965)} "
                  f"(cooling/plateau branch reachable now; A9 never reached 80).\n")
    else:
        md.append("* F_cal controller events: 0 (none recorded).\n")
    # compare to A9 gap
    md.append("* A9 gap (off−on) was +0.0577 std / +0.0816 hard. Here on fresh, F_off_tuned−F_on and F_off−F_on:\n")
    for v in VARIANTS:
        d_t = (fresh["means"][v]["F_off_tuned"] - fresh["means"][v]["F_on"]).mean()
        d_f = (fresh["means"][v]["F_off"] - fresh["means"][v]["F_on"]).mean()
        md.append(f"  * {v}: F_off_tuned−F_on={d_t:+.4f}; F_off−F_on={d_f:+.4f}")
    # checkpoints fresh
    md.append("\n## Score by checkpoint (FRESH; mean over streams)\n\n| variant | arm | " + " | ".join(CK) + " |\n|---|---|" + "---|" * len(CK))
    for v in VARIANTS:
        for a in ARMS:
            vals = [np.mean([dct[(a, v, s)]["score_fresh"][c] for s in SEEDS]) for c in CK]
            md.append(f"| {v} | {a} | " + " | ".join(f"{u:.4f}" for u in vals) + " |")

    odir = pathlib.Path(outdir) if pathlib.Path(outdir).is_absolute() else ROOT / outdir
    odir.mkdir(parents=True, exist_ok=True)
    (odir / "cal_summary.md").write_text("\n".join(md) + "\n", encoding="utf-8")

    # compact table
    tab = ["# A11 Experiment C - calibration table\n",
           f"Score = S1/ref @ 20k, mean over 4 splits. n=8 seeds (2600-2607). delta={DELTA}. "
           f"Confirmatory = FRESH (1000-1049). F_cal=theta idx05; F_off_tuned=incumbent F_off.\n"]
    for which, res in (("FRESH (confirmatory)", fresh), ("OLD (sensitivity)", old)):
        tab.append(f"\n## {which}\n")
        for v in VARIANTS:
            m = res["means"][v]
            tab.append(f"\n### {v}\n\n| arm | mean | vs F_on | vs F_off_tuned |\n|---|---|---|---|")
            for a in ARMS:
                tab.append(f"| {a} | {m[a].mean():.4f} | {(m[a]-m['F_on']).mean():+.4f} | {(m[a]-m['F_off_tuned']).mean():+.4f} |")
            tab.append(f"\nOutcome: **{res['outcomes'][v]}** (D1={res['per'][v]['D1']}; D2={res['per'][v]['D2']}; D3={res['per'][v]['D3']})\n")
        tab.append(f"\n**Overall: {res['overall']}.**\n")
    tab.append("\n## Claims (fresh)\n")
    tab.append(f"* Recalibrating recovers the loss: **{'CONFIRMED' if recover else 'NOT confirmed'}**\n")
    tab.append(f"* Controller > tuned schedule (O-1): **{'CONFIRMED' if better else 'NOT confirmed'}**\n")
    tab.append(f"* Design-not-thresholds (O-3): **{'SUPPORTED' if design else 'NOT supported'}**\n")
    tab.append(f"\n**Experiment C verdict: {fresh['overall']}**\n")
    (odir / "cal_table.md").write_text("\n".join(tab) + "\n", encoding="utf-8")
    keys = sorted({k for r in rows_csv for k in r})
    with open(odir / "cal_summary.csv", "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, keys); w.writeheader(); w.writerows(rows_csv)
    print("\n".join(md).encode("ascii","replace").decode("ascii")); print(f"\nwritten to {odir}")
    return fresh, old


def make_synthetic(tmp, refs_old, refs_fresh):
    rng = np.random.default_rng(1)
    def write(arm, v, seed, level):
        def make_ev(indices, refs):
            ev = {}
            for sp in SPLITS:
                ref = np.array([float(refs[(v, "capped_nat", sp, k)]["ref"]) for k in indices])
                ev[sp] = {"S1": (ref[:, None] * (level + rng.normal(0, 0.005, (len(indices), 3)))).ravel().tolist(),
                          "free": [100] * (3 * len(indices))}
            return ev
        evals = {ck: make_ev(range(50), refs_old) for ck in CK}
        evals_f = {ck: make_ev(range(1000, 1050), refs_fresh) for ck in CK}
        j = dict(arm=arm, variant=v, cond="capped_nat", seed=seed, n_ep=20000, train_frac=[0.7]*20000,
                 evals=evals, evals_fresh=evals_f, runtime_s=1.0, meta_events=[], n_meta_events=0,
                 A11={"phase": "final", "cal_idx": 5, "off_idx": 0, "theta": {"probe_good": 70.0}})
        p = pathlib.Path(tmp) / "streams"; p.mkdir(parents=True, exist_ok=True)
        (p / f"{arm}_{v}_capped_nat_s{seed}.json").write_text(json.dumps(j))
    # synthetic: F_off_tuned=F_off=0.90, F_on=0.84, F_cal=0.90 -> O-2 or O-1 tiny; N=0.87
    for v in VARIANTS:
        for s in SEEDS:
            write("F_cal", v, s, 0.900); write("F_off_tuned", v, s, 0.900); write("F_off", v, s, 0.900)
            write("F_on", v, s, 0.840); write("N", v, s, 0.870)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--streams", default="results_A11_final/streams")
    ap.add_argument("--out", default="analysis_A11")
    ap.add_argument("--allow-partial", action="store_true")
    ap.add_argument("--selftest", action="store_true")
    a = ap.parse_args()
    if a.selftest:
        tmp = tempfile.mkdtemp(prefix="a11_selftest_")
        refs_old, refs_fresh = AB.load_refs(), load_refs_fresh()
        make_synthetic(tmp, refs_old, refs_fresh)
        print("SELFTEST synthetic\n")
        analyse(str(pathlib.Path(tmp) / "streams"), str(pathlib.Path(tmp) / "out"), allow_partial=True)
        shutil.rmtree(tmp, ignore_errors=True); return
    analyse(a.streams, a.out, a.allow_partial)


if __name__ == "__main__":
    main()