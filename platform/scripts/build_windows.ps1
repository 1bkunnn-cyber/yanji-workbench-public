[CmdletBinding()]
param(
    [Parameter(Mandatory=$true)][string]$BuildPython,
    [Parameter(Mandatory=$true)][string]$InnoCompiler,
    [Parameter(Mandatory=$true)][string]$OutputRoot
)
$ErrorActionPreference = 'Stop'
$platform = [IO.Path]::GetFullPath((Join-Path $PSScriptRoot '..'))
$output = [IO.Path]::GetFullPath($OutputRoot)
$dist = Join-Path $output 'dist'
$work = Join-Path $output 'build'
New-Item -ItemType Directory -Path $output -Force | Out-Null
$arguments = @('-m','PyInstaller','--noconfirm','--onedir','--windowed','--name','Yanji',
    '--distpath',$dist,'--workpath',$work,'--specpath',$output,
    '--add-data',"$(Join-Path $platform 'static');static",
    '--add-data',"$(Join-Path $platform 'config');config",
    '--add-data',"$(Join-Path $platform 'scripts\ocr_image.ps1');scripts",
    '--add-data',"$(Join-Path $platform 'THIRD_PARTY.md');.",
    '--add-data',"$(Join-Path $platform '平台文档\Windows安装与使用.md');.",
    '--collect-all','pymupdf','--hidden-import','zstandard',
    '--recursive-copy-metadata','Flask','--recursive-copy-metadata','Pillow',
    '--recursive-copy-metadata','PyMuPDF','--recursive-copy-metadata','openpyxl',
    '--recursive-copy-metadata','zstandard', (Join-Path $platform 'desktop.py'))
& $BuildPython @arguments
if ($LASTEXITCODE -ne 0) { throw "PyInstaller failed: $LASTEXITCODE" }
$source = Join-Path $dist 'Yanji'
& $InnoCompiler "/DSourceDir=$source" "/DOutputDir=$output" (Join-Path $PSScriptRoot 'windows_setup.iss')
if ($LASTEXITCODE -ne 0) { throw "Installer compilation failed: $LASTEXITCODE" }
Write-Output "Installer output: $output"
