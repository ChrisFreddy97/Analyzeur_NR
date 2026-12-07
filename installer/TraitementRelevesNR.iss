; Installeur Windows de « Traitement des relèves NR » (Inno Setup 6).
; Lancé par build.ps1, qui donne la version et l'icône :
;   ISCC.exe /DAppVersion=1.0.0 /DAppIcon=<fichier .ico> installer\TraitementRelevesNR.iss
; Installe le dossier dist\TraitementRelevesNR produit par PyInstaller.

#ifndef AppVersion
  #error "AppVersion manquant : passer par build.ps1"
#endif

#define AppName "Traitement des relèves NR"
#define AppExe "TraitementRelevesNR.exe"

[Setup]
; Identifiant fixe : ne jamais le changer, sinon une nouvelle version s'installe à côté de l'ancienne
; au lieu de la remplacer.
AppId={{FACA6DDF-CCEE-49FF-8BCB-2D6F9B3E5704}
AppName={#AppName}
AppVersion={#AppVersion}
AppVerName={#AppName} {#AppVersion}
AppPublisher=Nanoe
VersionInfoVersion={#AppVersion}
VersionInfoProductName={#AppName}
; Sans droits administrateur : installé pour l'utilisateur (dans AppData\Local\Programs) ; un
; administrateur peut choisir d'installer pour tous les utilisateurs.
PrivilegesRequired=lowest
PrivilegesRequiredOverridesAllowed=dialog
DefaultDirName={autopf}\{#AppName}
DefaultGroupName={#AppName}
DisableProgramGroupPage=yes
UninstallDisplayName={#AppName}
UninstallDisplayIcon={app}\{#AppExe}
SetupIconFile={#AppIcon}
OutputDir=..\dist
OutputBaseFilename=TraitementRelevesNR-Setup-{#AppVersion}
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
; Ferme le logiciel s'il est ouvert pendant une mise à jour
CloseApplications=yes

[Languages]
Name: "french"; MessagesFile: "compiler:Languages\French.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"

[InstallDelete]
; Mise à jour : les bibliothèques de l'ancienne version sont retirées avant de copier les nouvelles
Type: filesandordirs; Name: "{app}\_internal"

[Files]
Source: "..\dist\TraitementRelevesNR\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{group}\{#AppName}"; Filename: "{app}\{#AppExe}"
Name: "{autodesktop}\{#AppName}"; Filename: "{app}\{#AppExe}"; Tasks: desktopicon

[Run]
Filename: "{app}\{#AppExe}"; Description: "{cm:LaunchProgram,{#AppName}}"; Flags: nowait postinstall skipifsilent
