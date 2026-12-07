@echo off
set PYTHONIOENCODING=utf-8
cd /d "%~dp0"
echo [%date% %time%] iniciando %* > jarvis_log.txt
".venv\Scripts\python.exe" -u jarvis_voz.py %* >> jarvis_log.txt 2>&1
echo [%date% %time%] terminou codigo %ERRORLEVEL% >> jarvis_log.txt
