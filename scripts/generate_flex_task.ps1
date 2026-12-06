# Generate an importable Windows Task Scheduler definition in ignored local_data.
# Import in Task Scheduler after running configure_localservice_acl.ps1 as
# administrator. LocalService runs after sign-out without an account password.
$ErrorActionPreference = 'Stop'
$projectRoot = Split-Path -Parent $PSScriptRoot
$scriptPath = Join-Path $PSScriptRoot 'collect_flex_once.ps1'
$escape = [System.Security.SecurityElement]::Escape
$rootXml = $escape.Invoke($projectRoot)
$argumentsXml = $escape.Invoke('-NoProfile -NonInteractive -ExecutionPolicy Bypass -File "' + $scriptPath + '"')
$startBoundary = (Get-Date).ToString('yyyy-MM-dd') + 'T10:00:00'
$taskXml = @"
<?xml version="1.0" encoding="UTF-16"?>
<Task version="1.4" xmlns="http://schemas.microsoft.com/windows/2004/02/mit/task">
  <RegistrationInfo><Description>Collect and validate the completed US-day IBKR Flex report on this Windows host.</Description></RegistrationInfo>
  <Triggers>
    <CalendarTrigger>
      <Repetition><Interval>PT1H</Interval><Duration>PT9H</Duration><StopAtDurationEnd>false</StopAtDurationEnd></Repetition>
      <StartBoundary>$startBoundary</StartBoundary><Enabled>true</Enabled>
      <ScheduleByWeek><DaysOfWeek><Tuesday/><Wednesday/><Thursday/><Friday/><Saturday/></DaysOfWeek><WeeksInterval>1</WeeksInterval></ScheduleByWeek>
    </CalendarTrigger>
  </Triggers>
  <Principals><Principal id="Author"><UserId>S-1-5-19</UserId><RunLevel>LeastPrivilege</RunLevel></Principal></Principals>
  <Settings>
    <MultipleInstancesPolicy>IgnoreNew</MultipleInstancesPolicy><DisallowStartIfOnBatteries>false</DisallowStartIfOnBatteries>
    <StopIfGoingOnBatteries>false</StopIfGoingOnBatteries><StartWhenAvailable>true</StartWhenAvailable>
    <WakeToRun>true</WakeToRun><ExecutionTimeLimit>PT5M</ExecutionTimeLimit><Enabled>true</Enabled>
  </Settings>
  <Actions Context="Author"><Exec>
    <Command>powershell.exe</Command><Arguments>$argumentsXml</Arguments><WorkingDirectory>$rootXml</WorkingDirectory>
  </Exec></Actions>
</Task>
"@
$outputDirectory = Join-Path $projectRoot 'local_data\scheduler'
New-Item -ItemType Directory -Path $outputDirectory -Force | Out-Null
$outputPath = Join-Path $outputDirectory 'PortfolioRiskFlex.xml'
[System.IO.File]::WriteAllText($outputPath, $taskXml, [System.Text.UnicodeEncoding]::new($false, $true))
Write-Output $outputPath
