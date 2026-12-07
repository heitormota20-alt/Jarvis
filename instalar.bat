@echo off
chcp 65001 >nul
setlocal
cd /d "%~dp0"
title Instalando o Jarvis
echo.
echo  ==============================
echo    Instalando o Jarvis
echo  ==============================
echo.

set "PYX="
for %%v in (3.13 3.12 3.11) do if not defined PYX (py -%%v -c "import sys" >nul 2>&1 && set "PYX=py -%%v")
if not defined PYX (
  echo Python 3.11 a 3.13 nao encontrado. Vou instalar pelo winget...
  winget install -e --id Python.Python.3.13 --accept-package-agreements --accept-source-agreements
  echo.
  echo Python instalado. FECHE esta janela e abra o instalar.bat de novo.
  pause
  exit /b 0
)
echo Usando: %PYX%

if not exist ".venv\Scripts\python.exe" (
  echo Criando o ambiente do Jarvis...
  %PYX% -m venv .venv
  if errorlevel 1 goto erro
)
echo Instalando as dependencias (a primeira vez demora alguns minutos)...
".venv\Scripts\python.exe" -m pip install --upgrade pip
".venv\Scripts\python.exe" -m pip install -r requirements.txt
if errorlevel 1 goto erro

echo.
set /p OLL=Quer usar o cerebro local (Ollama + Gemma, gratis e privado)? Baixa alguns GB. (S/N): 
if /i "%OLL%"=="S" (
  where ollama >nul 2>&1 || winget install -e --id Ollama.Ollama --accept-package-agreements --accept-source-agreements
  echo Baixando o modelo gemma4:e4b ...
  ollama pull gemma4:e4b
)

echo.
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0criar_atalho.ps1"
echo.
echo  Pronto! Abra o atalho "Jarvis" na area de trabalho.
echo  Na primeira vez ele mostra a tela de configuracao.
pause
exit /b 0

:erro
echo.
echo Algo deu errado na instalacao. Copie a mensagem acima e abra uma issue no GitHub.
pause
exit /b 1
