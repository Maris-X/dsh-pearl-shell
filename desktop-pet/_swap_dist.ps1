# Swap desktop-pet dist directory (ASCII-ONLY file: no Chinese anywhere).
# The exe/folder name is Chinese, so it is built from codepoints to avoid
# any encoding problem when PowerShell (GBK default) reads this file.
#
# Dev-only helper for the author's machine. Paths can be overridden:
#   $env:PEARL_SHELL_DIST  = live plugin dist dir   (default: this machine's vendor)
#   $env:PEARL_SHELL_BUILD = fresh PyInstaller out  (default: <repo>\desktop-pet\dist_new)
# -DryRun only prints the resolved paths, changes nothing.
param([switch]$DryRun)

$ErrorActionPreference = 'Stop'

# U+73CD U+73E0 U+8D1D U+60AC U+6D6E U+7403 = the ball's folder/exe name ("DSH" + "pearl shell ball")
$cn = 'DSH' + [string]::new([char[]]@(0x73CD,0x73E0,0x8D1D,0x60AC,0x6D6E,0x7403))

$petDir = $PSScriptRoot
$distDefault = 'E:\DSH\profiles\desktop\vendor\dsh-shell-floatingball\desktop-pet\dist'
$buildDefault = Join-Path $petDir 'dist_new'

$dist   = if ($env:PEARL_SHELL_DIST)  { $env:PEARL_SHELL_DIST }  else { $distDefault }
$build  = if ($env:PEARL_SHELL_BUILD) { $env:PEARL_SHELL_BUILD } else { $buildDefault }
$target = Join-Path $dist $cn
$newDir = Join-Path $build $cn
$stamp  = Get-Date -Format 'yyyyMMdd_HHmm'
$oldName = $cn + '_old_' + $stamp

Write-Host ("live dist : " + $dist)
Write-Host ("new build : " + $newDir)
if ($DryRun) { Write-Host 'dry run: nothing changed'; exit 0 }

if (-not (Test-Path -LiteralPath $newDir)) { throw ("new dir missing: " + $newDir) }

# Back up the local config (ball x/y + per-machine settings) before swapping,
# then restore it afterwards; otherwise the ball jumps back to the default corner.
$cfgName = 'pet-config.json'
$cfgBackup = Join-Path $env:TEMP ('pet-config-' + $stamp + '.json')
$oldCfg = Join-Path $target $cfgName
$hasCfg = $false
if (Test-Path -LiteralPath $oldCfg) {
    Copy-Item -LiteralPath $oldCfg -Destination $cfgBackup -Force
    $hasCfg = $true
    Write-Host ("backed up existing " + $cfgName)
}

# The host respawns the ball ~2s after it exits, so kill + rename must happen
# inside that window; retry a few times.
$ok = $false
for ($i = 1; $i -le 20; $i++) {
    Get-Process | Where-Object { $_.Path -like '*dsh-shell-floatingball*' } |
        ForEach-Object { try { Stop-Process -Id $_.Id -Force } catch {} }
    Start-Sleep -Milliseconds 100
    try {
        Rename-Item -LiteralPath $target -NewName $oldName -ErrorAction Stop
        Write-Host ("[try " + $i + "] old dir renamed to " + $oldName)
        $ok = $true
        break
    } catch {
        Write-Host ("[try " + $i + "] rename failed: " + $_.Exception.Message)
        Start-Sleep -Milliseconds 250
    }
}

if (-not $ok) { throw 'rename failed after 20 tries; nothing changed' }

Move-Item -LiteralPath $newDir -Destination $target
Write-Host ("new dir in place: " + $target)

if ($hasCfg) {
    Copy-Item -LiteralPath $cfgBackup -Destination (Join-Path $target $cfgName) -Force
    Write-Host ("restored " + $cfgName + " (keeps ball position)")
}

Get-ChildItem -LiteralPath $dist | ForEach-Object { Write-Host ("  entry: " + $_.Name) }
