#ifndef MyAppVersion
  #define MyAppVersion "0.2.0"
#endif

[Setup]
AppId={{7B6B4F78-4D9A-4E2A-9B6F-9B6A2E8C4F10}
AppName=CiteVault
AppVersion={#MyAppVersion}
AppPublisher=CiteVault
DefaultDirName={localappdata}\CiteVault
DefaultGroupName=CiteVault
DisableProgramGroupPage=yes
; Per-user install by default: no Administrator privileges required on university/lab PCs
PrivilegesRequired=lowest
PrivilegesRequiredOverridesAllowed=dialog
OutputDir=..\..\release
OutputBaseFilename=CiteVault-Setup-{#MyAppVersion}
Compression=lzma2/ultra64
SolidCompression=yes
WizardStyle=modern
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"

[Files]
Source: "..\..\dist\CiteVault\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs
Source: "..\..\LICENSE"; DestDir: "{app}"; Flags: ignoreversion
Source: "..\..\THIRD_PARTY_LICENSES.md"; DestDir: "{app}"; Flags: ignoreversion

[Icons]
Name: "{autoprograms}\CiteVault"; Filename: "{app}\CiteVault.exe"
Name: "{autodesktop}\CiteVault"; Filename: "{app}\CiteVault.exe"; Tasks: desktopicon

[Run]
Filename: "{app}\CiteVault.exe"; Description: "Launch CiteVault now"; Flags: nowait postinstall skipifsilent
