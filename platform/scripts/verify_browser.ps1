# Starts a fresh isolated database. Never points tests at the normal service on 8890.
param([string]$Python = 'D:\Anaconda\python.exe', [string]$Edge = 'C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe')
$ErrorActionPreference = 'Stop'
$platformDirectory = [IO.Path]::GetFullPath((Join-Path $PSScriptRoot '..'))
$testDataDirectory = Join-Path ([IO.Path]::GetTempPath()) ('haier-platform-ui-' + [Guid]::NewGuid().ToString('N'))
$oldData = $env:HAIER_PLATFORM_DATA
$oldEdge = $env:EDGE_PATH
$oldNodePath = $env:NODE_PATH
$probe = New-Object Net.Sockets.TcpClient
try { $probe.Connect('127.0.0.1',8891); throw 'Port 8891 is already occupied. Stop the previous isolated test service first.' }
catch [Net.Sockets.SocketException] { }
finally { $probe.Dispose() }
$testProcess = $null
try {
    $env:HAIER_PLATFORM_DATA = $testDataDirectory
    $env:EDGE_PATH = $Edge
    if (-not $env:NODE_PATH) { $env:NODE_PATH = Join-Path $env:USERPROFILE '.cache\codex-runtimes\codex-primary-runtime\dependencies\node\node_modules' }
    $testProcess = Start-Process -FilePath $Python -ArgumentList @('-X','utf8','-B','app.py','--port','8891','--import-case') -WorkingDirectory $platformDirectory -WindowStyle Hidden -RedirectStandardOutput (Join-Path $platformDirectory 'data\test-server.out.log') -RedirectStandardError (Join-Path $platformDirectory 'data\test-server.err.log') -PassThru
    $ready = $false
    for ($attempt=0; $attempt -lt 20; $attempt++) {
        try { $health = Invoke-RestMethod -Uri 'http://127.0.0.1:8891/api/health' -TimeoutSec 1; if ($health.service -eq 'haier-collection-workspace') { $ready = $true; break } }
        catch { }
        Start-Sleep -Milliseconds 500
    }
    if (-not $ready) { throw 'Isolated server did not become ready. Read data/test-server.err.log.' }
    & node (Join-Path $platformDirectory 'tests\browser_smoke.cjs')
    if ($LASTEXITCODE -ne 0) { throw 'Browser verification failed.' }
    Write-Output ('Isolated data retained for inspection: ' + $testDataDirectory)
} finally {
    if ($null -ne $testProcess -and -not $testProcess.HasExited) { Stop-Process -Id $testProcess.Id }
    $env:HAIER_PLATFORM_DATA = $oldData
    $env:EDGE_PATH = $oldEdge
    $env:NODE_PATH = $oldNodePath
}
