# A11 tuning phase, i9Win10 share (64 streams, whole configurations incl. both incumbents). NOT LAUNCHED YET: start only after A10 (results_A10) has finished all 64 streams.
# 16 workers, BELOW-NORMAL priority; resumable; up to 3 passes.
$ErrorActionPreference = "Continue"
(Get-Process -Id $PID).PriorityClass = "BelowNormal"
Set-Location (Split-Path -Parent $PSScriptRoot)
New-Item -ItemType Directory results_A11_tune_i9 -Force | Out-Null
"$(Get-Date -Format s) run_tune_i9.ps1 start (powershell pid $PID)" | Add-Content results_A11_tune_i9\run_log.txt
for ($pass = 1; $pass -le 3; $pass++) {
  python -u src\run_tune.py run --out results_A11_tune_i9 --machine i9Win10 --assign a11_assignment.json --who i9 --nw 16 >> results_A11_tune_i9\stdout.txt 2>> results_A11_tune_i9\stderr.txt
  $n = @(Get-ChildItem results_A11_tune_i9\streams -Filter "*.json" -ErrorAction SilentlyContinue).Count
  "$(Get-Date -Format s) pass $pass ended; $n/64 stream files" | Add-Content results_A11_tune_i9\run_log.txt
  if ($n -ge 64) { break }
}
"$(Get-Date -Format s) run_tune_i9.ps1 finished" | Add-Content results_A11_tune_i9\run_log.txt