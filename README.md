# Constructive packing with memory: reviewer repository

Standalone reviewer repository for the packing line of experiments (Expt-1 to Expt-23). It contains the experiment code, unit tests, the saved runs, and the supplementary tables and figures.

Associated manuscript (Part C): H. S. Mazumdar, "Why a self-tuning schedule controller hurts a self-improving learner: a pre-specified replay diagnosis traces the loss to exploration temperature" (in preparation for submission). The manuscript is not included in this repository.

Three studies share this repository:

| Part | Experiments | Question |
| --- | --- | --- |
| A | `Expt_01` to `Expt_19` | When does memory reduce deliberation? (effort saving from stored arrangements, exact recall, gates, recognizers) |
| B | `Expt_20` to `Expt_22e` | Continuous learning and memory consolidation for constructive packing (one box at a time, sleep consolidation, learned value function, under a 14-piece handicap) |
| C | `Expt_23_MultiProblem` | Multi-problem packing case study of the information -> knowledge -> application loop. Controller-on main run: negative. Post-hoc diagnostics D1-D4. Controller-off confirmation A8 (seeds 2400-2407, 80 streams, standard and hard): confirmed; guided vs random data and consolidation vs plain / compute-matched. Baselines DQN, PPO, hand rule. Controller diagnosis A9 to A12b: the controller causes the loss, and its softmax temperature alone reproduces essentially all of it |

## Read this first

1. [REVIEWER_GUIDE.md](REVIEWER_GUIDE.md): what was measured, what was not, and which run is authoritative, for all parts.
2. Part A: [supplementary/SUPPLEMENTARY_TABLES.md](supplementary/SUPPLEMENTARY_TABLES.md) (Word: `supplementary/SUPPLEMENTARY_TABLES.docx`) and [supplementary/SUPPLEMENTARY_FIGURES.pdf](supplementary/SUPPLEMENTARY_FIGURES.pdf).
3. Part B: [Expt_22e_Closure_Analyses/results/20261001_122457_run/report.md](Expt_22e_Closure_Analyses/results/20261001_122457_run/report.md) (paired statistics, multiplicity control, piece-P usage, baseline audit, evaluation-set description, provenance), and the `summary.md` of each authoritative run listed in the guide.
4. Part C: [Expt_23_MultiProblem/analysis_ctrloff/ctrloff_summary.md](Expt_23_MultiProblem/analysis_ctrloff/ctrloff_summary.md) (A8 controller-off confirmation, 80 streams, standard and hard variants, verdict: confirmed), [Expt_23_MultiProblem/DESIGN.md](Expt_23_MultiProblem/DESIGN.md), and the Part C section of the guide (what Expt-23 is, order of evidence, how to run the tests and re-analyse or rerun A8, where the results are, primary versus replicate data).
5. Part C, controller diagnosis: `Expt_23_MultiProblem/analysis_ctrlon/` (A9), `analysis_A10/`, `analysis_A11/`, `analysis_A12/`, `analysis_A12b/`, and the A9 to A12b section of the guide. A10 was specified with its contrasts oriented opposite to its hypothesis; read the erratum in `DESIGN.md` (filed with A12b) together with the A10 and A12 verdicts.

Double-click **`run_reviewer.bat`** for a menu. It opens the guide and the supplementary documents, runs unit tests, and can open the Expt-1 packing window. It does not start a new diagnostic or a new learning stream.

## Launchers

| File | What it does |
| --- | --- |
| `run_reviewer.bat` | Menu |
| `open_tables.bat` | Opens `supplementary/SUPPLEMENTARY_TABLES.docx` |
| `open_figures.bat` | Opens `supplementary/SUPPLEMENTARY_FIGURES.pdf` |
| `run_unit_tests.bat` | Pytest for Expt-1 through Expt-22d and Expt-23 (A9 to A12b tests included), then a read-only re-analysis of the saved A8 streams that must reproduce `analysis_ctrloff/` byte for byte. No new scientific run. Part B and Part C suites take several minutes |
| `run_expt01_demo.bat` | Opens the Expt-1 packing window |

Smoke, diagnostic and stream commands write a new results folder. They are not on the menu. A new smoke or a rerun is not a replacement for the runs named in `REVIEWER_GUIDE.md`.

## Environment

Windows. From this folder:

```bat
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
```

The experiments need `numpy`, `pandas`, `matplotlib`, `scipy` and `pytest`. The launchers use `.venv\Scripts\python.exe` in this folder. Part B runs were produced with Python 3.13.1; Part C (Expt-23) streams were produced on Python 3.12.x (i9: 3.12.4 / numpy 2.0.0 for seeds 2400-2405; i7: 3.12.10 / numpy 2.4.6 for seeds 2406-2407; the i7 streams are primary for those seeds, `results_ctrloff_i9b` is a replicate only). Library versions per run are in each run's `manifest.json` where present. Set `OMP_NUM_THREADS=1` (and `OPENBLAS_NUM_THREADS`, `MKL_NUM_THREADS`) before starting a multi-worker Part B or Part C run; the run scripts pin BLAS threads themselves.

All code locates sibling experiments by relative path (Part B imports the Expt-1 `mga` package from `Expt_01_10x10_Packing/code`), so the repository can sit on any drive. A few historical launch records (`Expt_22a.../results/_launch_main.bat`, `Expt_22d.../launch_main.bat`, `launch_resume.bat`, `Expt_22e.../code/launch_one.bat`) contain the drive letter of the machine that ran them; edit the `cd /d` line before reusing them.

## What a passing test means

A passing unit test means the checked function behaved as coded. It does not mean memory reduced deliberation or that the learner improved, and it does not replace the saved runs.

## Licence

MIT, see [LICENSE](LICENSE). It covers the code, the saved results and the documents in this repository.
