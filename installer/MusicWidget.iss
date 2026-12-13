; Installateur Inno Setup (installation par utilisateur, sans droits administrateur).
#ifndef AppVersion
  #define AppVersion "1.0.0"
#endif

[Setup]
AppId={{6F3C1B9E-8E0A-4B5D-9C59-7D9A4E2B6A11}
AppName=MusicWidget
AppVersion={#AppVersion}
AppPublisher=MusicWidget
DefaultDirName={autopf}\MusicWidget
DefaultGroupName=MusicWidget
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0
AppMutex=MusicWidgetRunning
CloseApplications=yes
OutputDir=Output
OutputBaseFilename=MusicWidget-Setup-{#AppVersion}
SetupIconFile=..\resources\app.ico
UninstallDisplayIcon={app}\MusicWidget.exe
Compression=lzma2
SolidCompression=yes
WizardStyle=modern

[Languages]
Name: "french"; MessagesFile: "compiler:Languages\French.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"

[InstallDelete]
; Évite de garder d'anciennes bibliothèques après une mise à jour.
Type: filesandordirs; Name: "{app}\_internal"

[Files]
Source: "..\dist\MusicWidget\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{group}\MusicWidget"; Filename: "{app}\MusicWidget.exe"
Name: "{autodesktop}\MusicWidget"; Filename: "{app}\MusicWidget.exe"; Tasks: desktopicon

[Registry]
; Ne crée rien : supprime seulement le démarrage automatique à la désinstallation.
Root: HKCU; Subkey: "Software\Microsoft\Windows\CurrentVersion\Run"; ValueType: none; ValueName: "MusicWidget"; Flags: dontcreatekey uninsdeletevalue

[Run]
Filename: "{app}\MusicWidget.exe"; Description: "{cm:LaunchProgram,MusicWidget}"; Flags: nowait postinstall skipifsilent

[Code]
procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
begin
  // Les données (bibliothèque, paroles, cache) sont conservées par défaut.
  if (CurUninstallStep = usPostUninstall) and not UninstallSilent then
    if MsgBox('Supprimer aussi vos données MusicWidget (bibliothèque, paroles modifiées, ' +
              'session Telegram, cache) ?', mbConfirmation, MB_YESNO or MB_DEFBUTTON2) = IDYES then
      DelTree(ExpandConstant('{localappdata}\MusicWidget'), True, True, True);
end;
