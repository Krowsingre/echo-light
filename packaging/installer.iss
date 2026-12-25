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
  Card: TSetupForm;
  AppFile: String;

function CreateRoundRectRgn(Left, Top, Right, Bottom, Width, Height: Integer): THandle;
  external 'CreateRoundRectRgn@gdi32.dll stdcall';
function SetWindowRgn(Wnd: HWND; Region: THandle; Redraw: BOOL): Integer;
  external 'SetWindowRgn@user32.dll stdcall';

function SetWindowPos(Wnd, After: HWND; X, Y, Width, Height: Integer; Flags: UINT): BOOL;
  external 'SetWindowPos@user32.dll stdcall';

function StartedByEchoLight: Boolean;
begin
  Result := ExpandConstant('{param:RELAUNCH|0}') = '1';
end;

procedure ShowCard;
var
  Picture: TBitmapImage;
  Corner: Integer;
begin
  Card := CreateCustomForm(100, 100, True, True);
  Card.BorderStyle := bsNone;
  Card.Caption := 'Updating Echo Light';
  Card.Position := poDesigned;
  Picture := TBitmapImage.Create(Card);
  Picture.Parent := Card;
  Picture.AutoSize := True;
  Picture.Bitmap.LoadFromFile(ExpandConstant('{param:CARD}'));
  { Set directly, as the form's own Left and Top can end up a pixel off. }
  SetWindowPos(Card.Handle, 0, StrToInt(ExpandConstant('{param:CARDX|0}')), StrToInt(ExpandConstant('{param:CARDY|0}')),
    Picture.Bitmap.Width, Picture.Bitmap.Height, $10 { SWP_NOACTIVATE });
  Corner := 2 * StrToInt(ExpandConstant('{param:CARDR|0}'));
  SetWindowRgn(Card.Handle, CreateRoundRectRgn(0, 0, Card.Width + 1, Card.Height + 1, Corner, Corner), False);
  Card.Show;
  Card.Update;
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
  if Card <> nil then
    Card.Free;
end;

function InitializeUninstall: Boolean;
begin
  Result := WaitUntilClosed;
end;
