@echo off
title Jarvis
for /f "delims=" %%i in ('py -3.13 -c "import sys,os;print(os.path.dirname(sys.executable))"') do set "PY=%%i"
set "PATH=%PY%;%PY%\Scripts;%PATH%"
py -3.13 "%USERPROFILE%\Documents\jarvis-voz\jarvis_atualizar.py"
cd /d "%LOCALAPPDATA%\OpenJarvis\src"
py -3.13 -m uv run --with edge-tts --with spotipy --with kokoro-onnx --with PySide6-Essentials --with icalendar --with recurring-ical-events --with pycaw --with nvidia-cublas-cu12 --with nvidia-cudnn-cu12 python "%USERPROFILE%\Documents\jarvis-voz\jarvis_voz.py" %*
if errorlevel 1 py -3.13 -m uv run --with edge-tts --with spotipy --with kokoro-onnx --with PySide6-Essentials --with icalendar --with recurring-ical-events --with pycaw python "%USERPROFILE%\Documents\jarvis-voz\jarvis_voz.py" %*
pause
