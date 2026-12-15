# Chamado pelo JarvisSetup.exe depois de copiar os arquivos.
# Baixa o Python 3.13 e as bibliotecas do Jarvis para DENTRO da pasta do Jarvis (nada fica espalhado pelo PC).
param([switch]$Ollama)

$ErrorActionPreference = "Continue"
$app = Split-Path -Parent $MyInvocation.MyCommand.Path
$Host.UI.RawUI.WindowTitle = "Instalando o Jarvis"
$uv = Join-Path $app "uv.exe"
$env:UV_PYTHON_INSTALL_DIR = Join-Path $app "python"
$env:UV_CACHE_DIR = Join-Path $app "cache"
$env:UV_PYTHON_PREFERENCE = "only-managed"
$venv = Join-Path $app ".venv"
$py = Join-Path $venv "Scripts\python.exe"
$log = Join-Path $app "instalacao_log.txt"

function Passo($n, $t) { Write-Host ""; Write-Host " [$n/4] $t" -ForegroundColor Green }
function Falhou($t) {
    Write-Host ""
    Write-Host " Algo deu errado: $t" -ForegroundColor Red
    Write-Host " Detalhes em: $log"
    Write-Host " Verifique a internet e rode o JarvisSetup.exe de novo."
    Read-Host " Enter para fechar"
    exit 1
}

Start-Transcript -Path $log -Force | Out-Null
Write-Host ""
Write-Host "  Instalando o Jarvis. Isso leva alguns minutos e precisa de internet." -ForegroundColor White
Write-Host "  Pode deixar esta janela aberta; ela fecha sozinha no fim."

Passo 1 "Baixando o Python 3.13 (so para o Jarvis)..."
& $uv python install 3.13
if ($LASTEXITCODE -ne 0) { Falhou "nao consegui baixar o Python." }

Passo 2 "Criando o ambiente do Jarvis..."
if (-not (Test-Path $py)) {
    & $uv venv --python 3.13 $venv
    if ($LASTEXITCODE -ne 0) { Falhou "nao consegui criar o ambiente." }
}

Passo 3 "Baixando as bibliotecas (voz, ilha, reconhecimento de fala)..."
& $uv pip install --python $py -r (Join-Path $app "requirements.txt")
if ($LASTEXITCODE -ne 0) { Falhou "nao consegui instalar as bibliotecas." }
if (Get-Command nvidia-smi -ErrorAction SilentlyContinue) {
    Write-Host "   Placa NVIDIA encontrada: instalando a aceleracao de voz (opcional)..."
    & $uv pip install --python $py nvidia-cublas-cu12 nvidia-cudnn-cu12
    if ($LASTEXITCODE -ne 0) { Write-Host "   Nao deu; o Jarvis usa o processador, tudo bem." -ForegroundColor Yellow }
}

Passo 4 "Cerebro local (Ollama + Gemma)"
if ($Ollama) {
    if (-not (Get-Command ollama -ErrorAction SilentlyContinue)) {
        if (Get-Command winget -ErrorAction SilentlyContinue) {
            winget install -e --id Ollama.Ollama --accept-package-agreements --accept-source-agreements
        } else {
            Write-Host "   Sem o winget aqui. Instale o Ollama em https://ollama.com/download" -ForegroundColor Yellow
        }
        $env:Path = [Environment]::GetEnvironmentVariable("Path", "User") + ";" + [Environment]::GetEnvironmentVariable("Path", "Machine")
    }
    $oll = Get-Command ollama -ErrorAction SilentlyContinue
    if (-not $oll) {
        $cand = Join-Path $env:LOCALAPPDATA "Programs\Ollama\ollama.exe"
        if (Test-Path $cand) { $oll = $cand }
    }
    if ($oll) {
        Write-Host "   Baixando o modelo gemma4:e4b (varios GB, uma vez so)..."
        & $oll pull gemma4:e4b
    } else {
        Write-Host "   Ollama nao encontrado; o Jarvis pode usar o Gemini (gratis) ate voce instalar." -ForegroundColor Yellow
    }
} else {
    Write-Host "   Pulado. Na primeira abertura voce escolhe o cerebro (Gemini tem plano gratis)."
}

& $uv cache clean | Out-Null
Stop-Transcript | Out-Null
Write-Host ""
Write-Host "  Pronto! O Jarvis vai abrir com a tela de boas-vindas." -ForegroundColor Green
Start-Sleep -Seconds 3
exit 0
