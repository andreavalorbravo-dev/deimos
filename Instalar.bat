@echo off
rem Instala Deimos en esta carpeta y crea los accesos directos.
cd /d "%~dp0"
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0instalar.ps1"
pause
