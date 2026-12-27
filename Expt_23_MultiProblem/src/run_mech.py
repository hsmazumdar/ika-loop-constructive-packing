r"""Amendment A10 (Experiment M, mechanism decomposition): arms F_off, F_on, F_expl, F_rest; seeds 2500-2507; std + hard; 20,000 episodes.

  F_off  = A8 F arm       ("full", dict(meta=False), False): fixed anneal tau 2.0->0.25, eps 0.10->0.01 over 5,000 episodes, H0 constants.
  F_on   = A9 Fon arm     ("full", {}, False): live meta-controller (unchanged meta.py).
  F_expl = controller off; tau and eps REPLAY the per-variant block table of the controller's mean trajectory (replay_tables_main2300.json);
           lr, dream, sleep_every, stm = H0 constants.
  F_rest = controller off; tau and eps = the fixed anneal exactly as F_off; lr, dream, sleep_every, stm REPLAY the per-variant block table.
No existing file is edited. src/run_e_streams.py is imported and its run_stream is used unchanged; this module only (inside one worker process,
one stream per process) (i) replaces run_e_streams.sched for F_expl, (ii) wraps Meta.end_epoch to record the realised knobs per block and, for F_rest,
to write the table values for the next block, (iii) swaps learner_full.FullAgent for a subclass whose play() is a copy with passive counters
(fraction of acting decisions with n>1 where the sampled action == argmax of the value net; mean probability of the top choice; no RNG use).
Resumable and idempotent: finished streams (json present) are skipped; json written atomically. A stream that crashes restarts from episode 0
(no mid-stream checkpoint exists in this code base).

  python src\run_mech.py run    --out results_A10 --machine i9Win10 --seeds 2500-2507 --nw 16
  python src\run_mech.py status --out results_A10 --seeds 2500-2507
"""
import os
for _k in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS"):
    os.environ[_k] = "1"   # before numpy is imported
import sys, json, time, pathlib, platform, argparse, datetime, hashlib, threading
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import numpy as np
import run_e_streams as E
import learner_full as LF
import meta as MT

ROOT = E.ROOT
TABLE_PATH = ROOT / "replay_tables_main2300.json"
NB = 20
ARMS = ("F_off", "F_on", "F_expl", "F_rest")
E.ARMS.update({"F_off": ("full", dict(meta=False), False), "F_on": ("full", dict(), False),
               "F_expl": ("full", dict(meta=False), False), "F_rest": ("full", dict(meta=False), False)})
VARIANTS = ("std", "hard")
COND = "capped_nat"
N_EP = 20000
COST = {"std": 5.4, "hard": 2.2}
EXPL_KNOBS = ("tau", "eps")
REST_KNOBS = ("lr", "dream", "sleep_every", "stm")
ALL_KNOBS = ("tau", "eps", "lr", "lam", "dream", "sleep_every", "stm")
STATE = {"arm": None, "table": None, "realised": [], "dq": [], "dq_on": False}
_ORIG_SCHED, _ORIG_END, _ORIG_AGENT = E.sched, MT.Meta.end_epoch, LF.FullAgent


def load_tables(path=TABLE_PATH):
    t = json.loads(pathlib.Path(path).read_text())
    for v in VARIANTS:
        for k in EXPL_KNOBS + REST_KNOBS:
            assert len(t[v][k]) == NB, (v, k)
        for k in EXPL_KNOBS + REST_KNOBS:
            assert abs(t[v][k][0] - LF.H0[k]) < 1e-12 and abs(t[v][k][1] - LF.H0[k]) < 1e-12, ("table must equal H0 in blocks 0-1", v, k)
    return t


def table_sha(path=TABLE_PATH):
    return hashlib.sha256(pathlib.Path(path).read_bytes()).hexdigest()


class FullAgentDQ(_ORIG_AGENT):
    """FullAgent with passive counters; play() is a verbatim copy of learner_full.FullAgent.play plus the lines marked DQ (no RNG, no state change)."""

    def __init__(self, *a, **k):
        super().__init__(*a, **k)
        self.dq = [0, 0, 0.0]   # decisions with n>1, sampled==argmax, sum of top-choice probability

    def play(self, env, enc, rng, tau, eps, natural, net=None, record=True, prefix=None, random=None):
        net = net or self.fast
        random = self.random if random is None else random
        count = (prefix is None) and record and (not random)   # DQ: acting decisions of training episodes only
        s = env.new_state()
        if prefix is not None:
            for i in prefix:
                env.place(s, int(i))
        Xs, Ks, pl = [], [], []
        while True:
            cand, _ = env.candidates(s, natural)
            if cand.size == 0:
                break
            X = enc.features(s, cand); keys = enc.keys(s, cand)
            n = cand.size
            if random:
                j = int(rng.integers(n)); need_v = False
            else:
                self._fill(X, keys)
                v = net.forward(X)
                if n == 1:
                    j = 0
                elif tau <= 0.02:
                    j = int(np.argmax(v))
                else:
                    z = (v - v.max()) * (LF.CELLS_UNIT / max(tau, 1e-3)); p = np.exp(z); p /= p.sum()
                    if eps > 0:
                        p = (1 - eps) * p + eps / n
                    j = min(int(np.searchsorted(np.cumsum(p), rng.random() * 0.999999999)), n - 1)
                    if count:   # DQ
                        top = int(np.argmax(v)); self.dq[0] += 1; self.dq[1] += int(j == top); self.dq[2] += float(p[top])
            if random and record:
                pass
            env.place(s, int(cand[j]))
            if record:
                Xs.append(X[j]); Ks.append(int(keys[j])); pl.append(int(cand[j]))
        if not record or not Xs:
            return s, None
        y = (s.filled / max(env.free_cells, 1) - LF.MU) / LF.SD
        return s, LF.Episode(np.array(Xs, np.float32), np.array(Ks, np.int64), env.prob, (list(prefix) if prefix is not None else []) + pl, y)


def _end_epoch(self, agent, box, probe, sleeps):
    st = STATE
    if st["arm"] is not None:
        rec = {k: agent.h[k] for k in ALL_KNOBS}; rec.update(block=box // 1000 - 1, sleeps=int(agent.sleeps))   # value in force DURING the block just finished
        st["realised"].append(rec)
        if st["dq_on"]:
            st["dq"].append(list(agent.dq))
    _ORIG_END(self, agent, box, probe, sleeps)
    if st["arm"] == "F_rest":
        b = box // 1000
        if b < NB:
            for k in REST_KNOBS:
                agent.h[k] = st["table"][k][b]


def install(arm, variant, tables, dq=True):
    STATE.update(arm=arm, table=tables[variant] if tables else None, realised=[], dq=[], dq_on=bool(dq))
    MT.Meta.end_epoch = _end_epoch
    E.sched = _ORIG_SCHED
    if arm == "F_expl":
        tau, eps = STATE["table"]["tau"], STATE["table"]["eps"]
        E.sched = lambda i: (tau[min(i // 1000, NB - 1)], eps[min(i // 1000, NB - 1)])
    LF.FullAgent = FullAgentDQ if dq else _ORIG_AGENT


def uninstall():
    STATE.update(arm=None, table=None, dq_on=False)
    MT.Meta.end_epoch = _ORIG_END
    E.sched = _ORIG_SCHED
    LF.FullAgent = _ORIG_AGENT


def run_one(arm, variant, seed, n_ep, log=None, tables=None, dq=True):
    """Run one stream through run_e_streams.run_stream (unchanged) with the A10 hooks installed; returns the stream dict (+ key 'A10')."""
    assert arm in ARMS
    tables = tables if tables is not None else (load_tables() if arm in ("F_expl", "F_rest") else None)
    install(arm, variant, tables, dq)
    try:
        r = E.run_stream(arm, variant, COND, seed, n_ep, log)
        real = list(STATE["realised"]); cum = list(STATE["dq"])
    finally:
        uninstall()
    a10 = {"realised_h_per_block": real, "tables_sha256": table_sha() if tables is not None else None}
    if dq:
        prev = [0, 0, 0.0]; nd, na, sp = [], [], []
        for c in cum:
            nd.append(c[0] - prev[0]); na.append(c[1] - prev[1]); sp.append(c[2] - prev[2]); prev = c
        a10["dq_blocks"] = {"n_decisions_gt1": nd, "n_sampled_eq_top": na, "sum_top_prob": sp,
                            "note": "acting decisions of training episodes with >1 candidate; per 1,000-episode block"}
    r["A10"] = a10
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
    return sorted(jobs, key=lambda j: (-COST[j[1]], j[3], ARMS.index(j[0])))   # longest first; all four arms of a seed adjacent


def machine_info(tag):
    import scipy
    return {"machine": tag, "node": platform.node(), "python": platform.python_version(), "numpy": np.__version__, "scipy": scipy.__version__,
            "platform": platform.platform(), "cpu_count": os.cpu_count(), "amendment": "A10",
            "tables_sha256": table_sha(), "run_mech_sha256": hashlib.sha256(pathlib.Path(__file__).read_bytes()).hexdigest()[:16]}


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
    load_tables()
    jobs = [j for j in job_list(seeds) if not path_of(out, j[0], j[1], j[3]).exists()]
    info = machine_info(a.machine); info.update(seeds=seeds, arms=list(ARMS), nw=a.nw, n_ep=a.n_ep, started=f"{datetime.datetime.now():%Y-%m-%d %H:%M:%S}",
                                                  cmd=" ".join(sys.argv), main_pid=os.getpid())
    mf = out / "manifest.json"
    hist = json.loads(mf.read_text()) if mf.exists() else []
    hist.append(info); mf.write_text(json.dumps(hist, indent=1))
    print(f"{len(jobs)} streams to run of {len(ARMS) * len(VARIANTS) * len(seeds)}; nw={a.nw}", flush=True)
    from multiprocessing import Pool
    write_status(out, seeds)
    stop = threading.Event()
    def beat():
        while not stop.wait(60):
            try: write_status(out, seeds)
            except Exception: pass
    threading.Thread(target=beat, daemon=True).start()
    with Pool(a.nw, maxtasksperchild=1) as pool:
        for arm, v, s, st in pool.imap_unordered(job, [(j, str(out), a.machine, a.n_ep) for j in jobs]):
            print(arm, v, s, st, flush=True); write_status(out, seeds)
    stop.set(); write_status(out, seeds)
    print("finished", flush=True)


def cmd_status(a):
    c = status_counts(a.out, parse_seeds(a.seeds)); print(sum(c.values()), "done;", c)


if __name__ == "__main__":
    ap = argparse.ArgumentParser(); sp = ap.add_subparsers(dest="c", required=True)
    r = sp.add_parser("run"); r.add_argument("--out", required=True); r.add_argument("--machine", required=True); r.add_argument("--seeds", required=True)
    r.add_argument("--nw", type=int, required=True); r.add_argument("--n-ep", type=int, default=N_EP); r.set_defaults(f=cmd_run)
    s = sp.add_parser("status"); s.add_argument("--out", required=True); s.add_argument("--seeds", default="2500-2507"); s.set_defaults(f=cmd_status)
    a = ap.parse_args(); a.f(a)