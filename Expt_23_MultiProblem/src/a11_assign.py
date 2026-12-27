r"""A11 tuning phase: assignment of the 128 tuning streams to machines (logistics only; does not influence selection, which uses dev scores alone).
Whole configurations (the 4 streams of a configuration: 2 seeds x 2 variants) go to one machine. Both incumbents (idx 00) stay on the i9 (the machine on
which the A11 confirmatory streams will run); i7Win11B gets cal idx 1,3,...,15 and off idx 2,4,...,14,15 (16 configurations = 64 streams); the i9 gets the other 16.
Rationale: measured i7 speed (6 workers) ~0.7-0.8 of the i9 per-stream time at 16 workers; the i9 only becomes free after A10 (~3-4 h later), so equal halves finish at about the same time.
  python src\a11_assign.py     # writes a11_assignment.json (refuses to overwrite a different file)
"""
import sys, json, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import run_tune as T

OUT = T.ROOT / "a11_assignment.json"
I7_CAL = [1, 3, 5, 7, 9, 11, 13, 15]
I7_OFF = [2, 4, 6, 8, 10, 12, 14, 15]


def build():
    i7, i9 = [], []
    for j in T.all_jobs():
        a, idx, v, s = T.parse_job(j)
        (i7 if idx in (I7_CAL if a == "cal" else I7_OFF) else i9).append(j)
    return {"i7": T.order(i7), "i9": T.order(i9), "note": "logistics only; whole configurations per machine; incumbents (idx 0) on i9"}


if __name__ == "__main__":
    d = build(); txt = json.dumps(d, indent=1)
    if OUT.exists() and OUT.read_text() != txt:
        sys.exit("exists and differs")
    OUT.write_text(txt); print("written", len(d["i7"]), len(d["i9"]))