r"""Amendment A12 (Experiment R): one-knob decomposition of A10's F_rest. Seeds 2800-2807; std + hard; 20,000 episodes; i9 only.
  F_off   = A8 F arm: fixed anneal tau 2.0->0.25, eps 0.10->0.01 over 5,000 episodes; H0 constants (sleep_every 200, lr 1e-3, dream 0.5, stm 1000).
  F_on    = A9 Fon arm: live meta-controller (unchanged meta.py).
  F_sleep = controller off; fixed anneal; sleep_every REPLAYS the per-variant block table; lr, dream, stm = H0.       (primary one-knob arm)
  F_rest3 = controller off; fixed anneal; lr, dream, stm REPLAY the per-variant block table; sleep_every = 200 (H0).
  F_rest4 = TEST-ONLY arm (not launched): all four rest knobs replayed = A10 F_rest; used to check bit-identity with run_mech.F_rest.
Replay table (A12-O5 default): replay_tables_a10on2500.json (A10 F_on streams 2500-2507, i9).
Evaluation (A12-O2 default): dual, as A11 final: OLD test indices 0-49 in `evals` (sensitivity) and FRESH 1000-1049 in `evals_fresh` (confirmatory),
refs in results/refs and results/refs_fresh. Passive top-choice counters (run_mech.FullAgentDQ) and realised knobs per block are logged.
No existing file is edited; run_e_streams.run_stream is used unchanged. Resumable/idempotent (json per stream, atomic).
  python src\run_a12.py run    --out results_A12 --machine i9Win10 --seeds 2800-2807 --nw 16
  python src\run_a12.py status --out results_A12 --seeds 2800-2807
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
import run_mech as M          # FullAgentDQ (verbatim play() copy + passive counters), table loader pattern
import run_final as FN        # evaluate_range (old/fresh index ranges)

ROOT = E.ROOT
TABLE_PATH = ROOT / "replay_tables_a10on2500.json"
NB = 20
ARMS = ("F_off", "F_on", "F_sleep", "F_rest3")
TEST_ONLY_ARMS = ("F_rest4",)
REPLAY_KNOBS = {"F_off": (), "F_on": (), "F_sleep": ("sleep_every",), "F_rest3": ("lr", "dream", "stm"),
                "F_rest4": ("lr", "dream", "sleep_every", "stm")}
E.ARMS.update({"F_off": ("full", dict(meta=False), False), "F_on": ("full", dict(), False),
               "F_sleep": ("full", dict(meta=False), False), "F_rest3": ("full", dict(meta=False), False),
               "F_rest4": ("full", dict(meta=False), False)})
VARIANTS = ("std", "hard")
COND = "capped_nat"
N_EP = 20000
COST = {"std": 5.4, "hard": 2.2}
OLD_IDX = range(0, 50)
FRESH_IDX = range(1000, 1050)
ALL_KNOBS = ("tau", "eps", "lr", "lam", "dream", "sleep_every", "stm")
STATE = {"arm": None, "table": None, "knobs": (), "realised": [], "dq": [], "fresh": [], "dual": True, "saved_eval": None}
_ORIG_EVAL, _ORIG_END, _ORIG_AGENT, _ORIG_SCHED = E.evaluate, M._ORIG_END, M._ORIG_AGENT, M._ORIG_SCHED


def load_tables(path=TABLE_PATH):
    t = json.loads(pathlib.Path(path).read_text())
    for v in VARIANTS:
        for k in ("lr", "dream", "sleep_every", "stm"):
            assert len(t[v][k]) == NB, (v, k)
            assert abs(t[v][k][0] - LF.H0[k]) < 1e-12 and abs(t[v][k][1] - LF.H0[k]) < 1e-12, ("blocks 0-1 must equal H0", v, k)
    return t


def table_sha(path=TABLE_PATH):
    return hashlib.sha256(pathlib.Path(path).read_bytes()).hexdigest()


def _end_epoch(self, agent, box, probe, sleeps):
    st = STATE
    if st["arm"] is not None:
        rec = {k: agent.h[k] for k in ALL_KNOBS}; rec.update(block=box // 1000 - 1, sleeps=int(agent.sleeps))
        st["realised"].append(rec)
        if hasattr(agent, "dq"):
            st["dq"].append(list(agent.dq))
    _ORIG_END(self, agent, box, probe, sleeps)
    if st["knobs"]:
        b = box // 1000
        if b < NB:
            for k in st["knobs"]:
                agent.h[k] = st["table"][k][b]


def evaluate_a12(agent, kind, variant, cond, seed, splits=V.TEST_SPLITS, n_prob=None):
    old = FN.evaluate_range(agent, kind, variant, cond, seed, OLD_IDX, splits)
    if STATE["dual"]:
        STATE["fresh"].append(FN.evaluate_range(agent, kind, variant, cond, seed, FRESH_IDX, splits))
    return old


def install(arm, variant, tables, dq=True, dual=True):
    knobs = REPLAY_KNOBS[arm]
    STATE.update(arm=arm, table=(tables[variant] if (tables and knobs) else None), knobs=knobs, realised=[], dq=[], fresh=[], dual=dual)
    MT.Meta.end_epoch = _end_epoch
    E.sched = _ORIG_SCHED
    if E.evaluate is not evaluate_a12:
        STATE["saved_eval"] = E.evaluate        # restore whatever was installed before (tests may patch E.evaluate)
    E.evaluate = evaluate_a12
    LF.FullAgent = M.FullAgentDQ if dq else _ORIG_AGENT


def uninstall():
    STATE.update(arm=None, table=None, knobs=(), dual=True)
    MT.Meta.end_epoch = _ORIG_END
    E.sched = _ORIG_SCHED
    E.evaluate = STATE["saved_eval"] or _ORIG_EVAL
    STATE["saved_eval"] = None
    LF.FullAgent = _ORIG_AGENT


def run_one(arm, variant, seed, n_ep, log=None, tables=None, dq=True, dual=True):
    assert arm in ARMS + TEST_ONLY_ARMS
    default_tables = REPLAY_KNOBS[arm] and tables is None
    if default_tables:
        tables = load_tables()
    install(arm, variant, tables, dq, dual)
    try:
        r = E.run_stream(arm, variant, COND, seed, n_ep, log)
        real = list(STATE["realised"]); cum = list(STATE["dq"]); fresh = list(STATE["fresh"])
    finally:
        uninstall()
    cks = sorted(r["evals"], key=lambda x: int(x))
    if dual:
        assert len(fresh) == len(cks), (len(fresh), cks)
        r["evals_fresh"] = {ck: fr for ck, fr in zip(cks, fresh)}
    a12 = {"replayed_knobs": list(REPLAY_KNOBS[arm]), "realised_h_per_block": real,
           "tables_sha256": None,
           "old_indices": [OLD_IDX.start, OLD_IDX.stop - 1], "fresh_indices": [FRESH_IDX.start, FRESH_IDX.stop - 1] if dual else None}
    if REPLAY_KNOBS[arm]:
        a12["tables_sha256"] = table_sha() if default_tables else "caller-supplied table (test only)"
    if dq:
        prev = [0, 0, 0.0]; nd, na, sp = [], [], []
        for c in cum:
            nd.append(c[0] - prev[0]); na.append(c[1] - prev[1]); sp.append(c[2] - prev[2]); prev = c
        a12["dq_blocks"] = {"n_decisions_gt1": nd, "n_sampled_eq_top": na, "sum_top_prob": sp}
    r["A12"] = a12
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
            "platform": platform.platform(), "cpu_count": os.cpu_count(), "amendment": "A12",
            "tables_sha256": table_sha(), "run_a12_sha256": hashlib.sha256(pathlib.Path(__file__).read_bytes()).hexdigest()[:16]}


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
    load_tables()
    missing = [f for v in VARIANTS for sp in V.TEST_SPLITS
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
    r = sp.add_parser("run"); r.add_argument("--out", required=True); r.add_argument("--machine", required=True); r.add_argument("--seeds", required=True)
    r.add_argument("--nw", type=int, required=True); r.add_argument("--n-ep", type=int, default=N_EP); r.set_defaults(f=cmd_run)
    s = sp.add_parser("status"); s.add_argument("--out", required=True); s.add_argument("--seeds", default="2800-2807"); s.set_defaults(f=cmd_status)
    a = ap.parse_args(); a.f(a)