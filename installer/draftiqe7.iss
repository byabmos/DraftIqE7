; The DRAFTIQE7 installer (milestone M13). Compile with build_installer.bat, which first checks
; the built program. Needs Inno Setup 6.3 or newer. docs/installation.md explains the rest.
;
; It installs for one Windows user without administrator rights, brings no hero data, pictures
; or keys, and downloads nothing. The player's data lives in %LOCALAPPDATA%\DraftIqE7, apart
; from the program, so updates keep it and uninstalling keeps it unless the player says not.

#include "..\build\release\version.iss"

#define Product "DRAFTIQᴱ⁷"
#define Program "DraftIqE7"
#define Built "..\dist\DraftIqE7"
; Never change this: it is how an update finds the installation it replaces.
#define AppGuid "1DFACEA2-BA0D-4A5C-A5F3-D4D2D0917403"
; The app holds this mutex while it runs, once __main__.py creates it.
#define Running "DraftIqE7.Running"

#if GetVersionNumbersString(SourcePath + Built + "\" + Program + ".exe") != AppNumbers
  #error The built program has another version. Run build_windows.bat again.
#endif

[Setup]
AppId={{{#AppGuid}}
AppName={#Product}
AppVersion={#AppVersion}
AppVerName={#Product} {#AppVersion}
AppPublisher=Private household project
VersionInfoVersion={#AppNumbers}
VersionInfoDescription={#Product} installer ({#AppDate})
PrivilegesRequired=lowest
DefaultDirName={localappdata}\Programs\{#Program}
DisableProgramGroupPage=yes
DisableDirPage=auto
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
; Windows 10 version 1809, the oldest that Qt 6.8 and newer support.
MinVersion=10.0.17763
AppMutex={#Running}
CloseApplications=yes
RestartApplications=no
SetupLogging=yes
SetupIconFile=..\src\draftiqe7\assets\icon.ico
UninstallDisplayIcon={app}\{#Program}.exe
UninstallDisplayName={#Product}
OutputDir=..\dist\installer
OutputBaseFilename={#Program}-Setup-{#AppVersion}
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern

[Messages]
WindowsVersionNotSupported={#Product} needs Windows 11, or Windows 10 version 1809 or newer, 64-bit. Run Windows Update, then start this installer again.

[Tasks]
Name: "desktopicon"; Description: "Create a desktop icon"; Flags: unchecked

[InstallDelete]
; Files of an older version that the new one no longer has. Only the program's own folder.
Type: filesandordirs; Name: "{app}\_internal"

[Files]
Source: "{#Built}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs
; The tester version: if its small file lies beside the installer, it goes to the player's
; data, where every update leaves it. "external" means that it is looked for there and then,
; on the tester's PC: it is not inside the installer, which is the same for everybody.
Source: "{src}\tester_version.txt"; DestDir: "{localappdata}\{#Program}"; Flags: external skipifsourcedoesntexist ignoreversion uninsneveruninstall

[Icons]
Name: "{autoprograms}\{#Product}"; Filename: "{app}\{#Program}.exe"
Name: "{autodesktop}\{#Product}"; Filename: "{app}\{#Program}.exe"; Tasks: desktopicon

[Run]
Filename: "{app}\{#Program}.exe"; Description: "Start {#Product}"; Flags: nowait postinstall skipifsilent
; An update started from the app itself is silent and opens the app again. Other silent runs do not.
Filename: "{app}\{#Program}.exe"; Flags: nowait skipifnotsilent; Check: OpenAgain

[Code]
const
  ProgramMB = 500;  // the program twice over, for an update
  DataMB = 400;     // hero data and pictures (about 140 MB), the database and copies of it

// The app passes this when it starts an update (src/draftiqe7/app_update/files.py).
function OpenAgain: Boolean;
begin
  Result := ExpandConstant('{param:OPENAGAIN|0}') = '1';
end;

function DataFolder: String;
begin
  Result := ExpandConstant('{localappdata}\{#Program}');
end;

// Qt's lock file cannot be deleted while the app that made it is running. A lock left
// behind by a crash can, and the app would treat it as stale anyway.
function AppIsRunning: Boolean;
var
  Lock: String;
begin
  Lock := DataFolder + '\app.lock';
  Result := CheckForMutexes('{#Running}') or (FileExists(Lock) and not DeleteFile(Lock));
end;

// Silent runs answer Cancel by themselves.
function WaitUntilClosed: Boolean;
begin
  Result := True;
  while Result and AppIsRunning do
    Result := SuppressibleMsgBox('{#Product} is still open.' + #13#10#13#10 +
      'Close it, then choose Retry. Nothing has been changed yet.',
      mbError, MB_RETRYCANCEL, IDCANCEL) = IDRETRY;
end;

function Installed(Value: String): String;
begin
  if not RegQueryStringValue(HKCU,
    'Software\Microsoft\Windows\CurrentVersion\Uninstall\' + '{' + '{#AppGuid}' + '}_is1',
    Value, Result) then
    Result := '';
end;

function InstalledVersion: String;
begin
  Result := Installed('DisplayVersion');
end;

function SameIsInstalled: Boolean;
begin
  Result := InstalledVersion = '{#AppVersion}';
end;

// The uninstaller asks by itself, also whether to keep the saved data.
procedure StartUninstaller;
var
  Code: Integer;
begin
  if not Exec(RemoveQuotes(Installed('UninstallString')), '', '', SW_SHOWNORMAL, ewNoWait, Code) then
    SuppressibleMsgBox('The uninstaller could not be started. You can remove {#Product} in ' +
      'the Windows settings, under Apps.', mbError, MB_OK, IDOK);
end;

// For somebody who opens the installer of the version that is there already.
function RepairOrUninstall: Boolean;
var
  Choice: Integer;
begin
  Choice := SuppressibleTaskDialogMsgBox('{#Product} {#AppVersion} is already installed',
    'What would you like to do? Repairing puts the program back in order. Your profiles, ' +
    'drafts and settings stay as they are.',
    mbConfirmation, MB_YESNOCANCEL, ['Repair', 'Uninstall'], 0, IDYES);
  if Choice = IDNO then
    StartUninstaller;
  Result := Choice = IDYES;
end;

function NewerIsInstalled: Boolean;
var
  Old, New: Int64;
begin
  Result := StrToVersion(InstalledVersion, Old) and StrToVersion('{#AppVersion}', New)
    and (ComparePackedVersion(Old, New) > 0);
end;

function InitializeSetup: Boolean;
begin
  Result := WaitUntilClosed;
  if Result and NewerIsInstalled then
    Result := SuppressibleMsgBox('A newer version (' + InstalledVersion + ') is installed. ' +
      'This installer holds version {#AppVersion}.' + #13#10#13#10 +
      'The older app may not be able to open data the newer one saved. Install it anyway?',
      mbConfirmation, MB_YESNO or MB_DEFBUTTON2, IDNO) = IDYES
  else if Result and SameIsInstalled then
    Result := RepairOrUninstall;
end;

// An update or a repair knows its folder and choices already: one click is enough.
function ShouldSkipPage(PageID: Integer): Boolean;
begin
  Result := (InstalledVersion <> '') and ((PageID = wpSelectDir) or (PageID = wpSelectTasks));
end;

procedure CurPageChanged(CurPageID: Integer);
begin
  if (CurPageID = wpReady) and (InstalledVersion <> '') then
    if SameIsInstalled then
      WizardForm.NextButton.Caption := '&Repair'
    else
      WizardForm.NextButton.Caption := '&Update';
end;

function TooFull(Folder: String; NeededMB: Integer): String;
var
  Free, Total: Int64;
begin
  Result := '';
  if GetSpaceOnDisk64(AddBackslash(ExtractFileDrive(Folder)), Free, Total) then
    if Free < Int64(NeededMB) * 1024 * 1024 then
      Result := 'There is not enough free space on drive ' + ExtractFileDrive(Folder) + '. ' +
        IntToStr(NeededMB) + ' MB are needed. Delete files or empty the Recycle Bin, ' +
        'then start the installer again.';
end;

// The last checks before anything is written. A text returned here stops the installation
// and is shown to the player.
function PrepareToInstall(var NeedsRestart: Boolean): String;
var
  Target, Data: String;
begin
  Result := '';
  Target := Lowercase(AddBackslash(ExpandConstant('{app}')));
  Data := Lowercase(AddBackslash(DataFolder));
  if Pos(Data, Target) = 1 then
    Result := 'The program cannot go into the folder that holds your saved data (' +
      DataFolder + '). Choose another folder.';
  if Result = '' then
    Result := TooFull(ExpandConstant('{app}'), ProgramMB);
  if Result = '' then
    Result := TooFull(DataFolder, DataMB);
  if (Result = '') and AppIsRunning then
    Result := '{#Product} is open. Close it, then start the installer again.';
end;

function UpdateReadyMemo(Space, NewLine, MemoUserInfoInfo, MemoDirInfo, MemoTypeInfo,
  MemoComponentsInfo, MemoGroupInfo, MemoTasksInfo: String): String;
begin
  Result := MemoDirInfo;
  if MemoTasksInfo <> '' then
    Result := Result + NewLine + NewLine + MemoTasksInfo;
  if InstalledVersion <> '' then
    if SameIsInstalled then
      Result := Result + NewLine + NewLine + 'Version {#AppVersion} will be repaired.' +
        NewLine + Space + 'Your profiles, drafts and settings stay.'
    else
      Result := Result + NewLine + NewLine + 'Version ' + InstalledVersion + ' is installed and ' +
        'will be updated to {#AppVersion}.' + NewLine + Space +
        'Your profiles, drafts and settings stay.';
end;

function InitializeUninstall: Boolean;
begin
  Result := WaitUntilClosed;
end;

// Asked only after the program is gone. The answer is No unless the player chooses Yes, and a
// silent uninstall keeps everything.
procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
begin
  if (CurUninstallStep <> usPostUninstall) or not DirExists(DataFolder) then
    Exit;
  if SuppressibleMsgBox('Also delete your saved data?' + #13#10#13#10 + DataFolder + #13#10#13#10 +
    'It holds your profiles, rosters, drafts, settings, hero data and access ' +
    'key. This cannot be undone. Choose No to keep it for a later installation.',
    mbConfirmation, MB_YESNO or MB_DEFBUTTON2, IDNO) = IDYES then
    if not DelTree(DataFolder, True, True, True) then
      SuppressibleMsgBox('Some of the data could not be deleted. You can delete this folder ' +
        'yourself: ' + DataFolder, mbError, MB_OK, IDOK);
end;
