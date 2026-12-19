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
OutputBaseFilename=JarvisSetup-{#Versao}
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
; o cerebro local agora e escolhido na tela de boas-vindas; esta opcao so vale na instalacao silenciosa (testes)
Name: "cerebrolocal"; Description: "Instalar o cérebro local (Ollama + Gemma)"; Flags: unchecked; Check: WizardSilent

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
#ifdef ConfigTeste
; build de teste (antes de publicar): nao baixa o codigo da main por cima do que esta sendo testado
Source: "{#ConfigTeste}"; DestDir: "{app}"; DestName: "jarvis_config.json"; Flags: onlyifdoesntexist
#endif
Source: "instalar_dependencias.ps1"; DestDir: "{app}"; Flags: ignoreversion
Source: "VERSAO"; DestDir: "{app}"; DestName: ".jarvis_versao_instalador"; Flags: ignoreversion
Source: "fechar_jarvis.ps1"; DestDir: "{app}"; Flags: ignoreversion
Source: "uv.exe"; DestDir: "{app}"; Flags: ignoreversion
Source: "Limpar_instalacao_antiga.ps1"; Flags: dontcopy

[Icons]
Name: "{userprograms}\Jarvis"; Filename: "{sys}\wscript.exe"; Parameters: """{app}\Jarvis.vbs"""; WorkingDir: "{app}"; IconFilename: "{app}\jarvis.ico"
Name: "{userdesktop}\Jarvis"; Filename: "{sys}\wscript.exe"; Parameters: """{app}\Jarvis.vbs"""; WorkingDir: "{app}"; IconFilename: "{app}\jarvis.ico"; Tasks: atalho
Name: "{userstartup}\Jarvis"; Filename: "{sys}\wscript.exe"; Parameters: """{app}\Jarvis.vbs"""; WorkingDir: "{app}"; IconFilename: "{app}\jarvis.ico"; Tasks: iniciar

[Run]
; as telas de boas-vindas abrem pelo [Code] (Preparar), logo depois do Python ficar pronto

[UninstallRun]
Filename: "{app}\.venv\Scripts\python.exe"; Parameters: """{app}\jarvis_voz.py"" --desligar-claude-code"; WorkingDir: "{app}"; Flags: runhidden waituntilterminated skipifdoesntexist; RunOnceId: "TirarClaude"
Filename: "powershell.exe"; Parameters: "-NoProfile -ExecutionPolicy Bypass -File ""{app}\fechar_jarvis.ps1"" -Pasta ""{app}"""; Flags: runhidden waituntilterminated; RunOnceId: "FecharJarvis"
Filename: "schtasks.exe"; Parameters: "/Delete /TN JarvisReiniciar /F"; Flags: runhidden waituntilterminated; RunOnceId: "TirarTarefa"

[UninstallDelete]
Type: filesandordirs; Name: "{app}"

[Messages]
pt.FinishedLabel=Pronto! A tela de boas-vindas do Jarvis abriu: escolha seu nome, rotina, ferramentas, voz e cérebro. Depois ela baixa o resto (voz e reconhecimento de fala).

[Code]
var
  PaginaAntiga: TInputOptionWizardPage;
  Preparado: Boolean;

function PastaAntiga(): String;
begin
  Result := '';
  if DirExists(ExpandConstant('{userdocs}\jarvis-voz')) then
    Result := ExpandConstant('{userdocs}\jarvis-voz')
  else if DirExists(ExpandConstant('{%USERPROFILE}\Documents\jarvis-voz')) then
    Result := ExpandConstant('{%USERPROFILE}\Documents\jarvis-voz');
end;

function TemAntiga(): Boolean;
begin
  Result := (PastaAntiga() <> '') or DirExists(ExpandConstant('{localappdata}\OpenJarvis'));
end;

function PreparoOk(): Boolean;
begin
  Result := Preparado;
end;

// Fecha um Jarvis aberto antes de copiar os arquivos (reinstalar ou atualizar sem erro de arquivo em uso).
function InitializeSetup(): Boolean;
var
  R: Integer;
begin
  Exec('powershell.exe', '-NoProfile -Command "Get-CimInstance Win32_Process | Where-Object { ($_.Name -in @(''Jarvis.exe'',''python.exe'',''pythonw.exe'',''wscript.exe'',''cmd.exe'')) -and $_.CommandLine -like ''*' +
       ExpandConstant('{localappdata}') + '\Programs\Jarvis*'' } | ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }"',
       '', SW_HIDE, ewWaitUntilTerminated, R);
  Preparado := False;
  Result := True;
end;

procedure InitializeWizard();
begin
  PaginaAntiga := CreateInputOptionPage(wpSelectTasks,
    'Encontrei uma versão antiga do Jarvis',
    'Ela está em Documentos\jarvis-voz e não pode ficar junto com a nova.',
    'O que você prefere? A versão antiga vai para a Lixeira (dá para restaurar de lá).',
    True, False);
  PaginaAntiga.Add('Trazer minhas configurações (nome, chaves, hábitos, rotinas e voz) e remover a versão antiga  (recomendado)');
  PaginaAntiga.Add('Começar do zero e remover a versão antiga');
  PaginaAntiga.Add('Não mexer na versão antiga (os dois Jarvis podem abrir juntos)');
  PaginaAntiga.SelectedValueIndex := 0;
end;

function ShouldSkipPage(PageID: Integer): Boolean;
begin
  Result := (PageID = PaginaAntiga.ID) and not TemAntiga();
end;

procedure TirarAntiga();
var
  R: Integer;
  Params: String;
begin
  if (not TemAntiga()) or (PaginaAntiga.SelectedValueIndex = 2) then
    Exit;
  WizardForm.StatusLabel.Caption := 'Removendo a versão antiga do Jarvis (vai para a Lixeira)...';
  ExtractTemporaryFile('Limpar_instalacao_antiga.ps1');
  Params := '-NoProfile -ExecutionPolicy Bypass -File "' + ExpandConstant('{tmp}\Limpar_instalacao_antiga.ps1') + '" -Automatico -SoJarvis';
  if PaginaAntiga.SelectedValueIndex = 0 then
    Params := Params + ' -LevarPara "' + ExpandConstant('{app}') + '"';
  Exec('powershell.exe', Params, ExpandConstant('{tmp}'), SW_HIDE, ewWaitUntilTerminated, R);
  Log('limpeza da versao antiga: codigo ' + IntToStr(R));
end;

procedure Preparar();
var
  R: Integer;
  Params: String;
begin
  WizardForm.StatusLabel.Caption := 'Preparando o Jarvis: acompanhe na janela verde...';
  WizardForm.ProgressGauge.Style := npbstMarquee;
  Params := '-NoProfile -ExecutionPolicy Bypass -STA -WindowStyle Hidden -File "' + ExpandConstant('{app}\instalar_dependencias.ps1') + '"';
  if WizardSilent() then
  begin
    Params := Params + ' -Silencioso';
    if WizardIsTaskSelected('cerebrolocal') then
      Params := Params + ' -Ollama';
  end
  else
    Params := Params + ' -SoBase';     // so o Python e a tela; o resto baixa depois das escolhas
  if Exec('powershell.exe', Params, ExpandConstant('{app}'), SW_HIDE, ewWaitUntilTerminated, R) and (R = 0) then
  begin
    Preparado := True;
    // abre as telas de boas-vindas (nome, rotina, ferramentas, voz, cerebro) ANTES do download grande
    if not WizardSilent() then
      Exec(ExpandConstant('{app}\.venv\Scripts\pythonw.exe'), '"' + ExpandConstant('{app}\jarvis_setup.py') + '" --instalacao',
           ExpandConstant('{app}'), SW_SHOWNORMAL, ewNoWait, R);
  end
  else
    SuppressibleMsgBox('A preparação do Jarvis não terminou (internet instável ou instalação cancelada).' + #13#10#13#10 +
           'Abra o JarvisSetup.exe de novo quando quiser: ele continua de onde parou.', mbError, MB_OK, IDOK);
  WizardForm.ProgressGauge.Style := npbstNormal;
end;

procedure CurStepChanged(CurStep: TSetupStep);
begin
  if CurStep = ssInstall then
    TirarAntiga()
  else if CurStep = ssPostInstall then
    Preparar();
end;
