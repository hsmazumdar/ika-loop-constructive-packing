r"""V7 manuscript: extract compact figure data from the saved stream files (read-only). Run from anywhere:
  python tools\extract_v7_data.py
Writes data/v7_figdata.json. Uses the scoring functions of the experiment's own analysis scripts (analyze_baselines, analyze_cal)."""
import sys, json, glob, pathlib
import numpy as np
HERE = pathlib.Path(__file__).resolve().parents[1]
EXP = HERE.parent
sys.path.insert(0, str(EXP / "src"))
import analyze_baselines as AB
import analyze_cal as AC

CK = ("0", "1000", "2000", "5000", "10000", "20000")
refs_old = AB.load_refs(); refs_fresh = AC.load_refs_fresh()


def h_from_events(events, knob, h0):
    evs = sorted([(e["box"], e["new"]) for e in events if e.get("param") == knob])
    row = []
    for b in range(20):
        cur = h0
        for box, new in evs:
            if box <= b * 1000:
                cur = new
        row.append(cur)
    return row


out = {"source": str(EXP), "A12b": {}, "A11": {}, "table_a10on2500": None}
# A12b: per-stream fresh/old checkpoint scores, realised tau/eps per block, top-choice agreement per block
for f in sorted(glob.glob(str(EXP / "results_A12b" / "streams" / "*_capped_nat_s*.json"))):
    j = json.load(open(f))
    a, v, s = j["arm"], j["variant"], j["seed"]
    x = j["A12b"]; dq = x["dq_blocks"]
    rec = {"fresh": {ck: AC.score_evals(j["evals_fresh"][ck], refs_fresh, v, j["cond"], range(1000, 1050)) for ck in CK},
           "old": {ck: AC.score_evals(j["evals"][ck], refs_old, v, j["cond"], range(50)) for ck in CK},
           "tau": [r["tau"] for r in x["realised_h_per_block"]], "eps": [r["eps"] for r in x["realised_h_per_block"]],
           "sleep_every": [r["sleep_every"] for r in x["realised_h_per_block"]],
           "agree": [na / nd if nd else None for na, nd in zip(dq["n_sampled_eq_top"], dq["n_decisions_gt1"])],
           "n_meta_events": j.get("n_meta_events", 0),
           "train_frac_block": [float(np.mean(j["train_frac"][i:i + 1000])) for i in range(0, 20000, 1000)]}
    out["A12b"].setdefault(a, {}).setdefault(v, {})[str(s)] = rec
# A11 final: F_cal and F_on tau per block from controller events (value in force during block b), fresh checkpoint scores
for f in sorted(glob.glob(str(EXP / "results_A11_final" / "streams" / "*_capped_nat_s*.json"))):
    j = json.load(open(f))
    a, v, s = j["arm"], j["variant"], j["seed"]
    rec = {"fresh": {ck: AC.score_evals(j["evals_fresh"][ck], refs_fresh, v, j["cond"], range(1000, 1050)) for ck in CK}}
    if a in ("F_cal", "F_on"):
        rec["tau"] = h_from_events(j.get("meta_events", []), "tau", 2.0)
        rec["n_meta_events"] = j.get("n_meta_events", 0)
    out["A11"].setdefault(a, {}).setdefault(v, {})[str(s)] = rec
out["table_a10on2500"] = {v: {k: json.load(open(EXP / "replay_tables_a10on2500.json"))[v][k] for k in ("tau", "eps", "sleep_every")} for v in ("std", "hard")}
p = HERE / "data" / "v7_figdata.json"
p.write_text(json.dumps(out))
print("written", p, {k: {a: {v: len(d) for v, d in vv.items()} for a, vv in out[k].items()} for k in ("A12b", "A11")})