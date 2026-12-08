; Inno Setup 6 — instalador por usuário (sem administrador). Opcional: requer o Inno Setup
; instalado (não incluído). Compile após o PyInstaller: iscc installer\companion.iss
#define AppName "ESP32 Desktop Companion"
#define AppVersion "0.3.0"

[Setup]
AppId={{6B1F1C1E-5D2A-4C55-9C8E-ESP32COMPANION}
AppName={#AppName}
AppVersion={#AppVersion}
DefaultDirName={localappdata}\Programs\ESP32DesktopCompanion
DefaultGroupName={#AppName}
PrivilegesRequired=lowest
OutputDir=..\dist
OutputBaseFilename=ESP32DesktopCompanion-{#AppVersion}-setup
Compression=lzma2
SolidCompression=yes
DisableProgramGroupPage=yes

[Tasks]
Name: "autostart"; Description: "Iniciar junto com o Windows (minimizado)"; Flags: unchecked

[Files]
Source: "..\dist\ESP32DesktopCompanion\*"; DestDir: "{app}"; Flags: recursesubdirs ignoreversion

[Icons]
Name: "{userprograms}\{#AppName}"; Filename: "{app}\ESP32DesktopCompanion.exe"

[Registry]
Root: HKCU; Subkey: "Software\Microsoft\Windows\CurrentVersion\Run"; ValueType: string; ValueName: "ESP32DesktopCompanion"; ValueData: """{app}\ESP32DesktopCompanion.exe"" --minimized"; Tasks: autostart; Flags: uninsdeletevalue

[Run]
Filename: "{app}\ESP32DesktopCompanion.exe"; Description: "Abrir agora"; Flags: nowait postinstall skipifsilent
