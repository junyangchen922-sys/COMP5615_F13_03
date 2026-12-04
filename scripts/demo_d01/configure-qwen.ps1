$ErrorActionPreference = 'Stop'
$repoRoot = [IO.Path]::GetFullPath((Join-Path $PSScriptRoot '../..'))
$requestConfig = Get-Content -LiteralPath (Join-Path $repoRoot 'scripts/g01b/config.json') -Raw | ConvertFrom-Json

Write-Host ('Qwen model: ' + $requestConfig.model)
Write-Host ('Required API key region: ' + $requestConfig.region)
Write-Host 'Create a key in the matching Model Studio region:'
Write-Host 'https://www.alibabacloud.com/help/en/model-studio/get-api-key'
Write-Host 'The key will be saved in your Windows user environment, not in this repository.'
Write-Host 'Paste your key at the hidden prompt. Press Ctrl+C to cancel.'

$secureKey = Read-Host 'DASHSCOPE_API_KEY' -AsSecureString
$keyPointer = [IntPtr]::Zero
try {
    $keyPointer = [Runtime.InteropServices.Marshal]::SecureStringToBSTR($secureKey)
    $qwenKey = [Runtime.InteropServices.Marshal]::PtrToStringBSTR($keyPointer).Trim()
    if ([string]::IsNullOrWhiteSpace($qwenKey) -or $qwenKey -match '\s') {
        throw 'No key saved: enter a nonempty API key without whitespace.'
    }
    [Environment]::SetEnvironmentVariable('DASHSCOPE_API_KEY', $qwenKey, 'User')
    [Environment]::SetEnvironmentVariable('DASHSCOPE_REGION', $requestConfig.region, 'User')
    Write-Host 'Saved DASHSCOPE_API_KEY and DASHSCOPE_REGION for the current Windows user.'
    Write-Host 'This saves configuration only; the API key has not been authenticated.'
    Write-Host 'Reopen Run-D01-Demo.cmd, update the 3D preview, then click Generate AI illustration.'
    Write-Host 'The app will show the references and its existing account allowance confirmation before sending.'
} finally {
    $qwenKey = $null
    if ($keyPointer -ne [IntPtr]::Zero) {
        [Runtime.InteropServices.Marshal]::ZeroFreeBSTR($keyPointer)
    }
    $secureKey.Dispose()
}
