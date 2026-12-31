[Setup]
SetupIconFile=zestbudget.ico
AppId={{7C1E5B2A-9D43-4F6E-A1B8-2E5C9F0D3A71}
AppName=ZestBudget
AppVersion=1.1.4
DefaultDirName={autopf}\ZestBudget
DefaultGroupName=ZestBudget
PrivilegesRequired=lowest
OutputDir=installateur
OutputBaseFilename=ZestBudget-Setup-1.1.4
Compression=lzma2
SolidCompression=yes
UninstallDisplayIcon={app}\zestbudget.ico

[Languages]
Name: "french"; MessagesFile: "compiler:Languages\French.isl"

[Tasks]
Name: "desktopicon"; Description: "Créer un raccourci sur le bureau";

[InstallDelete]
Type: files; Name: "{autodesktop}\ZestBudget.lnk"

[Files]
Source: "zestbudget.ico"; DestDir: "{app}"; Flags: ignoreversion
Source: "dist\ZestBudget\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{group}\ZestBudget"; Filename: "{app}\ZestBudget.exe"; IconFilename: "{app}\zestbudget.ico"; AppUserModelID: "PhilippeLeveque.ZestBudget"
Name: "{autodesktop}\ZestBudget"; Filename: "{app}\ZestBudget.exe"; Tasks: desktopicon; IconFilename: "{app}\zestbudget.ico"; AppUserModelID: "PhilippeLeveque.ZestBudget"

[Run]
Filename: "{app}\ZestBudget.exe"; Description: "Lancer ZestBudget"; Flags: nowait postinstall skipifsilent
