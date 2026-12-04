param([Parameter(Mandatory=$true)][string]$OutputDirectory)
$ErrorActionPreference = 'Stop'
$projectRoot = (Resolve-Path (Join-Path $PSScriptRoot '../..')).Path
Set-Location -LiteralPath $projectRoot
$destination = [System.IO.Path]::GetFullPath((Join-Path $projectRoot $OutputDirectory))
if (Test-Path -LiteralPath $destination) { throw 'Output already exists; choose a new directory. No historical output is overwritten.' }
New-Item -ItemType Directory -Path $destination | Out-Null
$python = Join-Path $projectRoot '.venv/Scripts/python.exe'
$blender = Join-Path $projectRoot 'output/tools/blender-5.2.1-windows-x64/blender.exe'
$original = Join-Path $projectRoot 'output/pose-phase0/frozen/output/hand-model-candidates/blendswap-hands-rigged/extracted/Hands + armature.blend'
function Invoke-Checked([string]$Executable, [string[]]$Arguments) {
    & $Executable @Arguments
    if ($LASTEXITCODE -ne 0) { throw "Stage failed: $Executable (exit $LASTEXITCODE)" }
}
Copy-Item -LiteralPath 'output/pose-phase1b/config-lock.json' -Destination (Join-Path $destination 'config-lock.json')
foreach ($group in @('scans','actions')) {
    $recipe = if ($group -eq 'scans') {'scan-recipes.json'} else {'action-recipes.json'}
    Invoke-Checked $blender @('-b',$original,'--python','scripts/pose_phase1b/native.py','--',(Join-Path $destination $group),(Join-Path $PSScriptRoot $recipe))
    Invoke-Checked $python @('scripts/pose_phase1b/render_native.py',(Join-Path $destination $group))
}
Invoke-Checked $blender @('-b',(Join-Path $destination 'actions/native-review.blend'),'--python','scripts/native_pose_audit/verify_blender_replay.py','--',(Join-Path $destination 'actions'))
Invoke-Checked $python @('scripts/pose_phase1b/calibrate.py',$destination,(Join-Path $destination 'recalibrated-asset-axes.json'))
# C always uses the locked asset profile. Recalibration is evidence, not tuning.
Invoke-Checked $python @('scripts/pose_phase1b/evaluate.py',$destination)
Invoke-Checked $python @('scripts/native_pose_audit/render_native.py',(Join-Path $destination 'actions'),'right')
Invoke-Checked $python @('scripts/native_pose_audit/contacts.py',$destination,'actions')
Invoke-Checked $python @('scripts/pose_phase1b/contacts.py',$destination)
Invoke-Checked $blender @('-b',$original,'--python','scripts/pose_phase1b/weight_trial.py','--',(Join-Path $destination 'weight-trial-v2'),'scripts/pose_phase1b/weight-trial-recipes.json')
foreach ($side in @('left','right')) { Invoke-Checked $python @('scripts/native_pose_audit/render_native.py',(Join-Path $destination 'weight-trial-v2'),$side) }
Invoke-Checked $blender @('-b','--python','scripts/pose_phase1b/check_weight_topology.py','--',$destination)
Invoke-Checked $python @('scripts/pose_phase1b/verify_weights.py',$destination)
Invoke-Checked $python @('scripts/pose_phase1b/evidence.py',$destination)
Invoke-Checked $python @('scripts/pose_phase1b/verify.py',$destination)
