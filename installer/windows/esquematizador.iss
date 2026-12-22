; Inno Setup script for the Windows installer (built by installer/build.py in CI).
;
; - Installs for the current user, without an administrator password:
;   %LocalAppData%\Programs\Esquematizador (another folder under "Opções avançadas").
; - Start Menu shortcut, optional Desktop shortcut, and an entry in
;   Configurações → Aplicativos for a clean uninstall.
; - Upgrades in place (fixed AppId). Settings, keys, templates and history live in
;   %APPDATA%\EsquematizadorReceitas and are never touched by install or uninstall.
; - The in-app updater opens this installer the normal Windows way (a visible window, no
;   command prompt, no helper scripts, no silent switches) in its short update form:
;     /SP- /UPDATE=1 /NORESTART /RELAUNCH=1 /LOG=...
;   The first-install pages are skipped; she sees "Pronto para atualizar" and clicks Instalar.
;   When Setup finishes, the program reopens. If installing fails, Setup puts the old files back
;   and reopens the old version with --update-failed, which explains the problem calmly; if she
;   clicks Cancel, it reopens with --update-cancelled and just says the update was cancelled.
; - Antivirus hygiene: standard (not maximum, not solid) compression, full version information,
;   per-user install without administrator rights.

#ifndef AppVersion
  #define AppVersion "0.0.0"
#endif
#ifndef SourceDir
  #define SourceDir "..\..\dist\Esquematizador"
#endif
#ifndef OutputDir
  #define OutputDir "..\..\dist"
#endif
; The pictures of the setup window, drawn by scripts/make_icon.py for this build.
#ifndef WizardPictures
  #define WizardPictures "..\..\build\wizard"
#endif

#define AppName "Esquematizador de Receitas"
#define AppExe "Esquematizador.exe"
#define AppUserModelID "EsquematizadorReceitas.Desktop"
#define RepoUrl "https://github.com/lkotlarenko/esquematizador"

[Setup]
; Never change the AppId: it is how Windows recognises upgrades and the uninstall entry.
AppId={{74304290-27E4-4B3E-873F-6D823EC0678A}
AppName={#AppName}
AppVersion={#AppVersion}
AppVerName={#AppName} {#AppVersion}
AppPublisher=Elly (lkotlarenko)
AppPublisherURL={#RepoUrl}
AppSupportURL={#RepoUrl}/issues
AppUpdatesURL={#RepoUrl}/releases/latest
AppCopyright=MIT License - Elly (lkotlarenko)
VersionInfoVersion={#AppVersion}
VersionInfoTextVersion={#AppVersion}
VersionInfoCompany=Elly (lkotlarenko)
VersionInfoCopyright=MIT License - Elly (lkotlarenko)
VersionInfoProductName=Esquematizador
VersionInfoProductVersion={#AppVersion}
VersionInfoProductTextVersion={#AppVersion}
VersionInfoDescription=Instalador do Esquematizador de Receitas
VersionInfoOriginalFileName=Esquematizador-Instalador-Windows.exe
PrivilegesRequired=lowest
PrivilegesRequiredOverridesAllowed=
DefaultDirName={localappdata}\Programs\Esquematizador
UsePreviousAppDir=yes
DisableDirPage=no
DisableProgramGroupPage=yes
DefaultGroupName={#AppName}
UsePreviousTasks=yes
OutputDir={#OutputDir}
OutputBaseFilename=Esquematizador-Instalador-Windows
SetupIconFile=..\..\receitas\Receitas.ico
UninstallDisplayIcon={app}\{#AppExe}
UninstallDisplayName={#AppName}
; Explorer draws the shortcuts again, so an update with a new icon shows it at once.
ChangesAssociations=yes
WizardStyle=modern
WizardImageFile={#WizardPictures}\grande-*.bmp
WizardSmallImageFile={#WizardPictures}\pequena-*.bmp
WizardSizePercent=110
Compression=lzma2
SolidCompression=no
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
CloseApplications=yes
RestartApplications=yes
ShowLanguageDialog=no
InfoBeforeFile=privacidade.txt

[Languages]
Name: "brazilianportuguese"; MessagesFile: "compiler:Languages\BrazilianPortuguese.isl"

[Messages]
brazilianportuguese.WelcomeLabel1=Boas-vindas ao Esquematizador de Receitas ♡
brazilianportuguese.WelcomeLabel2=Este instalador vai colocar o Esquematizador de Receitas no seu computador.%n%nNão precisa de senha de administrador, e seus ajustes e receitas de antes continuam guardados.%n%nClique em Avançar para continuar.
brazilianportuguese.InfoBeforeLabel=Antes de continuar, veja como o programa cuida dos seus dados:
brazilianportuguese.FinishedHeadingLabel=Tudo pronto!
brazilianportuguese.FinishedLabel=O Esquematizador de Receitas foi instalado. Para abrir, use o atalho no Menu Iniciar ou na Área de Trabalho.

[CustomMessages]
brazilianportuguese.AdvancedTitle=Opções avançadas
brazilianportuguese.AdvancedSubtitle=Quase sempre não é preciso mudar nada aqui.
brazilianportuguese.AdvancedCheck=Quero escolher outra pasta para instalar
brazilianportuguese.AdvancedNote=Se deixar desmarcado, o programa vai para a pasta padrão do seu usuário, sem pedir senha de administrador.
brazilianportuguese.DesktopShortcut=Criar um atalho na Área de Trabalho
brazilianportuguese.Shortcuts=Atalhos:
brazilianportuguese.OpenNow=Abrir o Esquematizador agora
brazilianportuguese.UpdateReady=Tudo pronto para atualizar o Esquematizador de Receitas para a versão {#AppVersion}.%n%nClique em Instalar. O programa fecha, é atualizado e abre de novo sozinho. Seus ajustes e receitas continuam guardados.
brazilianportuguese.UpdateFinished=O Esquematizador de Receitas foi atualizado e já está abrindo de novo. Pode fechar esta janela.
brazilianportuguese.FolderNotWritable=Não dá para instalar nesta pasta.%n%nO Windows só deixa gravar arquivos nela com senha de administrador.%n%nEscolha outra pasta dentro da sua pasta de usuário, ou volte e desmarque a opção "Quero escolher outra pasta para instalar".

[Tasks]
Name: "desktopicon"; Description: "{cm:DesktopShortcut}"; GroupDescription: "{cm:Shortcuts}"

[InstallDelete]
; Remove the previous version's libraries so nothing old is left behind after an upgrade.
Type: filesandordirs; Name: "{app}\_internal"

[Files]
Source: "{#SourceDir}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{autoprograms}\{#AppName}"; Filename: "{app}\{#AppExe}"; AppUserModelID: "{#AppUserModelID}"
Name: "{autodesktop}\{#AppName}"; Filename: "{app}\{#AppExe}"; AppUserModelID: "{#AppUserModelID}"; Tasks: desktopicon

[Run]
Filename: "{app}\{#AppExe}"; Description: "{cm:OpenNow}"; Flags: nowait postinstall skipifsilent; Check: not ShouldRelaunch
Filename: "{app}\{#AppExe}"; Flags: nowait; Check: ShouldRelaunch

[Code]
var
  AdvancedPage: TInputOptionWizardPage;

procedure InitializeWizard;
begin
  AdvancedPage := CreateInputOptionPage(wpInfoBefore,
    CustomMessage('AdvancedTitle'), CustomMessage('AdvancedSubtitle'),
    CustomMessage('AdvancedNote'), False, False);
  AdvancedPage.Add(CustomMessage('AdvancedCheck'));
  AdvancedPage.Values[0] := False;
end;

function IsUpdate: Boolean;
begin
  { Set by the in-app updater: the short update form, without the first-install pages. }
  Result := ExpandConstant('{param:update|0}') = '1';
end;

function ShouldSkipPage(PageID: Integer): Boolean;
begin
  Result := False;
  if IsUpdate and ((PageID = wpWelcome) or (PageID = wpInfoBefore) or (PageID = AdvancedPage.ID)
    or (PageID = wpSelectDir) or (PageID = wpSelectTasks)) then
  begin
    Result := True;
    exit;
  end;
  { The folder page only appears when "Opções avançadas" asks for it (or on an upgrade it keeps the old folder). }
  if PageID = wpSelectDir then
    Result := not AdvancedPage.Values[0];
end;

function FolderWritable(Dir: String): Boolean;
var
  Created: Boolean;
  Probe: String;
begin
  Created := False;
  if not DirExists(Dir) then
  begin
    if not ForceDirectories(Dir) then
    begin
      Result := False;
      exit;
    end;
    Created := True;
  end;
  Probe := AddBackslash(Dir) + 'esquematizador-teste.tmp';
  Result := SaveStringToFile(Probe, 'ok', False);
  if Result then
    DeleteFile(Probe);
  if Created then
    RemoveDir(Dir);
end;

function NextButtonClick(CurPageID: Integer): Boolean;
begin
  Result := True;
  { A folder like C:\Program Files needs an administrator; say so before installing fails. }
  if (CurPageID = wpSelectDir) and not FolderWritable(WizardDirValue) then
  begin
    MsgBox(CustomMessage('FolderNotWritable'), mbError, MB_OK);
    Result := False;
  end;
end;

procedure CurPageChanged(CurPageID: Integer);
begin
  if not IsUpdate then
    exit;
  if CurPageID = wpReady then
  begin
    WizardForm.ReadyLabel.Caption := CustomMessage('UpdateReady');
    WizardForm.ReadyMemo.Visible := False;
  end;
  if CurPageID = wpFinished then
    WizardForm.FinishedLabel.Caption := CustomMessage('UpdateFinished');
end;

function ShouldRelaunch: Boolean;
begin
  { Set by the in-app updater, so the program reopens after a silent update. }
  Result := ExpandConstant('{param:relaunch|0}') = '1';
end;

var
  InstallSucceeded: Boolean;
  UserCancelled: Boolean;

procedure CurStepChanged(CurStep: TSetupStep);
begin
  if CurStep = ssDone then
    InstallSucceeded := True;
end;

procedure CancelButtonClick(CurPageID: Integer; var Cancel, Confirm: Boolean);
begin
  { She chose to stop: the old version reopens calmly, without the "something went wrong" screen.
    (If she answers "No" to Setup's question, installing goes on and nothing is reopened here.) }
  UserCancelled := True;
end;

procedure DeinitializeSetup;
var
  Exe: String;
  Code: Integer;
begin
  { An update that didn't finish: Setup has put the old files back. Reopen the old version so
    it can explain what happened, instead of leaving her with the program closed. }
  if ShouldRelaunch and not InstallSucceeded then
  begin
    try
      Exe := ExpandConstant('{app}\{#AppExe}');
      if FileExists(Exe) then
      begin
        if UserCancelled then
          Exec(Exe, '--update-cancelled', '', SW_SHOWNORMAL, ewNoWait, Code)
        else
          Exec(Exe, '--update-failed 1', '', SW_SHOWNORMAL, ewNoWait, Code);
      end;
    except
    end;
  end;
end;
