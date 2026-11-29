# Build and send today's paper on Windows. Called by Task Scheduler (see
# install-task.ps1). Uses the repo's .venv and appends to logs\YYYY-MM.log.
$ErrorActionPreference = "Stop"
$repo = Split-Path -Parent (Split-Path -Parent $MyInvocation.MyCommand.Path)
Set-Location $repo
New-Item -ItemType Directory -Force -Path "$repo\logs" | Out-Null
$log = "$repo\logs\$(Get-Date -Format 'yyyy-MM').log"
# Calibre's default install folder, in case it isn't on PATH.
$env:PATH = "$env:PATH;C:\Program Files\Calibre2"
& "$repo\.venv\Scripts\dailyink.exe" run --config "$repo\config.yaml" *>> $log
exit $LASTEXITCODE
