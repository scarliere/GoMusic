[Setup]
AppId=GoMusic.Windows.x64
AppName=GoMusic
AppVersion={#Version}
VersionInfoVersion={#Version}.0
AppPublisher=GoMusic
AppPublisherURL=https://github.com/scarliere/GoMusic
DefaultDirName={localappdata}\Programs\GoMusic
DefaultGroupName=GoMusic
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0
WizardStyle=modern
DisableProgramGroupPage=yes
AllowNoIcons=yes
UninstallDisplayIcon={app}\Runtime\python.exe
Compression=lzma2/fast
SolidCompression=yes
RestartApplications=no
InfoBeforeFile=installed-readme.txt

[Files]
Source: "{#Source}\Runtime\*"; DestDir: "{app}\Runtime"; Flags: ignoreversion recursesubdirs
Source: "{#Source}\LICENSE.txt"; DestDir: "{app}"; Flags: ignoreversion
Source: "installed-readme.txt"; DestDir: "{app}"; Flags: ignoreversion

[Icons]
Name: "{group}\GoMusic"; Filename: "{app}\Runtime\python.exe"; Parameters: "-B -X utf8 ""{app}\Runtime\portable.py"" --installed --host 127.0.0.1 --port 5555 --next-port"; WorkingDir: "{win}"
Name: "{group}\GoMusic LAN"; Filename: "{app}\Runtime\python.exe"; Parameters: "-B -X utf8 ""{app}\Runtime\portable.py"" --installed --host 0.0.0.0 --port 5555 --next-port"; WorkingDir: "{win}"
Name: "{group}\GoMusic instructions"; Filename: "{app}\installed-readme.txt"
