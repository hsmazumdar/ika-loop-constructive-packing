r"""V7 manuscript: build every data table (tables/*.tex) and the new figures (figures/fig10-13) from the
experiment's analysis files and the compact stream extract data/v7_figdata.json (made by extract_v7_data.py).
No number is typed by hand: all values are read from
  analysis_ctrlon/ctrlon_summary.csv (A9), analysis_A10/mech_summary.csv + .md, analysis_A11/cal_summary.csv + .md,
  analysis_A12/a12_summary.csv + .md, analysis_A12b/a12b_summary.csv + .md, data/v7_figdata.json.
Usage:  python tools/make_v7_assets.py  [EXP_DIR]   (default EXP_DIR = ../../Expt_23_MultiProblem relative to V7)"""
import sys, json, re, pathlib
import numpy as np, pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

HERE = pathlib.Path(__file__).resolve().parents[1]
EXP = pathlib.Path(sys.argv[1]) if len(sys.argv) > 1 else HERE.parent
TAB = HERE / "tables"; FIG = HERE / "figures"; TAB.mkdir(exist_ok=True); FIG.mkdir(exist_ok=True)
V = ("std", "hard")
COL = {"F_off": "#1f77b4", "F_on": "#d62728", "F_expl": "#9467bd", "F_tau": "#ff7f0e", "F_eps": "#2ca02c",
       "F_cal": "#8c564b", "table": "#555555", "F_rest": "#17becf", "F_sleep": "#bcbd22", "F_rest3": "#7f7f7f"}
A9 = pd.read_csv(EXP / "analysis_ctrlon/ctrlon_summary.csv")
A10 = pd.read_csv(EXP / "analysis_A10/mech_summary.csv")
A11 = pd.read_csv(EXP / "analysis_A11/cal_summary.csv")
A12 = pd.read_csv(EXP / "analysis_A12/a12_summary.csv")
A12b = pd.read_csv(EXP / "analysis_A12b/a12b_summary.csv")
D = json.load(open(HERE / "data/v7_figdata.json"))
MD12b = (EXP / "analysis_A12b/a12b_summary.md").read_text(encoding="utf-8")
MD11 = (EXP / "analysis_A11/cal_summary.md").read_text(encoding="utf-8")
MD10 = (EXP / "analysis_A10/mech_summary.md").read_text(encoding="utf-8")
MD12 = (EXP / "analysis_A12/a12_summary.md").read_text(encoding="utf-8")


def row(df, contrast, variant, split=None):
    q = (df.contrast == contrast) & (df.variant == variant)
    if split is not None:
        q &= df.split == split
    r = df[q]
    assert len(r) == 1, (contrast, variant, split, len(r))
    return r.iloc[0]


def f3(x): return f"{x:.3f}".replace("-", "$-$")
def f4(x): return f"{x:.4f}"
def sg(x, n=4): return f"{x:+.{n}f}".replace("-", "$-$")
def ci(lo, hi, n=4, sign=True): return (f"[{lo:+.{n}f}, {hi:+.{n}f}]" if sign else f"[{lo:.{n}f}, {hi:.{n}f}]").replace("-", "$-$")
def pf(p):
    if p < 1e-4: return f"{p:.1e}".replace("e-0", "e-")
    return f"{p:.4f}" if p < 0.01 else f"{p:.3f}"
def verd(s): return s.replace("opposite direction", "opposite").replace("supported", "supported")


def E_from_R(r):  # E = 1 - R, interval reversed
    return 1 - r.d_mean, 1 - r.ci_hi, 1 - r.ci_lo


def write(name, body):
    (TAB / name).write_text(body, encoding="utf-8")
    print("table", name)


# ---------- Table: gap G = F_off - F_on in every experiment ----------
lines = []
for exp, seeds, split, getter in [
        ("A9", "2400--2407", "old", lambda v: A9[(A9.variant == v) & A9.set.str.startswith("PRIMARY")].iloc[0]),
        ("A10", "2500--2507", "old", lambda v: row(A10, "G", v)),
        ("A11", "2600--2607", "fresh", lambda v: row(A11, "D2", v, "fresh")),
        ("A12", "2800--2807", "fresh", lambda v: row(A12, "G", v, "fresh")),
        ("A12b", "2900--2907", "fresh", lambda v: row(A12b, "G", v, "fresh"))]:
    cells = []
    for v in V:
        r = getter(v)
        if exp == "A9":
            off, on, d, lo, hi, ver = r.off_mean, r.on_mean, r["diff"], r.ci_lo, r.ci_hi, r.verdict
        else:
            off, on, d, lo, hi, ver = r.left_mean, r.right_mean, r.d_mean, r.ci_lo, r.ci_hi, r.verdict
        cells += [f4(off), f4(on), sg(d), ci(lo, hi)]
        assert ver == "supported", (exp, v, ver)
    lines.append(f"{exp} & {seeds} & {split} & " + " & ".join(cells) + r" \\")
write("tab_gap.tex", r"""\begin{table}[t]
\centering
\caption{The controller deficit $G=F_{\mathrm{off}}-F_{\mathrm{on}}$ (normalised score at 20{,}000 episodes, mean of 8 seeds) in the five pre-registered experiments that contain both arms. Bracket: 95\% percentile bootstrap interval of the paired mean. $G$ is ``supported'' (Section~\ref{sec:protocol}) in all ten rows. In A11, $F_{\mathrm{off}}$ is the tuned-schedule incumbent, identical to $F_{\mathrm{off}}$. Split: test-problem indices 0--49 (old) or 1000--1049 (fresh, confirmatory from A11 on).}
\label{tab:gap}
\begin{adjustbox}{max width=\textwidth}
\begin{tabular}{lllcccccccc}
\toprule
 & & & \multicolumn{4}{c}{std} & \multicolumn{4}{c}{hard}\\
\cmidrule(lr){4-7}\cmidrule(lr){8-11}
Exp. & seeds & split & $F_{\mathrm{off}}$ & $F_{\mathrm{on}}$ & $G$ & 95\% CI & $F_{\mathrm{off}}$ & $F_{\mathrm{on}}$ & $G$ & 95\% CI\\
\midrule
""" + "\n".join(lines) + r"""
\bottomrule
\end{tabular}
\end{adjustbox}
\end{table}
""")

# ---------- Table: diagnosis chain (share of the gap reproduced, E) ----------
chain = []  # (exp, arm label, knobs, split, seeds, {v:(E,lo,hi)}, src)
for arm, knobs, c in [("$F_{\\mathrm{expl}}$", "$\\tau$, $\\varepsilon$", "R_expl"), ("$F_{\\mathrm{rest}}$", "lr, dream, sleep\\_every, stm", "R_rest")]:
    chain.append(("A10", arm, knobs, "old", "2500--2507", {v: E_from_R(row(A10, c, v)) for v in V}))
for arm, knobs, c in [("$F_{\\mathrm{sleep}}$", "sleep\\_every", "R_sleep"), ("$F_{\\mathrm{rest3}}$", "lr, dream, stm", "R_rest3")]:
    chain.append(("A12", arm, knobs, "fresh", "2800--2807", {v: E_from_R(row(A12, c, v, "fresh")) for v in V}))
for arm, knobs, c in [("$F_{\\mathrm{expl}}$", "$\\tau$, $\\varepsilon$", "E_expl"), ("$F_{\\tau}$", "$\\tau$", "E_tau"), ("$F_{\\varepsilon}$", "$\\varepsilon$", "E_eps")]:
    chain.append(("A12b", arm, knobs, "fresh", "2900--2907", {v: (lambda r: (r.d_mean, r.ci_lo, r.ci_hi))(row(A12b, c, v, "fresh")) for v in V}))
lines = []
for exp, arm, knobs, split, seeds, e in chain:
    lines.append(f"{exp} & {arm} & {knobs} & {split} & " + " & ".join(f"{f3(e[v][0])} & {ci(e[v][1], e[v][2], 3, False)}" for v in V) + r" \\")
write("tab_chain.tex", r"""\begin{table}[t]
\centering
\caption{Diagnosis chain. Each replay arm is the controller-off learner $F_{\mathrm{off}}$ with the listed knob(s) replaced by the controller's per-block mean trajectory; all other knobs keep their $F_{\mathrm{off}}$ values. $E_X=(F_{\mathrm{off}}-F_X)/(F_{\mathrm{off}}-F_{\mathrm{on}})$ is the share of the deficit the arm reproduces (1 = the whole deficit, 0 = none); 95\% joint percentile bootstrap over seeds (10{,}000 resamples). A10 and A12 reported $R_X=1-E_X$; the values here are the same estimates re-expressed (interval end points swapped). A10 used the main-run trajectory table (seeds 2300--2307), A12 and A12b the A10 controller-on table (seeds 2500--2507).}
\label{tab:chain}
\begin{adjustbox}{max width=\textwidth}
\begin{tabular}{llllcccc}
\toprule
 & & & & \multicolumn{2}{c}{std} & \multicolumn{2}{c}{hard}\\
\cmidrule(lr){5-6}\cmidrule(lr){7-8}
Exp. & arm & controller knobs replayed & split & $E$ & 95\% CI & $E$ & 95\% CI\\
\midrule
""" + "\n".join(lines) + r"""
\bottomrule
\end{tabular}
\end{adjustbox}
\end{table}
""")

# ---------- Table: A12b confirmatory contrasts ----------
lab = {"G": r"$G=F_{\mathrm{off}}-F_{\mathrm{on}}$ ($+$)",
       "C_expl": r"$C_{\mathrm{expl}}=F_{\mathrm{expl}}-\tfrac12(F_{\mathrm{on}}+F_{\mathrm{off}})$ ($-$)",
       "C_tau": r"$C_{\tau}=F_{\tau}-\tfrac12(F_{\mathrm{on}}+F_{\mathrm{off}})$ ($-$)",
       "C_eps": r"$C_{\varepsilon}=F_{\varepsilon}-(\tfrac14F_{\mathrm{on}}+\tfrac34F_{\mathrm{off}})$ ($+$)"}
lines = []
for c in ("G", "C_expl", "C_tau", "C_eps"):
    for v in V:
        r = row(A12b, c, v, "fresh"); ro = row(A12b, c, v, "old")
        lines.append(f"{lab[c] if v == 'std' else ''} & {v} & {sg(r.d_mean)} & {ci(r.ci_lo, r.ci_hi)} & {pf(r.p_holm_t)} & {pf(r.p_holm_perm)} & {pf(r.p_holm_wilcoxon)} & {verd(r.verdict)} & {verd(ro.verdict)}" + r" \\")
m = re.search(r"Experiment X verdict \(FRESH\): H_X ([A-Z ]+)", MD12b); verdict12b = m.group(1).strip()
write("tab_a12b.tex", r"""\begin{table}[t]
\centering
\caption{A12b confirmatory contrasts (fresh split, seeds 2900--2907, $n=8$ pairs per variant; predicted sign in brackets). Holm-adjusted $p$ values over the two variants for the paired $t$-test, the exact sign-flip permutation test and the exact Wilcoxon test. Pre-specified verdict on the fresh split: H$_X$ \textsc{""" + verdict12b.lower() + r"""} (both variants; gatekeeping order $G\to C_{\mathrm{expl}}\to C_{\tau}\to C_{\varepsilon}$). The old split gives the same verdict in every row.}
\label{tab:a12b}
\begin{adjustbox}{max width=\textwidth}
\begin{tabular}{llcccccll}
\toprule
contrast (predicted sign) & variant & mean & 95\% CI & $p_t$ & $p_{\mathrm{perm}}$ & $p_W$ & verdict (fresh) & verdict (old)\\
\midrule
""" + "\n".join(lines) + r"""
\bottomrule
\end{tabular}
\end{adjustbox}
\end{table}
""")

# ---------- Table: A12b diagnostics (agreement, sleeps, dream tau, S2, S1) ----------
def md_row(md, header_regex, variant):
    sec = md[re.search(header_regex, md).end():]
    for ln in sec.splitlines():
        if ln.startswith(f"| {variant} |"):
            return [c.strip() for c in ln.strip().strip("|").split("|")]
    raise KeyError(header_regex)


arms5 = ("F_off", "F_on", "F_expl", "F_tau", "F_eps")
lines = []
for v in V:
    ag = md_row(MD12b, r"### S3 top-choice agreement", v)
    sl = md_row(MD12b, r"### Sleeps per stream at 20k", v)
    dt = md_row(MD12b, r"### Implied dream-continuation tau at block 19", v)
    # recompute agreement and realised tau from the stream extract as a cross-check
    A = D["A12b"]
    for i, a in enumerate(arms5):
        mine = np.mean([np.mean(A[a][v][s]["agree"][10:20]) for s in A[a][v]])
        assert abs(mine - float(ag[1 + i])) < 2e-3, (v, a, mine, ag[1 + i])
    tau19 = [np.mean([A[a][v][s]["tau"][19] for s in A[a][v]]) for a in arms5]
    lines.append(f"{v} & top-choice agreement, blocks 10--19 & " + " & ".join(ag[1:6]) + r" \\")
    lines.append(f" & acting $\\tau$ in block 19 & " + " & ".join(f3(t) for t in tau19) + r" \\")
    lines.append(f" & dream-continuation $\\tau$ in block 19 & " + " & ".join(dt[1:6]) + r" \\")
    lines.append(f" & sleeps per stream & " + " & ".join(x.split(" ")[0].replace(".0", "") for x in sl[1:6]) + r" \\")
    if v == "std":
        lines.append(r"\midrule")
rs = {v: md_row(MD12b, r"### S3 top-choice agreement", v)[7] for v in V}
write("tab_a12b_diag.tex", r"""\begin{table}[t]
\centering
\caption{A12b process diagnostics (mean over 8 seeds per arm). Top-choice agreement: fraction of training decisions with more than one candidate in which the sampled placement equals the policy's greedy top choice. Acting $\tau$: realised softmax temperature. Dream-continuation $\tau=1.5\max(\tau,0.3)$ (learner code). Across the 40 streams of a variant, agreement in blocks 10--19 correlates with the fresh 20k score at $r=""" + rs["std"] + r"""$ (std) and $""" + rs["hard"] + r"""$ (hard); descriptive only, both share a cause.}
\label{tab:a12bdiag}
\begin{adjustbox}{max width=\textwidth}
\begin{tabular}{llccccc}
\toprule
variant & quantity & $F_{\mathrm{off}}$ & $F_{\mathrm{on}}$ & $F_{\mathrm{expl}}$ & $F_{\tau}$ & $F_{\varepsilon}$\\
\midrule
""" + "\n".join(lines) + r"""
\bottomrule
\end{tabular}
\end{adjustbox}
\end{table}
""")

# ---------- Table: A12b near-perfection / difficulty tertiles + secondary S1/S2 ----------
sec = MD12b[re.search(r"G and E_expl by tertile", MD12b).end():]
tl = []
for ln in sec.splitlines():
    if re.match(r"\| (std|hard) \|", ln):
        c = [x.strip() for x in ln.strip().strip("|").split("|")]
        tl.append(f"{c[0]} & {c[2]} & {c[3]} & {c[4]} & {c[5]} & {c[6].replace('+', '$+$')} & {c[7].replace('+', '')}" + r" \\")
    if ln.startswith("## "):
        break
np_rows = {v: md_row(MD12b, r"Share of problem-instances", v) for v in V}
s2 = {}
for v in V:
    m = re.search(r"### S2 .*?\n(.*?)###", MD12b, re.S).group(1)
    s2[v] = m
write("tab_tertile.tex", r"""\begin{table}[t]
\centering
\caption{Near-perfection check (A12b, fresh split, 20k). Problems are split into tertiles of their checkpoint-0 score (before any learning, identical across arms), within each seed. The deficit $G$ and the share $E_{\mathrm{expl}}$ are essentially flat across tertiles. Share of problem instances at or above the reference ($S_1/\mathrm{ref}\ge 1.0$): at most """ + max(np_rows[v][i].split(" / ")[0] for v in V for i in range(1, 6)) + r""" in any arm.}
\label{tab:tertile}
\begin{tabular}{lcccccc}
\toprule
variant & tertile & $F_{\mathrm{off}}$ & $F_{\mathrm{on}}$ & $F_{\mathrm{expl}}$ & $G$ & $E_{\mathrm{expl}}$\\
\midrule
""" + "\n".join(tl) + r"""
\bottomrule
\end{tabular}
\end{table}
""")

# ---------- Table: A11 recalibration ----------
lines = []
labs = {"D1": r"D1 $=F_{\mathrm{cal}}-F_{\mathrm{off\_tuned}}$", "D2": r"D2 $=F_{\mathrm{off\_tuned}}-F_{\mathrm{on}}$",
        "D3": r"D3 $=F_{\mathrm{cal}}-(\tfrac34F_{\mathrm{on}}+\tfrac14F_{\mathrm{off\_tuned}})$"}
for c in ("D1", "D2", "D3"):
    for v in V:
        r = row(A11, c, v, "fresh"); ro = row(A11, c, v, "old")
        lines.append(f"{labs[c] if v == 'std' else ''} & {v} & {sg(r.d_mean)} & {ci(r.ci_lo, r.ci_hi)} & {pf(r.p_holm_t)} & {verd(r.verdict)} & {verd(ro.verdict)}" + r" \\")
sec = MD11[MD11.index("## FRESH"):MD11.index("## OLD")]
fc = re.search(r"### F_cal − F_on.*?\n\|.*?\n\|.*?\n(\| std.*?)\n(\| hard.*?)\n", sec, re.S)
for v, ln in zip(V, fc.groups()):
    c = [x.strip() for x in ln.strip().strip("|").split("|")]
    lines.append((r"$F_{\mathrm{cal}}-F_{\mathrm{on}}$" if v == "std" else "") + f" & {v} & {c[1]} & {c[2].replace('-', '$-$')} & {pf(float(c[3]))} & {c[6].replace('opposite direction','opposite')} & " + r"-- \\")
mm = re.search(r"\| std \| ([0-9.]+) \| ([0-9.]+) \| ([0-9.]+) \| ([0-9.]+) \| ([0-9.]+) \|\n\| hard \| ([0-9.]+) \| ([0-9.]+) \| ([0-9.]+) \| ([0-9.]+) \| ([0-9.]+) \|", sec)
means = [float(x) for x in mm.groups()]
rec = {"std": (means[0] - means[2]) / (means[1] - means[2]), "hard": (means[5] - means[7]) / (means[6] - means[7])}
out11 = re.search(r"\*\*Overall on this split: (O-\d)", sec).group(1)
write("tab_a11.tex", r"""\begin{table}[t]
\centering
\caption{A11 recalibration (fresh split, seeds 2600--2607, $n=8$ pairs). $F_{\mathrm{cal}}$: controller with eight numeric constants of its rules chosen by a 16-configuration random search on dev problems; $F_{\mathrm{off\_tuned}}$: fixed schedule given the same search budget (the search returned the incumbent, so $F_{\mathrm{off\_tuned}}\equiv F_{\mathrm{off}}$). Means at 20k: $F_{\mathrm{cal}}$ """ + f"{means[0]:.4f}/{means[5]:.4f}" + r""", $F_{\mathrm{off\_tuned}}$ """ + f"{means[1]:.4f}/{means[6]:.4f}" + r""", $F_{\mathrm{on}}$ """ + f"{means[2]:.4f}/{means[7]:.4f}" + r""" (std/hard). $p_t$: Holm-adjusted paired $t$. Pre-specified outcome in both variants and both splits: """ + out11 + r""" (intermediate). $F_{\mathrm{cal}}$ closes """ + f"{rec['std']:.2f}" + r""" (std) and """ + f"{rec['hard']:.2f}" + r""" (hard) of the gap $F_{\mathrm{off\_tuned}}-F_{\mathrm{on}}$ (ratio of means).}
\label{tab:a11}
\begin{adjustbox}{max width=\textwidth}
\begin{tabular}{llcccll}
\toprule
contrast & variant & mean & 95\% CI & $p_t$ & verdict (fresh) & verdict (old)\\
\midrule
""" + "\n".join(lines) + r"""
\bottomrule
\end{tabular}
\end{adjustbox}
\end{table}
""")
json.dump({"a11_recovered_share": rec, "a11_means": means}, open(HERE / "data/derived_numbers.json", "w"), indent=1)


# ---------- Appendix table: A10 and A12 confirmatory contrasts as recorded ----------
labx = {("A10", "G"): r"$G$ ($+$)", ("A10", "C1"): r"C1 $=F_{\mathrm{expl}}-\tfrac12(F_{\mathrm{on}}+F_{\mathrm{off}})$ (pred.\ $+$)",
        ("A10", "C2"): r"C2 $=F_{\mathrm{rest}}-(\tfrac34F_{\mathrm{on}}+\tfrac14F_{\mathrm{off}})$ (pred.\ $-$)",
        ("A12", "G"): r"$G$ ($+$)", ("A12", "C_sleep"): r"$C_{\mathrm{sleep}}=F_{\mathrm{sleep}}-\tfrac12(F_{\mathrm{on}}+F_{\mathrm{off}})$ (pred.\ $+$)",
        ("A12", "C_rest3"): r"$C_{\mathrm{rest3}}=F_{\mathrm{rest3}}-(\tfrac34F_{\mathrm{on}}+\tfrac14F_{\mathrm{off}})$ (pred.\ $-$)"}
lines = []
for exp, df, cs, split in (("A10", A10, ("G", "C1", "C2"), None), ("A12", A12, ("G", "C_sleep", "C_rest3"), "fresh")):
    for c in cs:
        for v in V:
            r = row(df, c, v, split)
            lines.append((f"{exp} & {labx[(exp, c)]}" if v == "std" else " & ") + f" & {v} & {sg(r.d_mean)} & {ci(r.ci_lo, r.ci_hi)} & {pf(r.p_holm_t)} & {verd(r.verdict)}" + r" \\")
    if exp == "A10":
        lines.append(r"\midrule")
v10 = re.search(r"\*\*Overall H_M \(exploration is the cause\): ([A-Z/ ]+)\.\*\*", MD10).group(1).strip()
v12 = re.search(r"Experiment R verdict \(FRESH\): H_R ([A-Z/ ]+)", MD12).group(1).strip()
write("tab_a10_a12.tex", r"""\begin{table}[t]
\centering
\caption{Recorded confirmatory contrasts of A10 (old split, seeds 2500--2507) and A12 (fresh split, seeds 2800--2807), exactly as pre-specified, including the contrast orientation later found to be inverted (Appendix~\ref{app:prereg}). $p_t$: Holm-adjusted paired $t$. Recorded overall verdicts: A10 H$_M$ \textsc{""" + v10.lower() + r"""}; A12 H$_R$ \textsc{""" + v12.lower() + r"""}.}
\label{tab:a10a12}
\begin{adjustbox}{max width=\textwidth}
\begin{tabular}{lllcccl}
\toprule
Exp. & contrast & variant & mean & 95\% CI & $p_t$ & recorded verdict\\
\midrule
""" + "\n".join(lines) + r"""
\bottomrule
\end{tabular}
\end{adjustbox}
\end{table}
""")
der = json.load(open(HERE / "data/derived_numbers.json"))
arms5 = ("F_off", "F_on", "F_expl", "F_tau", "F_eps")
for v in V:
    der[f"A11_F_cal_tau_block9_14_19_{v}"] = [float(np.mean([r["tau"][b] for r in D["A11"]["F_cal"][v].values()])) for b in (9, 14, 19)]
    der[f"A11_F_on_tau_block19_{v}"] = float(np.mean([r["tau"][19] for r in D["A11"]["F_on"][v].values()]))
    der[f"A12b_F_on_tau_block19_{v}"] = float(np.mean([r["tau"][19] for r in D["A12b"]["F_on"][v].values()]))
    der[f"A12b_F_on_tau_block19_range_{v}"] = [float(min(r["tau"][19] for r in D["A12b"]["F_on"][v].values())), float(max(r["tau"][19] for r in D["A12b"]["F_on"][v].values()))]
    der[f"table_tau_block19_{v}"] = D["table_a10on2500"][v]["tau"][19]
    der[f"A12b_gap_per_seed_{v}"] = {s: D["A12b"]["F_off"][v][s]["fresh"]["20000"] - D["A12b"]["F_on"][v][s]["fresh"]["20000"] for s in D["A12b"]["F_on"][v]}
    S = D["A12b"]["F_on"][v]
    der[f"A12b_F_on_per_seed_{v}"] = {k: {"tau_b19": S[k]["tau"][19], "tau_mean_b10_19": float(np.mean(S[k]["tau"][10:20])), "fresh20k": S[k]["fresh"]["20000"]} for k in S}
    der[f"A12b_F_on_r_tau_mean_b10_19_vs_score_{v}"] = float(np.corrcoef([np.mean(S[k]["tau"][10:20]) for k in S], [S[k]["fresh"]["20000"] for k in S])[0, 1])
    der[f"A12b_eps_block19_{v}"] = {a: float(np.mean([r["eps"][19] for r in D["A12b"][a][v].values()])) for a in arms5}
    der[f"A12b_eps_mean_b10_19_{v}"] = {a: float(np.mean([np.mean(r["eps"][10:20]) for r in D["A12b"][a][v].values()])) for a in arms5}
json.dump(der, open(HERE / "data/derived_numbers.json", "w"), indent=1)

# ================= FIGURES =================
plt.rcParams.update({"font.size": 9, "axes.spines.top": False, "axes.spines.right": False})

# Fig 10: gap-share bars
fig, axs = plt.subplots(1, 2, figsize=(9.2, 3.4), sharey=True)
names = {"A10": "A10", "A12": "A12", "A12b": "A12b"}
labels = ["A10\n$\\tau,\\varepsilon$", "A10\nlr,dream,\nsleep,stm", "A12\nsleep", "A12\nlr,dream,\nstm", "A12b\n$\\tau,\\varepsilon$", "A12b\n$\\tau$", "A12b\n$\\varepsilon$"]
cols = [COL["F_expl"], COL["F_rest"], COL["F_sleep"], COL["F_rest3"], COL["F_expl"], COL["F_tau"], COL["F_eps"]]
for ax, v in zip(axs, V):
    e = np.array([c[5][v] for c in chain])
    x = np.arange(len(e)) + np.array([0, 0, 0.5, 0.5, 1, 1, 1])
    ax.bar(x, e[:, 0], color=cols, width=0.75, edgecolor="k", linewidth=0.4)
    ax.errorbar(x, e[:, 0], yerr=[e[:, 0] - e[:, 1], e[:, 2] - e[:, 0]], fmt="none", ecolor="k", capsize=3, lw=0.9)
    for yv, ls in ((1, "--"), (0.5, ":"), (0.25, ":"), (0, "-")):
        ax.axhline(yv, color="0.4", lw=0.7, ls=ls)
    ax.set_xticks(x); ax.set_xticklabels(labels, fontsize=7.2)
    ax.set_title(f"{v} variant"); ax.set_ylim(-0.15, 1.4)
axs[0].set_ylabel("share of the deficit reproduced, $E$")
fig.text(0.5, -0.02, "A10: old split, seeds 2500-2507; A12/A12b: fresh split, seeds 2800-2807 / 2900-2907. Dotted lines: pre-specified 1/2 and 1/4 marks.", ha="center", fontsize=7.5)
fig.tight_layout(); fig.savefig(FIG / "fig10_gap_share.png", dpi=200, bbox_inches="tight"); plt.close(fig)

# Fig 11: tau trajectories
fig, axs = plt.subplots(1, 2, figsize=(9.2, 3.3), sharey=True)
blocks = np.arange(20) + 0.5
for ax, v in zip(axs, V):
    A = D["A12b"]
    for s, rec_ in A["F_on"][v].items():
        ax.plot(blocks, rec_["tau"], color=COL["F_on"], alpha=0.25, lw=0.8)
    ax.plot(blocks, np.mean([r["tau"] for r in A["F_on"][v].values()], 0), color=COL["F_on"], lw=2, label="$F_{on}$ (A12b, live controller; thin: 8 seeds)")
    ax.plot(blocks, D["table_a10on2500"][v]["tau"], color=COL["F_tau"], lw=1.8, ls="--", label="replayed in $F_\\tau$, $F_{expl}$ (A10 $F_{on}$ mean)")
    ax.plot(blocks, np.mean([r["tau"] for r in A["F_off"][v].values()], 0), color=COL["F_off"], lw=2, label="$F_{off}$, $F_\\varepsilon$ (fixed anneal)")
    cal = D["A11"]["F_cal"][v]
    ax.plot(blocks, np.mean([r["tau"] for r in cal.values()], 0), color=COL["F_cal"], lw=1.6, ls="-.", label="$F_{cal}$ (A11, recalibrated controller)")
    ax.set_title(f"{v} variant"); ax.set_xlabel("training episodes (thousands)"); ax.set_xticks([0, 5, 10, 15, 20])
axs[0].set_ylabel("softmax temperature $\\tau$ (block mean)")
axs[1].legend(fontsize=7, frameon=False, loc="upper right")
fig.tight_layout(); fig.savefig(FIG / "fig11_tau_trajectories.png", dpi=200, bbox_inches="tight"); plt.close(fig)

# Fig 12: A12b checkpoint curves (fresh), mean and 95% bootstrap CI over seeds
rng = np.random.default_rng(0)
CK = ["0", "1000", "2000", "5000", "10000", "20000"]
xk = np.array([int(c) for c in CK]) / 1000
fig, axs = plt.subplots(1, 2, figsize=(9.2, 3.3))
for ax, v in zip(axs, V):
    for a in arms5:
        M = np.array([[r["fresh"][c] for c in CK] for r in D["A12b"][a][v].values()])
        mu = M.mean(0)
        bs = np.array([M[rng.integers(0, len(M), len(M))].mean(0) for _ in range(10000)])
        lo, hi = np.percentile(bs, [2.5, 97.5], 0)
        lab_ = {"F_off": "$F_{off}$", "F_on": "$F_{on}$", "F_expl": "$F_{expl}$", "F_tau": "$F_\\tau$", "F_eps": "$F_\\varepsilon$"}[a]
        ax.plot(xk, mu, marker="o", ms=3, color=COL[a], label=lab_, lw=1.4)
        ax.fill_between(xk, lo, hi, color=COL[a], alpha=0.18, lw=0)
    ax.set_title(f"{v} variant (A12b, fresh split)"); ax.set_xlabel("training episodes (thousands)"); ax.set_xticks([0, 5, 10, 15, 20])
axs[0].set_ylabel("normalised score $S_1$/ref")
axs[0].legend(fontsize=7.5, frameon=False, loc="upper left")
fig.tight_layout(); fig.savefig(FIG / "fig12_checkpoints_a12b.png", dpi=200, bbox_inches="tight"); plt.close(fig)
# cross-check the 20k means against the analysis file
for v in V:
    for a in arms5:
        mu = np.mean([r["fresh"]["20000"] for r in D["A12b"][a][v].values()])
        ln = md_row(MD12b, r"## FRESH \(confirmatory\): scores at 20,000", v)
        idx = {"F_off": 1, "F_on": 2, "F_expl": 3, "F_tau": 4, "F_eps": 5}[a]
        assert abs(mu - float(ln[idx])) < 6e-5, (v, a, mu, ln)

# Fig 13: top-choice agreement per block
fig, axs = plt.subplots(1, 2, figsize=(9.2, 3.1), sharey=True)
for ax, v in zip(axs, V):
    for a in arms5:
        M = np.array([[x if x is not None else np.nan for x in r["agree"]] for r in D["A12b"][a][v].values()])
        ax.plot(blocks, np.nanmean(M, 0), color=COL[a], lw=1.5, label={"F_off": "$F_{off}$", "F_on": "$F_{on}$", "F_expl": "$F_{expl}$", "F_tau": "$F_\\tau$", "F_eps": "$F_\\varepsilon$"}[a])
    ax.set_title(f"{v} variant (A12b)"); ax.set_xlabel("training episodes (thousands)"); ax.set_xticks([0, 5, 10, 15, 20]); ax.set_ylim(0, 1)
axs[0].set_ylabel("top-choice agreement")
axs[1].legend(fontsize=7.5, frameon=False, loc="upper left", ncol=2)
fig.tight_layout(); fig.savefig(FIG / "fig13_agreement.png", dpi=200, bbox_inches="tight"); plt.close(fig)
print("figures written; all cross-checks passed")
