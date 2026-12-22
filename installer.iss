; Inno Setup script for Feaky Downloader. Built by build.py (needs dist\FeakyDownloader\ first).
; Installs per-user (no admin prompt) into %LOCALAPPDATA%\Programs, so the in-app
; "Update yt-dlp" button can update the bundled yt-dlp.

#define MyAppName "Feaky Downloader"
#define MyAppExeName "FeakyDownloader.exe"
#ifndef MyAppVersion
  #define MyAppVersion "1.0.0"
#endif
; With /DUpdateTools=<TOOLS_VERSION> this builds the small update installer: the same app without
; the bundled tools, for copies that already have them (see feaky\updater.py).

[Setup]
AppId={{A10321E7-AF5A-472D-9A20-0A96FDF1AE15}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
AppVerName={#MyAppName} {#MyAppVersion}
AppPublisher=Feaky Downloader
AppPublisherURL=https://github.com/gituser162/yt-dlp-md
AppSupportURL=https://github.com/gituser162/yt-dlp-md/issues
DefaultDirName={autopf}\{#MyAppName}
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
OutputDir=dist
#ifdef UpdateTools
OutputBaseFilename=FeakyDownloader-Update-{#MyAppVersion}-tools{#UpdateTools}
#else
OutputBaseFilename=FeakyDownloader-Setup-{#MyAppVersion}
#endif
SetupIconFile=assets\icon.ico
UninstallDisplayIcon={app}\{#MyAppExeName}
UninstallDisplayName={#MyAppName}
Compression=lzma2/ultra64
SolidCompression=yes
LZMAUseSeparateProcess=yes
WizardStyle=modern dynamic
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
CloseApplications=yes
RestartApplications=no

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"

[Files]
#ifdef UpdateTools
Source: "dist\FeakyDownloader\*"; DestDir: "{app}"; Excludes: "\_internal\bin"; Flags: ignoreversion recursesubdirs createallsubdirs
#else
Source: "dist\FeakyDownloader\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs
#endif

[Icons]
Name: "{autoprograms}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"
Name: "{autodesktop}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"; Tasks: desktopicon

[Run]
Filename: "{app}\{#MyAppExeName}"; Description: "{cm:LaunchProgram,{#MyAppName}}"; Flags: nowait postinstall skipifsilent
; The in-app update runs this installer silently and wants the app back afterwards
Filename: "{app}\{#MyAppExeName}"; Flags: nowait; Check: WantsRelaunch

[UninstallDelete]
; yt-dlp may have updated itself, leaving files the installer did not create
Type: filesandordirs; Name: "{app}\_internal"

[Code]
function WantsRelaunch: Boolean;
begin
  Result := ExpandConstant('{param:RELAUNCH|0}') = '1';
end;

#ifdef UpdateTools
function PrepareToInstall(var NeedsRestart: Boolean): String;
begin
  if not FileExists(ExpandConstant('{app}\_internal\bin\ffmpeg.exe')) then
    Result := 'This file only updates an installed {#MyAppName}. Please download FeakyDownloader-Setup instead.';
end;
#endif
