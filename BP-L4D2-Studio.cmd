@echo off
setlocal
call "%~dp0env.cmd"
set "PYTHONUTF8=1"
set "PYTHONIOENCODING=utf-8"
set "PYTHONDONTWRITEBYTECODE=1"
powershell.exe -NoProfile -STA -ExecutionPolicy Bypass -File "%~dp0studio.ps1"
if errorlevel 1 pause
