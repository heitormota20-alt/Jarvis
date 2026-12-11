@echo off
set PYTHONIOENCODING=utf-8
set "LOG=%USERPROFILE%\Documents\jarvis-voz\jarvis_log.txt"
echo [%date% %time%] iniciando %* > "%LOG%"
for /f "delims=" %%i in ('py -3.13 -c "import sys,os;print(os.path.dirname(sys.executable))"') do set "PY=%%i"
echo python em: %PY% >> "%LOG%"
set "PATH=%PY%;%PY%\Scripts;%PATH%"
rem traz a versao mais nova do GitHub antes de abrir (sem internet, segue com a que esta na pasta)
py -3.13 "%USERPROFILE%\Documents\jarvis-voz\jarvis_atualizar.py" >> "%LOG%" 2>&1
cd /d "%LOCALAPPDATA%\OpenJarvis\src"
echo pasta: %CD% >> "%LOG%"
rem primeiro tenta com as bibliotecas da placa NVIDIA (voz na GPU); se nao der, abre normal na CPU
py -3.13 -m uv run --with edge-tts --with spotipy --with kokoro-onnx --with PySide6-Essentials --with icalendar --with recurring-ical-events --with pycaw --with nvidia-cublas-cu12 --with nvidia-cudnn-cu12 python -u "%USERPROFILE%\Documents\jarvis-voz\jarvis_voz.py" %* >> "%LOG%" 2>&1
if errorlevel 1 (
  echo [%date% %time%] falhou com GPU, abrindo sem as bibliotecas NVIDIA >> "%LOG%"
  py -3.13 -m uv run --with edge-tts --with spotipy --with kokoro-onnx --with PySide6-Essentials --with icalendar --with recurring-ical-events --with pycaw python -u "%USERPROFILE%\Documents\jarvis-voz\jarvis_voz.py" %* >> "%LOG%" 2>&1
)
echo [%date% %time%] terminou codigo %ERRORLEVEL% >> "%LOG%"
