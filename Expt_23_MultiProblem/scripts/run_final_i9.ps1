# A11 FINAL confirmatory streams on i9Win10: arms F_cal, F_off_tuned, F_on, F_off, N x std+hard x seeds 2600-2607 = 80 streams, 16 workers, BELOW-NORMAL.
# Dual eval (old 0-49 + fresh 1000-1049). Resumable: just start again. Up to 3 passes.
$ErrorActionPreference = "Continue"
(Get-Process -Id $PID).PriorityClass = "BelowNormal"
Set-Location (Split-Path -Parent $PSScriptRoot)
New-Item -ItemType Directory results_A11_final -Force | Out-Null
"$(Get-Date -Format s) run_final_i9.ps1 start (powershell pid $PID)" | Add-Content results_A11_final\run_log.txt
for ($pass = 1; $pass -le 3; $pass++) {
  python -u src\run_final.py run --out results_A11_final --machine i9Win10 --seeds 2600-2607 --nw 16 --cal-idx 5 --off-idx 0 >> results_A11_final\stdout.txt 2>> results_A11_final\stderr.txt
  $n = @(Get-ChildItem results_A11_final\streams -Filter "*.json" -ErrorAction SilentlyContinue).Count
  "$(Get-Date -Format s) pass $pass ended; $n/80 stream files" | Add-Content results_A11_final\run_log.txt
  if ($n -ge 80) { break }
}
"$(Get-Date -Format s) run_final_i9.ps1 finished" | Add-Content results_A11_final\run_log.txt