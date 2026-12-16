# Registers a Windows Scheduled Task that runs the NORDGRID worker every 15 minutes.
# Runs without Claude Code or any LLM. Remove with:  Unregister-ScheduledTask -TaskName NORDGRID-worker
$repo = Split-Path -Parent $PSScriptRoot
$uv = (Get-Command uv).Source
$action = New-ScheduledTaskAction -Execute $uv -Argument "run --project `"$repo`" nordgrid-worker tick" -WorkingDirectory $repo
$trigger = New-ScheduledTaskTrigger -Once -At (Get-Date).AddMinutes(1) -RepetitionInterval (New-TimeSpan -Minutes 15)
$settings = New-ScheduledTaskSettingsSet -StartWhenAvailable -DontStopOnIdleEnd -ExecutionTimeLimit (New-TimeSpan -Minutes 10) -MultipleInstances IgnoreNew
Register-ScheduledTask -TaskName "NORDGRID-worker" -Action $action -Trigger $trigger -Settings $settings -Description "NORDGRID ingestion, forecasts, scoring" -Force
Write-Host "Registered NORDGRID-worker (every 15 min). Logs: data/nordgrid.sqlite table ingest_log; reports/daily/"
