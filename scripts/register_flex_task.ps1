# Run from elevated PowerShell if Task Scheduler's XML import cannot save.
# Registers the generated task as LocalService (no password) through the API.
$ErrorActionPreference = 'Stop'
$projectRoot = Split-Path -Parent $PSScriptRoot
$xmlPath = Join-Path $projectRoot 'local_data\scheduler\PortfolioRiskFlex.xml'
if (-not (Test-Path -LiteralPath $xmlPath)) {
    throw 'Run generate_flex_task.ps1 first.'
}
$identity = [System.Security.Principal.WindowsIdentity]::GetCurrent()
$principal = [System.Security.Principal.WindowsPrincipal]::new($identity)
if (-not $principal.IsInRole([System.Security.Principal.WindowsBuiltInRole]::Administrator)) {
    throw 'Open PowerShell as Administrator, then rerun this script.'
}
$xmlText = [System.IO.File]::ReadAllText($xmlPath, [System.Text.Encoding]::Unicode)
$service = New-Object -ComObject 'Schedule.Service'
$service.Connect()
$folder = $service.GetFolder('\')
$definition = $service.NewTask(0)
$definition.XmlText = $xmlText
# TASK_CREATE_OR_UPDATE = 6, TASK_LOGON_SERVICE_ACCOUNT = 5.
# The COM API accepts this logon enum; the XML schema does not.
$registered = $folder.RegisterTaskDefinition('PortfolioRiskFlex', $definition, 6, 'S-1-5-19', $null, 5, $null)
if ($registered.Definition.Principal.UserId -notin @('S-1-5-19', 'NT AUTHORITY\LOCAL SERVICE', 'LOCALSERVICE') -or
    $registered.Definition.Principal.LogonType -ne 5) {
    throw 'Task registered but principal must be checked in Task Scheduler.'
}
Write-Output 'PortfolioRiskFlex registered as LocalService without a password.'
