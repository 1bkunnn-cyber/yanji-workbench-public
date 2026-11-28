# Starts a fresh isolated database on 8891 for V0.4 supply browser tests. Never touches port 8890 or production data.
[CmdletBinding(PositionalBinding = $false)]
param(
    [string]$Python = 'D:\Anaconda\python.exe',
    [string]$Edge = 'C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe',
    [string[]]$Scripts = @('supply_capture.cjs', 'supply_download.cjs'),
    [switch]$EnableV04
)
$ErrorActionPreference = 'Stop'
$Scripts = @($Scripts | ForEach-Object { $_ -split ',' } | ForEach-Object { $_.Trim() } | Where-Object { $_ })
$pythonCmd = Get-Command $Python -ErrorAction SilentlyContinue | Select-Object -First 1
if (-not $pythonCmd) { throw "Python executable not found: $Python" }
$Python = $pythonCmd.Source
$platformDirectory = [IO.Path]::GetFullPath((Join-Path $PSScriptRoot '..'))
$testDataDirectory = Join-Path ([IO.Path]::GetTempPath()) ('haier-supply-ui-' + [Guid]::NewGuid().ToString('N'))
$oldData = $env:HAIER_PLATFORM_DATA
$oldEdge = $env:EDGE_PATH
$oldNodePath = $env:NODE_PATH
$oldV04 = $env:ENABLE_SUPPLY_V04

$probe = New-Object Net.Sockets.TcpClient
try {
    $probe.Connect('127.0.0.1', 8891)
    throw 'Port 8891 is already occupied. Stop the previous isolated test service first.'
} catch [Net.Sockets.SocketException] { }
finally { $probe.Dispose() }

$testProcess = $null
try {
    New-Item -ItemType Directory -Path $testDataDirectory -Force | Out-Null
    $env:HAIER_PLATFORM_DATA = $testDataDirectory
    $env:EDGE_PATH = $Edge
    $env:ENABLE_SUPPLY_V04 = if ($EnableV04) { '1' } else { '0' }
    if (-not $env:NODE_PATH) {
        $env:NODE_PATH = Join-Path $env:USERPROFILE '.cache\codex-runtimes\codex-primary-runtime\dependencies\node\node_modules'
    }
    $testProcess = Start-Process -FilePath $Python -ArgumentList @('-X', 'utf8', '-B', 'app.py', '--port', '8891', '--import-case') `
        -WorkingDirectory $platformDirectory -WindowStyle Hidden `
        -RedirectStandardOutput (Join-Path $testDataDirectory 'server.out.log') `
        -RedirectStandardError (Join-Path $testDataDirectory 'server.err.log') -PassThru

    $ready = $false
    for ($attempt = 0; $attempt -lt 30; $attempt++) {
        try {
            $health = Invoke-RestMethod -Uri 'http://127.0.0.1:8891/api/health' -TimeoutSec 1
            if ($health.service -eq 'haier-collection-workspace') { $ready = $true; break }
        } catch { }
        Start-Sleep -Milliseconds 500
    }
    if (-not $ready) { throw "Isolated server did not become ready. Check $testDataDirectory\server.err.log" }

    foreach ($scriptName in $Scripts) {
        Write-Output "=== Running $scriptName ==="
        & 'D:\Node\node.EXE' (Join-Path $platformDirectory "tests\$scriptName")
        if ($LASTEXITCODE -ne 0) { throw "Supply browser verification failed: $scriptName" }
    }
    Write-Output "Isolated supply test data retained: $testDataDirectory"
} finally {
    if ($null -ne $testProcess -and -not $testProcess.HasExited) { Stop-Process -Id $testProcess.Id }
    $env:HAIER_PLATFORM_DATA = $oldData
    $env:EDGE_PATH = $oldEdge
    $env:NODE_PATH = $oldNodePath
    $env:ENABLE_SUPPLY_V04 = $oldV04
}
