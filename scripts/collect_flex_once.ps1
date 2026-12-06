# One unattended attempt. Task Scheduler retries hourly Tue-Sat SGT.
# Only safe JSON statuses are logged; the token stays in ignored .env.
$ErrorActionPreference = 'Stop'
$projectRoot = Split-Path -Parent $PSScriptRoot
$store = Join-Path $projectRoot 'local_data'
$record = @{
    attempted_at_utc = [DateTimeOffset]::UtcNow.ToString('O')
    runner_sid = [System.Security.Principal.WindowsIdentity]::GetCurrent().User.Value
}
$exitCode = 2
$stage = 'startup'
try {
    $env:PYTHONPATH = Join-Path $projectRoot 'src'
    $env:PYTHONDONTWRITEBYTECODE = '1'
    $python = Join-Path $projectRoot '.venv\Scripts\python.exe'
    $secrets = Join-Path $projectRoot '.env'
    $stage = 'collection'
    $output = & $python -m portfolio_risk.data.flex_cli --expected-date auto --store $store --secrets-file $secrets
    $collectionExit = $LASTEXITCODE
    $collection = $output | Select-Object -Last 1 | ConvertFrom-Json -ErrorAction Stop
    $record.collection = $collection
    $exitCode = $collectionExit
    if ($collectionExit -eq 0 -and $collection.state -in @('raw_unmapped', 'already_archived_raw')) {
        $stage = 'mapping'
        $mappedOutput = & $python -m portfolio_risk.data.flex_daily_cli --expected-date auto --store $store --secrets-file $secrets
        $exitCode = $LASTEXITCODE
        $record.mapping = $mappedOutput | Select-Object -Last 1 | ConvertFrom-Json -ErrorAction Stop
    }
} catch {
    # Avoid logging a PowerShell/Python exception that might include a request URL.
    $record.error = 'execution_or_output_error'
    $record.stage = $stage
    $exitCode = 2
}
$logDirectory = Join-Path $store 'flex_status'
New-Item -ItemType Directory -Path $logDirectory -Force | Out-Null
$sgtDate = [DateTimeOffset]::UtcNow.ToOffset([TimeSpan]::FromHours(8)).ToString('yyyy-MM-dd')
$log = Join-Path $logDirectory ($sgtDate + '.jsonl')
Add-Content -LiteralPath $log -Value ($record | ConvertTo-Json -Compress -Depth 6) -Encoding utf8
exit $exitCode
