; Inno Setup script for the Echo Light installer. Run through packaging/build.ps1,
; which passes AppVersion. Installs for the current user only, so neither installing
; nor updating asks for an administrator.
#define AppName "Echo Light"
#define AppExe "Echo Light.exe"

[Setup]
; Never change AppId: it is how an update finds the installed copy.
AppId={{6B0C7C0E-5C0B-4B6E-9A54-3E1D7E0C51A8}
AppName={#AppName}
AppVersion={#AppVersion}
AppVerName={#AppName} {#AppVersion}
AppPublisher=Krowsingre
AppPublisherURL=https://github.com/Krowsingre/echo-light
VersionInfoVersion={#AppVersion}
DefaultDirName={autopf}\{#AppName}
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
DisableProgramGroupPage=yes
CloseApplications=no
SetupIconFile=out\echo_light.ico
UninstallDisplayIcon={app}\{#AppExe}
OutputDir=out
OutputBaseFilename=Echo-Light-Setup
Compression=lzma2
SolidCompression=yes
WizardStyle=modern

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"

[InstallDelete]
; An update must not leave the previous version's libraries behind.
Type: filesandordirs; Name: "{app}\_internal"

[Files]
Source: "out\dist\Echo Light\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{autoprograms}\{#AppName}"; Filename: "{app}\{#AppExe}"
Name: "{autodesktop}\{#AppName}"; Filename: "{app}\{#AppExe}"; Tasks: desktopicon

[Run]
Filename: "{app}\{#AppExe}"; Description: "{cm:LaunchProgram,{#AppName}}"; Flags: nowait postinstall skipifsilent

[UninstallDelete]
; Settings, logs and downloaded updates. Transcripts are in Documents and stay.
Type: filesandordirs; Name: "{localappdata}\{#AppName}"

[Code]
{ An update from inside Echo Light passes /RELAUNCH=1 and a picture of its card. Setup
  runs out of sight and shows only that picture, in the same place, until the new
  version's own card is up. }
var
  Card: HWND;
  AppFile: String;

function CreateWindowEx(ExStyle: DWORD; ClassName, WindowName: String; Style: DWORD; X, Y, Width, Height: Integer;
  Parent: HWND; Menu, Instance, Param: THandle): HWND;
  external 'CreateWindowExW@user32.dll stdcall';
function DestroyWindow(Wnd: HWND): BOOL;
  external 'DestroyWindow@user32.dll stdcall';
function LoadImage(Instance: THandle; Name: String; ImageType: UINT; Width, Height: Integer; Flags: UINT): THandle;
  external 'LoadImageW@user32.dll stdcall';
function CreateRoundRectRgn(Left, Top, Right, Bottom, Width, Height: Integer): THandle;
  external 'CreateRoundRectRgn@gdi32.dll stdcall';
function SetWindowRgn(Wnd: HWND; Region: THandle; Redraw: BOOL): Integer;
  external 'SetWindowRgn@user32.dll stdcall';
function GetWindowRect(Wnd: HWND; var Rect: TRect): BOOL;
  external 'GetWindowRect@user32.dll stdcall';
function UpdateWindow(Wnd: HWND): BOOL;
  external 'UpdateWindow@user32.dll stdcall';
function SetWindowPos(Wnd, After: HWND; X, Y, Width, Height: Integer; Flags: UINT): BOOL;
  external 'SetWindowPos@user32.dll stdcall';

function StartedByEchoLight: Boolean;
begin
  Result := ExpandConstant('{param:RELAUNCH|0}') = '1';
end;

{ A plain Windows picture window: it takes the picture's size and redraws itself. }
procedure ShowCard;
var
  Picture: THandle;
  Size: TRect;
  Corner: Integer;
begin
  Picture := LoadImage(0, ExpandConstant('{param:CARD}'), 0 { IMAGE_BITMAP }, 0, 0, $10 { LR_LOADFROMFILE });
  if Picture = 0 then
    Exit;
  Card := CreateWindowEx($80 { WS_EX_TOOLWINDOW }, 'STATIC', 'Updating Echo Light', $8000000E { WS_POPUP, SS_BITMAP },
    StrToInt(ExpandConstant('{param:CARDX|0}')), StrToInt(ExpandConstant('{param:CARDY|0}')), 0, 0, 0, 0, 0, 0);
  SendMessage(Card, $0172 { STM_SETIMAGE }, 0, Picture);
  GetWindowRect(Card, Size);
  Corner := 2 * StrToInt(ExpandConstant('{param:CARDR|0}'));
  SetWindowRgn(Card, CreateRoundRectRgn(0, 0, Size.Right - Size.Left + 1, Size.Bottom - Size.Top + 1, Corner, Corner), False);
  SetWindowPos(Card, 0, 0, 0, 0, 0, $53 { NOSIZE, NOMOVE, NOACTIVATE, SHOWWINDOW });
  UpdateWindow(Card);
end;

procedure InitializeWizard;
begin
  AppFile := AddBackslash(WizardDirValue) + '{#AppExe}';
  if StartedByEchoLight and FileExists(ExpandConstant('{param:CARD}')) then
    try
      ShowCard;
    except
      Log('The card could not be shown: ' + GetExceptionMessage);
    end;
end;

function WaitUntilClosed: Boolean;
var
  Waited: Integer;
begin
  Result := True;
  Waited := 0;
  { When Echo Light starts an update it is still closing at this point. }
  while CheckForMutexes('EchoLightRunning') do begin
    if (not StartedByEchoLight) or (Waited >= 20000) then
      if MsgBox('Echo Light is open. Close it, then choose Retry.', mbError, MB_RETRYCANCEL) <> IDRETRY then begin
        Result := False;
        Exit;
      end;
    Sleep(100);
    Waited := Waited + 100;
  end;
end;

function PrepareToInstall(var NeedsRestart: Boolean): String;
begin
  if not WaitUntilClosed then
    Result := 'Echo Light is still open, so nothing was changed.';
end;

{ Runs however Setup ends, so a failed update still brings Echo Light back. }
procedure DeinitializeSetup;
var
  Waited, Code: Integer;
begin
  if not StartedByEchoLight then
    Exit;
  if FileExists(AppFile) and (not CheckForMutexes('EchoLightRunning')) then
    if Exec(AppFile, '', ExtractFileDir(AppFile), SW_SHOWNORMAL, ewNoWait, Code) then begin
      Waited := 0;
      while (not CheckForMutexes('EchoLightCardShown')) and (Waited < 15000) do begin
        Sleep(50);
        Waited := Waited + 50;
      end;
      Sleep(150);
    end;
  if Card <> 0 then
    DestroyWindow(Card);
end;

function InitializeUninstall: Boolean;
begin
  Result := WaitUntilClosed;
end;
