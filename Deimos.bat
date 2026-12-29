@echo off
rem Deimos en la terminal (CLI)
title Deimos
chcp 65001 >nul
cd /d "%~dp0"
set PYTHONIOENCODING=utf-8
if not exist ".venv\Scripts\python.exe" (
  echo Deimos todavia no esta instalado en este PC. Se abre el instalador.
  call "%~dp0Instalar.bat"
  if not exist ".venv\Scripts\python.exe" exit /b 1
)
".venv\Scripts\python.exe" main.py %*
if errorlevel 1 pause
