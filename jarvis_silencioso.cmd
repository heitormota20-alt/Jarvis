@echo off
rem Abre o Jarvis (chamado pelo Jarvis.vbs, sem janela). Funciona em qualquer pasta.
set PYTHONIOENCODING=utf-8
set "PASTA=%~dp0"
set "LOG=%PASTA%jarvis_log.txt"
rem guarda o registro da vez anterior: se o Jarvis fechou sozinho, abrir de novo nao apaga o motivo
if exist "%LOG%" copy /y "%LOG%" "%PASTA%jarvis_log_anterior.txt" >nul 2>&1
echo [%date% %time%] iniciando %* > "%LOG%"

rem Instalacao nova (JarvisSetup.exe): Python e bibliotecas ficam em .venv dentro da pasta do Jarvis
if not exist "%PASTA%.venv\Scripts\python.exe" goto antiga
"%PASTA%.venv\Scripts\python.exe" "%PASTA%jarvis_atualizar.py" >> "%LOG%" 2>&1
rem download grande ainda nao terminou (fecharam a tela "Preparando seu espaco"): volta para ela em vez de quebrar
"%PASTA%.venv\Scripts\python.exe" -c "import sys;sys.path.insert(0,r'%PASTA%.');import jarvis_setup as s;sys.exit(0 if s.deps_ok() else 5)" >> "%LOG%" 2>&1
if "%ERRORLEVEL%"=="5" (
  echo [%date% %time%] faltam bibliotecas: abrindo a preparacao >> "%LOG%"
  start "" "%PASTA%.venv\Scripts\pythonw.exe" "%PASTA%jarvis_setup.py" --instalacao
  exit /b
)
rem Jarvis.exe = o mesmo Python com nome e icone do Jarvis (Gerenciador de Tarefas mostra "Jarvis"); criado pelo jarvis_exe.py
set "PYJ=%PASTA%.venv\Scripts\python.exe"
if exist "%PASTA%.venv\Scripts\Jarvis.exe" set "PYJ=%PASTA%.venv\Scripts\Jarvis.exe"
"%PYJ%" -u "%PASTA%jarvis_voz.py" %* >> "%LOG%" 2>&1
set "COD=%ERRORLEVEL%"
echo [%date% %time%] terminou codigo %COD% >> "%LOG%"
rem 0 = fechou normal; 3 = erro ja mostrado na tela.
rem 1 sem erro no log = alguem fechou o Jarvis (Gerenciador de Tarefas, reinicio, atualizacao): nao e erro, nao avisa.
rem 1 com erro do Python no log, ou outro codigo (o Python caindo de repente): avisa, em vez de sumir sem dizer nada
set "AVISAR=1"
if "%COD%"=="0" set "AVISAR=0"
if "%COD%"=="3" set "AVISAR=0"
if "%COD%"=="1" (
  findstr /C:"Traceback" "%LOG%" >nul 2>&1 || set "AVISAR=0"
)
if "%AVISAR%"=="1" powershell -NoProfile -WindowStyle Hidden -Command "Add-Type -AssemblyName PresentationFramework; [void][System.Windows.MessageBox]::Show('O Jarvis encontrou um erro e nao conseguiu abrir. Detalhes em: %PASTA%jarvis_log.txt - mande esse arquivo para o suporte ou reinstale o Jarvis.', 'Jarvis', 'OK', 'Error')"
exit /b

:antiga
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
