# A11 tuning: 22 not-yet-started i7 hard jobs moved to i9Win10 on 2026-10-05 ~13:35 IST (timing). Placeholders on i7 make its runner skip them.
# 16 workers, BELOW-NORMAL priority; resumable; up to 3 passes. Resume = rerun this script.
$ErrorActionPreference = "Continue"
(Get-Process -Id $PID).PriorityClass = "BelowNormal"
Set-Location (Split-Path -Parent $PSScriptRoot)
New-Item -ItemType Directory results_A11_tune_i9_takeover -Force | Out-Null
"$(Get-Date -Format s) run_tune_i9_takeover.ps1 start (powershell pid $PID)" | Add-Content results_A11_tune_i9_takeover\run_log.txt
for ($pass = 1; $pass -le 3; $pass++) {
  python -u src\run_tune.py run --out results_A11_tune_i9_takeover --machine i9Win10 --jobs off:06:hard:2700,off:06:hard:2701,cal:07:hard:2700,cal:07:hard:2701,off:08:hard:2700,off:08:hard:2701,cal:09:hard:2700,cal:09:hard:2701,off:10:hard:2700,off:10:hard:2701,cal:11:hard:2700,cal:11:hard:2701,off:12:hard:2700,off:12:hard:2701,cal:13:hard:2700,cal:13:hard:2701,off:14:hard:2700,off:14:hard:2701,cal:15:hard:2700,cal:15:hard:2701,off:15:hard:2700,off:15:hard:2701 --nw 16 >> results_A11_tune_i9_takeover\stdout.txt 2>> results_A11_tune_i9_takeover\stderr.txt
  $n = @(Get-ChildItem results_A11_tune_i9_takeover\streams -Filter "*.json" -ErrorAction SilentlyContinue).Count
  "$(Get-Date -Format s) pass $pass ended; $n/22 stream files" | Add-Content results_A11_tune_i9_takeover\run_log.txt
  if ($n -ge 22) { break }
}
"$(Get-Date -Format s) run_tune_i9_takeover.ps1 finished" | Add-Content results_A11_tune_i9_takeover\run_log.txt
