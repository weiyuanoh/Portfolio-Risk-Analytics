# Run once in an elevated PowerShell window before importing the service task.
# Grants the built-in low-privilege LocalService account only the paths needed.
$ErrorActionPreference = 'Stop'
$projectRoot = (Resolve-Path -LiteralPath (Split-Path -Parent $PSScriptRoot)).Path
$identity = [System.Security.Principal.WindowsIdentity]::GetCurrent()
$principal = [System.Security.Principal.WindowsPrincipal]::new($identity)
if (-not $principal.IsInRole([System.Security.Principal.WindowsBuiltInRole]::Administrator)) {
    throw 'Open PowerShell as Administrator, then rerun this script.'
}

function Grant-LocalService([string]$relative, [string]$access, [bool]$recursive) {
    $path = if ($relative -eq '.') { $projectRoot } else { Join-Path $projectRoot $relative }
    $resolved = (Resolve-Path -LiteralPath $path).Path
    if ($resolved -ne $projectRoot -and -not $resolved.StartsWith($projectRoot + '\', [StringComparison]::OrdinalIgnoreCase)) {
        throw 'Path must be inside the repository.'
    }
    $grant = if ($recursive) { '*S-1-5-19:(OI)(CI)' + $access } else { '*S-1-5-19:' + $access }
    $arguments = @($resolved, '/grant', $grant)
    if ($recursive) { $arguments += '/T' }
    & icacls.exe @arguments | Out-Null
    if ($LASTEXITCODE -ne 0) { throw ('ACL grant failed: ' + $relative) }
}

Grant-LocalService '.' 'RX' $false
foreach ($relative in @('scripts', 'src', '.venv', '.uv-python')) {
    Grant-LocalService $relative 'RX' $true
}
Grant-LocalService '.env' 'R' $false
Grant-LocalService 'local_data' 'M' $true
Write-Output 'LocalService permissions configured for read-only code/token and writable local_data.'
