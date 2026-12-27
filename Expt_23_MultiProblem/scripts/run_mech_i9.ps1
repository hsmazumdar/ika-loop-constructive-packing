# A10 (Experiment M) mechanism decomposition on the i9Win10: arms F_off, F_on, F_expl, F_rest x std+hard x seeds 2500-2507 = 64 streams, 16 workers,
# BELOW-NORMAL priority (children inherit it). Resumable and idempotent: finished streams (json present) are skipped, so just start it again after a crash.
# Up to 3 passes: a stream that failed in one pass is rerun (same seed) in the next.
$ErrorActionPreference = "Continue"
(Get-Process -Id $PID).PriorityClass = "BelowNormal"
Set-Location (Split-Path -Parent $PSScriptRoot)
New-Item -ItemType Directory results_A10 -Force | Out-Null
"$(Get-Date -Format s) run_mech_i9.ps1 start (powershell pid $PID)" | Add-Content results_A10\run_log.txt
for ($pass = 1; $pass -le 3; $pass++) {
  python -u src\run_mech.py run --out results_A10 --machine i9Win10 --seeds 2500-2507 --nw 16 >> results_A10\stdout.txt 2>> results_A10\stderr.txt
  $n = @(Get-ChildItem results_A10\streams -Filter "*.json" -ErrorAction SilentlyContinue).Count
  "$(Get-Date -Format s) pass $pass ended; $n/64 stream files" | Add-Content results_A10\run_log.txt
  if ($n -ge 64) { break }
}
"$(Get-Date -Format s) run_mech_i9.ps1 finished" | Add-Content results_A10\run_log.txt