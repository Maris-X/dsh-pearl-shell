# Pack helper: copy the anim/ assets next to the built exe (ASCII-only file).
# The pet loads its animation frames from <exe dir>\anim, so they must live
# beside the exe, not inside _internal.
#
# Dev-only helper for the author's machine. Override the paths with:
#   $env:PEARL_SHELL_PET   = repo's desktop-pet dir (default: this machine's path)
#   $env:PEARL_SHELL_BUILD = fresh PyInstaller out (default: <desktop-pet>\dist_new)
$ErrorActionPreference = 'Stop'

$cn = 'DSH' + [string]::new([char[]]@(0x73CD,0x73E0,0x8D1D,0x60AC,0x6D6E,0x7403))
$petDir = if ($env:PEARL_SHELL_PET) { $env:PEARL_SHELL_PET } else { 'E:\DSH_Chat\DSH_Common\dsh-shell-floatingball\desktop-pet' }
$buildDir = if ($env:PEARL_SHELL_BUILD) { $env:PEARL_SHELL_BUILD } else { Join-Path $petDir 'dist_new' }
$srcAnim = Join-Path $petDir 'anim'
$dstRoot = Join-Path $buildDir $cn
$dstAnim = Join-Path $dstRoot 'anim'

Write-Host ("source    : " + $petDir)
Write-Host ("build out : " + $dstRoot)

if (-not (Test-Path -LiteralPath $dstRoot)) { throw ("build output missing: " + $dstRoot) }
if (-not (Test-Path -LiteralPath $srcAnim)) { throw ("anim source missing: " + $srcAnim) }

if (Test-Path -LiteralPath $dstAnim) { Remove-Item -LiteralPath $dstAnim -Recurse -Force }
New-Item -ItemType Directory -Path $dstAnim | Out-Null

# Only ship the runtime assets (skip the dev-only check images).
$keep = @('shell_closed.png','layer_back.png','layer_tray.png','layer_pearl.png','meta.json')
foreach ($f in $keep) {
    $src = Join-Path $srcAnim $f
    if (Test-Path -LiteralPath $src) {
        Copy-Item -LiteralPath $src -Destination (Join-Path $dstAnim $f) -Force
        Write-Host ("  anim: " + $f)
    } else {
        Write-Host ("  MISSING: " + $f)
    }
}

# Sequence frames (plan A): copy the whole frames tree recursively.
$framesSrc = Join-Path $srcAnim 'frames'
if (Test-Path -LiteralPath $framesSrc) {
    Copy-Item -LiteralPath $framesSrc -Destination $dstAnim -Recurse -Force
    Write-Host ("  anim/frames copied")
} else {
    Write-Host ("  MISSING: frames")
}

# HD pre-generated frames (Mitchell + local contrast boost, exact physical px).
# Runtime prefers anim/hd over anim/frames when present; missing hd just falls
# back to the old path, so this copy is optional but strongly recommended.
$hdSrc = Join-Path $srcAnim 'hd'
if (Test-Path -LiteralPath $hdSrc) {
    $hdDst = Join-Path $dstAnim 'hd'
    if (Test-Path -LiteralPath $hdDst) { Remove-Item -LiteralPath $hdDst -Recurse -Force }
    Copy-Item -LiteralPath $hdSrc -Destination $hdDst -Recurse -Force
    $n = (Get-ChildItem -LiteralPath $hdDst -Recurse -File -Filter *.png).Count
    Write-Host ("  anim/hd copied (" + $n + " png)")
} else {
    Write-Host ("  anim/hd absent (will fall back to frames)")
}

# Breathing glow layer (v18): 40-frame loop played while the shell is fully open.
# Frame count differs from the 25-frame open/close sequence, so it lives in its
# own directory; the player reads it via _load_breath_set. Absent = no breathing.
$breathSrc = Join-Path $srcAnim 'breath'
if (Test-Path -LiteralPath $breathSrc) {
    $breathDst = Join-Path $dstAnim 'breath'
    if (Test-Path -LiteralPath $breathDst) { Remove-Item -LiteralPath $breathDst -Recurse -Force }
    Copy-Item -LiteralPath $breathSrc -Destination $breathDst -Recurse -Force
    $n = (Get-ChildItem -LiteralPath $breathDst -Recurse -File -Filter *.png).Count
    Write-Host ("  anim/breath copied (" + $n + " png)")
} else {
    Write-Host ("  anim/breath absent (no breathing layer)")
}

# Sparkle sprite (v18 random sparks): a single small PNG drawn at runtime.
# Absent = breathing still works, just no sparks.
$sparkleSrc = Join-Path $srcAnim 'sparkle'
if (Test-Path -LiteralPath $sparkleSrc) {
    $sparkleDst = Join-Path $dstAnim 'sparkle'
    if (Test-Path -LiteralPath $sparkleDst) { Remove-Item -LiteralPath $sparkleDst -Recurse -Force }
    Copy-Item -LiteralPath $sparkleSrc -Destination $sparkleDst -Recurse -Force
    $n = (Get-ChildItem -LiteralPath $sparkleDst -Recurse -File -Filter *.png).Count
    Write-Host ("  anim/sparkle copied (" + $n + " png)")
} else {
    Write-Host ("  anim/sparkle absent (no sparks)")
}
Write-Host ("anim copied to " + $dstAnim)

# Status sounds (2026-11-16): the ball plays WAV files from <exe dir>\sounds,
# so they must be copied next to the exe as well. Only ship the three built-in
# WAVs plus any user-imported ones; skip the runtime volume cache (_cache).
$srcSnd = Join-Path $petDir 'sounds'
$dstSnd = Join-Path $dstRoot 'sounds'
if (Test-Path -LiteralPath $srcSnd) {
    if (Test-Path -LiteralPath $dstSnd) { Remove-Item -LiteralPath $dstSnd -Recurse -Force }
    New-Item -ItemType Directory -Path $dstSnd | Out-Null
    Get-ChildItem -LiteralPath $srcSnd -File -Filter *.wav | ForEach-Object {
        Copy-Item -LiteralPath $_.FullName -Destination (Join-Path $dstSnd $_.Name) -Force
    }
    $customSrc = Join-Path $srcSnd 'custom'
    if (Test-Path -LiteralPath $customSrc) {
        Copy-Item -LiteralPath $customSrc -Destination (Join-Path $dstSnd 'custom') -Recurse -Force
    }
    $n = (Get-ChildItem -LiteralPath $dstSnd -Recurse -File -Filter *.wav).Count
    Write-Host ("sounds copied (" + $n + " wav)")
} else {
    Write-Host ("sounds/ absent (no status sounds)")
}
