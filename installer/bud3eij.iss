; bud3eij.iss - Inno Setup script for the Bu D3eij feature-selective installer.
;
; Compile with Inno Setup 6 (ISCC.exe) AFTER running installer\build.ps1 to stage
; installer\build\. Test on a clean Windows VM (no Python, no model cache).
;
; Flow: component page (Core forced + optional Vanguard and the PyTorch tools Marquee/
; Sonara) -> a PyTorch page (Automatic / CPU / NVIDIA GPU; shown only if a torch tool
; is picked) -> copy the staged Python + app source -> run bootstrap.py, which picks
; the torch build from nvidia-smi (compute capability + driver) and pip-installs the
; selection, logging to {app}\install.log. ML model weights download on first tool use.

#define AppName "Bu D3eij"
#define AppVersion "4.5.0"
#define Publisher "Kha73k"
#define AppURL "https://github.com/Kha73k/Bu-D3eij"

[Setup]
AppId={{B7D3E1A0-1F2C-4B5A-9C6D-BUD3EIJ00001}}
AppName={#AppName}
AppVersion={#AppVersion}
AppPublisher={#Publisher}
AppPublisherURL={#AppURL}
WizardStyle=modern
DefaultDirName={autopf}\{#AppName}
DefaultGroupName={#AppName}
DisableProgramGroupPage=yes
LicenseFile=..\LICENSE
SetupIconFile=..\AppLogo.ico
OutputDir=dist
OutputBaseFilename=BuD3eij-Setup
Compression=lzma2/max
SolidCompression=yes
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
; Per-user by default (no admin needed); the user can elevate for a machine-wide install.
PrivilegesRequired=lowest
PrivilegesRequiredOverridesAllowed=dialog

[Messages]
; Tell the user up front that a setup window will appear after the wizard, so the
; pip-install console reads as an expected, safe step rather than something scary.
WelcomeLabel2=This will install [name/ver] on your computer.%n%nAfter the wizard copies the app, a small "Bu D3eij - Setup" window will open and install the parts you choose. It downloads the components the app needs and sets them up on this PC - nothing of yours is uploaded. That step is normal and can take a few minutes; please let it finish.%n%nIt's recommended that you close all other applications before continuing.

[Types]
Name: "full"; Description: "All features"
Name: "compact"; Description: "Core only"
Name: "custom"; Description: "Custom"; Flags: iscustom

[Components]
; ExtraDiskSpaceRequired = what pip installs (measured), since the staged files are
; only the Python runtime + app source. PyTorch is the parent of Marquee and Sonara,
; so it is counted once whenever either is picked. Its size is the NVIDIA GPU build
; (~4.1 GB installed; CPU build ~0.5 GB); pip also needs a temporary ~2.5 GB download.
Name: "core";        Description: "Core - File Converter, Nexus, YouTube, ASCII Art"; Types: full compact custom; Flags: fixed; ExtraDiskSpaceRequired: 629145600
Name: "vanguard";    Description: "Vanguard - AI Text Detector, Text Extraction, Font ID"; Types: full; ExtraDiskSpaceRequired: 262144000
Name: "ai";          Description: "PyTorch AI engine (shared by Marquee and Sonara)"; Types: full; ExtraDiskSpaceRequired: 4718592000
Name: "ai\marquee";  Description: "Marquee - Background Remover, Upscaler, Image to Prompt"; Types: full; ExtraDiskSpaceRequired: 419430400
Name: "ai\sonara";   Description: "Sonara - Audio Stem Splitter"; Types: full; ExtraDiskSpaceRequired: 52428800

[Tasks]
Name: "desktopicon"; Description: "Create a desktop shortcut"; GroupDescription: "Additional shortcuts:"

[Files]
; The staged folder (installer\build\) holds the standalone Python + all app source.
; Shipping all source is cheap; the feature selection only changes which pip packages
; bootstrap.py installs. (Run installer\build.ps1 first.)
Source: "build\*"; DestDir: "{app}"; Excludes: "_cache\*"; Flags: recursesubdirs createallsubdirs ignoreversion

[Icons]
Name: "{group}\{#AppName}"; Filename: "{app}\python\pythonw.exe"; Parameters: """{app}\app.py"""; WorkingDir: "{app}"; IconFilename: "{app}\AppLogo.ico"
Name: "{autodesktop}\{#AppName}"; Filename: "{app}\python\pythonw.exe"; Parameters: """{app}\app.py"""; WorkingDir: "{app}"; IconFilename: "{app}\AppLogo.ico"; Tasks: desktopicon

[Run]
; "Launch Bu D3eij" checkbox on the final wizard page - only when the components installed.
Filename: "{app}\python\pythonw.exe"; Parameters: """{app}\app.py"""; WorkingDir: "{app}"; Description: "Launch {#AppName}"; Flags: postinstall nowait skipifsilent; Check: ComponentsInstalled

[UninstallDelete]
; Inno only removes the files it copied; pip's packages (~0.5-5 GB in python\Lib\
; site-packages), bytecode caches and the install log are not in its list.
Type: filesandordirs; Name: "{app}\python"
Type: filesandordirs; Name: "{app}\_cache"
Type: filesandordirs; Name: "{app}\__pycache__"
Type: filesandordirs; Name: "{app}\bud3eij\__pycache__"
Type: files; Name: "{app}\install.log"

[Code]
var
  GpuPage: TInputOptionWizardPage;
  BootstrapOK: Boolean;

procedure InitializeWizard();
begin
  GpuPage := CreateInputOptionPage(wpSelectComponents,
    'PyTorch build', 'Choose how the AI tools run.',
    'Marquee and Sonara use PyTorch. Automatic installs the NVIDIA GPU build when ' +
    'this PC has a supported NVIDIA GPU and driver (RTX 50-series get the CUDA 13 ' +
    'build), otherwise the CPU build, which works on any PC.',
    True, False);
  GpuPage.Add('Automatic  (recommended)');
  GpuPage.Add('CPU only  (works on any PC, smallest download)');
  GpuPage.Add('NVIDIA GPU  (CUDA - much faster, ~2 GB larger download)');
  GpuPage.SelectedValueIndex := 0;
end;

function NeedsTorch(): Boolean;
begin
  Result := WizardIsComponentSelected('ai\marquee') or WizardIsComponentSelected('ai\sonara');
end;

function ShouldSkipPage(PageID: Integer): Boolean;
begin
  // Only ask about the PyTorch build when a torch-dependent feature is selected.
  if (PageID = GpuPage.ID) then
    Result := not NeedsTorch()
  else
    Result := False;
end;

function GetFeatures(): String;
var
  s: String;
begin
  s := '';
  if WizardIsComponentSelected('ai\marquee') then s := s + 'marquee,';
  if WizardIsComponentSelected('vanguard')   then s := s + 'vanguard,';
  if WizardIsComponentSelected('ai\sonara')  then s := s + 'sonara,';
  if (Length(s) > 0) and (s[Length(s)] = ',') then
    s := Copy(s, 1, Length(s) - 1);
  Result := s;
end;

function GetTorchChoice(): String;
begin
  // bootstrap.py --torch: auto = nvidia-smi decides (cu126 / cu130 / cpu).
  case GpuPage.SelectedValueIndex of
    1: Result := 'cpu';
    2: Result := 'cuda';
  else
    Result := 'auto';
  end;
end;

function ComponentsInstalled(): Boolean;
begin
  Result := BootstrapOK;
end;

// /SILENT installs suppress the error box: a non-zero exit code tells scripts.
function GetCustomSetupExitCode(): Integer;
begin
  if BootstrapOK then
    Result := 0
  else
    Result := 1;
end;

procedure CurStepChanged(CurStep: TSetupStep);
var
  ResultCode: Integer;
  Args, LogFile: String;
begin
  if CurStep = ssPostInstall then
  begin
    LogFile := ExpandConstant('{app}\install.log');
    Args := 'bootstrap.py --features "' + GetFeatures() + '" --torch ' + GetTorchChoice() +
            ' --reqs-dir "' + ExpandConstant('{app}\requirements') + '"' +
            ' --log "' + LogFile + '"';
    // SW_SHOW: the user watches the branded "Bu D3eij - Setup" console (bootstrap.py)
    // explain itself and show pip's progress (this can take minutes / GBs).
    BootstrapOK := Exec(ExpandConstant('{app}\python\python.exe'), Args, ExpandConstant('{app}'),
                        SW_SHOW, ewWaitUntilTerminated, ResultCode) and (ResultCode = 0);
    if not BootstrapOK then
      SuppressibleMsgBox('Bu D3eij could not finish installing its components (code ' +
             IntToStr(ResultCode) + '), so it will not start yet.' + #13#10#13#10 +
             'Common causes: no internet connection, not enough disk space, or ' +
             'antivirus blocking the download. The details are in:' + #13#10 +
             LogFile + #13#10#13#10 +
             'Fix the cause and run the installer again.', mbError, MB_OK, IDOK);
  end;
end;

procedure CurPageChanged(CurPageID: Integer);
begin
  if (CurPageID = wpFinished) and not BootstrapOK then
    WizardForm.FinishedLabel.Caption :=
      'Bu D3eij was copied, but its components did not finish installing, so it ' +
      'will not start yet. See ' + ExpandConstant('{app}\install.log') +
      ' and run the installer again.';
end;

procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
begin
  // Downloaded AI models (several GB), ffmpeg, currency rates, history and logs live
  // outside {app}. Keep them unless the user says otherwise; silent uninstalls keep them.
  if (CurUninstallStep = usPostUninstall) and not UninstallSilent() then
    if MsgBox('Also delete the downloaded AI models and caches (can be several GB) ' +
              'and your Recent history?' + #13#10#13#10 +
              'Choose No to keep them for a later reinstall.',
              mbConfirmation, MB_YESNO or MB_DEFBUTTON2) = IDYES then
    begin
      DelTree(ExpandConstant('{%USERPROFILE}\.bud3eij'), True, True, True);
      DelTree(ExpandConstant('{%USERPROFILE}\.u2net'), True, True, True);
      DelTree(ExpandConstant('{localappdata}\Bu D3eij'), True, True, True);
    end;
end;
