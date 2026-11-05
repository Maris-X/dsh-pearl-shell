# Pack helper: copy the anim/ assets next to the built exe (ASCII-only file).
# The pet loads its animation frames from <exe dir>\anim, so they must live
# beside the exe, not inside _internal.
$ErrorActionPreference = 'Stop'

$cn = 'DSH' + [string]::new([char[]]@(0x9CB8,0x9C7C,0x60AC,0x6D6E,0x7403))
$petDir = 'E:\DSH_Chat\DSH_Common\whale-ball\desktop-pet'
$srcAnim = Join-Path $petDir 'anim'
$dstRoot = Join-Path (Join-Path $petDir 'dist_new') $cn
$dstAnim = Join-Path $dstRoot 'anim'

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
Write-Host ("anim copied to " + $dstAnim)
