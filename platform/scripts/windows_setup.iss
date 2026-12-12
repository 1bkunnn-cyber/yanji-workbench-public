#ifndef SourceDir
  #error SourceDir must point to the built Yanji directory
#endif
#ifndef OutputDir
  #error OutputDir must point to the installer output directory
#endif
#ifndef AppVersion
  #define AppVersion "0.6.3"
#endif
#ifndef SetupAppId
  #define SetupAppId "{{9D7AE26C-DDF7-4397-BC85-C19A546DA635}"
#endif

[Setup]
AppId={#SetupAppId}
AppName=研集工业设计资料工作台
AppVersion={#AppVersion}
AppPublisher=研集项目组
#ifdef CandidateBuild
DefaultDirName={localappdata}\Programs\YanjiCandidate063
AllowNoIcons=yes
#else
DefaultDirName={localappdata}\Programs\YanjiWorkbench
#endif
DefaultGroupName=研集
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
OutputDir={#OutputDir}
OutputBaseFilename=Yanji-Workbench-{#AppVersion}-Windows-x64-Setup
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
#ifdef SetupIcon
SetupIconFile={#SetupIcon}
#endif
UninstallDisplayIcon={app}\Yanji.exe

[Languages]
Name: "chinesesimp"; MessagesFile: "compiler:Languages\ChineseSimplified.isl"

#ifndef CandidateBuild
[Tasks]
Name: "desktopicon"; Description: "创建桌面快捷方式"; GroupDescription: "快捷方式："

#endif
[Files]
Source: "{#SourceDir}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

#ifndef CandidateBuild
[Icons]
Name: "{group}\研集工作台"; Filename: "{app}\Yanji.exe"
Name: "{group}\安装与使用说明"; Filename: "{app}\_internal\Windows安装与使用.md"
Name: "{autodesktop}\研集工作台"; Filename: "{app}\Yanji.exe"; Tasks: desktopicon
Name: "{group}\卸载研集工作台"; Filename: "{uninstallexe}"

#endif
[Run]
Filename: "{app}\Yanji.exe"; Description: "打开研集工作台"; Flags: nowait postinstall skipifsilent
