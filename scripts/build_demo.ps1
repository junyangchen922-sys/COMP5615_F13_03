[CmdletBinding()]
param(
    [switch]$RequireRiggedHandAsset
)

$ErrorActionPreference = "Stop"
$RepoRoot = [IO.Path]::GetFullPath((Join-Path $PSScriptRoot ".."))
$RepoPrefix = $RepoRoot.TrimEnd([IO.Path]::DirectorySeparatorChar) + [IO.Path]::DirectorySeparatorChar
$BuildTarget = [IO.Path]::GetFullPath((Join-Path $RepoRoot "build\FingerspellingAssetGenerator"))
$DistTarget = [IO.Path]::GetFullPath((Join-Path $RepoRoot "dist\FingerspellingAssetGenerator"))
$ZipTarget = [IO.Path]::GetFullPath((Join-Path $RepoRoot "dist\FingerspellingAssetGenerator-Windows-x64.zip"))
$Python = Join-Path $RepoRoot ".venv\Scripts\python.exe"

if (-not (Test-Path -LiteralPath $Python -PathType Leaf)) {
    throw "Create the uv environment before building: $Python"
}

foreach ($Target in @($BuildTarget, $DistTarget, $ZipTarget)) {
    if (-not $Target.StartsWith($RepoPrefix, [StringComparison]::OrdinalIgnoreCase)) {
        throw "Refusing to remove a path outside the repository: $Target"
    }
}

foreach ($Required in @(
    "models\hand_landmarker.task",
    "models\pose_landmarker_full.task",
    "schemas\schema3.0\body.schema.json",
    "schemas\schema3.0\hand.schema.json"
)) {
    $RequiredPath = Join-Path $RepoRoot $Required
    if (-not (Test-Path -LiteralPath $RequiredPath -PathType Leaf)) {
        throw "Required build resource is missing: $RequiredPath"
    }
}

$AssetValidationArguments = @((Join-Path $RepoRoot "scripts\validate_hand_assets.py"))
if ($RequireRiggedHandAsset) {
    $AssetValidationArguments += "--require"
}
& $Python @AssetValidationArguments
if ($LASTEXITCODE -ne 0) {
    throw "Rigged-hand asset validation failed with exit code $LASTEXITCODE"
}

foreach ($Target in @($BuildTarget, $DistTarget, $ZipTarget)) {
    if (Test-Path -LiteralPath $Target) {
        Remove-Item -LiteralPath $Target -Recurse -Force
    }
}

Push-Location $RepoRoot
try {
    & $Python -m PyInstaller --noconfirm --clean `
        --workpath (Join-Path $RepoRoot "build") `
        --distpath (Join-Path $RepoRoot "dist") `
        (Join-Path $RepoRoot "packaging\FingerspellingAssetGenerator.spec")
    if ($LASTEXITCODE -ne 0) {
        throw "PyInstaller failed with exit code $LASTEXITCODE"
    }
} finally {
    Pop-Location
}

$Executable = Join-Path $DistTarget "FingerspellingAssetGenerator.exe"
if (-not (Test-Path -LiteralPath $Executable -PathType Leaf)) {
    throw "PyInstaller did not create the expected executable: $Executable"
}
Compress-Archive -LiteralPath $DistTarget -DestinationPath $ZipTarget -CompressionLevel Optimal
$Bytes = (Get-ChildItem -LiteralPath $DistTarget -Recurse -File | Measure-Object Length -Sum).Sum
Write-Host ("Built {0:N1} MiB: {1}" -f ($Bytes / 1MB), $DistTarget)
Write-Host "ZIP: $ZipTarget"
