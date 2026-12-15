$ErrorActionPreference = 'Stop'
. (Join-Path (Split-Path $PSScriptRoot) 'settings.ps1')
$script:localPaths = Join-Path (Split-Path $PSScriptRoot) "work\test-$([Guid]::NewGuid()).json"
[void][IO.Directory]::CreateDirectory((Split-Path $script:localPaths))
$original = @{blender=$env:BP_BLENDER; game=$env:L4D2_ROOT; paks=$env:BP_PAK_DIR}
try {
    Save-StudioPaths $original.blender $original.game ''
    if ($env:BP_PAK_DIR) { throw 'Expected model-only setting' }
    $invalid = $false
    try { Save-StudioPaths $original.blender $PSScriptRoot '' } catch { $invalid = $true }
    if (!$invalid) { throw 'Accepted invalid game root' }
    $env:L4D2_ROOT = ''
    Import-StudioPaths
    if ($env:L4D2_ROOT -ne $original.game -or $env:BP_PAK_DIR) { throw 'Invalid setting persisted' }
    $fakePaks = Join-Path $PSScriptRoot "测试 Paks $([Guid]::NewGuid())"
    [void][IO.Directory]::CreateDirectory($fakePaks)
    Save-StudioPaths $original.blender $original.game $fakePaks
    $env:BP_BLENDER = $env:L4D2_ROOT = $env:BP_PAK_DIR = ''
    Import-StudioPaths
    if ($env:BP_BLENDER -ne $original.blender -or $env:L4D2_ROOT -ne $original.game -or
        $env:BP_PAK_DIR -ne $fakePaks -or $env:L4D2_GAME -ne (Join-Path $original.game 'left4dead2')) { throw 'Path mismatch' }
    Write-Output 'Settings OK: Unicode, spaces, invalid SDK root rejected, optional Paks, save and reload.'
} finally {
    Set-StudioPaths $original
    [IO.File]::Delete($script:localPaths)
    if ($fakePaks -and [IO.Directory]::Exists($fakePaks)) { [IO.Directory]::Delete($fakePaks) }
}
