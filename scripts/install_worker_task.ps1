# Registers a Windows Scheduled Task that runs one NORDGRID worker cycle every 15 minutes while you are signed in.
# Runs without Claude Code or any LLM. Remove with:  Unregister-ScheduledTask -TaskName NORDGRID-worker
# pythonw from the project's own environment: no console window, and no `uv run` that would sync optional extras away.
$repo = Split-Path -Parent $PSScriptRoot
$py = Join-Path $repo ".venv\Scripts\pythonw.exe"
if (-not (Test-Path $py)) { throw "Run 'uv sync --extra forecast' first: $py is missing." }
$action = New-ScheduledTaskAction -Execute $py -Argument "-m nordgrid.eval.worker tick" -WorkingDirectory $repo
$trigger = New-ScheduledTaskTrigger -Once -At (Get-Date).AddMinutes(1) -RepetitionInterval (New-TimeSpan -Minutes 15)
$settings = New-ScheduledTaskSettingsSet -StartWhenAvailable -DontStopOnIdleEnd -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries `
  -ExecutionTimeLimit (New-TimeSpan -Minutes 14) -MultipleInstances IgnoreNew
Register-ScheduledTask -TaskName "NORDGRID-worker" -Action $action -Trigger $trigger -Settings $settings -Description "NORDGRID ingestion, forecasts, scoring" -Force | Out-Null
Write-Host "Registered NORDGRID-worker (every 15 min). Log: data/logs/worker.log; reports: reports/daily/"
