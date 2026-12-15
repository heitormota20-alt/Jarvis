# Roda no GitHub Actions (Windows limpo): instala o JarvisSetup.exe como um usuario faria, confere tudo e desinstala.
# Qualquer falha encerra com erro e o Release NAO e publicado.
param([string]$Setup = "instalador\saida\JarvisSetup.exe")

$ErrorActionPreference = "Continue"
$falhas = @()
function Conferir($nome, $ok) {
    if ($ok) { Write-Host "  OK    $nome" -ForegroundColor Green }
    else { Write-Host "  FALHA $nome" -ForegroundColor Red; $script:falhas += $nome }
}

$app = Join-Path $env:LOCALAPPDATA "Programs\Jarvis"
$docs = [Environment]::GetFolderPath("MyDocuments")
$velha = Join-Path $docs "jarvis-voz"

Write-Host "== 1) Simulando uma versao antiga em $velha"
New-Item -ItemType Directory -Force -Path $velha | Out-Null
'{"usuario_nome": "Teste", "setup_ok": true, "tom": "amigo"}' | Out-File (Join-Path $velha "jarvis_config.json") -Encoding utf8
'{"agua": {"meta_ml": 2000}}' | Out-File (Join-Path $velha "jarvis_habitos.json") -Encoding utf8

Write-Host "== 2) Instalando (silencioso, com atalho e cerebro local)"
$env:JARVIS_TESTE_SEM_MODELO = "1"
$log = Join-Path $env:RUNNER_TEMP "setup.log"
$t0 = Get-Date
$p = Start-Process -FilePath $Setup -ArgumentList "/VERYSILENT /SUPPRESSMSGBOXES /NORESTART /TASKS=""atalho,cerebrolocal"" /LOG=""$log""" -Wait -PassThru
Write-Host ("   instalador terminou com codigo {0} em {1:n0} s" -f $p.ExitCode, ((Get-Date) - $t0).TotalSeconds)
Conferir "instalador terminou sem erro" ($p.ExitCode -eq 0)

$py = Join-Path $app ".venv\Scripts\python.exe"
$ilog = Join-Path $app "instalacao_log.txt"
Conferir "pasta do Jarvis criada" (Test-Path $app)
Conferir "Python proprio do Jarvis instalado" (Test-Path $py)
Conferir "preparacao concluida (instalacao_log)" ((Test-Path $ilog) -and ((Get-Content $ilog -Raw) -match "instalacao concluida"))
Conferir "uv.exe e lancador presentes" ((Test-Path (Join-Path $app "uv.exe")) -and (Test-Path (Join-Path $app "Jarvis.vbs")) -and (Test-Path (Join-Path $app "jarvis_silencioso.cmd")))

Write-Host "== 3) Bibliotecas"
& $py -c "import faster_whisper, sounddevice, numpy, spotipy, edge_tts, kokoro_onnx, soundfile, icalendar, recurring_ical_events, pypdf; from PySide6 import QtWidgets; from pycaw.pycaw import AudioUtilities; print('bibliotecas ok')"
Conferir "todas as bibliotecas importam" ($LASTEXITCODE -eq 0)

Write-Host "== 4) Codigo do Jarvis abre sem erro"
$env:QT_QPA_PLATFORM = "offscreen"
Push-Location $app
foreach ($m in @("jarvis_voz", "jarvis_ilha", "jarvis_setup", "jarvis_habitos", "jarvis_teclas", "jarvis_disco", "jarvis_vozstudio", "jarvis_volapp", "jarvis_paineis", "jarvis_barra")) {
    $j = Start-Job -ScriptBlock { param($py, $app, $m) Set-Location $app; $env:QT_QPA_PLATFORM = "offscreen"; & $py -c "import sys; sys.path.insert(0, r'$app'); import $m; print('importou $m')" 2>&1; "SAIDA=$LASTEXITCODE" } -ArgumentList $py, $app, $m
    if (Wait-Job $j -Timeout 180) {
        $saida = Receive-Job $j | Out-String
        Write-Host $saida.Trim()
        Conferir "importa $m" ($saida -match "SAIDA=0")
    } else { Stop-Job $j; Conferir "importa $m (passou de 3 min)" $false }
    Remove-Job $j -Force
}
foreach ($t in @("jarvis_teclas.py", "jarvis_disco.py", "jarvis_vozstudio.py")) {
    & $py $t --autoteste
    Conferir "autoteste $t" ($LASTEXITCODE -eq 0)
}
Pop-Location

Write-Host "== 5) Migracao da versao antiga"
$cfg = Join-Path $app "jarvis_config.json"
Conferir "configuracoes trazidas da versao antiga" ((Test-Path $cfg) -and ((Get-Content $cfg -Raw) -match "Teste"))
Conferir "dados (habitos) trazidos" (Test-Path (Join-Path $app "jarvis_habitos.json"))
if (Test-Path $velha) { Write-Host "  AVISO a pasta antiga ainda existe (a Lixeira do Windows deste servidor pode nao funcionar)" -ForegroundColor Yellow }
else { Write-Host "  OK    pasta antiga foi para a Lixeira" -ForegroundColor Green }

Write-Host "== 6) Atalhos e cerebro local"
Conferir "atalho no Menu Iniciar" (Test-Path (Join-Path ([Environment]::GetFolderPath("Programs")) "Jarvis.lnk"))
Conferir "atalho na Area de Trabalho" (Test-Path (Join-Path ([Environment]::GetFolderPath("Desktop")) "Jarvis.lnk"))
Conferir "Ollama instalado" (Test-Path (Join-Path $env:LOCALAPPDATA "Programs\Ollama\ollama.exe"))

Write-Host "== 7) Desinstalando"
Get-Process -Name "ollama*" -ErrorAction SilentlyContinue | Stop-Process -Force -ErrorAction SilentlyContinue
$unins = Join-Path $app "unins000.exe"
Conferir "desinstalador registrado" (Test-Path $unins)
if (Test-Path $unins) {
    Start-Process -FilePath $unins -ArgumentList "/VERYSILENT /SUPPRESSMSGBOXES /NORESTART" -Wait
    for ($k = 0; $k -lt 30 -and (Test-Path $app); $k++) { Start-Sleep -Seconds 2 }
    Conferir "pasta do Jarvis removida" (-not (Test-Path $app))
    Conferir "atalho do Menu Iniciar removido" (-not (Test-Path (Join-Path ([Environment]::GetFolderPath("Programs")) "Jarvis.lnk")))
}

if ($falhas.Count) {
    Write-Host ""
    Write-Host "== Log do instalador" ; if (Test-Path $log) { Get-Content $log -Tail 80 }
    Write-Host "== Log da preparacao" ; if (Test-Path $ilog) { Get-Content $ilog -Tail 120 }
    Write-Host ""
    Write-Host ("{0} falha(s): {1}" -f $falhas.Count, ($falhas -join "; ")) -ForegroundColor Red
    exit 1
}
Write-Host ""
Write-Host "Tudo certo: o JarvisSetup.exe instalou, abriu o codigo, migrou e desinstalou." -ForegroundColor Green
exit 0
