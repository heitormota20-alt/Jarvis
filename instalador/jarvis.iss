; Instalador do Jarvis (Inno Setup 6). Gerado no GitHub Actions: .github/workflows/instalador.yml
; Instala so para o usuario (sem administrador) em %LOCALAPPDATA%\Programs\Jarvis.
; Python, bibliotecas e cache ficam dentro dessa pasta; desinstalar remove tudo.

#ifndef Versao
  #define Versao "0.0.0"
#endif

[Setup]
AppId={{8E5C2B7A-4D1F-4C3E-9A6B-2F7D1E0C9A51}
AppName=Jarvis
AppVersion={#Versao}
AppPublisher=Heitor Mota
AppPublisherURL=https://github.com/heitormota20-alt/Jarvis
AppSupportURL=https://github.com/heitormota20-alt/Jarvis/issues
DefaultDirName={localappdata}\Programs\Jarvis
DisableDirPage=yes
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
OutputDir=saida
OutputBaseFilename=JarvisSetup
SetupIconFile=..\jarvis.ico
UninstallDisplayIcon={app}\jarvis.ico
UninstallDisplayName=Jarvis
WizardStyle=modern
Compression=lzma2
SolidCompression=yes
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0

[Languages]
Name: "pt"; MessagesFile: "compiler:Languages\BrazilianPortuguese.isl"

[Tasks]
Name: "atalho"; Description: "Criar atalho na Área de Trabalho"
Name: "iniciar"; Description: "Abrir o Jarvis junto com o Windows"
Name: "cerebrolocal"; Description: "Instalar o cérebro local (Ollama + Gemma; grátis e privado, baixa vários GB)"; Flags: unchecked

[Files]
Source: "..\jarvis_*.py"; DestDir: "{app}"; Flags: ignoreversion
Source: "..\Jarvis.vbs"; DestDir: "{app}"; Flags: ignoreversion
Source: "..\jarvis_silencioso.cmd"; DestDir: "{app}"; Flags: ignoreversion
Source: "..\jarvis.ico"; DestDir: "{app}"; Flags: ignoreversion
Source: "..\jarvis_icone.png"; DestDir: "{app}"; Flags: ignoreversion
Source: "..\requirements.txt"; DestDir: "{app}"; Flags: ignoreversion
Source: "..\README.md"; DestDir: "{app}"; Flags: ignoreversion
Source: "..\LICENSE"; DestDir: "{app}"; Flags: ignoreversion
Source: "..\jarvis_config.exemplo.json"; DestDir: "{app}"; Flags: ignoreversion
Source: "instalar_dependencias.ps1"; DestDir: "{app}"; Flags: ignoreversion
Source: "uv.exe"; DestDir: "{app}"; Flags: ignoreversion

[Icons]
Name: "{userprograms}\Jarvis"; Filename: "{sys}\wscript.exe"; Parameters: """{app}\Jarvis.vbs"""; WorkingDir: "{app}"; IconFilename: "{app}\jarvis.ico"
Name: "{userdesktop}\Jarvis"; Filename: "{sys}\wscript.exe"; Parameters: """{app}\Jarvis.vbs"""; WorkingDir: "{app}"; IconFilename: "{app}\jarvis.ico"; Tasks: atalho
Name: "{userstartup}\Jarvis"; Filename: "{sys}\wscript.exe"; Parameters: """{app}\Jarvis.vbs"""; WorkingDir: "{app}"; IconFilename: "{app}\jarvis.ico"; Tasks: iniciar

[Run]
Filename: "powershell.exe"; Parameters: "-NoProfile -ExecutionPolicy Bypass -File ""{app}\instalar_dependencias.ps1"" -Ollama"; StatusMsg: "Baixando o Python, as bibliotecas e o cérebro local (alguns minutos)..."; Flags: waituntilterminated; Tasks: cerebrolocal
Filename: "powershell.exe"; Parameters: "-NoProfile -ExecutionPolicy Bypass -File ""{app}\instalar_dependencias.ps1"""; StatusMsg: "Baixando o Python e as bibliotecas (alguns minutos)..."; Flags: waituntilterminated; Tasks: not cerebrolocal
Filename: "{sys}\wscript.exe"; Parameters: """{app}\Jarvis.vbs"""; WorkingDir: "{app}"; Description: "Abrir o Jarvis agora"; Flags: postinstall nowait skipifsilent

[UninstallRun]
Filename: "{app}\.venv\Scripts\python.exe"; Parameters: """{app}\jarvis_voz.py"" --desligar-claude-code"; WorkingDir: "{app}"; Flags: runhidden waituntilterminated skipifdoesntexist; RunOnceId: "TirarClaude"
Filename: "powershell.exe"; Parameters: "-NoProfile -Command ""Get-CimInstance Win32_Process | Where-Object {{ ($_.Name -in @('python.exe','pythonw.exe','wscript.exe','cmd.exe','uv.exe')) -and $_.CommandLine -like '*{app}*' } | ForEach-Object {{ Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }"""; Flags: runhidden waituntilterminated; RunOnceId: "FecharJarvis"
Filename: "schtasks.exe"; Parameters: "/Delete /TN JarvisReiniciar /F"; Flags: runhidden waituntilterminated; RunOnceId: "TirarTarefa"

[UninstallDelete]
Type: filesandordirs; Name: "{app}"

[Code]
// Fecha um Jarvis aberto antes de copiar os arquivos (reinstalar ou atualizar sem erro de arquivo em uso).
function InitializeSetup(): Boolean;
var
  R: Integer;
begin
  Exec('powershell.exe', '-NoProfile -Command "Get-CimInstance Win32_Process | Where-Object { ($_.Name -in @(''python.exe'',''pythonw.exe'',''wscript.exe'',''cmd.exe'')) -and $_.CommandLine -like ''*' +
       ExpandConstant('{localappdata}') + '\Programs\Jarvis*'' } | ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }"',
       '', SW_HIDE, ewWaitUntilTerminated, R);
  Result := True;
end;
