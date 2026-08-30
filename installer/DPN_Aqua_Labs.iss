; DPN Aqua Labs Windows installer
#define MyAppName "DPN Aqua Labs"
#define MyAppVersion "2.21.7"
#define MyAppPublisher "DPN Technology"
#define MyAppExeName "DPN Aqua Labs.exe"

[Setup]
AppId={{DPN-AQUA-LABS-0015}}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
AppPublisher={#MyAppPublisher}
AppPublisherURL=https://www.dpntechnology.com
AppCopyright=Copyright (c) DPN Technology
VersionInfoCompany=DPN Technology
VersionInfoDescription=DPN Aqua Labs Store Operations Platform
VersionInfoProductName=DPN Aqua Labs
VersionInfoProductVersion={#MyAppVersion}
DefaultDirName={autopf}\DPN Aqua Labs
DefaultGroupName={#MyAppName}
OutputDir=..\installer_output
OutputBaseFilename=DPN_Aqua_Labs_Setup_v2.21.7
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
ArchitecturesInstallIn64BitMode=x64compatible
PrivilegesRequired=admin
UninstallDisplayIcon={app}\assets\dpn_aqua_labs.ico

[Files]
Source: "..\RELEASE\DPN Aqua Labs\*"; DestDir: "{app}"; Flags: recursesubdirs ignoreversion
Source: "..\RELEASE\Website Server\*"; DestDir: "{app}\Website Server"; Flags: recursesubdirs ignoreversion
Source: "..\RELEASE\Controller Firmware\*"; DestDir: "{app}\Controller Firmware"; Flags: recursesubdirs ignoreversion

[Icons]
Name: "{group}\DPN Aqua Labs"; Filename: "{app}\{#MyAppExeName}"; WorkingDir: "{app}"; IconFilename: "{app}\assets\dpn_aqua_labs.ico"
Name: "{commondesktop}\DPN Aqua Labs"; Filename: "{app}\{#MyAppExeName}"; WorkingDir: "{app}"; IconFilename: "{app}\assets\dpn_aqua_labs.ico"

[Run]
Filename: "{app}\{#MyAppExeName}"; Description: "Launch DPN Aqua Labs"; Flags: nowait postinstall skipifsilent
