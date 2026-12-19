param([Parameter(Mandatory=$true)][string]$Dependencies,[Parameter(Mandatory=$true)][string]$Output)
$ErrorActionPreference='Stop'
$Output=[IO.Path]::GetFullPath($Output)
New-Item -ItemType Directory -Force $Output | Out-Null
$stage=Join-Path $Output ("stage-"+[guid]::NewGuid())
New-Item -ItemType Directory $stage | Out-Null
$files='yanji.ico migrate.py blend_worker.py checks.py docling06.py evidence04.py local.py office_canvas.py service.py sessions.py verify06.py package-lock.json package.json requirements.txt index.html intro06.mp4 persist.js'.Split(' ')
foreach($n in 'compare22 discover22 evidence04 express22 handoff home22 verify06'.Split(' ')){$files+="$n.js";$files+="$n.css"}
foreach($name in $files){Copy-Item -LiteralPath "$PSScriptRoot/app/$name" -Destination $stage}
foreach($name in 'runtime','node_modules'){Copy-Item -Recurse -LiteralPath "$Dependencies/$name" -Destination $stage}
$blocked=Get-ChildItem -LiteralPath $stage -Recurse -File | Where-Object {$_.Name -match '\.(sqlite.*|db|env|log|pem|key|pyc|pfx|pptx|docx|xlsx|pdf)$|^storage\.txt$|^originals\.json$'}
$blocked=$blocked | Where-Object {$_.FullName -notmatch '\\site-packages\\(docx|pptx)\\templates\\default\.(docx|pptx)$'}
if($blocked){throw "Unexpected data: $blocked"}
$csc="$env:WINDIR\Microsoft.NET\Framework64\v4.0.30319\csc.exe"
$opts=@('/nologo','/target:winexe','/optimize+',"/win32icon:$stage\yanji.ico",'/r:System.IO.Compression.dll','/r:System.IO.Compression.FileSystem.dll')
& $csc @opts "/out:$stage\研集 v0.7.exe" "$PSScriptRoot\desktop\Entry.cs"
if($LASTEXITCODE){throw 'launcher'}
Add-Type -AssemblyName System.IO.Compression.FileSystem
Get-ChildItem -LiteralPath $stage -File -Recurse | ForEach-Object {$_.FullName.Substring($stage.Length+1)} | Set-Content -Encoding utf8 "$stage/program.files"
$payload="$stage.zip"
[IO.Compression.ZipFile]::CreateFromDirectory($stage,$payload)
$setup="$Output\Yanji-0.7.1-Windows-x64-Setup.exe"
& $csc @opts "/resource:$payload,payload" "/out:$setup" "$PSScriptRoot\desktop\Entry.cs"
if($LASTEXITCODE){throw 'setup'}
(Get-FileHash $setup).Hash.ToLower()+'  '+[IO.Path]::GetFileName($setup) | Set-Content -Encoding ascii "$Output\SHA256SUMS.txt"
Get-Item $setup | Select-Object Name,Length
