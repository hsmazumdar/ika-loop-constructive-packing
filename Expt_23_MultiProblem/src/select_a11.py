r"""A11-P2 selection (DESIGN.md Amendment A11, tuning phase). Reads all 128 tuning streams, computes the pre-specified
configuration score, and selects the winners. Does NOT launch any final stream.

Selection rule (DESIGN.md (3.4), draft defaults; author changed none):
  Configuration score = mean over the 2 seeds (2700, 2701) and the 2 variants (std, hard; equal weight) of the
  20,000-episode DEV score (S1/free on dev indices 50-149, 2 reps). Selection = highest configuration score;
  ties to the lower index; no human override. One pooled configuration per arm (cal and off separately).
  If configuration 0 (incumbent) wins: report "no improvement found within the budget"; confirmatory streams of that
  arm still use the existing code path under an alias.

Sources (first real stream wins; placeholder JSON files from JOB_MOVES are skipped):
  results_A11_tune_i9/streams
  results_A11_tune_i9_takeover/streams
  results_A11_tune_i7_import/streams

  python src\select_a11.py
  python src\select_a11.py --out analysis_A11
"""
import sys, json, pathlib, argparse, hashlib, datetime, collections
import numpy as np

ROOT = pathlib.Path(__file__).resolve().parents[1]
SOURCES = [
    ROOT / "results_A11_tune_i9" / "streams",
    ROOT / "results_A11_tune_i9_takeover" / "streams",
    ROOT / "results_A11_tune_i7_import" / "streams",
]
ARMS = ("cal", "off")
VARIANTS = ("std", "hard")
SEEDS = (2700, 2701)
K = 16
CFG_PATH = ROOT / "a11_configs.json"
ASSIGN_PATH = ROOT / "a11_assignment.json"
JOB_MOVES = ROOT / "results_A11_tune_i7_import" / "JOB_MOVES.txt"


def sha(p):
    return hashlib.sha256(pathlib.Path(p).read_bytes()).hexdigest()


def expected_jobs():
    return [f"{a}:{i:02d}:{v}:{s}" for a in ARMS for i in range(K) for v in VARIANTS for s in SEEDS]


def load_all():
    """Return {job_id: stream_dict}. Skip placeholders. First real file wins (i9, then takeover, then i7 import)."""
    out = {}; sources = {}; skipped_ph = []
    for folder in SOURCES:
        if not folder.exists():
            continue
        for p in sorted(folder.glob("tune_*.json")):
            d = json.loads(p.read_text())
            if d.get("placeholder") is True:
                skipped_ph.append(str(p.relative_to(ROOT))); continue
            j = d["job"]
            if j in out:
                continue   # first real wins
            # basic integrity
            assert d["tune"]["dev_score_selection"] == d["tune"]["dev_score"]["20000"], j
            assert abs(d["tune"]["dev_score_selection"] - float(np.mean(np.array(d["evals"]["20000"]["dev"]["S1"]) / np.array(d["evals"]["20000"]["dev"]["free"])))) < 1e-12, j
            out[j] = d; sources[j] = str(folder.relative_to(ROOT))
    return out, sources, skipped_ph


def config_score(streams, arm, idx):
    vals = []
    for v in VARIANTS:
        for s in SEEDS:
            j = f"{arm}:{idx:02d}:{v}:{s}"
            vals.append(streams[j]["tune"]["dev_score_selection"])
    return float(np.mean(vals)), vals


def fmt_params(p):
    parts = []
    for k, v in p.items():
        if isinstance(v, float):
            parts.append(f"{k}={v:.6g}" if (v < 1e-2 or v >= 100) else f"{k}={v:.4f}")
        else:
            parts.append(f"{k}={v}")
    return ", ".join(parts)


def select(outdir):
    cfg = json.loads(CFG_PATH.read_text())
    assert cfg["K"] == K and len(cfg["cal"]) == K and len(cfg["off"]) == K
    streams, sources, skipped_ph = load_all()
    exp = expected_jobs()
    miss = sorted(set(exp) - set(streams)); extra = sorted(set(streams) - set(exp))
    if miss or extra:
        raise SystemExit(f"sanity failed: miss={miss} extra={extra} n={len(streams)}")
    # uniqueness of (arm,cfg,seed,variant) is the job id itself
    assert len(streams) == 128

    rows = {a: [] for a in ARMS}
    winners = {}
    for a in ARMS:
        scored = []
        for i in range(K):
            mean, vals = config_score(streams, a, i)
            # machine(s) that ran this config's 4 streams
            jobs = [f"{a}:{i:02d}:{v}:{s}" for v in VARIANTS for s in SEEDS]
            machines = sorted({streams[j]["machine"] for j in jobs})
            srcs = sorted({sources[j] for j in jobs})
            per = {f"{v}/{s}": streams[f"{a}:{i:02d}:{v}:{s}"]["tune"]["dev_score_selection"] for v in VARIANTS for s in SEEDS}
            scored.append(dict(arm=a, idx=i, mean=mean, vals=vals, sd=float(np.std(vals, ddof=1)),
                               min=float(np.min(vals)), max=float(np.max(vals)),
                               params=dict(cfg[a][i]), machines=machines, sources=srcs, per=per,
                               incumbent=(i == 0)))
        # rank: highest mean, ties to lower index (stable: sort by (-mean, idx))
        scored.sort(key=lambda r: (-r["mean"], r["idx"]))
        for rank, r in enumerate(scored, 1):
            r["rank"] = rank
        rows[a] = scored
        winners[a] = scored[0]

    odir = pathlib.Path(outdir) if pathlib.Path(outdir).is_absolute() else ROOT / outdir
    odir.mkdir(parents=True, exist_ok=True)
    now = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    # ---- ranked tables md ----
    md = [f"# A11 tuning selection (A11-P2)\n",
          f"Generated {now} IST by `src/select_a11.py`. Final confirmatory streams are **NOT launched** by this script.\n",
          f"Selection rule (DESIGN.md Amendment A11 (3.4); draft defaults, author changed none): "
          f"configuration score = mean over 2 seeds (2700, 2701) x 2 variants (std, hard) of the 20,000-episode DEV score "
          f"(S1/free on dev indices 50-149, 2 reps). Highest score wins; ties to the lower index; no human override; "
          f"one pooled configuration per arm.\n",
          f"Configs file: `a11_configs.json` SHA-256 `{sha(CFG_PATH)}`. Assignment: `a11_assignment.json` SHA-256 `{sha(ASSIGN_PATH)}`.\n",
          f"Sanity: 128/128 unique jobs present; 0 missing; {len(skipped_ph)} placeholder files skipped "
          f"(i7 JOB_MOVES placeholders).\n"]

    for a, label in (("cal", "T_cal (controller ON, theta)"), ("off", "T_off / F_off_tuned (controller OFF, fixed schedule phi)")):
        md.append(f"\n## Ranked table: {label}\n")
        md.append("| rank | idx | mean dev@20k | SD (4 streams) | min | max | vs incumbent | machine(s) | source folder(s) |")
        md.append("|---|---|---|---|---|---|---|---|---|")
        inc_mean = next(r["mean"] for r in rows[a] if r["idx"] == 0)
        for r in rows[a]:
            vs = r["mean"] - inc_mean
            md.append(f"| {r['rank']} | {r['idx']:02d}{' *' if r['incumbent'] else ''} | {r['mean']:.4f} | {r['sd']:.4f} | {r['min']:.4f} | {r['max']:.4f} | {vs:+.4f} | {', '.join(r['machines'])} | {', '.join(r['sources'])} |")
        md.append("")
        md.append("Per-stream scores (std/2700, std/2701, hard/2700, hard/2701) for each idx, in rank order:\n")
        for r in rows[a]:
            per = " / ".join(f"{r['per'][f'{v}/{s}']:.4f}" for v in VARIANTS for s in SEEDS)
            md.append(f"* idx {r['idx']:02d} (rank {r['rank']}): {per}")
        md.append("")

    # winners detail
    md.append("\n## Winners\n")
    for a, name in (("cal", "theta_cal (F_cal)"), ("off", "phi_off (F_off_tuned)")):
        w = winners[a]; runner = rows[a][1]
        md.append(f"### {name}\n")
        md.append(f"* **Selected idx: {w['idx']:02d}** (rank 1). Incumbent: {'YES - no improvement within the budget' if w['idx']==0 else 'no'}.")
        md.append(f"* Mean dev@20k: **{w['mean']:.6f}** (SD {w['sd']:.4f} over 4 streams; range {w['min']:.4f}-{w['max']:.4f}).")
        md.append(f"* Per-stream: " + ", ".join(f"{k}={v:.4f}" for k, v in w["per"].items()))
        md.append(f"* Full knobs: `{fmt_params(w['params'])}`")
        md.append(f"* Machines: {', '.join(w['machines'])}. Sources: {', '.join(w['sources'])}.")
        md.append(f"* Runner-up: idx {runner['idx']:02d}, mean {runner['mean']:.6f} (delta vs winner {runner['mean']-w['mean']:+.4f}).")
        md.append(f"* vs incumbent (idx 00, mean {next(r['mean'] for r in rows[a] if r['idx']==0):.6f}): {w['mean']-next(r['mean'] for r in rows[a] if r['idx']==0):+.4f}.\n")

    # JOB_MOVES
    md.append("\n## JOB_MOVES\n")
    if JOB_MOVES.exists():
        md.append("```\n" + JOB_MOVES.read_text().strip() + "\n```\n")
        md.append(f"Placeholders skipped by this script: {len(skipped_ph)} files under `results_A11_tune_i7_import/streams` "
                  f"(real results taken from `results_A11_tune_i9_takeover/streams`).\n")
    else:
        md.append("(JOB_MOVES.txt not found)\n")

    md.append("\n## Optimistic bias (stated in advance)\n")
    md.append("Best-of-16 on a noisy score (2 seeds x 2 variants) is optimistically biased (winner's curse). "
              "DESIGN.md (3.4) flagged this; the fresh test split of the confirmatory phase exists to expose it. "
              "The selected configs' fresh-test values will be reported alongside their (optimistic) dev scores. "
              "Machine is confounded with configuration by design (not estimable).\n")

    md.append("\n## Final runs\n")
    md.append("**NOT LAUNCHED.** This note only records the selection. The confirmatory phase (fresh test split, "
              "seeds 2600-2607, arms F_cal / F_off_tuned / F_on / F_off / N) needs a separate go-ahead and a "
              "separately stamped launch time (A11-F0 / A11-P3).\n")

    (odir / "A11_P2_selection_note.md").write_text("\n".join(md) + "\n", encoding="utf-8")
    (odir / "a11_selection_ranked.md").write_text("\n".join(md) + "\n", encoding="utf-8")  # same content includes tables

    # machine-readable selection
    sel = {
        "selected_at": now + " IST",
        "rule": "mean over seeds 2700,2701 and variants std,hard of tune.dev_score_selection (20k DEV S1/free); highest; ties to lower idx",
        "configs_sha256": sha(CFG_PATH),
        "assignment_sha256": sha(ASSIGN_PATH),
        "n_streams": 128,
        "placeholders_skipped": len(skipped_ph),
        "cal": {"idx": winners["cal"]["idx"], "mean": winners["cal"]["mean"], "sd": winners["cal"]["sd"],
                "params": winners["cal"]["params"], "per": winners["cal"]["per"],
                "machines": winners["cal"]["machines"], "incumbent_won": winners["cal"]["idx"] == 0,
                "runner_up_idx": rows["cal"][1]["idx"], "runner_up_mean": rows["cal"][1]["mean"]},
        "off": {"idx": winners["off"]["idx"], "mean": winners["off"]["mean"], "sd": winners["off"]["sd"],
                "params": winners["off"]["params"], "per": winners["off"]["per"],
                "machines": winners["off"]["machines"], "incumbent_won": winners["off"]["idx"] == 0,
                "runner_up_idx": rows["off"][1]["idx"], "runner_up_mean": rows["off"][1]["mean"]},
        "ranked": {a: [dict(rank=r["rank"], idx=r["idx"], mean=r["mean"], sd=r["sd"], min=r["min"], max=r["max"],
                            machines=r["machines"], sources=r["sources"], per=r["per"], params=r["params"])
                       for r in rows[a]] for a in ARMS},
        "final_streams_launched": False,
    }
    (odir / "a11_selection.json").write_text(json.dumps(sel, indent=2), encoding="utf-8")

    # also a compact ranked csv-like md just the tables
    tab = ["# A11 ranked configuration tables\n",
           f"Score = mean DEV S1/free @ 20k over seeds 2700/2701 x variants std/hard. Generated {now} IST.\n"]
    for a, label in (("cal", "T_cal"), ("off", "T_off (F_off_tuned)")):
        tab.append(f"\n## {label}\n")
        tab.append("| rank | idx | mean | SD | std/2700 | std/2701 | hard/2700 | hard/2701 | machines |")
        tab.append("|---|---|---|---|---|---|---|---|---|")
        for r in rows[a]:
            tab.append(f"| {r['rank']} | {r['idx']:02d} | {r['mean']:.4f} | {r['sd']:.4f} | "
                       f"{r['per']['std/2700']:.4f} | {r['per']['std/2701']:.4f} | "
                       f"{r['per']['hard/2700']:.4f} | {r['per']['hard/2701']:.4f} | {', '.join(r['machines'])} |")
        w = winners[a]
        tab.append(f"\n**Winner: idx {w['idx']:02d}** mean {w['mean']:.6f}. Knobs: `{fmt_params(w['params'])}`\n")
    (odir / "a11_ranked_tables.md").write_text("\n".join(tab) + "\n", encoding="utf-8")

    print("\n".join(md))
    print(f"\nwritten to {odir}")
    return sel


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="analysis_A11")
    select(ap.parse_args().out)