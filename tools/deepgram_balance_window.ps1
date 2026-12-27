$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
$pointer = [IntPtr]::Zero
try {
  Write-Host 'Read-only Deepgram project/balance lookup. No model or audio generation.' -ForegroundColor Cyan
  Write-Host 'Enter your key in this local terminal only. It will not be preserved by this script.' -ForegroundColor Yellow
  $secret = Read-Host 'Deepgram API key (input is hidden)' -AsSecureString
  $pointer = [Runtime.InteropServices.Marshal]::SecureStringToBSTR($secret)
  $key = [Runtime.InteropServices.Marshal]::PtrToStringBSTR($pointer).Trim()
  if ($key.Length -lt 16 -or $key -match '\s') { throw 'Enter a valid Deepgram key only, not context or spaces.' }
  [Runtime.InteropServices.Marshal]::ZeroFreeBSTR($pointer)
  $pointer = [IntPtr]::Zero
  $env:DEEPGRAM_API_KEY = $key
  $env:PYTHONIOENCODING = 'utf-8'
  Push-Location $root
  try {
    $providerArgs = @('--live')
    if ($args.Count -gt 0 -and -not [string]::IsNullOrWhiteSpace([string]$args[0])) {
      $providerArgs += @('--project-id', [string]$args[0])
    }
    & (Join-Path $root 'tools/.venv-tts/Scripts/python.exe') -m tools.deepgram_balance @providerArgs
    $code = $LASTEXITCODE
    if ($code -ne 0) { throw "Balance lookup exited $code. Review its public-safe fields/report." }
  } finally {
    Pop-Location
  }
  Write-Host 'Balance lookup completed without requesting AI/audio generation.' -ForegroundColor Green
} catch {
  Write-Error $_
  if ($null -ne $code) { exit $code }
  exit 1
} finally {
  if ($pointer -ne [IntPtr]::Zero) { [Runtime.InteropServices.Marshal]::ZeroFreeBSTR($pointer) }
  Remove-Item Env:DEEPGRAM_API_KEY -ErrorAction SilentlyContinue
  $secret = $null
  $key = $null
}
