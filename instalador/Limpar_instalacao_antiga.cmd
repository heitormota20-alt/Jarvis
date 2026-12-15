@echo off
rem Abre o limpador (PowerShell) que esta na mesma pasta. Tudo vai para a Lixeira.
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0Limpar_instalacao_antiga.ps1"
