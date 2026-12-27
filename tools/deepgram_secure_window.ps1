$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
$pointer = [IntPtr]::Zero
try {
  Write-Host 'Deepgram live smoke: two API requests (Aura-2 + Nova-3).' -ForegroundColor Cyan
  Write-Host 'Enter your key in this private terminal only. Do not paste it into River Pilot chat.' -ForegroundColor Yellow
  $secret = Read-Host 'Deepgram API key (input is hidden)' -AsSecureString
  $pointer = [Runtime.InteropServices.Marshal]::SecureStringToBSTR($secret)
  $key = [Runtime.InteropServices.Marshal]::PtrToStringBSTR($pointer).Trim()
  if ($key.Length -lt 16 -or $key -match '\s') { throw 'Enter a valid Deepgram API key without surrounding messages/spaces.' }
  [Runtime.InteropServices.Marshal]::ZeroFreeBSTR($pointer)
  $pointer = [IntPtr]::Zero
  $env:DEEPGRAM_API_KEY = $key
  $env:PYTHONIOENCODING = 'utf-8'
  Push-Location $root
  try {
    py -3 -m tools.deepgram_live_once --live
    $code = $LASTEXITCODE
    if ($code -ne 0) { throw "Deepgram smoke exited with status $code; inspect the redacted report." }
  } finally {
    Pop-Location
  }
  Write-Host 'Real Deepgram smoke completed. Credential was not included in reports.' -ForegroundColor Green
} catch {
  Write-Error $_
  exit 1
} finally {
  if ($pointer -ne [IntPtr]::Zero) { [Runtime.InteropServices.Marshal]::ZeroFreeBSTR($pointer) }
  Remove-Item Env:DEEPGRAM_API_KEY -ErrorAction SilentlyContinue
  $secret = $null
  $key = $null
}
