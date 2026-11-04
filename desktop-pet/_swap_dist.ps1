# Swap desktop-pet dist directory (ASCII-only script body).
# The exe name is Chinese, so it is built by codepoints to avoid any
# encoding problem when PowerShell reads this file.
$ErrorActionPreference = 'Stop'

# U+9CB8 U+9C7C U+60AC U+6D6E U+7403  = the ball's folder/exe name
$cn = 'DSH' + [string]::new([char[]]@(0x9CB8,0x9C7C,0x60AC,0x6D6E,0x7403))

$dist   = 'E:\DSH\profiles\desktop\vendor\dsh-whale-ball\desktop-pet\dist'
$target = Join-Path $dist $cn
$newDir = Join-Path 'E:\DSH_Chat\DSH_Common\whale-ball\desktop-pet\dist_new' $cn
$stamp  = Get-Date -Format 'yyyyMMdd_HHmm'
$oldName = $cn + '_old_' + $stamp
$oldDir  = Join-Path $dist $oldName

if (-not (Test-Path -LiteralPath $newDir)) { throw "new dir missing: $newDir" }

$ok = $false
for ($i = 1; $i -le 20; $i++) {
    Get-Process | Where-Object { $_.Path -like '*dsh-whale-ball*' } |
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
Get-ChildItem -LiteralPath $dist | ForEach-Object { Write-Host ("  entry: " + $_.Name) }
