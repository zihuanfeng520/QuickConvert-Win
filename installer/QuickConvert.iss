; QuickConvert Inno Setup 6 Installer Script (Windows 10 & Windows 11 x64)
#define MyAppName "快速轉檔 QuickConvert"
#define MyAppShortName "QuickConvert"
#define MyAppVersion "1.2.2"
#define MyAppPublisher "QuickConvert Open Tools"
#define MyAppExeName "QuickConvert.exe"

[Setup]
AppId={{8D4F6A2E-1B9C-4E7A-9F31-6C2A8E5B3D10}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
AppVerName={#MyAppName} v{#MyAppVersion}
AppPublisher={#MyAppPublisher}
DefaultDirName={autopf}\{#MyAppShortName}
DefaultGroupName={#MyAppName}
AllowNoIcons=yes
PrivilegesRequired=admin
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
OutputDir=..\Release
OutputBaseFilename=QuickConvert_Setup_v{#MyAppVersion}
SetupIconFile=..\assets\app_icon.ico
UninstallDisplayIcon={app}\assets\app_icon.ico
UninstallDisplayName={#MyAppName}
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
CloseApplications=yes
RestartApplications=no
MinVersion=10.0.17763

[Languages]
Name: "chinesetrad"; MessagesFile: "compiler:Default.isl,ChineseTraditional.isl"

[Tasks]
Name: "desktopicon"; Description: "建立桌面捷徑(&D)"; GroupDescription: "附加捷徑："

[Files]
; PyInstaller --onedir bundle (QuickConvert.exe + _internal + assets)
Source: "..\staging\app\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{group}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"; IconFilename: "{app}\assets\app_icon.ico"
Name: "{group}\解除安裝 {#MyAppName}"; Filename: "{uninstallexe}"
Name: "{autodesktop}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"; IconFilename: "{app}\assets\app_icon.ico"; Tasks: desktopicon

[Run]
; Step 1 (Admin): Import local self-signed certificate so Win11 Modern Context Menu Sparse MSIX registers without Developer Mode
Filename: "{app}\{#MyAppExeName}"; Parameters: "--install-cert --silent"; StatusMsg: "正在設定 Windows 11 原生右鍵選單憑證..."; Flags: runhidden waituntilterminated
; Step 2 (Original User): Register Classic Context Menu (Win10/Win11) + Win11 Modern First-Level Context Menu
Filename: "{app}\{#MyAppExeName}"; Parameters: "--register --silent"; StatusMsg: "正在註冊檔案總管右鍵轉檔選單..."; Flags: runasoriginaluser runhidden waituntilterminated
; Step 3 (Optional): Launch Settings Manager after finish
Filename: "{app}\{#MyAppExeName}"; Description: "立即開啟 {#MyAppName} 設定視窗"; Flags: nowait postinstall skipifsilent runasoriginaluser

[UninstallRun]
Filename: "{app}\{#MyAppExeName}"; Parameters: "--unregister --silent"; RunOnceId: "QC_UnregMenu"; Flags: runhidden waituntilterminated
Filename: "{app}\{#MyAppExeName}"; Parameters: "--uninstall-cert --silent"; RunOnceId: "QC_UnregCert"; Flags: runhidden waituntilterminated
Filename: "{app}\{#MyAppExeName}"; Parameters: "--purge-managed-engines --silent"; RunOnceId: "QC_PurgeEngines"; Flags: runhidden waituntilterminated

[UninstallDelete]
Type: files; Name: "{app}\menu_rules.ini"
Type: filesandordirs; Name: "{userappdata}\QuickConvert"
Type: filesandordirs; Name: "{localappdata}\QuickConvert"
