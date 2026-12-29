@echo off
rem Cierra el panel web de Deimos, que funciona en segundo plano.
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0web.ps1" -Detener
