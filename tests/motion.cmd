@echo off
setlocal
cd /d "%~dp0.."
call env.cmd
set "PYTHONUTF8=1"
set "PYTHONDONTWRITEBYTECODE=1"
powershell.exe -NoProfile -ExecutionPolicy Bypass -File tests\motion.ps1 %*
exit /b %errorlevel%
