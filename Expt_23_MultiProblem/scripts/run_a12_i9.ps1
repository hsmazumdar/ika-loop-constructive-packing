# A12 (Experiment R) one-knob split of F_rest on i9Win10: arms F_off, F_on, F_sleep, F_rest3 x std+hard x seeds 2800-2807 = 64 streams,
# 16 workers, BELOW-NORMAL priority (children inherit). Dual eval (old 0-49 + fresh 1000-1049). Resumable: just start again. Up to 3 passes.
$ErrorActionPreference = "Continue"
(Get-Process -Id $PID).PriorityClass = "BelowNormal"
Set-Location (Split-Path -Parent $PSScriptRoot)
New-Item -ItemType Directory results_A12 -Force | Out-Null
"$(Get-Date -Format s) run_a12_i9.ps1 start (powershell pid $PID)" | Add-Content results_A12\run_log.txt
for ($pass = 1; $pass -le 3; $pass++) {
  python -u src\run_a12.py run --out results_A12 --machine i9Win10 --seeds 2800-2807 --nw 16 >> results_A12\stdout.txt 2>> results_A12\stderr.txt
  $n = @(Get-ChildItem results_A12\streams -Filter "*.json" -ErrorAction SilentlyContinue).Count
  "$(Get-Date -Format s) pass $pass ended; $n/64 stream files" | Add-Content results_A12\run_log.txt
  if ($n -ge 64) { break }
}
"$(Get-Date -Format s) run_a12_i9.ps1 finished" | Add-Content results_A12\run_log.txt