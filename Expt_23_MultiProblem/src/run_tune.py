r"""Amendment A11, TUNING PHASE ONLY (dev split; no test split, no reference, no confirmatory seed).
A tuning stream = a normal 20,000-episode training stream of the full learner (src/run_e_streams.run_stream, unchanged) with
  arm T_cal: controller ON with parameterised thresholds theta (src/meta_cal.py), or
  arm T_off: controller OFF with a fixed schedule/constants phi (tau/eps linear anneal tau_start->tau_end, eps_start->eps_end over anneal_len episodes;
             lr, dream, sleep_every, stm constant),
scored on DEV problems 50-149 (variant of the stream, capped_nat, tau 0.25, eps 0, 2 reps, S1/free) at episodes 0, 5,000, 10,000 and 20,000;
the selection score uses the 20,000-episode value only. Dev seeds 2700, 2701. Job id = "<cal|off>:<cfg idx 00-15>:<std|hard>:<seed>".
Config table: a11_configs.json (src/a11_configs.py). No existing file is edited. Resumable/idempotent (json per stream, atomic).

  python src\run_tune.py run --out results_A11_tune_i7 --machine i7Win11B --assign a11_assignment.json --who i7 --nw 6
  python src\run_tune.py run --out results_A11_bench --machine i7Win11B --jobs cal:00:std:1,cal:00:hard:1 --nw 2 --n-ep 1500 --ckpts 0,500,1000,1500
  python src\run_tune.py status --out results_A11_tune_i7 --assign a11_assignment.json --who i7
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

ROOT = E.ROOT
N_EP = 20000
CKPTS = (0, 5000, 10000, 20000)
DEV_LO, DEV_N, DEV_REPS, DEV_EVAL_SEED = 50, 100, 2, 8_700_000
COND = "capped_nat"
DEV_SEEDS = (2700, 2701)
VARIANTS = ("std", "hard")
COST = {"std": 5.4, "hard": 2.2}
E.ARMS.update({"T_cal": ("full", dict(), False), "T_off": ("full", dict(meta=False), False)})
STATE = {"theta": None, "phi": None}
_ORIG_SCHED, _ORIG_AGENT, _ORIG_EVAL, _ORIG_CK = E.sched, LF.FullAgent, E.evaluate, E.CKPTS


class FullAgentTune(_ORIG_AGENT):
    def __init__(self, *a, **k):
        super().__init__(*a, **k)
        if STATE["theta"] is not None:
            self.meta = MC.MetaCal(LF.MetaCfg, self.flags["meta"], STATE["theta"])
        if STATE["phi"] is not None:
            for key in ("lr", "dream", "sleep_every", "stm"):
                self.h[key] = STATE["phi"][key]


def make_sched(phi):
    L, t0, t1, e0, e1 = phi["anneal_len"], phi["tau_start"], phi["tau_end"], phi["eps_start"], phi["eps_end"]
    def sched(i):
        f = min(1.0, i / L)
        return t0 + (t1 - t0) * f, e0 + (e1 - e0) * f
    return sched


def dev_eval(agent, kind, variant, cond, seed, **kw):
    nat = V.natural_of(cond); S1, free = [], []
    for j in range(DEV_LO, DEV_LO + DEV_N):
        prob = V.make(variant, "dev", j, cond); env, enc = agent.get_env(prob)
        for r in range(DEV_REPS):
            rng = np.random.default_rng((DEV_EVAL_SEED, seed, j, r))
            s, _ = agent.play(env, enc, rng, 0.25, 0.0, nat, net=agent.memory_net(), record=False, random=False)
            S1.append(s.filled); free.append(env.free_cells)
    return {"dev": {"S1": S1, "free": free}}


def install(arm, params, ckpts=CKPTS):
    STATE.update(theta=None, phi=None)
    E.sched = _ORIG_SCHED
    if arm == "T_cal":
        STATE["theta"] = dict(params)
    else:
        STATE["phi"] = dict(params); E.sched = make_sched(params)
    LF.FullAgent = FullAgentTune; E.evaluate = dev_eval; E.CKPTS = tuple(ckpts)


def uninstall():
    STATE.update(theta=None, phi=None)
    E.sched, LF.FullAgent, E.evaluate, E.CKPTS = _ORIG_SCHED, _ORIG_AGENT, _ORIG_EVAL, _ORIG_CK


def dev_score(evals, ep):
    d = evals[str(ep)]["dev"] if str(ep) in evals else evals[ep]["dev"]
    return float(np.mean(np.array(d["S1"]) / np.array(d["free"])))


def run_one(arm, params, variant, seed, n_ep, log=None, ckpts=CKPTS):
    assert arm in ("T_cal", "T_off")
    install(arm, params, [c for c in ckpts])
    try:
        r = E.run_stream(arm, variant, COND, seed, n_ep, log)
    finally:
        uninstall()
    r["tune"] = {"arm": arm, "params": params, "dev_score": {str(k): dev_score(r["evals"], k) for k in sorted(int(x) for x in r["evals"])},
                 "dev_score_selection": dev_score(r["evals"], n_ep)}
    return r


def parse_job(j):
    a, idx, v, s = j.split(":"); return a, int(idx), v, int(s)


def job_id(a, idx, v, s):
    return f"{a}:{idx:02d}:{v}:{s}"


def all_jobs():
    return [job_id(a, i, v, s) for a in ("cal", "off") for i in range(CF.K) for v in VARIANTS for s in DEV_SEEDS]


def path_of(out, j):
    a, idx, v, s = parse_job(j)
    return pathlib.Path(out) / "streams" / f"tune_{a}_c{idx:02d}_{v}_s{s}.json"


def order(jobs):
    return sorted(jobs, key=lambda j: (-COST[parse_job(j)[2]], parse_job(j)[1], parse_job(j)[0], parse_job(j)[3]))


def machine_info(tag):
    import scipy
    return {"machine": tag, "node": platform.node(), "python": platform.python_version(), "numpy": np.__version__, "scipy": scipy.__version__,
            "platform": platform.platform(), "cpu_count": os.cpu_count(), "amendment": "A11-tuning",
            "configs_sha256": CF.sha(CF.OUT), "run_tune_sha256": hashlib.sha256(pathlib.Path(__file__).read_bytes()).hexdigest()[:16]}


def job(args):
    j, out, tag, n_ep, ckpts = args
    p = path_of(out, j)
    if p.exists():
        return j, "exists"
    p.parent.mkdir(parents=True, exist_ok=True)
    lf = open(pathlib.Path(out) / "log.txt", "a")
    def log(m):
        lf.write(f"{datetime.datetime.now():%m-%d %H:%M:%S} {m}\n"); lf.flush()
    a, idx, v, s = parse_job(j)
    log(f"START {j} pid {os.getpid()}")
    try:
        cfg = CF.load()[a][idx] if idx < 1000 else None
        r = run_one("T_cal" if a == "cal" else "T_off", cfg, v, s, n_ep, lambda m: log(f"[{j}] {m}"), ckpts)
    except Exception:
        import traceback
        log(f"FAILED {j}: {traceback.format_exc()}"); lf.close()
        return j, "failed"
    r.update(machine_info(tag)); r["job"] = j; r["cfg_idx"] = idx
    with open(str(p) + ".tmp", "w") as fh:
        json.dump(r, fh)
    os.replace(str(p) + ".tmp", p)
    log(f"DONE {j} {r['runtime_s']:.0f}s dev_score {r['tune']['dev_score_selection']:.4f}"); lf.close()
    return j, "done"


def jobs_from_args(a):
    if a.jobs:
        return a.jobs.split(",")
    return json.loads(pathlib.Path(a.assign).read_text())[a.who]


def write_status(out, jobs):
    d = sum(1 for j in jobs if path_of(out, j).exists()); now = f"{datetime.datetime.now():%Y-%m-%d %H:%M:%S}"
    (pathlib.Path(out) / "status.txt").write_text(f"{now}: {d}/{len(jobs)} tuning streams done\n")
    tmp = pathlib.Path(out) / "progress.json.tmp"
    tmp.write_text(json.dumps({"updated": now, "done": d, "total": len(jobs), "main_pid": os.getpid(), "remaining": [j for j in jobs if not path_of(out, j).exists()]}, indent=1))
    os.replace(tmp, pathlib.Path(out) / "progress.json")


def cmd_run(a):
    out = pathlib.Path(a.out); out.mkdir(parents=True, exist_ok=True)
    jobs = jobs_from_args(a); todo = order([j for j in jobs if not path_of(out, j).exists()])
    ck = tuple(int(x) for x in a.ckpts.split(","))
    info = machine_info(a.machine); info.update(n_jobs=len(jobs), nw=a.nw, n_ep=a.n_ep, ckpts=ck, started=f"{datetime.datetime.now():%Y-%m-%d %H:%M:%S}", cmd=" ".join(sys.argv), main_pid=os.getpid())
    mf = out / "manifest.json"; hist = json.loads(mf.read_text()) if mf.exists() else []
    hist.append(info); mf.write_text(json.dumps(hist, indent=1))
    print(f"{len(todo)} streams to run of {len(jobs)}; nw={a.nw}", flush=True)
    from multiprocessing import Pool
    write_status(out, jobs); stop = threading.Event()
    def beat():
        while not stop.wait(60):
            try: write_status(out, jobs)
            except Exception: pass
    threading.Thread(target=beat, daemon=True).start()
    with Pool(a.nw, maxtasksperchild=1) as pool:
        for j, st in pool.imap_unordered(job, [(j, str(out), a.machine, a.n_ep, ck) for j in todo]):
            print(j, st, flush=True); write_status(out, jobs)
    stop.set(); write_status(out, jobs); print("finished", flush=True)


def cmd_status(a):
    jobs = jobs_from_args(a); d = sum(1 for j in jobs if path_of(a.out, j).exists()); print(f"{d}/{len(jobs)} done")


if __name__ == "__main__":
    ap = argparse.ArgumentParser(); sp = ap.add_subparsers(dest="c", required=True)
    for name, f in (("run", cmd_run), ("status", cmd_status)):
        p = sp.add_parser(name); p.add_argument("--out", required=True); p.add_argument("--assign"); p.add_argument("--who"); p.add_argument("--jobs")
        if name == "run":
            p.add_argument("--machine", required=True); p.add_argument("--nw", type=int, required=True); p.add_argument("--n-ep", type=int, default=N_EP)
            p.add_argument("--ckpts", default=",".join(str(c) for c in CKPTS))
        p.set_defaults(f=f)
    a = ap.parse_args(); a.f(a)