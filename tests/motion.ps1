$ErrorActionPreference='Stop'
$forward=$args
. (Join-Path (Split-Path $PSScriptRoot) 'settings.ps1')
Import-StudioPaths
if (!$env:BP_BLENDER -or !$env:L4D2_ROOT) { throw 'Please save the paths in the Studio window first.' }
$python=Get-StudioPython $env:BP_BLENDER
& $python -u (Join-Path $PSScriptRoot 'verify_motion.py') @forward
exit $LASTEXITCODE
