[CmdletBinding()]
param(
    [Parameter(Mandatory=$true)][string]$BuildPython,
    [Parameter(Mandatory=$true)][string]$InnoCompiler,
    [Parameter(Mandatory=$true)][string]$OutputRoot,
    [string]$AppVersion = '0.6.3',
    [string]$SetupAppId = ''
)
$ErrorActionPreference = 'Stop'
$platform = [IO.Path]::GetFullPath((Join-Path $PSScriptRoot '..'))
$output = [IO.Path]::GetFullPath($OutputRoot)
$dist = Join-Path $output 'dist'
$work = Join-Path $output 'build'
$iconFile = Join-Path $platform 'static\yanji.ico'
New-Item -ItemType Directory -Path $output -Force | Out-Null
$arguments = @('-m','PyInstaller','--noconfirm','--onedir','--windowed','--name','Yanji',
    '--icon',$iconFile,
    '--distpath',$dist,'--workpath',$work,'--specpath',$output,
    '--add-data',"$(Join-Path $platform 'config');config",
    '--add-data',"$(Join-Path $platform 'scripts\ocr_image.ps1');scripts",
    '--add-data',"$(Join-Path $platform 'THIRD_PARTY.md');.",
    '--add-data',"$(Join-Path $platform '平台文档\Windows安装与使用.md');.",
    '--collect-all','pymupdf','--hidden-import','zstandard',
    '--recursive-copy-metadata','Flask','--recursive-copy-metadata','Pillow',
    '--recursive-copy-metadata','PyMuPDF','--recursive-copy-metadata','openpyxl',
    '--recursive-copy-metadata','zstandard','--recursive-copy-metadata','waitress', (Join-Path $platform 'desktop.py'))
foreach ($entry in Get-ChildItem -LiteralPath (Join-Path $platform 'static')) {
    if ($entry.Name -eq 'g2') { continue }
    $destination = if ($entry.PSIsContainer) { "static/$($entry.Name)" } else { "static" }
    $arguments += @('--add-data', "$($entry.FullName);$destination")
}
if ($SetupAppId) {
    $marker = Join-Path $output 'candidate.txt'
    $AppVersion | Set-Content -LiteralPath $marker -Encoding Ascii
    $arguments += @('--add-data', "$marker;.")
}
& $BuildPython @arguments
if ($LASTEXITCODE -ne 0) { throw "PyInstaller failed: $LASTEXITCODE" }
$source = Join-Path $dist 'Yanji'
$compilerArgs = @("/DSourceDir=$source", "/DOutputDir=$output", "/DAppVersion=$AppVersion", "/DSetupIcon=$iconFile")
if ($SetupAppId) { $compilerArgs += @("/DSetupAppId=$SetupAppId", "/DCandidateBuild=1") }
& $InnoCompiler @compilerArgs (Join-Path $PSScriptRoot 'windows_setup.iss')
if ($LASTEXITCODE -ne 0) { throw "Installer compilation failed: $LASTEXITCODE" }
$setupExe = Join-Path $output "Yanji-Workbench-$AppVersion-Windows-x64-Setup.exe"
if (Test-Path $setupExe) {
    $hash = (Get-FileHash -Path $setupExe -Algorithm SHA256).Hash.ToLowerInvariant()
    "$hash  $(Split-Path $setupExe -Leaf)" | Set-Content -Path (Join-Path $output 'SHA256SUMS.txt') -Encoding Ascii
}
Write-Output "Installer output: $output"
