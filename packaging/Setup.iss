; Inno Setup 6 脚本：产出 dist/Setup.exe（安装到用户目录，无需管理员）
; 卸载只删安装文件，data/ 下的对局数据保留。

#define AppName "炉石传说AI助手"
#define AppExe "炉石传说AI助手.exe"

[Setup]
AppId={{8F3A1C2D-5B6E-4A7F-9C0D-2E1F3A4B5C6D}
AppName={#AppName}
AppVersion=1.0.0
DefaultDirName={localappdata}\Programs\{#AppName}
DefaultGroupName={#AppName}
OutputDir=..\dist
OutputBaseFilename=Setup
Compression=lzma2
SolidCompression=yes
PrivilegesRequired=lowest
UninstallDisplayIcon={app}\{#AppExe}
DisableProgramGroupPage=yes
; 无管理员权限，只写用户目录与用户级开始菜单
WizardStyle=modern

[Files]
; 无控制台悬浮窗 exe
Source: "..\dist\{#AppExe}"; DestDir: "{app}"; Flags: ignoreversion
; 控制台 CLI exe
Source: "..\dist\hsai.exe"; DestDir: "{app}"; Flags: ignoreversion
; 离线首启数据：effects.json 是行为定义不能丢；cards_zhCN.json 免首启下载
Source: "..\data\effects.json"; DestDir: "{app}\data"; Flags: ignoreversion
Source: "..\data\cards_zhCN.json"; DestDir: "{app}\data"; Flags: ignoreversion

[Icons]
Name: "{group}\{#AppName}"; Filename: "{app}\{#AppExe}"
Name: "{group}\炉石传说AI助手（命令行）"; Filename: "{app}\hsai.exe"
Name: "{autodesktop}\{#AppName}"; Filename: "{app}\{#AppExe}"; Tasks: desktopicon

[Tasks]
Name: desktopicon; Description: "创建桌面快捷方式"; GroupDescription: "快捷方式："

[UninstallDelete]
; 只删安装时带的文件；data/ 下其它运行产物（对局记录/权重等）保留
Type: files; Name: "{app}\data\effects.json"
Type: files; Name: "{app}\data\cards_zhCN.json"
Type: files; Name: "{app}\hsai.exe"

[Run]
; 安装完可选启动悬浮窗
Filename: "{app}\{#AppExe}"; Description: "启动 {#AppName}"; Flags: postinstall nowait skipifsilent
