[CmdletBinding()]
param(
    [Parameter(Mandatory=$true)][string]$DataDirectory,
    [string]$Python='',
    [int]$Port=8892,
    [switch]$NoBrowser
)
$ErrorActionPreference='Stop'
$data=[IO.Path]::GetFullPath($DataDirectory)
$platform=[IO.Path]::GetFullPath((Join-Path $PSScriptRoot '..'))
if (-not $Python) {
    $projectPython=Join-Path $platform '.venv\Scripts\python.exe'
    $Python=if (Test-Path -LiteralPath $projectPython) { $projectPython } else { 'python' }
}
$marker=Join-Path $data 'uat-isolated.json'
if (-not (Test-Path -LiteralPath $marker) -or (Get-Content -LiteralPath $marker -Raw | ConvertFrom-Json).purpose -ne 'user-acceptance') { throw 'A prepared UAT directory is required' }
$url="http://127.0.0.1:$Port/"
$probe=[Net.Sockets.TcpClient]::new()
try { $probe.Connect('127.0.0.1',$Port); throw "Port $Port is occupied; existing services were preserved" }
catch [Net.Sockets.SocketException] { }
finally { $probe.Dispose() }
$oldData=$env:HAIER_PLATFORM_DATA
$oldFlag=$env:ENABLE_SUPPLY_V04
try {
    $env:HAIER_PLATFORM_DATA=$data
    $env:ENABLE_SUPPLY_V04='1'
    $root=Split-Path $data -Parent
    $appFile=Join-Path $platform 'app.py'
    $server=Start-Process -FilePath $Python -ArgumentList @('-X','utf8','-B',('"'+$appFile+'"'),'--port',"$Port") -WorkingDirectory $platform -WindowStyle Hidden -RedirectStandardOutput (Join-Path $root 'uat-server.out.log') -RedirectStandardError (Join-Path $root 'uat-server.err.log') -PassThru
    $ready=$false
    for ($attempt=0;$attempt -lt 30;$attempt++) {
        try { $health=Invoke-RestMethod ($url+'api/health') -TimeoutSec 1; if ($health.service -eq 'haier-collection-workspace') { $ready=$true;break } } catch { }
        Start-Sleep -Milliseconds 500
    }
    if (-not $ready) { if (-not $server.HasExited) { Stop-Process -Id $server.Id };throw 'UAT startup failed; inspect the UAT server logs' }
    @{pid=$server.Id;start_utc=$server.StartTime.ToUniversalTime().ToString('o');url=$url;data=$data;app=$appFile;port=$Port} | ConvertTo-Json | Set-Content -LiteralPath (Join-Path $root 'uat-server.json') -Encoding utf8
    Write-Output "UAT running: $url"
    Write-Output "UAT data: $data"
    if (-not $NoBrowser) { Start-Process $url }
} finally { $env:HAIER_PLATFORM_DATA=$oldData;$env:ENABLE_SUPPLY_V04=$oldFlag }
