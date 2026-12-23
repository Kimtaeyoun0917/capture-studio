; Capture Studio — Inno Setup installer script (v1.1.0+)
; Replaces the old PyQt5-based installer wizard (installer_wizard.py) which
; duplicated the whole PyQt5 runtime inside the setup EXE.
;
; Features kept from the old wizard:
;   - install folder selection (default: %LOCALAPPDATA%\Programs\CaptureStudio)
;   - desktop shortcut / Start Menu registration (both optional, checked by default)
;   - "Windows 시작 시 자동 실행 (트레이 상주)" option (checked by default, HKCU Run)
;   - "설치 완료 후 바로 실행" (Finished page checkbox, checked by default)
;   - Windows Settings > Apps uninstall registration (installed for current user)
;   - embedded settings backup restore (payload appended to this Setup EXE by
;     Capture Studio's "내 설정 포함 설치 파일 만들기" feature)
;   - saves a clean copy of itself as SetupTemplate.exe for that feature
;   - installs the app as --onedir (no _MEI extraction delay on every launch)

#define MyAppName "Capture Studio"
#ifndef MyAppVersion
  #define MyAppVersion "1.1.0"
#endif
#define MyAppPublisher "Capture Studio"
#define MyAppExeName "CaptureStudio.exe"
#define MyAppId "{{3F2C1A77-9B4D-4E62-8A19-7D5C2E0F6B41}"

[Setup]
AppId={#MyAppId}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
AppVerName={#MyAppName} {#MyAppVersion}
AppPublisher={#MyAppPublisher}
VersionInfoVersion={#MyAppVersion}
DefaultDirName={localappdata}\Programs\CaptureStudio
DefaultGroupName={#MyAppName}
DisableProgramGroupPage=yes
DisableWelcomePage=yes
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
OutputDir=..\release
OutputBaseFilename=CaptureStudio_Setup
SetupIconFile=capture_studio.ico
UninstallDisplayIcon={app}\{#MyAppExeName}
UninstallDisplayName={#MyAppName}
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
MinVersion=10.0
CloseApplications=no
RestartApplications=no
AllowNoIcons=yes
UsePreviousAppDir=yes
SetupLogging=no
ChangesAssociations=no

[Languages]
Name: "korean"; MessagesFile: "compiler:Languages\Korean.isl"

[Tasks]
Name: "desktopicon"; Description: "바탕화면 바로가기 만들기"; GroupDescription: "바로가기 및 시작 옵션:"
Name: "startmenuicon"; Description: "시작 메뉴(Windows 검색)에 등록"; GroupDescription: "바로가기 및 시작 옵션:"
Name: "startup"; Description: "Windows 시작 시 자동 실행 (트레이 상주)"; GroupDescription: "바로가기 및 시작 옵션:"

[Files]
Source: "..\dist\CaptureStudio\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs
Source: "capture_studio.ico"; DestDir: "{app}"; Flags: ignoreversion

[Icons]
Name: "{autodesktop}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"; WorkingDir: "{app}"; IconFilename: "{app}\capture_studio.ico"; Tasks: desktopicon
Name: "{group}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"; WorkingDir: "{app}"; IconFilename: "{app}\capture_studio.ico"; Tasks: startmenuicon
Name: "{group}\{#MyAppName} 제거"; Filename: "{uninstallexe}"; Tasks: startmenuicon

[Registry]
Root: HKCU; Subkey: "Software\Microsoft\Windows\CurrentVersion\Run"; ValueType: string; ValueName: "CaptureStudio"; ValueData: """{app}\{#MyAppExeName}"""; Flags: uninsdeletevalue; Tasks: startup

[Run]
Filename: "{app}\{#MyAppExeName}"; Description: "{#MyAppName} 바로 실행"; Flags: nowait postinstall skipifsilent

[UninstallDelete]
Type: files; Name: "{app}\SetupTemplate.exe"
Type: files; Name: "{app}\Uninstall_CaptureStudio.bat"

[Code]
var
  BackupIncluded: Boolean;
  BackupRestored: Boolean;
  ReadyNoteAdded: Boolean;

function InitializeSetup(): Boolean;
var
  S: AnsiString;
begin
  BackupIncluded := False;
  BackupRestored := False;
  ReadyNoteAdded := False;
  try
    if LoadStringFromFile(ExpandConstant('{srcexe}'), S) then
      BackupIncluded := Pos('CAPTURESTUDIO_BACKUP_START', S) > 0;
  except
    BackupIncluded := False;
  end;
  Result := True;
end;

function PrepareToInstall(var NeedsRestart: Boolean): String;
var
  ResultCode: Integer;
begin
  // 기존 설치 마법사처럼, 설치 전에 실행 중인 Capture Studio를 종료한다.
  Exec(ExpandConstant('{sys}\taskkill.exe'), '/F /IM CaptureStudio.exe', '', SW_HIDE, ewWaitUntilTerminated, ResultCode);
  Result := '';
end;

procedure CurStepChanged(CurStep: TSetupStep);
var
  ResultCode: Integer;
  SrcExe, DstTemplate, AppExe: String;
begin
  if CurStep = ssPostInstall then
  begin
    SrcExe := ExpandConstant('{srcexe}');
    DstTemplate := ExpandConstant('{app}\SetupTemplate.exe');
    AppExe := ExpandConstant('{app}\CaptureStudio.exe');

    // '내 설정 포함 설치 EXE 만들기'가 사용할 원본 설치 템플릿을 저장한다(기존 마법사와 동일).
    if FileExists(SrcExe) then
      FileCopy(SrcExe, DstTemplate, False);

    // 기존 v1.0.x(파이썬 마법사) 설치가 남긴 제거 스크립트와 제거 등록 항목을 정리한다.
    if FileExists(ExpandConstant('{app}\Uninstall_CaptureStudio.bat')) then
      DeleteFile(ExpandConstant('{app}\Uninstall_CaptureStudio.bat'));
    RegDeleteKeyIncludingSubkeys(HKCU, 'Software\Microsoft\Windows\CurrentVersion\Uninstall\CaptureStudio');

    // '시작 시 자동 실행'을 체크하지 않았다면 이전 설치가 남긴 Run 값을 지운다.
    if not WizardIsTaskSelected('startup') then
      RegDeleteValue(HKCU, 'Software\Microsoft\Windows\CurrentVersion\Run', 'CaptureStudio');

    // 설치 파일 끝에 덧붙인 설정 백업이 있으면 앱 CLI로 복원한다(PyQt5/CV2 로드 전에 처리되는 빠른 경로).
    if FileExists(AppExe) then
    begin
      if Exec(AppExe, '--import-backup "' + SrcExe + '"', ExpandConstant('{app}'), SW_HIDE, ewWaitUntilTerminated, ResultCode) then
      begin
        if ResultCode = 0 then
          BackupRestored := True;
      end;
    end;
  end;
end;

procedure CurPageChanged(CurPageID: Integer);
begin
  if (CurPageID = wpReady) and BackupIncluded and (not ReadyNoteAdded) then
  begin
    ReadyNoteAdded := True;
    WizardForm.ReadyMemo.Text := WizardForm.ReadyMemo.Text + #13#10#13#10 +
      '✓ 백업된 내 설정(단축키 · 환경설정 · 프리셋)이 포함되어 있습니다. 설치 시 자동 복원됩니다.';
  end;
  if (CurPageID = wpFinished) and BackupRestored then
    WizardForm.FinishedLabel.Caption := WizardForm.FinishedLabel.Caption + #13#10#13#10 +
      '백업된 설정과 단축키도 함께 복원되었습니다.';
end;
