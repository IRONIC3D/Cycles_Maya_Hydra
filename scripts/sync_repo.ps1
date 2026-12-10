<#
.SYNOPSIS
    Syncs our Maya 2027 Cycles work between the working build tree and this Git repo.
.PARAMETER ToInstall
    Copy tracked maya/scripts/*.py into install_maya2027/scripts/ instead of the default workspace -> repo direction.
#>
param(
    [switch]$ToInstall
)

$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot

if ($ToInstall) {
    $dst = Join-Path $root "install_maya2027\scripts"
    $dstIcons = Join-Path $root "install_maya2027\icons"
    $dstDesc = Join-Path $root "install_maya2027\renderDesc"
    New-Item -ItemType Directory -Force -Path $dst | Out-Null
    New-Item -ItemType Directory -Force -Path $dstIcons | Out-Null
    New-Item -ItemType Directory -Force -Path $dstDesc | Out-Null
    Copy-Item -Force (Join-Path $root "maya\scripts\*.py") $dst
    if (Test-Path (Join-Path $root "maya\icons\*.png")) {
        Copy-Item -Force (Join-Path $root "maya\icons\*.png") $dstIcons
    }
    if (Test-Path (Join-Path $root "maya\renderDesc\*.xml")) {
        Copy-Item -Force (Join-Path $root "maya\renderDesc\*.xml") $dstDesc
    }
    Write-Host "Synced maya/scripts, icons, renderDesc -> install_maya2027/"
    exit 0
}

# 1. Regenerate clean patch against upstream blender/cycles (src/ only, excluding submodules)
$patchPath = Join-Path $root "patches\cycles_hdcycles_maya2027.patch"
New-Item -ItemType Directory -Force -Path (Split-Path -Parent $patchPath) | Out-Null
$diff = & git -C (Join-Path $root "cycles") diff -- src/
if ($LASTEXITCODE -ne 0) {
    throw "git diff in cycles/ failed."
}
[System.IO.File]::WriteAllText($patchPath, ($diff -join "`n") + "`n", [System.Text.UTF8Encoding]::new($false))

# 2. Sync standalone FindUSDMaya.cmake
New-Item -ItemType Directory -Force -Path (Join-Path $root "cmake") | Out-Null
Copy-Item -Force (Join-Path $root "cycles\src\cmake\Modules\FindUSDMaya.cmake") (Join-Path $root "cmake\FindUSDMaya.cmake")

# 3. Sync Maya scripts, icons & Hydra plugin manifests
New-Item -ItemType Directory -Force -Path (Join-Path $root "maya\scripts") | Out-Null
New-Item -ItemType Directory -Force -Path (Join-Path $root "maya\icons") | Out-Null
New-Item -ItemType Directory -Force -Path (Join-Path $root "maya\renderDesc") | Out-Null
New-Item -ItemType Directory -Force -Path (Join-Path $root "maya\hydra\hdCycles\resources") | Out-Null
Copy-Item -Force (Join-Path $root "install_maya2027\scripts\*.py") (Join-Path $root "maya\scripts\")
if (Test-Path (Join-Path $root "install_maya2027\icons\*.png")) {
    Copy-Item -Force (Join-Path $root "install_maya2027\icons\*.png") (Join-Path $root "maya\icons\")
}
if (Test-Path (Join-Path $root "install_maya2027\renderDesc\*.xml")) {
    Copy-Item -Force (Join-Path $root "install_maya2027\renderDesc\*.xml") (Join-Path $root "maya\renderDesc\")
}
Copy-Item -Force (Join-Path $root "install_maya2027\hydra\plugInfo.json") (Join-Path $root "maya\hydra\plugInfo.json")
Copy-Item -Force (Join-Path $root "install_maya2027\hydra\hdCycles\resources\plugInfo.json") (Join-Path $root "maya\hydra\hdCycles\resources\plugInfo.json")

Write-Host "Repo synced cleanly. Run 'git status' to review changes."
