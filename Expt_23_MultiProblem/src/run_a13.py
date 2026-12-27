r"""Amendment A13 (Experiment Y): reverse intervention on the LIVE controller. Seeds 3000-3007; std + hard; 20,000 episodes; capped_nat.
  F_off     = fixed anneal, controller off (A8 F arm).            F_on = live controller, all knobs adaptive (A9 Fon arm).
  F_on_tau  = live controller, but tau is overwritten before every episode by the fixed anneal; eps and all other knobs stay adaptive.
  F_on_expl = live controller, but tau AND eps are overwritten by the fixed anneal; lr, dream, sleep_every, stm stay adaptive.
How: the agent is built with flags["meta"]=False, so the unchanged run_stream writes h["tau"], h["eps"] = sched(i) before every episode, and
agent.meta.enabled is then set to True, so the unchanged Meta.end_epoch keeps adjusting every knob from the probe. For F_on_tau, sched returns
the controller's own current eps. With both knobs passed through ("F_on_pass", tests only) the stream must be bit-identical to F_on.
Dual evaluation: OLD 0-49 in `evals` (sensitivity), FRESH 1000-1049 in `evals_fresh` (confirmatory). Resumable (one json per stream).
  python src/run_a13.py run    --out results_A13 --machine NAME --nw 16
  python src/run_a13.py status --out results_A13
"""
import os
for _k in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS"):
    os.environ[_k] = "1"
import sys, json, time, pathlib, platform, argparse, datetime, hashlib, threading
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import numpy as np
import run_e_streams as E
import learner_full as LF
import meta as MT
import variants as V
import run_mech as M          # FullAgentDQ (verbatim play() copy + passive counters), original hooks
import run_final as FN        # evaluate_range (old / fresh index ranges)

ROOT = E.ROOT
ARMS = ("F_off", "F_on", "F_on_tau", "F_on_expl")
FIXED = {"F_off": (), "F_on": (), "F_on_tau": ("tau",), "F_on_expl": ("tau", "eps"), "F_on_pass": ()}   # knobs taken from the fixed anneal
LIVE = ("F_on_tau", "F_on_expl", "F_on_pass")      # controller enabled although flags["meta"] is False
E.ARMS.update({"F_off": ("full", dict(meta=False), False), "F_on": ("full", dict(), False)})
E.ARMS.update({a: ("full", dict(meta=False), False) for a in LIVE})
VARIANTS = ("std", "hard")
COND = "capped_nat"
N_EP = 20000
SEEDS_DEFAULT = "3000-3007"
COST = {"std": 5.4, "hard": 2.2}
OLD_IDX = range(0, 50)
FRESH_IDX = range(1000, 1050)
ALL_KNOBS = ("tau", "eps", "lr", "lam", "dream", "sleep_every", "stm")
STATE = {"arm": None, "realised": [], "dq": [], "fresh": [], "dual": True, "saved_eval": None, "agent": None}
_ORIG_EVAL, _ORIG_END, _ORIG_AGENT, _ORIG_SCHED = E.evaluate, M._ORIG_END, M._ORIG_AGENT, M._ORIG_SCHED


class LiveAgent(M.FullAgentDQ):
    """FullAgentDQ whose controller runs although flags["meta"] is False (run_stream then writes tau, eps = sched(i) every episode)."""
    def __init__(self, *a, **k):
        super().__init__(*a, **k)
        self.meta.enabled = True
        STATE["agent"] = self


def make_sched(arm):
    if arm not in LIVE:
        return _ORIG_SCHED
    fixed = FIXED[arm]
    def sched(i):
        a_tau, a_eps = _ORIG_SCHED(i); h = STATE["agent"].h
        return (a_tau if "tau" in fixed else h["tau"], a_eps if "eps" in fixed else h["eps"])
    return sched


def _end_epoch(self, agent, box, probe, sleeps):
    st = STATE
    if st["arm"] is not None:
        rec = {k: agent.h[k] for k in ALL_KNOBS}; rec.update(block=box // 1000 - 1, sleeps=int(agent.sleeps))
        st["realised"].append(rec)
        if hasattr(agent, "dq"):
            st["dq"].append(list(agent.dq))
    _ORIG_END(self, agent, box, probe, sleeps)


def evaluate_a13(agent, kind, variant, cond, seed, splits=V.TEST_SPLITS, n_prob=None):
    old = FN.evaluate_range(agent, kind, variant, cond, seed, OLD_IDX, splits)
    if STATE["dual"]:
        STATE["fresh"].append(FN.evaluate_range(agent, kind, variant, cond, seed, FRESH_IDX, splits))
    return old


def install(arm, dual=True):
    STATE.update(arm=arm, realised=[], dq=[], fresh=[], dual=dual, agent=None)
    MT.Meta.end_epoch = _end_epoch
    E.sched = make_sched(arm)
    if E.evaluate is not evaluate_a13:
        STATE["saved_eval"] = E.evaluate
    E.evaluate = evaluate_a13
    LF.FullAgent = LiveAgent if arm in LIVE else M.FullAgentDQ


def uninstall():
    STATE.update(arm=None, dual=True, agent=None)
    MT.Meta.end_epoch = _ORIG_END
    E.sched = _ORIG_SCHED
    E.evaluate = STATE["saved_eval"] or _ORIG_EVAL
    STATE["saved_eval"] = None
    LF.FullAgent = _ORIG_AGENT


def run_one(arm, variant, seed, n_ep, log=None, dual=True):
    assert arm in FIXED
    install(arm, dual)
    try:
        r = E.run_stream(arm, variant, COND, seed, n_ep, log)
        real = list(STATE["realised"]); cum = list(STATE["dq"]); fresh = list(STATE["fresh"])
    finally:
        uninstall()
    cks = sorted(r["evals"], key=lambda x: int(x))
    if dual:
        assert len(fresh) == len(cks), (len(fresh), cks)
        r["evals_fresh"] = {ck: fr for ck, fr in zip(cks, fresh)}
    x = {"fixed_knobs": list(FIXED[arm]), "controller_live": arm == "F_on" or arm in LIVE, "realised_h_per_block": real,
         "old_indices": [OLD_IDX.start, OLD_IDX.stop - 1], "fresh_indices": [FRESH_IDX.start, FRESH_IDX.stop - 1] if dual else None}
    if cum:
        prev = [0, 0, 0.0]; nd, na, sp = [], [], []
        for c in cum:
            nd.append(c[0] - prev[0]); na.append(c[1] - prev[1]); sp.append(c[2] - prev[2]); prev = c
        x["dq_blocks"] = {"n_decisions_gt1": nd, "n_sampled_eq_top": na, "sum_top_prob": sp}
    r["A13"] = x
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
            "platform": platform.platform(), "cpu_count": os.cpu_count(), "amendment": "A13",
            "run_a13_sha256": hashlib.sha256(pathlib.Path(__file__).read_bytes()).hexdigest()[:16]}


def job(args):
    (arm, variant, cond, seed), out, tag, n_ep = args
    p = path_of(out, arm, variant, seed)
    if p.exists():
        return arm, variant, seed, "exists"
    p.parent.mkdir(parents=True, exist_ok=True)
    lf = open(pathlib.Path(out) / "log.txt", "a")
    def log(m):
        lf.write(f"{datetime.datetime.now():%m-%d %H:%M:%S} {m}\n"); lf.flush()
    log(f"START {arm} {variant} s{seed} pid {os.getpid()}")
    try:
        r = run_one(arm, variant, seed, n_ep, log)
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
    return {f"{a}/{v}": sum(1 for s in seeds if path_of(out, a, v, s).exists()) for a in ARMS for v in VARIANTS}


def write_status(out, seeds):
    c = status_counts(out, seeds); d = sum(c.values()); t = len(ARMS) * len(VARIANTS) * len(seeds)
    now = f"{datetime.datetime.now():%Y-%m-%d %H:%M:%S}"
    (pathlib.Path(out) / "status.txt").write_text(f"{now} IST: {d}/{t} streams done\n" + "  ".join(f"{k} {v}/{len(seeds)}" for k, v in c.items()) + "\n")
    tmp = pathlib.Path(out) / "progress.json.tmp"
    tmp.write_text(json.dumps({"updated": now, "done": d, "total": t, "per_arm_variant": c, "main_pid": os.getpid()}, indent=1))
    os.replace(tmp, pathlib.Path(out) / "progress.json")


def cmd_run(a):
    seeds = parse_seeds(a.seeds); out = pathlib.Path(a.out); out.mkdir(parents=True, exist_ok=True)
    missing = [str(f) for v in VARIANTS for sp in V.TEST_SPLITS
               for f in [ROOT / "results" / "refs_fresh" / f"refs_{v}_{COND}_{sp}.csv"] if not f.exists()]
    if missing:
        raise SystemExit(f"fresh refs missing: {missing}")
    jobs = [j for j in job_list(seeds) if not path_of(out, j[0], j[1], j[3]).exists()]
    info = machine_info(a.machine); info.update(seeds=seeds, arms=list(ARMS), nw=a.nw, n_ep=a.n_ep,
                                                  started=f"{datetime.datetime.now():%Y-%m-%d %H:%M:%S}", cmd=" ".join(sys.argv), main_pid=os.getpid())
    mf = out / "manifest.json"; hist = json.loads(mf.read_text()) if mf.exists() else []
    hist.append(info); mf.write_text(json.dumps(hist, indent=1))
    print(f"{len(jobs)} streams to run of {len(ARMS) * len(VARIANTS) * len(seeds)}; nw={a.nw}", flush=True)
    from multiprocessing import Pool
    write_status(out, seeds); stop = threading.Event()
    def beat():
        while not stop.wait(60):
            try: write_status(out, seeds)
            except Exception: pass
    threading.Thread(target=beat, daemon=True).start()
    with Pool(a.nw, maxtasksperchild=1) as pool:
        for arm, v, s, st in pool.imap_unordered(job, [(j, str(out), a.machine, a.n_ep) for j in jobs]):
            print(arm, v, s, st, flush=True); write_status(out, seeds)
    stop.set(); write_status(out, seeds); print("finished", flush=True)


def cmd_status(a):
    c = status_counts(a.out, parse_seeds(a.seeds)); print(sum(c.values()), "done;", c)


if __name__ == "__main__":
    ap = argparse.ArgumentParser(); sp = ap.add_subparsers(dest="c", required=True)
    r = sp.add_parser("run"); r.add_argument("--out", required=True); r.add_argument("--machine", required=True); r.add_argument("--seeds", default=SEEDS_DEFAULT)
    r.add_argument("--nw", type=int, required=True); r.add_argument("--n-ep", type=int, default=N_EP); r.set_defaults(f=cmd_run)
    s = sp.add_parser("status"); s.add_argument("--out", required=True); s.add_argument("--seeds", default=SEEDS_DEFAULT); s.set_defaults(f=cmd_status)
    a = ap.parse_args(); a.f(a)