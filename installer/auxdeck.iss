; Instalador do AuxDeck (Inno Setup 6). Gerado por scripts\build_app.ps1:
;   ISCC /DAppVersion=X.Y.Z installer\auxdeck.iss   ->  dist\AuxDeck-X.Y.Z-Setup.exe
; Por usuário, sem administrador, em %LOCALAPPDATA%\Programs\AuxDeck. Rodar o Setup de uma versão nova atualiza
; (configurações e layouts em %APPDATA%\AuxDeck ficam). Sem scripts externos: atalhos, registro e desinstalação são do
; próprio Inno Setup — menos cara de "programa suspeito" para antivírus.
; Linha de comando: /VERYSILENT /SUPPRESSMSGBOXES (silencioso)  /MERGETASKS="!autostart" (não iniciar com o Windows)

#ifndef AppVersion
  #define AppVersion "0.0.0"
#endif
#define AppName "AuxDeck"
#define AppExe "AuxDeck.exe"
#define AppPublisher "maicontalgatti"
#define AppURL "https://github.com/maicontalgatti/auxdeck"

[Setup]
; AppId nunca muda: é por ele que o Windows reconhece instalações anteriores (atualizar / desinstalar)
AppId={{87EA8C40-45FC-4D96-818E-E3DEB5BACAEE}
AppName={#AppName}
AppVersion={#AppVersion}
AppVerName={#AppName} {#AppVersion}
AppPublisher={#AppPublisher}
AppPublisherURL={#AppURL}
AppSupportURL={#AppURL}/issues
AppUpdatesURL={#AppURL}/releases
DefaultDirName={localappdata}\Programs\{#AppName}
DisableDirPage=yes
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
OutputDir=..\dist
OutputBaseFilename={#AppName}-{#AppVersion}-Setup
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
CloseApplications=no
UninstallDisplayName={#AppName}
UninstallDisplayIcon={app}\{#AppExe}
VersionInfoVersion={#AppVersion}
VersionInfoCompany={#AppPublisher}
VersionInfoDescription=Instalador do {#AppName}
VersionInfoProductName={#AppName}
VersionInfoProductVersion={#AppVersion}
VersionInfoCopyright=Copyright (c) 2026 {#AppPublisher} - MIT

[Languages]
Name: "ptbr"; MessagesFile: "compiler:Languages\BrazilianPortuguese.isl"

[Messages]
FinishedLabel=O AuxDeck foi instalado.%n%nAo abrir, ele mostra a tela "Verificar este PC": ligue o painel no USB (cabo de dados, direto no PC) e acompanhe. Cada item com problema tem o botão que resolve.

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"
Name: "autostart"; Description: "Iniciar junto com o Windows (dá para desligar no programa)"; GroupDescription: "Opções:"

[InstallDelete]
; atualização limpa: as bibliotecas da versão anterior saem antes de copiar as novas
Type: filesandordirs; Name: "{app}\_internal"
Type: files; Name: "{app}\uninstall.ps1"

[Files]
Source: "..\dist\AuxDeck\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{autoprograms}\{#AppName}"; Filename: "{app}\{#AppExe}"
Name: "{autodesktop}\{#AppName}"; Filename: "{app}\{#AppExe}"; Tasks: desktopicon

[Registry]
; mesmo valor que desktop/app/autostart.py grava (o programa liga/desliga depois)
Root: HKCU; Subkey: "Software\Microsoft\Windows\CurrentVersion\Run"; ValueType: string; ValueName: "{#AppName}"; \
  ValueData: """{app}\{#AppExe}"" --minimized"; Tasks: autostart
; ao desinstalar, remove mesmo que tenha sido ligado pelo programa
Root: HKCU; Subkey: "Software\Microsoft\Windows\CurrentVersion\Run"; ValueType: none; ValueName: "{#AppName}"; \
  Flags: uninsdeletevalue

[Run]
Filename: "{app}\{#AppExe}"; Parameters: "--check"; Description: "Abrir o AuxDeck"; Flags: nowait postinstall skipifsilent
Filename: "{app}\{#AppExe}"; Flags: nowait skipifnotsilent

[UninstallRun]
Filename: "{sys}\taskkill.exe"; Parameters: "/F /IM {#AppExe}"; Flags: runhidden; RunOnceId: "CloseAuxDeck"

[UninstallDelete]
Type: filesandordirs; Name: "{app}"

[Code]
const
  RunKey = 'Software\Microsoft\Windows\CurrentVersion\Run';
  UninstKey = 'Software\Microsoft\Windows\CurrentVersion\Uninstall\';

procedure CloseApp(const Exe: String);
var
  Rc: Integer;
begin
  Exec(ExpandConstant('{sys}\taskkill.exe'), '/F /IM ' + Exe, '', SW_HIDE, ewWaitUntilTerminated, Rc);
end;

{ Instalações feitas pelos instaladores antigos (Python): "ESP32 Desktop Companion" (até 0.7.x) e AuxDeck até 0.9.x,
  que registrava a desinstalação na chave "AuxDeck" (o Inno usa "<AppId>_is1"). Configurações ficam: o app migra. }
procedure RemoveLegacy();
var
  Desk, Menu: String;
begin
  Desk := ExpandConstant('{userdesktop}');
  Menu := ExpandConstant('{userprograms}');
  RegDeleteValue(HKCU, RunKey, 'ESP32DesktopCompanion');
  RegDeleteKeyIncludingSubkeys(HKCU, UninstKey + 'ESP32DesktopCompanion');
  RegDeleteKeyIncludingSubkeys(HKCU, UninstKey + 'AuxDeck');
  DeleteFile(Menu + '\ESP32 Desktop Companion.lnk');
  DeleteFile(Desk + '\ESP32 Desktop Companion.lnk');
  DelTree(ExpandConstant('{localappdata}\Programs\ESP32DesktopCompanion'), True, True, True);
end;

function PrepareToInstall(var NeedsRestart: Boolean): String;
begin
  CloseApp('{#AppExe}');
  CloseApp('ESP32DesktopCompanion.exe');
  Sleep(1000);  { o Windows demora a soltar os arquivos do programa que acabou de fechar }
  RemoveLegacy();
  Result := '';
end;
