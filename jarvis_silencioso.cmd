@echo off
rem Abre o Jarvis (chamado pelo Jarvis.vbs, sem janela). Funciona em qualquer pasta.
set PYTHONIOENCODING=utf-8
set "PASTA=%~dp0"
set "LOG=%PASTA%jarvis_log.txt"
echo [%date% %time%] iniciando %* > "%LOG%"

rem Instalacao nova (JarvisSetup.exe): Python e bibliotecas ficam em .venv dentro da pasta do Jarvis
if exist "%PASTA%.venv\Scripts\python.exe" (
  "%PASTA%.venv\Scripts\python.exe" "%PASTA%jarvis_atualizar.py" >> "%LOG%" 2>&1
  "%PASTA%.venv\Scripts\python.exe" -u "%PASTA%jarvis_voz.py" %* >> "%LOG%" 2>&1
  echo [%date% %time%] terminou codigo %ERRORLEVEL% >> "%LOG%"
  exit /b
)

rem Instalacao antiga (Python do sistema + OpenJarvis)
for /f "delims=" %%i in ('py -3.13 -c "import sys,os;print(os.path.dirname(sys.executable))"') do set "PY=%%i"
echo python em: %PY% >> "%LOG%"
set "PATH=%PY%;%PY%\Scripts;%PATH%"
py -3.13 "%PASTA%jarvis_atualizar.py" >> "%LOG%" 2>&1
cd /d "%LOCALAPPDATA%\OpenJarvis\src"
py -3.13 -m uv run --with edge-tts --with spotipy --with kokoro-onnx --with PySide6-Essentials --with icalendar --with recurring-ical-events --with pycaw --with nvidia-cublas-cu12 --with nvidia-cudnn-cu12 python -u "%PASTA%jarvis_voz.py" %* >> "%LOG%" 2>&1
if errorlevel 1 (
  echo [%date% %time%] falhou com GPU, abrindo sem as bibliotecas NVIDIA >> "%LOG%"
  py -3.13 -m uv run --with edge-tts --with spotipy --with kokoro-onnx --with PySide6-Essentials --with icalendar --with recurring-ical-events --with pycaw python -u "%PASTA%jarvis_voz.py" %* >> "%LOG%" 2>&1
)
echo [%date% %time%] terminou codigo %ERRORLEVEL% >> "%LOG%"
