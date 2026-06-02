param(
  [int]$Port = 8000,
  [string]$HostAddress = "127.0.0.1"
)

$ErrorActionPreference = "Stop"

$ProjectRoot = Split-Path -Parent $MyInvocation.MyCommand.Path
$Python = Join-Path $ProjectRoot ".venv\Scripts\python.exe"
$BaseUrl = "http://$($HostAddress):$Port"

if (-not (Test-Path -LiteralPath $Python)) {
  $PreferredPython = @(
    "$env:APPDATA\uv\python\cpython-3.11-windows-x86_64-none\python.exe",
    "$env:APPDATA\uv\python\cpython-3.11.15-windows-x86_64-none\python.exe"
  ) | Where-Object { Test-Path -LiteralPath $_ } | Select-Object -First 1

  if ($PreferredPython) {
    & $PreferredPython -m venv (Join-Path $ProjectRoot ".venv")
  } else {
    py -3.11 -m venv (Join-Path $ProjectRoot ".venv")
  }
  & $Python -m pip install -r (Join-Path $ProjectRoot "requirements.txt")
}

$processEnv = [Environment]::GetEnvironmentVariables("Process")
if ($processEnv.Contains("Path") -and $processEnv.Contains("PATH")) {
  [Environment]::SetEnvironmentVariable("PATH", $null, "Process")
}

try {
  $health = Invoke-WebRequest -Uri "$BaseUrl/api/health" -UseBasicParsing -TimeoutSec 3
  if ($health.StatusCode -eq 200) {
    Write-Host "Already running: $BaseUrl/"
    exit 0
  }
} catch {
}

$Stamp = Get-Date -Format "yyyyMMdd_HHmmss"
$Stdout = Join-Path $ProjectRoot "server_stdout_$Stamp.log"
$Stderr = Join-Path $ProjectRoot "server_stderr_$Stamp.log"

$Proc = Start-Process `
  -FilePath $Python `
  -ArgumentList @("-m", "uvicorn", "app:app", "--app-dir", "backend", "--host", $HostAddress, "--port", "$Port") `
  -WorkingDirectory $ProjectRoot `
  -WindowStyle Hidden `
  -RedirectStandardOutput $Stdout `
  -RedirectStandardError $Stderr `
  -PassThru

for ($i = 0; $i -lt 20; $i++) {
  Start-Sleep -Seconds 1
  try {
    $health = Invoke-WebRequest -Uri "$BaseUrl/api/health" -UseBasicParsing -TimeoutSec 3
    if ($health.StatusCode -eq 200) {
      Write-Host "Started patent-intelligence server."
      Write-Host "URL: $BaseUrl/"
      Write-Host "PID: $($Proc.Id)"
      exit 0
    }
  } catch {
  }
}

$errorPreview = ""
if (Test-Path -LiteralPath $Stderr) {
  $errorPreview = (Get-Content -LiteralPath $Stderr -ErrorAction SilentlyContinue | Select-Object -First 20) -join " "
}

throw "Server did not become healthy. Stderr: $errorPreview"
