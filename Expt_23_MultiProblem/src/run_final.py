r"""Amendment A11 FINAL phase (confirmatory): arms F_cal, F_off_tuned, F_on, F_off, N; seeds 2600-2607; std+hard; 20,000 episodes.
All on one machine (i9). Dual evaluation at every checkpoint: OLD test indices 0-49 (sensitivity) and FRESH indices 1000-1049 (confirmatory).
F_cal = full learner, controller ON with theta = a11_configs.json cal[idx] (selected idx 05).
F_off_tuned = full learner, controller OFF; with selected off idx 00 (= incumbent) this is an alias of F_off (same code path).
F_on / F_off / N = A9/A8 reference arms.
No existing file is edited. run_e_streams.run_stream is used unchanged; this module (i) installs MetaCal for F_cal, (ii) wraps evaluate to also score the fresh indices (stashed, then attached as evals_fresh).
Resumable/idempotent. Progress: status.txt + progress.json every 60s.

  python src\run_final.py run --out results_A11_final --machine i9Win10 --seeds 2600-2607 --nw 16 --cal-idx 5 --off-idx 0
  python src\run_final.py status --out results_A11_final --seeds 2600-2607
"""
import os
for _k in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS"):
    os.environ[_k] = "1"
import sys, json, time, pathlib, platform, argparse, datetime, hashlib, threading
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import numpy as np
import run_e_streams as E
import learner_full as LF
import variants as V
import meta_cal as MC
import a11_configs as CF
from env import Env
from encode import Encoder

ROOT = E.ROOT
ARMS = ("F_cal", "F_off_tuned", "F_on", "F_off", "N")
E.ARMS.update({
    "F_cal": ("full", dict(), False),
    "F_off_tuned": ("full", dict(meta=False), False),
    "F_on": ("full", dict(), False),
    "F_off": ("full", dict(meta=False), False),
    "N": ("plain", dict(), False),
})
VARIANTS = ("std", "hard")
COND = "capped_nat"
N_EP = 20000
FRESH_LO, FRESH_HI = 1000, 1050
COST = {"std": 5.4, "hard": 2.2}   # relative; N cheaper but we keep simple
STATE = {"theta": None, "fresh_queue": [], "cal_idx": None, "off_idx": None}
_ORIG_EVAL = E.evaluate
_ORIG_AGENT = LF.FullAgent


class FullAgentCal(_ORIG_AGENT):
    def __init__(self, *a, **k):
        super().__init__(*a, **k)
        if STATE["theta"] is not None:
            self.meta = MC.MetaCal(LF.MetaCfg, self.flags["meta"], STATE["theta"])


def evaluate_range(agent, kind, variant, cond, seed, indices, splits=V.TEST_SPLITS):
    nat = V.natural_of(cond); res = {}
    for sp in splits:
        S1, free = [], []
        for j in indices:
            prob = V.make(variant, sp, j, cond)
            if kind == "full":
                env, enc = agent.get_env(prob)
            else:
                env = Env(prob); enc = Encoder(env)
            for r in range(E.N_REP):
                rng = np.random.default_rng((E.EVAL_SEED, seed, j, r))
                if kind == "full":
                    s, _ = agent.play(env, enc, rng, 0.25, 0.0, nat, net=agent.memory_net(), record=False, random=False)
                else:
                    s, _ = agent.play(env, enc, rng, 0.25, 0.0, nat, net=agent.memory_net(), record=False)
                S1.append(s.filled); free.append(env.free_cells)
        res[sp] = {"S1": S1, "free": free}
    return res


def evaluate_dual(agent, kind, variant, cond, seed, splits=V.TEST_SPLITS, n_prob=E.N_PROB):
    old = evaluate_range(agent, kind, variant, cond, seed, range(n_prob), splits)
    fr = evaluate_range(agent, kind, variant, cond, seed, range(FRESH_LO, FRESH_HI), splits)
    STATE["fresh_queue"].append(fr)
    return old


def install(arm, cal_idx, off_idx):
    STATE.update(theta=None, fresh_queue=[], cal_idx=cal_idx, off_idx=off_idx)
    E.evaluate = evaluate_dual
    LF.FullAgent = _ORIG_AGENT
    if arm == "F_cal":
        STATE["theta"] = dict(CF.load()["cal"][cal_idx])
        LF.FullAgent = FullAgentCal
    # F_off_tuned with off_idx==0 is identical to F_off (incumbent); no extra hooks


def uninstall():
    STATE.update(theta=None, fresh_queue=[])
    E.evaluate = _ORIG_EVAL
    LF.FullAgent = _ORIG_AGENT


def run_one(arm, variant, seed, n_ep, log=None, cal_idx=5, off_idx=0):
    install(arm, cal_idx, off_idx)
    try:
        r = E.run_stream(arm, variant, COND, seed, n_ep, log)
        fresh = list(STATE["fresh_queue"])
    finally:
        uninstall()
    cks = sorted(r["evals"], key=lambda x: int(x))
    assert len(fresh) == len(cks), (len(fresh), cks)
    r["evals_fresh"] = {ck: fr for ck, fr in zip(cks, fresh)}
    r["A11"] = {"phase": "final", "cal_idx": cal_idx, "off_idx": off_idx,
                "theta": dict(CF.load()["cal"][cal_idx]) if arm == "F_cal" else None,
                "off_is_incumbent_alias": (arm == "F_off_tuned" and off_idx == 0),
                "fresh_indices": [FRESH_LO, FRESH_HI - 1], "old_indices": [0, 49],
                "configs_sha256": CF.sha(CF.OUT)}
    return r


def parse_seeds(s):
    out = []
    for part in s.replace(",", " ").split():
        if "-" in part:
            a, b = part.split("-"); out += list(range(int(a), int(b) + 1))
        else:
            out.append(int(part))
    return out


def path_of(out, arm, variant, seed):
    return pathlib.Path(out) / "streams" / f"{arm}_{variant}_{COND}_s{seed}.json"


def job_list(seeds):
    jobs = [(a, v, COND, s) for v in VARIANTS for s in seeds for a in ARMS]
    return sorted(jobs, key=lambda j: (-COST[j[1]], j[3], ARMS.index(j[0])))


def machine_info(tag):
    import scipy
    return {"machine": tag, "node": platform.node(), "python": platform.python_version(), "numpy": np.__version__, "scipy": scipy.__version__,
            "platform": platform.platform(), "cpu_count": os.cpu_count(), "amendment": "A11-final",
            "configs_sha256": CF.sha(CF.OUT), "run_final_sha256": hashlib.sha256(pathlib.Path(__file__).read_bytes()).hexdigest()[:16]}


def job(args):
    (arm, variant, cond, seed), out, tag, n_ep, cal_idx, off_idx = args
    p = path_of(out, arm, variant, seed)
    if p.exists():
        return arm, variant, seed, "exists"
    p.parent.mkdir(parents=True, exist_ok=True)
    lf = open(pathlib.Path(out) / "log.txt", "a")
    def log(m):
        lf.write(f"{datetime.datetime.now():%m-%d %H:%M:%S} {m}\n"); lf.flush()
    log(f"START {arm} {variant} s{seed} pid {os.getpid()}")
    try:
        r = run_one(arm, variant, seed, n_ep, log, cal_idx, off_idx)
    except Exception:
        import traceback
        log(f"FAILED {arm} {variant} s{seed}: {traceback.format_exc()}"); lf.close()
        return arm, variant, seed, "failed"
    r.update(machine_info(tag))
    with open(str(p) + ".tmp", "w") as fh:
        json.dump(r, fh)
    os.replace(str(p) + ".tmp", p)
    log(f"DONE {arm} {variant} s{seed} {r['runtime_s']:.0f}s"); lf.close()
    return arm, variant, seed, "done"


def status_counts(out, seeds):
    c = {}
    for a in ARMS:
        for v in VARIANTS:
            c[f"{a}/{v}"] = sum(1 for s in seeds if path_of(out, a, v, s).exists())
    return c


def write_status(out, seeds):
    c = status_counts(out, seeds); d = sum(c.values()); t = len(ARMS) * len(VARIANTS) * len(seeds)
    now = f"{datetime.datetime.now():%Y-%m-%d %H:%M:%S}"
    (pathlib.Path(out) / "status.txt").write_text(f"{now} IST: {d}/{t} streams done\n" + "  ".join(f"{k} {v}/{len(seeds)}" for k, v in c.items()) + "\n")
    tmp = pathlib.Path(out) / "progress.json.tmp"
    tmp.write_text(json.dumps({"updated": now, "done": d, "total": t, "per_arm_variant": c, "main_pid": os.getpid()}, indent=1))
    os.replace(tmp, pathlib.Path(out) / "progress.json")


def cmd_run(a):
    seeds = parse_seeds(a.seeds); out = pathlib.Path(a.out); out.mkdir(parents=True, exist_ok=True)
    # require fresh refs
    missing = [f"refs_{v}_{COND}_{sp}.csv" for v in VARIANTS for sp in V.TEST_SPLITS
               if not (ROOT / "results" / "refs_fresh" / f"refs_{v}_{COND}_{sp}.csv").exists()]
    if missing:
        raise SystemExit(f"fresh refs missing: {missing}. Run src/run_refs_fresh.py first.")
    jobs = [j for j in job_list(seeds) if not path_of(out, j[0], j[1], j[3]).exists()]
    info = machine_info(a.machine); info.update(seeds=seeds, arms=list(ARMS), nw=a.nw, n_ep=a.n_ep, cal_idx=a.cal_idx, off_idx=a.off_idx,
                                                  started=f"{datetime.datetime.now():%Y-%m-%d %H:%M:%S}", cmd=" ".join(sys.argv), main_pid=os.getpid())
    mf = out / "manifest.json"; hist = json.loads(mf.read_text()) if mf.exists() else []
    hist.append(info); mf.write_text(json.dumps(hist, indent=1))
    print(f"{len(jobs)} streams to run of {len(ARMS)*len(VARIANTS)*len(seeds)}; nw={a.nw}; cal_idx={a.cal_idx} off_idx={a.off_idx}", flush=True)
    from multiprocessing import Pool
    write_status(out, seeds); stop = threading.Event()
    def beat():
        while not stop.wait(60):
            try: write_status(out, seeds)
            except Exception: pass
    threading.Thread(target=beat, daemon=True).start()
    with Pool(a.nw, maxtasksperchild=1) as pool:
        for arm, v, s, st in pool.imap_unordered(job, [(j, str(out), a.machine, a.n_ep, a.cal_idx, a.off_idx) for j in jobs]):
            print(arm, v, s, st, flush=True); write_status(out, seeds)
    stop.set(); write_status(out, seeds); print("finished", flush=True)


def cmd_status(a):
    c = status_counts(a.out, parse_seeds(a.seeds)); print(sum(c.values()), "done;", c)


if __name__ == "__main__":
    ap = argparse.ArgumentParser(); sp = ap.add_subparsers(dest="c", required=True)
    r = sp.add_parser("run"); r.add_argument("--out", required=True); r.add_argument("--machine", required=True); r.add_argument("--seeds", required=True)
    r.add_argument("--nw", type=int, required=True); r.add_argument("--n-ep", type=int, default=N_EP)
    r.add_argument("--cal-idx", type=int, default=5); r.add_argument("--off-idx", type=int, default=0); r.set_defaults(f=cmd_run)
    s = sp.add_parser("status"); s.add_argument("--out", required=True); s.add_argument("--seeds", default="2600-2607"); s.set_defaults(f=cmd_status)
    a = ap.parse_args(); a.f(a)