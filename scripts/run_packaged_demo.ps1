[CmdletBinding()]
param(
    [switch]$PrepareOnly,
    [string]$CacheRoot = (Join-Path $env:LOCALAPPDATA 'FingerspellingAssetGenerator\packages')
)

$ErrorActionPreference = 'Stop'
$CacheRoot = [IO.Path]::GetFullPath($CacheRoot)
if (-not [Environment]::Is64BitOperatingSystem) {
    throw 'This package requires 64-bit Windows.'
}
$RepoRoot = [IO.Path]::GetFullPath((Join-Path $PSScriptRoot '..'))
$PackageRoot = Join-Path $RepoRoot 'releases\windows-x64'
$Manifest = Get-Content -LiteralPath (Join-Path $PackageRoot 'manifest.json') -Raw | ConvertFrom-Json
if ($Manifest.archive_sha256 -notmatch '^[a-fA-F0-9]{64}$') {
    throw 'Invalid package manifest: SHA256.'
}
$Destination = Join-Path $CacheRoot $Manifest.archive_sha256
$Bundle = Join-Path $Destination 'FingerspellingAssetGenerator'
$Executable = Join-Path $Bundle 'FingerspellingAssetGenerator.exe'
$Ready = Join-Path $Destination 'ready.txt'

if (-not (Test-Path -LiteralPath $Ready -PathType Leaf)) {
    if (Test-Path -LiteralPath $Destination) {
        throw "Incomplete cache at $Destination. Rename this folder and try again."
    }
    New-Item -ItemType Directory -Path $CacheRoot -Force | Out-Null
    $Staging = Join-Path $CacheRoot ('preparing-' + [Guid]::NewGuid().ToString('N'))
    New-Item -ItemType Directory -Path $Staging | Out-Null
    $Archive = Join-Path $Staging 'demo.zip'
    Write-Host 'Preparing Demo for first use. Verifying and extracting the bundled files...'
    $Stream = [IO.File]::Create($Archive)
    try {
        foreach ($Part in $Manifest.parts) {
            if ($Part.name -notmatch '^demo\.zip\.part[0-9]{3}$') {
                throw 'Invalid package part name.'
            }
            $PartPath = Join-Path $PackageRoot $Part.name
            if (-not (Test-Path -LiteralPath $PartPath -PathType Leaf)) {
                throw "Missing $($Part.name). Complete git pull before running the Demo."
            }
            if ((Get-Item -LiteralPath $PartPath).Length -ne $Part.bytes -or
                (Get-FileHash -LiteralPath $PartPath -Algorithm SHA256).Hash -ne $Part.sha256) {
                throw "Package verification failed: $($Part.name). Restore this file from Git."
            }
            $InputStream = [IO.File]::OpenRead($PartPath)
            try { $InputStream.CopyTo($Stream) } finally { $InputStream.Dispose() }
        }
    } finally { $Stream.Dispose() }
    if ((Get-FileHash -LiteralPath $Archive -Algorithm SHA256).Hash -ne $Manifest.archive_sha256) {
        throw 'Combined archive checksum mismatch.'
    }
    Expand-Archive -LiteralPath $Archive -DestinationPath $Staging
    Remove-Item -LiteralPath $Archive
    foreach ($Relative in @(
        'FingerspellingAssetGenerator.exe',
        '_internal\models\hand_landmarker.task',
        '_internal\models\pose_landmarker_full.task',
        '_internal\schemas\schema3.0\body.schema.json',
        '_internal\schemas\schema3.0\hand.schema.json'
    )) {
        if (-not (Test-Path -LiteralPath (Join-Path "$Staging\FingerspellingAssetGenerator" $Relative) -PathType Leaf)) {
            throw "Incomplete extracted package: $Relative"
        }
    }
    Set-Content -LiteralPath (Join-Path $Staging 'ready.txt') -Value $Manifest.archive_sha256 -Encoding ASCII
    $CachePrefix = $CacheRoot.TrimEnd([IO.Path]::DirectorySeparatorChar) + [IO.Path]::DirectorySeparatorChar
    foreach ($Target in @($Staging, $Destination)) {
        if (-not [IO.Path]::GetFullPath($Target).StartsWith($CachePrefix, [StringComparison]::OrdinalIgnoreCase)) {
            throw 'Refusing to move a directory outside the package cache.'
        }
    }
    Move-Item -LiteralPath $Staging -Destination $Destination
}
if (-not (Test-Path -LiteralPath $Executable -PathType Leaf)) {
    throw "Cached executable missing. Rename cache folder $Destination and try again."
}
if ($PrepareOnly) {
    Write-Output $Bundle
} else {
    Start-Process -FilePath $Executable -WorkingDirectory $Bundle
}
