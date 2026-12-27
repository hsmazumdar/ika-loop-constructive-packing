# A9 same-seed controller-ON F streams, i9Win10: seeds 2400-2407 x std+hard (16 streams), 16 workers, BELOW-NORMAL priority (children inherit it). Resumable: just start again.
$ErrorActionPreference = "Continue"
(Get-Process -Id $PID).PriorityClass = "BelowNormal"
Set-Location (Split-Path -Parent $PSScriptRoot)
New-Item -ItemType Directory results_ctrlon_i9 -Force | Out-Null
"$(Get-Date -Format s) run_ctrlon_i9.ps1 start" | Add-Content results_ctrlon_i9\run_log.txt
python -u src\run_ctrlon.py run --out results_ctrlon_i9 --machine i9Win10 --seeds 2400-2407 --nw 16
"$(Get-Date -Format s) run_ctrlon_i9.ps1 finished" | Add-Content results_ctrlon_i9\run_log.txt
