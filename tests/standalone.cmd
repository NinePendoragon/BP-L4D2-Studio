@echo off
setlocal
cd /d "%~dp0.."
set "BP_STUDIO_HOME=%CD%\work\missing-project"
set "BP_UMODEL="
set "PYTHONPATH="
call env.cmd
set "PYTHONDONTWRITEBYTECODE=1"
powershell.exe -NoProfile -STA -ExecutionPolicy Bypass -File studio.ps1 -CheckUI || exit /b 1
powershell.exe -NoProfile -ExecutionPolicy Bypass -Command "$ErrorActionPreference='Stop'; . .\settings.ps1; Import-StudioPaths; $py=Get-StudioPython $env:BP_BLENDER; & .\tests\settings.ps1; & $py tests\verify.py; if ($LASTEXITCODE) {exit 1}; & $py tests\verify_icons.py; if ($LASTEXITCODE) {exit 1}; & $py tests\verify_arms.py; exit $LASTEXITCODE" || exit /b 1
if "%~1"=="" exit /b 0
call build.cmd "%~f1" --role Zoey --quality balanced --voice auto
exit /b %errorlevel%
