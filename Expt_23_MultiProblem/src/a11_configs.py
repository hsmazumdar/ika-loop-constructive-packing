r"""Amendment A11 (tuning phase): the tuning configurations. Non-adaptive random search, fixed generator seed; configuration 0 of each arm is the
incumbent (the current hand-set controller thresholds / the A8 fixed schedule and constants). Writes a11_configs.json (SHA-256 printed).
  K = 16 configurations per arm (incumbent + 15 draws). Arms: 'cal' (controller ON, theta = 8 thresholds), 'off' (controller OFF, fixed schedule
  phi = 9 numbers). L = log-uniform, U = uniform. For 'off': tau_end := min(tau_end, tau_start), eps_end := min(eps_end, eps_start) (applied after the draw).
  python src\a11_configs.py          # write (refuses to overwrite a different file)
  python src\a11_configs.py --check
"""
import sys, json, pathlib, hashlib
import numpy as np

ROOT = pathlib.Path(__file__).resolve().parents[1]
OUT = ROOT / "a11_configs.json"
GEN_SEED, K = 20261005, 16
SPACE = {
    "cal": [("stag_gain", "L", 0.02, 0.20, False), ("improve_gain", "L", 0.10, 0.60, False), ("probe_good", "U", 60.0, 90.0, False),
            ("move_scale", "L", 0.5, 2.0, False), ("loss_rise", "L", 1.1, 2.0, False), ("loss_fall", "U", 0.5, 0.95, False),
            ("forget_ratio", "L", 1.2, 2.5, False), ("surprise_ratio", "L", 1.1, 2.0, False)],
    "off": [("tau_start", "U", 1.0, 2.5, False), ("tau_end", "L", 0.25, 1.5, False), ("eps_start", "U", 0.05, 0.15, False),
            ("eps_end", "L", 0.005, 0.08, False), ("anneal_len", "U", 2000, 20000, True), ("lr", "L", 3e-4, 3e-3, False),
            ("dream", "U", 0.0, 1.0, False), ("sleep_every", "U", 100, 400, True), ("stm", "L", 500, 3000, True)],
}
INCUMBENT = {
    "cal": dict(stag_gain=0.08, improve_gain=0.25, probe_good=80.0, move_scale=1.0, loss_rise=1.3, loss_fall=0.8, forget_ratio=1.6, surprise_ratio=1.4),
    "off": dict(tau_start=2.0, tau_end=0.25, eps_start=0.10, eps_end=0.01, anneal_len=5000, lr=1e-3, dream=0.5, sleep_every=200, stm=1000),
}


def draw(rng, arm):
    p = {}
    for name, kind, lo, hi, is_int in SPACE[arm]:
        u = float(rng.random())
        x = float(np.exp(np.log(lo) + u * (np.log(hi) - np.log(lo)))) if kind == "L" else lo + u * (hi - lo)
        p[name] = int(round(x)) if is_int else x
    if arm == "off":
        p["tau_end"] = min(p["tau_end"], p["tau_start"]); p["eps_end"] = min(p["eps_end"], p["eps_start"])
    return p


def build():
    rng = np.random.default_rng(GEN_SEED)
    cfg = {"generator_seed": GEN_SEED, "K": K, "note": "idx 0 = incumbent; idx 1..K-1 drawn in order cal then off", "cal": [dict(INCUMBENT["cal"])], "off": [dict(INCUMBENT["off"])]}
    for arm in ("cal", "off"):
        for _ in range(1, K):
            cfg[arm].append(draw(rng, arm))
    return cfg


def sha(p):
    return hashlib.sha256(pathlib.Path(p).read_bytes()).hexdigest()


def load():
    return json.loads(OUT.read_text())


if __name__ == "__main__":
    cfg = build(); txt = json.dumps(cfg, indent=1)
    if "--check" in sys.argv:
        assert json.loads(OUT.read_text()) == json.loads(txt); print("CHECK OK", sha(OUT))
    else:
        if OUT.exists() and OUT.read_text() != txt:
            sys.exit("exists and differs")
        OUT.write_text(txt); print("written", OUT, "SHA-256", sha(OUT))