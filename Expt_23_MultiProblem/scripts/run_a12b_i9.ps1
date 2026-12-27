# A12b (Experiment X) on i9Win10: arms F_off, F_on, F_expl, F_tau, F_eps x std+hard x seeds 2900-2907 = 80 streams,
# 16 workers, BELOW-NORMAL priority (children inherit). Dual eval (old 0-49 + fresh 1000-1049). Relative paths (repo root = parent of scripts\).
# Resumable: just start again (finished streams are skipped). Up to 3 passes.
$ErrorActionPreference = "Continue"
(Get-Process -Id $PID).PriorityClass = "BelowNormal"
Set-Location (Split-Path -Parent $PSScriptRoot)
New-Item -ItemType Directory results_A12b -Force | Out-Null
"$(Get-Date -Format s) run_a12b_i9.ps1 start (powershell pid $PID)" | Add-Content results_A12b\run_log.txt
for ($pass = 1; $pass -le 3; $pass++) {
  python -u src\run_a12b.py run --out results_A12b --machine i9Win10 --seeds 2900-2907 --nw 16 >> results_A12b\stdout.txt 2>> results_A12b\stderr.txt
  $n = @(Get-ChildItem results_A12b\streams -Filter "*.json" -ErrorAction SilentlyContinue).Count
  "$(Get-Date -Format s) pass $pass ended; $n/80 stream files" | Add-Content results_A12b\run_log.txt
  if ($n -ge 80) { break }
}
"$(Get-Date -Format s) run_a12b_i9.ps1 finished" | Add-Content results_A12b\run_log.txt