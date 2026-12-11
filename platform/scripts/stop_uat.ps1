[CmdletBinding()]
param([Parameter(Mandatory=$true)][string]$UatDirectory)
$ErrorActionPreference='Stop'
$root=[IO.Path]::GetFullPath($UatDirectory)
$info=Get-Content -LiteralPath (Join-Path $root 'uat-server.json') -Raw | ConvertFrom-Json
$process=Get-Process -Id ([int]$info.pid) -ErrorAction SilentlyContinue
if (-not $process) { Write-Output 'UAT server already stopped';exit }
$savedStart = ([datetime]$info.start_utc).ToUniversalTime()
if ([math]::Abs(($process.StartTime.ToUniversalTime() - $savedStart).TotalMilliseconds) -gt 1) { throw 'PID was reused; no process was stopped' }
$command=(Get-CimInstance Win32_Process -Filter "ProcessId=$($info.pid)").CommandLine
if (-not $command.Contains($info.app) -or -not $command.Contains("--port $($info.port)")) { throw 'Process does not match UAT server; nothing stopped' }
Stop-Process -Id $process.Id
Write-Output 'UAT stopped; all acceptance data retained'
