; Script Inno Setup pour IntermitDoc
; Compiler : "C:\Program Files (x86)\Inno Setup 6\ISCC.exe" installer.iss
; Prérequis :
;   1. Avoir généré dist\IntermitDoc\ via PyInstaller au préalable.
;   2. Avoir récupéré l'installeur Tesseract OCR (non versionné, trop lourd) :
;      powershell -File installer_assets\telecharger_tesseract.ps1

#define MyAppName "IntermitDoc"
#define MyAppVersion "1.6.0"
#define MyAppPublisher "IntermitDoc"
#define MyAppURL "https://github.com/ethilbalde/IntermitDoc"
#define MyAppExeName "IntermitDoc.exe"

[Setup]
AppId={{6F8C8B2E-3E7A-4C5B-9D1F-7A2E4B9C1D3A}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
AppPublisher={#MyAppPublisher}
AppPublisherURL={#MyAppURL}
AppSupportURL={#MyAppURL}
AppUpdatesURL={#MyAppURL}/releases
DefaultDirName={autopf}\{#MyAppName}
DefaultGroupName={#MyAppName}
DisableProgramGroupPage=yes
; Pas besoin de droits admin : installation dans AppData\Local par défaut si l'utilisateur préfère,
; mais Program Files reste l'usage standard — on autorise le choix.
PrivilegesRequired=lowest
PrivilegesRequiredOverridesAllowed=dialog
OutputDir=installer_output
OutputBaseFilename=IntermitDoc-Setup-{#MyAppVersion}
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
SetupIconFile=icon.ico
UninstallDisplayIcon={app}\{#MyAppExeName}
LicenseFile=LICENSE
SetupLogging=yes

[Languages]
Name: "french"; MessagesFile: "compiler:Languages\French.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"; Flags: unchecked
Name: "installtesseract"; Description: "Installer Tesseract OCR (recommandé — nécessaire uniquement pour analyser des PDF scannés / images)"; Check: not TesseractDejaInstalle
Name: "installlocalai"; Description: "IA locale (bêta) : installer Ollama, le moteur d'une IA qui tourne sur votre PC sans clé API (téléchargement ; carte graphique NVIDIA 8 Go conseillée ; résultats imparfaits)"; GroupDescription: "Intelligence artificielle :"; Flags: unchecked; Check: not OllamaDejaInstalle

[Files]
Source: "dist\IntermitDoc\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs
Source: "README.md"; DestDir: "{app}"; Flags: ignoreversion
Source: "installer_assets\README.html"; DestDir: "{app}"; Flags: ignoreversion
Source: "LICENSE"; DestDir: "{app}"; Flags: ignoreversion
Source: "THIRD_PARTY_NOTICES.md"; DestDir: "{app}"; Flags: ignoreversion
Source: "installer_assets\tesseract-ocr-w64-setup.exe"; DestDir: "{tmp}"; Flags: deleteafterinstall; Tasks: installtesseract

[Icons]
Name: "{group}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"
Name: "{group}\{cm:UninstallProgram,{#MyAppName}}"; Filename: "{uninstallexe}"
Name: "{autodesktop}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"; Tasks: desktopicon

[Run]
Filename: "{tmp}\tesseract-ocr-w64-setup.exe"; Parameters: "/VERYSILENT /SUPPRESSMSGBOXES /NORESTART"; StatusMsg: "Installation de Tesseract OCR..."; Tasks: installtesseract; Verb: "runas"; Flags: waituntilterminated shellexec
Filename: "{tmp}\OllamaSetup.exe"; Parameters: "/VERYSILENT /NORESTART"; StatusMsg: "Installation d'Ollama (IA locale)..."; Tasks: installlocalai; Flags: waituntilterminated
Filename: "{app}\README.html"; Description: "Lire le guide d'utilisation"; Flags: shellexec postinstall skipifsilent
Filename: "{app}\{#MyAppExeName}"; Description: "{cm:LaunchProgram,{#StringChange(MyAppName, '&', '&&')}}"; Flags: nowait postinstall skipifsilent

[UninstallDelete]
; Ne supprime PAS %APPDATA%\IntermitDoc (données utilisateur : clés API, employeurs,
; contrats, prévisionnels) — l'utilisateur les retrouve intactes en cas de réinstallation.
; Ne désinstalle pas non plus Tesseract OCR (programme tiers indépendant, peut être
; utilisé par d'autres logiciels).

[Code]
function TesseractDejaInstalle(): Boolean;
begin
  Result := FileExists(GetEnv('ProgramW6432') + '\Tesseract-OCR\tesseract.exe')
         or FileExists(ExpandConstant('{pf}\Tesseract-OCR\tesseract.exe'))
         or FileExists(ExpandConstant('{pf32}\Tesseract-OCR\tesseract.exe'));
end;

function OllamaDejaInstalle(): Boolean;
begin
  Result := FileExists(ExpandConstant('{localappdata}\Programs\Ollama\ollama.exe'));
end;

var
  PageDossierClasses: TInputDirWizardPage;
  PageAvertissementIA: TOutputMsgMemoWizardPage;
  PageTelechargement: TDownloadWizardPage;

function ConfigPath(): String;
begin
  Result := ExpandConstant('{userappdata}\IntermitDoc\config.json');
end;

procedure InitializeWizard();
begin
  PageDossierClasses := CreateInputDirPage(wpSelectTasks,
    'Dossier des fichiers classés',
    'Où IntermitDoc doit-il ranger vos PDF classés ?',
    'Choisissez le dossier de base où seront rangés les documents classés ' +
    '(par année, mois et type). Vous pourrez le changer plus tard dans les paramètres.',
    False, '');
  PageDossierClasses.Add('');
  PageDossierClasses.Values[0] := ExpandConstant('{userdocs}');

  PageAvertissementIA := CreateOutputMsgMemoPage(wpSelectTasks,
    'IA locale (bêta) : à lire avant de continuer',
    'Cette IA fonctionne sur votre PC, mais elle n''est pas parfaite.',
    'Vos documents ne quittent jamais votre ordinateur. En contrepartie :',
    'Elle se trompe parfois : TOUTE AEM doit être relue avant classement ' +
    '(c''est aussi le cas avec les IA en ligne), et les autres documents en cas de doute.' + #13#10 + #13#10 +
    'La liste des employeurs l''aide beaucoup : gardez-la à jour.' + #13#10 + #13#10 +
    'Matériel : carte graphique NVIDIA avec au moins 8 Go de mémoire vidéo conseillée ' +
    '(environ 6,6 Go de mémoire mesurés ; non testé sur une carte 8 Go). ' +
    'Sans carte adaptée, le traitement est bien plus lent.' + #13#10 + #13#10 +
    'Mesures indicatives sur 50 PDF avec une RTX 3080 (environ 2,6 s par PDF) :' + #13#10 +
    ' - employeur : 92 % avec la liste d''employeurs, 58 % sans' + #13#10 +
    ' - type de document : 92 %, date de début : 84 %' + #13#10 +
    ' - heures AEM : 23 sur 24, salaire brut AEM : 24 sur 24' + #13#10 +
    ' - 12 documents sur 50 avaient au moins une erreur, dont 3 sans aucune alerte' + #13#10 + #13#10 +
    'Petit échantillon : ces chiffres ne sont pas une garantie.' + #13#10 + #13#10 +
    'Après l''installation : ouvrez IntermitDoc, menu Boost IA, carte « IA locale », ' +
    'cochez-la puis cliquez sur « Télécharger le modèle » (environ 3,3 Go).');

  PageTelechargement := CreateDownloadPage(SetupMessage(msgWizardPreparing),
    SetupMessage(msgPreparingDesc), nil);
end;

{ Télécharge Ollama (trop volumineux pour être embarqué) avant l'installation. }
function NextButtonClick(CurPageID: Integer): Boolean;
begin
  Result := True;
  if (CurPageID = wpReady) and WizardIsTaskSelected('installlocalai') then
  begin
    PageTelechargement.Clear;
    PageTelechargement.Add('https://ollama.com/download/OllamaSetup.exe', 'OllamaSetup.exe', '');
    PageTelechargement.Show;
    try
      try
        PageTelechargement.Download;
      except
        if not PageTelechargement.AbortedByUser then
          SuppressibleMsgBox('Téléchargement d''Ollama impossible : ' + GetExceptionMessage +
            #13#10 + 'Vérifiez votre connexion, ou décochez « IA locale » à l''étape précédente.',
            mbCriticalError, MB_OK, IDOK);
        Result := False;
      end;
    finally
      PageTelechargement.Hide;
    end;
  end;
end;

{ Mise à jour : config.json existe déjà, on ne redemande rien et on n'y touche pas. }
function ShouldSkipPage(PageID: Integer): Boolean;
begin
  Result := False;
  if (PageDossierClasses <> nil) and (PageID = PageDossierClasses.ID) then
    Result := FileExists(ConfigPath());
  if (PageAvertissementIA <> nil) and (PageID = PageAvertissementIA.ID) then
    Result := not WizardIsTaskSelected('installlocalai');
end;

{ Échappe un chemin pour JSON (ASCII seul : pas de souci d'encodage). }
function JsonEscape(const S: String): String;
var
  I, C: Integer;
  H: String;
begin
  Result := '';
  for I := 1 to Length(S) do
  begin
    C := Ord(S[I]);
    if S[I] = '\' then Result := Result + '\\'
    else if S[I] = '"' then Result := Result + '\"'
    else if (C < 32) or (C > 126) then
    begin
      H := Format('%.4x', [C]);
      Result := Result + '\u' + H;
    end
    else Result := Result + S[I];
  end;
end;

{ Installation neuve uniquement : crée config.json avec le seul champ dossier_base.
  L'appli complète les autres réglages par ses valeurs par défaut. }
procedure CurStepChanged(CurStep: TSetupStep);
var
  Dossier: String;
begin
  if (CurStep = ssPostInstall) and (not FileExists(ConfigPath())) then
  begin
    Dossier := RemoveBackslashUnlessRoot(Trim(PageDossierClasses.Values[0]));
    if Dossier <> '' then
    begin
      ForceDirectories(Dossier);
      ForceDirectories(ExtractFilePath(ConfigPath()));
      SaveStringToFile(ConfigPath(), '{"dossier_base": "' + JsonEscape(Dossier) + '"}', False);
    end;
  end;
end;
