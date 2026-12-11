# Starts a fresh isolated database on a dedicated port. Preserves existing services and production data.
[CmdletBinding(PositionalBinding = $false)]
param(
    [string]$Python = '',
    [string]$Edge = 'C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe',
    [ValidateSet(8891, 8893, 8894)][int]$Port = 8891,
    [string[]]$Scripts = @('supply_capture.cjs', 'supply_download.cjs'),
    [switch]$EnableV04,
    [string]$PreparedDataDirectory = ''
)
$ErrorActionPreference = 'Stop'
$Scripts = @($Scripts | ForEach-Object { $_ -split ',' } | ForEach-Object { $_.Trim() } | Where-Object { $_ })
if (-not $Python) {
    $projectPython=Join-Path (Join-Path $PSScriptRoot '..') '.venv\Scripts\python.exe'
    $Python=if (Test-Path -LiteralPath $projectPython) { $projectPython } else { 'python' }
}
$pythonCmd = Get-Command $Python -ErrorAction SilentlyContinue | Select-Object -First 1
if (-not $pythonCmd) { throw "Python executable not found: $Python" }
$Python = $pythonCmd.Source
$platformDirectory = [IO.Path]::GetFullPath((Join-Path $PSScriptRoot '..'))
$testDataDirectory = Join-Path ([IO.Path]::GetTempPath()) ('haier-supply-ui-' + [Guid]::NewGuid().ToString('N'))
if ($PreparedDataDirectory) {
    $prepared = [IO.Path]::GetFullPath($PreparedDataDirectory)
    $liveData = [IO.Path]::GetFullPath((Join-Path $platformDirectory 'data'))
    if ($prepared -eq $liveData -or $prepared.StartsWith($liveData + [IO.Path]::DirectorySeparatorChar, [StringComparison]::OrdinalIgnoreCase)) { throw 'Production data cannot be used for verification' }
    $marker = Join-Path $prepared 'verification-isolated.json'
    if (-not (Test-Path -LiteralPath $marker) -or (Get-Content -LiteralPath $marker -Raw | ConvertFrom-Json).purpose -ne 'real-case-verification') { throw 'Prepared data requires the isolated real-case verification marker' }
    $testDataDirectory = $prepared
}
$oldData = $env:HAIER_PLATFORM_DATA
$oldEdge = $env:EDGE_PATH
$oldNodePath = $env:NODE_PATH
$oldV04 = $env:ENABLE_SUPPLY_V04
$oldTestBase = $env:TEST_BASE_URL

$probe = New-Object Net.Sockets.TcpClient
try {
    $probe.Connect('127.0.0.1', $Port)
    throw "Port $Port is already occupied. Choose a free isolated test port; existing services are preserved."
} catch [Net.Sockets.SocketException] { }
finally { $probe.Dispose() }

$testProcess = $null
try {
    New-Item -ItemType Directory -Path $testDataDirectory -Force | Out-Null
    Write-Output "Isolated supply test data: $testDataDirectory"
    $env:HAIER_PLATFORM_DATA = $testDataDirectory
    $env:EDGE_PATH = $Edge
    $env:ENABLE_SUPPLY_V04 = if ($EnableV04) { '1' } else { '0' }
    $env:TEST_BASE_URL = "http://127.0.0.1:$Port"
    if (-not $env:NODE_PATH) {
        $env:NODE_PATH = Join-Path $env:USERPROFILE '.cache\codex-runtimes\codex-primary-runtime\dependencies\node\node_modules'
    }
    $serverArgs = @('-X', 'utf8', '-B', 'app.py', '--port', "$Port")
    if (-not $PreparedDataDirectory) { $serverArgs += '--import-case' }
    $testProcess = Start-Process -FilePath $Python -ArgumentList $serverArgs `
        -WorkingDirectory $platformDirectory -WindowStyle Hidden `
        -RedirectStandardOutput (Join-Path $testDataDirectory 'server.out.log') `
        -RedirectStandardError (Join-Path $testDataDirectory 'server.err.log') -PassThru

    $ready = $false
    for ($attempt = 0; $attempt -lt 30; $attempt++) {
        try {
            $health = Invoke-RestMethod -Uri "$($env:TEST_BASE_URL)/api/health" -TimeoutSec 1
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
    $env:TEST_BASE_URL = $oldTestBase
}
