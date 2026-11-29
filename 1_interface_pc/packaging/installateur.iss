; Installateur Windows de l'interface du banc d'essai (Inno Setup 6).
; Compilé par packaging\construire.bat après PyInstaller :
;   ISCC.exe /DAppVersion=1.0 packaging\installateur.iss
; Résultat : dist_installateur\Banc_testV<version>.exe (ex. Banc_testV1.0.exe)

#define AppName "Banc d'essai"
#define AppExe "BancEssai.exe"
#ifndef AppVersion
  #define AppVersion "1.0"
#endif

[Setup]
; Identifiant fixe : une nouvelle version remplace l'ancienne au lieu de s'installer à côté.
AppId={{BBA4D356-AF0C-4DF2-A4CE-ABB4E8EB2CFD}
AppName={#AppName}
AppVersion={#AppVersion}
AppVerName={#AppName} {#AppVersion}
AppPublisher=Henallux - équipe Shell Eco-marathon
DefaultDirName={autopf}\{#AppName}
DefaultGroupName={#AppName}
DisableProgramGroupPage=yes
; Sans droits administrateur par défaut (PC de l'école) ; l'installateur propose
; aussi « pour tous les utilisateurs » si on a les droits.
PrivilegesRequired=lowest
PrivilegesRequiredOverridesAllowed=dialog
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
OutputDir=..\dist_installateur
OutputBaseFilename=Banc_testV{#AppVersion}
SetupIconFile=..\assets\app_icon.ico
UninstallDisplayIcon={app}\{#AppExe}
UninstallDisplayName={#AppName}
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
; Ferme l'interface si elle tourne pendant une mise à jour.
CloseApplications=yes

[Languages]
Name: "french"; MessagesFile: "compiler:Languages\French.isl"
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"

[Files]
Source: "..\dist\BancEssai\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Dirs]
; Dossier des données de l'opérateur : jamais supprimé à la désinstallation.
Name: "{userdocs}\{#AppName}"; Flags: uninsneveruninstall

[Icons]
Name: "{group}\{#AppName}"; Filename: "{app}\{#AppExe}"
Name: "{group}\Essais et réglages du banc"; Filename: "{userdocs}\{#AppName}"
Name: "{group}\{cm:UninstallProgram,{#AppName}}"; Filename: "{uninstallexe}"
Name: "{autodesktop}\{#AppName}"; Filename: "{app}\{#AppExe}"; Tasks: desktopicon

[Run]
Filename: "{app}\{#AppExe}"; Description: "{cm:LaunchProgram,{#AppName}}"; Flags: nowait postinstall skipifsilent
