param([switch]$Remove)
$ErrorActionPreference = 'Stop'
$project = Split-Path -Parent $PSScriptRoot
$taskName = 'Smart Deck'
if ($Remove) {
    Unregister-ScheduledTask -TaskName $taskName -Confirm:$false
    Write-Output 'Removed the Smart Deck login task.'
    exit
}
if (-not (Test-Path -LiteralPath (Join-Path $project '.venv\Scripts\python.exe'))) {
    throw 'Create .venv and install requirements.txt first.'
}
$action = New-ScheduledTaskAction -Execute "$env:WINDIR\System32\wscript.exe" -Argument ('"' + (Join-Path $project 'start_deck.vbs') + '"') -WorkingDirectory $project
$trigger = New-ScheduledTaskTrigger -AtLogOn -User ([Security.Principal.WindowsIdentity]::GetCurrent().Name)
$trigger.Delay = 'PT20S'
$principal = New-ScheduledTaskPrincipal -UserId ([Security.Principal.WindowsIdentity]::GetCurrent().Name) -LogonType Interactive -RunLevel Limited
$settings = New-ScheduledTaskSettingsSet -ExecutionTimeLimit ([TimeSpan]::Zero) -RestartCount 3 -RestartInterval (New-TimeSpan -Minutes 1) -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries
Register-ScheduledTask -TaskName $taskName -Action $action -Trigger $trigger -Principal $principal -Settings $settings -Force | Out-Null
Write-Output 'Installed the Smart Deck login task. Use Task Scheduler > Smart Deck > Run to test it.'
