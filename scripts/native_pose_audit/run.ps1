param([Parameter(Mandatory=$true)][string]$OutputRoot)
$ErrorActionPreference = 'Stop'
$AuditRepo = [IO.Path]::GetFullPath((Join-Path $PSScriptRoot '../..'))
$AuditOutput = [IO.Path]::GetFullPath((Join-Path $AuditRepo $OutputRoot))
$AuditAllowed = [IO.Path]::GetFullPath((Join-Path $AuditRepo 'output')) + [IO.Path]::DirectorySeparatorChar
if (-not $AuditOutput.StartsWith($AuditAllowed, [StringComparison]::OrdinalIgnoreCase)) { throw 'Choose a new directory inside the project output folder.' }
if (Test-Path -LiteralPath $AuditOutput) { throw 'Output already exists; refusing to overwrite an audit.' }
$AuditPython = Join-Path $AuditRepo '.venv/Scripts/python.exe'
$AuditBlender = Join-Path $AuditRepo 'output/tools/blender-5.2.1-windows-x64/blender.exe'
$AuditOriginal = Join-Path $AuditRepo 'output/pose-phase0/frozen/output/hand-model-candidates/blendswap-hands-rigged/extracted/Hands + armature.blend'
if ((Get-FileHash -LiteralPath $AuditOriginal -Algorithm SHA256).Hash.ToLower() -ne '6cca25beb3f48460f977f1e47f76612eb87900b64b71cc8b4627d52e54561f40') { throw 'Original Blender source hash differs.' }
New-Item -ItemType Directory -Path $AuditOutput | Out-Null
Push-Location $AuditRepo
try {
    & $AuditBlender --background --factory-startup --disable-autoexec $AuditOriginal --python-exit-code 1 --python scripts/native_pose_audit/inspect_native.py -- $AuditOutput *> (Join-Path $AuditOutput 'inspection.log')
    if ($LASTEXITCODE) { throw 'Native inspection failed.' }
    $AuditCases = @(
        @('sweeps', ''), @('corrected', 'corrected'), @('distributed', 'distributed'),
        @('rigid-control', 'rigid'), @('legacy-native', 'legacy'), @('sign-only', 'sign-only'), @('contact-check', 'contact-check')
    )
    foreach ($AuditCase in $AuditCases) {
        $AuditDest = Join-Path $AuditOutput $AuditCase[0]
        $AuditArgs = @('--background','--factory-startup','--disable-autoexec',$AuditOriginal,'--python-exit-code','1','--python','scripts/native_pose_audit/exercise_native.py','--',$AuditDest)
        if ($AuditCase[1]) { $AuditArgs += (Join-Path $PSScriptRoot ('recipes/' + $AuditCase[1] + '.json')) }
        & $AuditBlender @AuditArgs *> (Join-Path $AuditOutput ($AuditCase[0] + '.log'))
        if ($LASTEXITCODE) { throw ('Native pose evaluation failed: ' + $AuditCase[0]) }
        foreach ($AuditSide in @('right','left')) {
            if ($AuditSide -eq 'left' -and $AuditCase[0] -ne 'corrected') { continue }
            & $AuditPython scripts/native_pose_audit/render_native.py $AuditDest $AuditSide *> (Join-Path $AuditOutput ($AuditCase[0] + '-' + $AuditSide + '-render.log'))
            if ($LASTEXITCODE) { throw ('Native render failed: ' + $AuditCase[0]) }
        }
    }
    & $AuditBlender --background --factory-startup --disable-autoexec (Join-Path $AuditOutput 'corrected/native-review.blend') --python-exit-code 1 --python scripts/native_pose_audit/verify_blender_replay.py -- (Join-Path $AuditOutput 'corrected') *> (Join-Path $AuditOutput 'replay.log')
    if ($LASTEXITCODE) { throw 'Saved Blender pose replay failed.' }
    foreach ($AuditPair in @(@('corrected','comparison-v2'),@('rigid-control','rigid-comparison'))) {
        & $AuditPython scripts/native_pose_audit/compare.py (Join-Path $AuditOutput $AuditPair[0]) (Join-Path $AuditOutput $AuditPair[1]) *> (Join-Path $AuditOutput ($AuditPair[1] + '.log'))
        if ($LASTEXITCODE) { throw ('A/B/C comparison failed: ' + $AuditPair[1]) }
    }
    foreach ($AuditContactGroup in @('corrected','contact-check')) {
        & $AuditPython scripts/native_pose_audit/contacts.py $AuditOutput $AuditContactGroup *> (Join-Path $AuditOutput ($AuditContactGroup + '-contacts.log'))
        if ($LASTEXITCODE) { throw ('Native contact check failed: ' + $AuditContactGroup) }
    }
    & $AuditPython scripts/native_pose_audit/evidence.py $AuditOutput *> (Join-Path $AuditOutput 'evidence.log')
    if ($LASTEXITCODE) { throw 'Evidence boards failed.' }
    & $AuditPython scripts/native_pose_audit/gallery.py $AuditOutput
    if ($LASTEXITCODE) { throw 'Gallery generation failed.' }
    & $AuditPython scripts/pose_phase1/verify.py --output (Join-Path $AuditOutput 'protected-state-verification.json') *> (Join-Path $AuditOutput 'protection.log')
    if ($LASTEXITCODE) { throw 'Protected baseline verification failed.' }
    Write-Output ('Completed independent audit: ' + (Join-Path $AuditOutput 'index.html'))
} finally { Pop-Location }
