$ErrorActionPreference = 'Stop'
$repoRoot = [IO.Path]::GetFullPath((Join-Path $PSScriptRoot '../..'))
$configPath = if ($env:D01_CONFIG) { $env:D01_CONFIG } else { Join-Path $repoRoot '.d01.local.json' }
$demoConfig = if (Test-Path -LiteralPath $configPath) { Get-Content -LiteralPath $configPath -Raw | ConvertFrom-Json } else { $null }
$pythonPath = if ($env:D01_PYTHON) { $env:D01_PYTHON } elseif ($demoConfig.python) { $demoConfig.python } else { Join-Path $repoRoot '.venv/Scripts/python.exe' }
if (-not (Test-Path -LiteralPath $pythonPath -PathType Leaf)) { throw 'Python environment missing. Set D01_PYTHON or python in .d01.local.json; see docs/demo/D01_DEMO_INTEGRATION.md.' }
$env:PYTHONPATH = "$repoRoot;$repoRoot/src;$repoRoot/scripts;$repoRoot/fingerspelling-asset-generator/src;$repoRoot/schema3.0viewer/src"
$env:PYTHONDONTWRITEBYTECODE = '1'
& $pythonPath -m scripts.demo_d01.app
exit $LASTEXITCODE
