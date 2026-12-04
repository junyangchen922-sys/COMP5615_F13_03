[CmdletBinding()]
param(
    [Parameter(Mandatory = $true)]
    [string]$BundleRoot,
    [string]$ImagePath,
    [string]$ReportDirectory,
    [switch]$Manual
)

$ErrorActionPreference = "Stop"
$Root = [IO.Path]::GetFullPath($BundleRoot)
$Executable = Join-Path $Root "FingerspellingAssetGenerator.exe"
$Internal = Join-Path $Root "_internal"
foreach ($Required in @(
    $Executable,
    (Join-Path $Internal "models\hand_landmarker.task"),
    (Join-Path $Internal "models\pose_landmarker_full.task"),
    (Join-Path $Internal "schemas\schema3.0\body.schema.json"),
    (Join-Path $Internal "schemas\schema3.0\hand.schema.json"),
    (Join-Path $Internal "notices\THIRD_PARTY_NOTICES.txt")
)) {
    if (-not (Test-Path -LiteralPath $Required -PathType Leaf)) {
        throw "Incomplete onedir bundle; missing: $Required"
    }
}

if ($Manual) {
    Start-Process -FilePath $Executable -WorkingDirectory $Root
    Write-Host "Started the Demo. Choose the registered BSL/B image and Generate."
    Write-Host "Edit Joints -> select/drag or enter X/Y/Z -> adjust Depth -> Undo/Reset Joints/Swap Hands -> Save Reviewed Version."
    Write-Host "Open Output Folder must open the reviewed sibling; verify the original three JSON files are unchanged."
    Write-Host "Check shoulder/elbow/wrist and MCP/PIP/fingertip hierarchy, invalid-save prevention, Save/Discard/Cancel prompts, and camera rotation/zoom."
    Write-Host "Record observed clicks and reviewed path in docs/demo/ACCEPTANCE_SAMPLES.md; untested manual items remain pending."
    return
}

$PreviousProbe = $env:FAG_STARTUP_PROBE
$PreviousLog = $env:FAG_STARTUP_PROBE_LOG
$PreviousImage = $env:FAG_STARTUP_PROBE_IMAGE
$PreviousOutput = $env:FAG_STARTUP_PROBE_OUTPUT
$ProbeLog = Join-Path $env:TEMP "FingerspellingAssetGenerator-startup.log"
Remove-Item -LiteralPath $ProbeLog -Force -ErrorAction SilentlyContinue
$env:FAG_STARTUP_PROBE = "1"
$env:FAG_STARTUP_PROBE_LOG = $ProbeLog
if ($ImagePath) {
    if (-not $ReportDirectory) {
        throw "Provide -ReportDirectory when running an image processing probe."
    }
    $env:FAG_STARTUP_PROBE_IMAGE = [IO.Path]::GetFullPath($ImagePath)
    $env:FAG_STARTUP_PROBE_OUTPUT = [IO.Path]::GetFullPath($ReportDirectory)
} else {
    $env:FAG_STARTUP_PROBE_IMAGE = $null
    $env:FAG_STARTUP_PROBE_OUTPUT = $null
}
$Timer = [Diagnostics.Stopwatch]::StartNew()
try {
    $Process = Start-Process -FilePath $Executable -WorkingDirectory $Root -WindowStyle Hidden -PassThru
    if (-not $Process.WaitForExit(30000)) {
        Stop-Process -Id $Process.Id -Force
        $Details = if (Test-Path -LiteralPath $ProbeLog) {
            Get-Content -Raw -LiteralPath $ProbeLog
        } else {
            "No Python startup traceback was produced."
        }
        throw "Startup probe did not finish within 30 seconds.`n$Details"
    }
    if ($Process.ExitCode -ne 0) {
        $Details = if (Test-Path -LiteralPath $ProbeLog) {
            Get-Content -Raw -LiteralPath $ProbeLog
        } else {
            "No Python startup traceback was produced."
        }
        throw "Startup probe exited with code $($Process.ExitCode).`n$Details"
    }
} finally {
    $Timer.Stop()
    $env:FAG_STARTUP_PROBE = $PreviousProbe
    $env:FAG_STARTUP_PROBE_LOG = $PreviousLog
    $env:FAG_STARTUP_PROBE_IMAGE = $PreviousImage
    $env:FAG_STARTUP_PROBE_OUTPUT = $PreviousOutput
}
Write-Host ("Startup probe passed in {0:N2} seconds: {1}" -f $Timer.Elapsed.TotalSeconds, $Executable)
if ($ImagePath) {
    $ReportPath = Join-Path ([IO.Path]::GetFullPath($ReportDirectory)) "probe-report.json"
    $Report = Get-Content -Raw -Encoding UTF8 -LiteralPath $ReportPath | ConvertFrom-Json
    Write-Host "Joint edit saved: $($Report.joint_edit_saved); reviewed strict reload: $($Report.reviewed_strict_reload)"
    Write-Host "Original output unchanged: $($Report.original_output_unchanged)"
    Write-Host "SVG exported: $($Report.svg_exported); Manifest valid: $($Report.manifest_valid); SVG hash valid: $($Report.svg_hash_valid)"
    Write-Host "Reviewed JSON unchanged after SVG: $($Report.reviewed_json_unchanged_after_svg)"
    Write-Host "SVG: $($Report.svg_path)"
    Write-Host "Reviewed output: $($Report.reviewed_output_dir)"
    Write-Host "Report: $ReportPath"
}
