r"""Analysis of A12 (Experiment R, DESIGN.md Amendment A12): one-knob decomposition of A10's F_rest. Reads results_A12/streams (64 streams:
F_off, F_on, F_sleep, F_rest3 x std/hard x seeds 2800-2807). Per-stream value = mean over the 4 test splits of mean(S1/ref) at 20,000 episodes.
  FRESH (confirmatory, A12-O2): evals_fresh, indices 1000-1049, refs results/refs_fresh
  OLD (sensitivity):            evals,       indices 0-49,      refs results/refs
Contrasts per variant (std and hard), paired by seed (n=8):
  G       = F_off - F_on;                          predicted > 0 (gap replicates)
  C_sleep = F_sleep - (F_on + F_off)/2;            predicted > 0 (sleep_every alone recovers >= 1/2)
  C_rest3 = F_rest3 - (0.75*F_on + 0.25*F_off);    predicted < 0 (lr+dream+stm recover < 1/4)
Stats (A9/A10): paired t two-sided, Holm over the 2 variants within each contrast; exact Wilcoxon and exact sign-flip permutation, each Holm.
'supported' = t-Holm < 0.05 AND perm-Holm < 0.10 AND Wilcoxon-Holm < 0.10 AND predicted sign; 'opposite direction' = t-Holm < 0.05, wrong sign.
Per variant: CONFIRMED iff G, C_sleep, C_rest3 all supported; REFUTED iff G supported and C_sleep opposite; MIXED iff G supported and neither;
UNINFORMATIVE iff G not supported. Overall H_R: CONFIRMED iff CONFIRMED in both; PARTIALLY CONFIRMED iff in one (and no REFUTED);
REFUTED iff REFUTED in both; else MIXED / INCONCLUSIVE. Verdict = FRESH split; OLD reported as sensitivity.
Descriptive: R_sleep, R_rest3 = mean(arm - F_on)/mean(F_off - F_on), 95% joint percentile bootstrap (10,000); R_sleep + R_rest3;
checkpoint curves; sleeps per arm; replay fidelity; top-choice agreement.
  python src\analyze_a12.py                 # refuses unless all 64 streams are complete
  python src\analyze_a12.py --selftest      # synthetic data only (asserts the decision logic)
"""
import sys, pathlib, csv, glob, json, argparse, tempfile, shutil
import numpy as np
from scipy import stats
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import analyze_baselines as AB
import analyze_cal as AC      # score_evals, load_refs_fresh, paired_perm_p, verdict (A11 implementations, reused unchanged)

ROOT = AB.ROOT
SPLITS = AB.SPLITS
VARIANTS = ("std", "hard")
ARMS = ("F_off", "F_on", "F_sleep", "F_rest3")
SEEDS = list(range(2800, 2808))
CK = ("0", "1000", "2000", "5000", "10000", "20000")
TABLE = ROOT / "replay_tables_a10on2500.json"
REPLAYED = {"F_sleep": ("sleep_every",), "F_rest3": ("lr", "dream", "stm")}
H0 = {"lr": 1e-3, "dream": 0.5, "sleep_every": 200, "stm": 1000, "lam": 1.0}
RNG = np.random.default_rng(20261006)
CONTRASTS = (
    ("G", "F_off - F_on (gap replicates)", +1, lambda m: (m["F_off"], m["F_on"])),
    ("C_sleep", "F_sleep - midpoint(F_on, F_off) (recovers >= 1/2)", +1, lambda m: (m["F_sleep"], 0.5 * (m["F_on"] + m["F_off"]))),
    ("C_rest3", "F_rest3 - quarter-point(F_on, F_off) (recovers < 1/4)", -1, lambda m: (m["F_rest3"], 0.75 * m["F_on"] + 0.25 * m["F_off"])),
)


def boot_mean(d, n=10000):
    d = np.asarray(d, float); b = [RNG.choice(d, len(d)).mean() for _ in range(n)]
    return float(np.percentile(b, 2.5)), float(np.percentile(b, 97.5))


def boot_recovery(off, on, arm, n=10000):
    off, on, arm = map(np.asarray, (off, on, arm)); m = len(off); rs = []
    for _ in range(n):
        i = RNG.integers(0, m, m); den = (off[i] - on[i]).mean()
        rs.append(((arm[i] - on[i]).mean() / den) if abs(den) > 1e-15 else float("nan"))
    rs = np.array(rs, float); rs = rs[np.isfinite(rs)]
    return float(np.percentile(rs, 2.5)), float(np.percentile(rs, 97.5))


def holm(ps):
    return AB.holm(np.array(ps, float))


def load_streams(folder, refs_old, refs_fresh):
    out = {}
    for f in sorted(glob.glob(str(pathlib.Path(folder) / "*_capped_nat_s*.json"))):
        j = json.load(open(f))
        if j.get("arm") not in ARMS or j.get("seed") not in SEEDS:
            continue
        so = {ck: AC.score_evals(ev, refs_old, j["variant"], j["cond"], range(50)) for ck, ev in j["evals"].items()}
        sf = {ck: AC.score_evals(ev, refs_fresh, j["variant"], j["cond"], range(1000, 1050)) for ck, ev in j.get("evals_fresh", {}).items()}
        out[(j["arm"], j["variant"], j["seed"])] = dict(score_old=so, score_fresh=sf, j=j)
    return out


def integrity(dct):
    miss = [(a, v, s) for a in ARMS for v in VARIANTS for s in SEEDS if (a, v, s) not in dct]
    bad = []
    for (a, v, s), rec in dct.items():
        j = rec["j"]
        if j.get("n_ep") != 20000 or set(j["evals"]) != set(CK) or set(j.get("evals_fresh", {})) != set(CK):
            bad.append((a, v, s, "evals")); continue
        x = j.get("A12")
        if not x or len(x.get("realised_h_per_block", [])) != 20 or "dq_blocks" not in x:
            bad.append((a, v, s, "A12 block"))
        elif list(x["replayed_knobs"]) != list(REPLAYED.get(a, ())):
            bad.append((a, v, s, "replayed_knobs"))
    return miss, bad


def scores(dct, arm, v, which, ck="20000"):
    key = "score_fresh" if which == "fresh" else "score_old"
    return np.array([dct[(arm, v, s)][key][ck] for s in SEEDS])


def variant_verdict(g, cs, cr):
    if g == "supported" and cs == "supported" and cr == "supported":
        return "CONFIRMED"
    if g == "supported" and cs == "opposite direction":
        return "REFUTED"
    if g == "supported":
        return f"MIXED (G supported; C_sleep={cs}; C_rest3={cr})"
    return f"UNINFORMATIVE (G={g})"


def overall_verdict(vs):
    if all(x == "CONFIRMED" for x in vs):
        return "CONFIRMED"
    if all(x == "REFUTED" for x in vs):
        return "REFUTED"
    if any(x == "CONFIRMED" for x in vs) and not any(x.startswith("REFUTED") for x in vs):
        return "PARTIALLY CONFIRMED"
    return "MIXED / INCONCLUSIVE"


def analyse_split(dct, which, md, rows_csv):
    label = "FRESH (confirmatory)" if which == "fresh" else "OLD (sensitivity)"
    md.append(f"\n## {label}: scores at 20,000 episodes (mean over 8 seeds)\n\n| variant | F_off | F_on | F_sleep | F_rest3 |\n|---|---|---|---|---|")
    means = {}
    for v in VARIANTS:
        means[v] = {a: scores(dct, a, v, which) for a in ARMS}
        md.append(f"| {v} | " + " | ".join(f"{means[v][a].mean():.4f}" for a in ARMS) + " |")
    per = {}
    for cid, clabel, pred, fn in CONTRASTS:
        rows = []
        for v in VARIANTS:
            left, right = fn(means[v]); d = left - right
            pt = stats.ttest_rel(left, right).pvalue
            pw = stats.wilcoxon(d, method="exact", alternative="two-sided").pvalue if np.any(d != 0) else 1.0
            pp = AC.paired_perm_p(d)
            rows.append((v, left, right, d, pt, pp, pw))
        ht = holm([r[4] for r in rows]); hp = holm([r[5] for r in rows]); hw = holm([r[6] for r in rows])
        md.append(f"\n### {cid}: {clabel}; predicted sign {'+' if pred > 0 else '-'}\n\n"
                  "| variant | n | left | right | mean d | 95% boot CI | SD | d_z | t p | Holm(t) | perm p | Holm(perm) | W p | Holm(W) | verdict |\n"
                  "|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|")
        for (v, left, right, d, pt, pp, pw), a1, a2, a3 in zip(rows, ht, hp, hw):
            lo, hi = boot_mean(d); sd = d.std(ddof=1); dz = d.mean() / sd if sd > 0 else float("nan")
            ver = AC.verdict(a1, a2, a3, d.mean(), pred)
            per.setdefault(v, {})[cid] = ver
            md.append(f"| {v} | {len(d)} | {left.mean():.4f} | {right.mean():.4f} | {d.mean():+.4f} | [{lo:+.4f}, {hi:+.4f}] | {sd:.4f} | {dz:.2f} | "
                      f"{pt:.4g} | {a1:.4g} | {pp:.4g} | {a2:.4g} | {pw:.4g} | {a3:.4g} | {ver} |")
            md.append(f"\nPer-seed d ({v}): " + ", ".join(f"s{s}: {x:+.4f}" for s, x in zip(SEEDS, d)) + "\n")
            rows_csv.append(dict(split=which, contrast=cid, variant=v, n=len(d), left_mean=left.mean(), right_mean=right.mean(), d_mean=d.mean(),
                                 ci_lo=lo, ci_hi=hi, sd_d=sd, dz=dz, p_t=pt, p_holm_t=a1, p_perm=pp, p_holm_perm=a2, p_wilcoxon=pw,
                                 p_holm_wilcoxon=a3, verdict=ver))
    md.append("\n### Recovery fractions (descriptive; no verdict)\n\nR_x = mean(F_x - F_on) / mean(F_off - F_on); 95% joint percentile bootstrap over seeds (10,000).\n\n"
              "| variant | F_off - F_on | R_sleep | 95% CI | R_rest3 | 95% CI | R_sleep + R_rest3 |\n|---|---|---|---|---|---|---|")
    rec = {}
    for v in VARIANTS:
        m = means[v]; gap = (m["F_off"] - m["F_on"]).mean()
        rs = (m["F_sleep"] - m["F_on"]).mean() / gap if abs(gap) > 1e-15 else float("nan")
        r3 = (m["F_rest3"] - m["F_on"]).mean() / gap if abs(gap) > 1e-15 else float("nan")
        l1, h1 = boot_recovery(m["F_off"], m["F_on"], m["F_sleep"]); l2, h2 = boot_recovery(m["F_off"], m["F_on"], m["F_rest3"])
        rec[v] = (rs, r3)
        md.append(f"| {v} | {gap:+.4f} | {rs:+.3f} | [{l1:+.3f}, {h1:+.3f}] | {r3:+.3f} | [{l2:+.3f}, {h2:+.3f}] | {rs + r3:+.3f} |")
        rows_csv.append(dict(split=which, contrast="R_sleep", variant=v, d_mean=rs, ci_lo=l1, ci_hi=h1, verdict="descriptive"))
        rows_csv.append(dict(split=which, contrast="R_rest3", variant=v, d_mean=r3, ci_lo=l2, ci_hi=h2, verdict="descriptive"))
    md.append("\nReference (different seeds, old split only, not a contrast): A10 R_rest (all four rest knobs, seeds 2500-2507) = +0.807 std, +0.954 hard.\n")
    vv = {v: variant_verdict(per[v]["G"], per[v]["C_sleep"], per[v]["C_rest3"]) for v in VARIANTS}
    ov = overall_verdict(list(vv.values()))
    md.append(f"\n### Decision ({label})\n")
    for v in VARIANTS:
        md.append(f"* {v}: **{vv[v]}**")
    md.append(f"\n**H_R on this split: {ov}.**\n")
    return dict(means=means, per=per, vv=vv, overall=ov, rec=rec)


def checks(dct, md):
    md.append("\n## Checks\n")
    tab = json.loads(TABLE.read_text()) if TABLE.exists() else None
    for a, knobs in REPLAYED.items():
        diffs, h0d = [], []
        for v in VARIANTS:
            for s in SEEDS:
                for b, r in enumerate(dct[(a, v, s)]["j"]["A12"]["realised_h_per_block"]):
                    for k in ("lr", "dream", "sleep_every", "stm", "lam"):
                        if k in knobs and tab is not None:
                            diffs.append(abs(r[k] - tab[v][k][b]))
                        elif k not in knobs:
                            h0d.append(abs(r[k] - H0[k]))
        md.append(f"* {a}: max |realised - table| (replayed {', '.join(knobs)}) = {max(diffs) if diffs else float('nan'):.3e}; "
                  f"max |realised - H0| (other rest knobs + lam) = {max(h0d):.3e}.")
    hd = [abs(r[k] - H0[k]) for v in VARIANTS for s in SEEDS for r in dct[("F_off", v, s)]["j"]["A12"]["realised_h_per_block"] for k in H0]
    md.append(f"* F_off: max |realised - H0| over rest knobs + lam = {max(hd):.3e}.")
    for a in ARMS:
        ns = [dct[(a, v, s)]["j"].get("n_meta_events", 0) for v in VARIANTS for s in SEEDS]
        md.append(f"* {a} n_meta_events: min {min(ns)} max {max(ns)}" + (" (expected 0)" if a != "F_on" else ""))
    md.append("\n### Sleeps per stream (cumulative at 20k; must follow the sleep_every schedule)\n\n| variant | " + " | ".join(ARMS) + " |\n|---|" + "---|" * len(ARMS))
    for v in VARIANTS:
        cells = []
        for a in ARMS:
            sl = [dct[(a, v, s)]["j"]["A12"]["realised_h_per_block"][-1]["sleeps"] for s in SEEDS]
            cells.append(f"{np.mean(sl):.1f} ({min(sl)}-{max(sl)})")
        md.append(f"| {v} | " + " | ".join(cells) + " |")
    md.append("\n### Top-choice agreement (sampled == greedy top, training decisions with >1 candidate; mean over blocks and seeds)\n\n| variant | " + " | ".join(ARMS) + " |\n|---|" + "---|" * len(ARMS))
    for v in VARIANTS:
        cells = []
        for a in ARMS:
            fr = []
            for s in SEEDS:
                dq = dct[(a, v, s)]["j"]["A12"]["dq_blocks"]; nd = np.array(dq["n_decisions_gt1"], float); na = np.array(dq["n_sampled_eq_top"], float)
                fr.append(na.sum() / nd.sum() if nd.sum() > 0 else float("nan"))
            cells.append(f"{np.nanmean(fr):.3f}")
        md.append(f"| {v} | " + " | ".join(cells) + " |")


def analyse(folder, outdir, allow_partial=False):
    refs_old = AB.load_refs(); refs_fresh = AC.load_refs_fresh()
    dct = load_streams(folder, refs_old, refs_fresh)
    miss, bad = integrity(dct)
    if (miss or bad) and not allow_partial:
        print(f"A12 analysis refused: missing {len(miss)} bad {len(bad)}", miss[:3], bad[:3]); sys.exit(2)
    md = ["# A12 (Experiment R): one-knob decomposition of F_rest - analysis (generated by analyze_a12.py)\n",
          f"Streams: {len(dct)}/64 in `{folder}`. Seeds 2800-2807, n=8 pairs per variant. Score = S1/ref mean over the 4 test splits at 20k. "
          "Replay table replay_tables_a10on2500.json (A10 F_on 2500-2507). Verdict on FRESH (1000-1049); OLD (0-49) is sensitivity.\n"]
    rows = []
    fresh = analyse_split(dct, "fresh", md, rows)
    old = analyse_split(dct, "old", md, rows)
    md.append(f"\n## Experiment R verdict (FRESH): H_R {fresh['overall']}\n")
    md.append(f"Old-split sensitivity: {old['overall']}" + (" (agrees)." if old["overall"] == fresh["overall"] else " (DIFFERS; the fresh verdict stands).") + "\n")
    if not (miss or bad):
        checks(dct, md)
    md.append("\n## Score by checkpoint (FRESH; mean over seeds)\n\n| variant | arm | " + " | ".join(CK) + " |\n|---|---|" + "---|" * len(CK))
    for v in VARIANTS:
        for a in ARMS:
            ks = [k for k in [(a, v, s) for s in SEEDS] if k in dct]
            if ks:
                md.append(f"| {v} | {a} | " + " | ".join(f"{np.mean([dct[k]['score_fresh'][c] for k in ks]):.4f}" for c in CK) + " |")
    odir = pathlib.Path(outdir) if pathlib.Path(outdir).is_absolute() else ROOT / outdir
    odir.mkdir(parents=True, exist_ok=True)
    (odir / "a12_summary.md").write_text("\n".join(md) + "\n", encoding="utf-8")
    tab = ["# A12 Experiment R - table\n", "Score = S1/ref @ 20k, 4-split mean, n=8 seeds (2800-2807). FRESH = confirmatory.\n"]
    for which, res in (("FRESH (confirmatory)", fresh), ("OLD (sensitivity)", old)):
        tab.append(f"\n## {which}\n")
        for v in VARIANTS:
            m = res["means"][v]; gap = (m["F_off"] - m["F_on"]).mean()
            tab.append(f"\n### {v}\n\n| arm | mean | vs F_on | recovery of gap |\n|---|---|---|---|")
            for a in ARMS:
                dd = (m[a] - m["F_on"]).mean()
                tab.append(f"| {a} | {m[a].mean():.4f} | {dd:+.4f} | {dd / gap if abs(gap) > 1e-15 else float('nan'):+.3f} |")
            tab.append(f"\nG={res['per'][v]['G']}; C_sleep={res['per'][v]['C_sleep']}; C_rest3={res['per'][v]['C_rest3']} -> **{res['vv'][v]}**\n")
        tab.append(f"\n**H_R: {res['overall']}**\n")
    (odir / "a12_table.md").write_text("\n".join(tab) + "\n", encoding="utf-8")
    keys = sorted({k for r in rows for k in r})
    with open(odir / "a12_summary.csv", "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, keys); w.writeheader(); w.writerows(rows)
    print("\n".join(md).encode("ascii", "replace").decode("ascii")); print(f"\nwritten to {odir}")
    return fresh, old


def make_synthetic(tmp, refs_old, refs_fresh, levels, seed=1):
    rng = np.random.default_rng(seed)
    tab = json.loads(TABLE.read_text())
    p = pathlib.Path(tmp) / "streams"; p.mkdir(parents=True, exist_ok=True)
    for v in VARIANTS:
        for s in SEEDS:
            for a in ARMS:
                lvl = levels[v][a] + rng.normal(0, 0.003)
                def ev(indices, refs):
                    out = {}
                    for sp in SPLITS:
                        ref = np.array([float(refs[(v, "capped_nat", sp, k)]["ref"]) for k in indices])
                        out[sp] = {"S1": (ref[:, None] * (lvl + rng.normal(0, 0.003, (len(indices), 3)))).ravel().tolist(), "free": [100] * (3 * len(indices))}
                    return out
                real = []
                for b in range(20):
                    r = {"tau": 1.0, "eps": 0.05, "lam": 1.0, "block": b, "sleeps": 5 * (b + 1)}
                    for k in ("lr", "dream", "sleep_every", "stm"):
                        r[k] = tab[v][k][b] if k in REPLAYED.get(a, ()) else H0[k]
                    real.append(r)
                j = dict(arm=a, variant=v, cond="capped_nat", seed=s, n_ep=20000, evals={ck: ev(range(50), refs_old) for ck in CK},
                         evals_fresh={ck: ev(range(1000, 1050), refs_fresh) for ck in CK}, meta_events=[], n_meta_events=(30 if a == "F_on" else 0),
                         A12={"replayed_knobs": list(REPLAYED.get(a, ())), "realised_h_per_block": real,
                              "dq_blocks": {"n_decisions_gt1": [100] * 20, "n_sampled_eq_top": [60] * 20, "sum_top_prob": [55.0] * 20}})
                (p / f"{a}_{v}_capped_nat_s{s}.json").write_text(json.dumps(j))
    return str(p)


def selftest():
    refs_old, refs_fresh = AB.load_refs(), AC.load_refs_fresh()
    scen = {
        "CONFIRMED": {v: {"F_off": 0.90, "F_on": 0.84, "F_sleep": 0.88, "F_rest3": 0.845} for v in VARIANTS},
        "REFUTED": {v: {"F_off": 0.90, "F_on": 0.84, "F_sleep": 0.845, "F_rest3": 0.89} for v in VARIANTS},
        "MIXED / INCONCLUSIVE": {v: {"F_off": 0.86, "F_on": 0.86, "F_sleep": 0.86, "F_rest3": 0.86} for v in VARIANTS},   # no gap: UNINFORMATIVE per variant
        "PARTIALLY CONFIRMED": {"std": {"F_off": 0.90, "F_on": 0.84, "F_sleep": 0.88, "F_rest3": 0.845},
                                "hard": {"F_off": 0.90, "F_on": 0.84, "F_sleep": 0.87, "F_rest3": 0.87}},
    }
    for want, lv in scen.items():
        tmp = tempfile.mkdtemp(prefix="a12_selftest_")
        try:
            folder = make_synthetic(tmp, refs_old, refs_fresh, lv)
            fresh, old = analyse(folder, str(pathlib.Path(tmp) / "out"))
            assert fresh["overall"] == want, (want, fresh["overall"], fresh["vv"])
            assert old["overall"] == want, (want, old["overall"])
            if want == "MIXED / INCONCLUSIVE":
                assert all(fresh["vv"][v].startswith("UNINFORMATIVE") for v in VARIANTS), fresh["vv"]
            if want == "PARTIALLY CONFIRMED":
                assert fresh["vv"]["std"] == "CONFIRMED" and fresh["vv"]["hard"].startswith("MIXED"), fresh["vv"]
            if want == "CONFIRMED":
                for v in VARIANTS:
                    rs, r3 = fresh["rec"][v]
                    assert abs(rs - 2 / 3) < 0.05 and abs(r3 - 1 / 12) < 0.05, (rs, r3)
            for f in ("a12_summary.md", "a12_table.md", "a12_summary.csv"):
                assert (pathlib.Path(tmp) / "out" / f).exists()
        finally:
            shutil.rmtree(tmp, ignore_errors=True)
        print(f"SELFTEST scenario {want}: OK")
    # partial folder must be refused
    tmp = tempfile.mkdtemp(prefix="a12_selftest_")
    try:
        folder = make_synthetic(tmp, refs_old, refs_fresh, scen["CONFIRMED"])
        pathlib.Path(folder, "F_sleep_hard_capped_nat_s2803.json").unlink()
        try:
            analyse(folder, str(pathlib.Path(tmp) / "out")); raise AssertionError("partial not refused")
        except SystemExit as e:
            assert e.code == 2
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    print("SELFTEST partial-refusal: OK\nSELFTEST ALL OK")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--streams", default="results_A12/streams"); ap.add_argument("--out", default="analysis_A12")
    ap.add_argument("--allow-partial", action="store_true"); ap.add_argument("--selftest", action="store_true")
    a = ap.parse_args()
    if a.selftest:
        selftest(); return
    analyse(a.streams, a.out, a.allow_partial)


if __name__ == "__main__":
    main()