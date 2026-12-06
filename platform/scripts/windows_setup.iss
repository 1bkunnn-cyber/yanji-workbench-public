#ifndef SourceDir
  #error SourceDir must point to the built Yanji directory
#endif
#ifndef OutputDir
  #error OutputDir must point to the installer output directory
#endif
#ifndef AppVersion
  #define AppVersion "0.6.0"
#endif

[Setup]
AppId={{9D7AE26C-DDF7-4397-BC85-C19A546DA635}
AppName=鐮旈泦宸ヤ笟璁捐璧勬枡宸ヤ綔鍙?AppVersion={#AppVersion}
AppPublisher=鐮旈泦椤圭洰缁?DefaultDirName={localappdata}\Programs\YanjiWorkbench
DefaultGroupName=鐮旈泦
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
OutputDir={#OutputDir}
OutputBaseFilename=Yanji-Workbench-{#AppVersion}-Windows-x64-Setup
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
UninstallDisplayIcon={app}\Yanji.exe

[Languages]
Name: "chinesesimp"; MessagesFile: "compiler:Languages\ChineseSimplified.isl"

[Tasks]
Name: "desktopicon"; Description: "鍒涘缓妗岄潰蹇嵎鏂瑰紡"; GroupDescription: "蹇嵎鏂瑰紡锛?

[Files]
Source: "{#SourceDir}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{group}\鐮旈泦宸ヤ綔鍙?; Filename: "{app}\Yanji.exe"
Name: "{group}\瀹夎涓庝娇鐢ㄨ鏄?; Filename: "{app}\_internal\Windows瀹夎涓庝娇鐢?md"
Name: "{autodesktop}\鐮旈泦宸ヤ綔鍙?; Filename: "{app}\Yanji.exe"; Tasks: desktopicon
Name: "{group}\鍗歌浇鐮旈泦宸ヤ綔鍙?; Filename: "{uninstallexe}"

[Run]
Filename: "{app}\Yanji.exe"; Description: "鎵撳紑鐮旈泦宸ヤ綔鍙?; Flags: nowait postinstall skipifsilent

