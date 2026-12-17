$ErrorActionPreference = "Continue"
$Root = $PSScriptRoot
Set-Location $Root
$Data = Join-Path $Root "data"
New-Item -ItemType Directory -Force -Path $Data | Out-Null
New-Item -ItemType Directory -Force -Path (Join-Path $Root "workspace") | Out-Null
$KeyPath = Join-Path $Data "api_auth_key.txt"
if (!(Test-Path $KeyPath)) {
    $KeyBytes = New-Object byte[] 32
    [Security.Cryptography.RandomNumberGenerator]::Create().GetBytes($KeyBytes)
    [IO.File]::WriteAllText($KeyPath, [Convert]::ToBase64String($KeyBytes))
}
$Log = Join-Path $Data "startup.log"

function Log($Message) {
    Add-Content -Path $Log -Value ("[{0}] {1}" -f (Get-Date -Format "yyyy-MM-dd HH:mm:ss"), $Message)
}

Log "Startup triggered (user: $env:USERNAME)."

$OllamaExe = Join-Path $env:LOCALAPPDATA "Programs\Ollama\ollama.exe"
$Python = Join-Path $Root ".venv\Scripts\python.exe"

# Start Ollama only if its local API is not already responding.
$OllamaReady = $false
try {
    Invoke-RestMethod "http://127.0.0.1:11434/api/tags" -TimeoutSec 3 | Out-Null
    $OllamaReady = $true
} catch {}

if (-not $OllamaReady) {
    if (Test-Path $OllamaExe) {
        Log "Starting Ollama."
        Start-Process -FilePath $OllamaExe -ArgumentList "serve" -WindowStyle Hidden
        for ($i = 0; $i -lt 30; $i++) {
            Start-Sleep -Seconds 2
            try {
                Invoke-RestMethod "http://127.0.0.1:11434/api/tags" -TimeoutSec 3 | Out-Null
                $OllamaReady = $true
                break
            } catch {}
        }
    }
}
if (-not $OllamaReady) {
    Log "WARNING: Ollama API did not become ready. Continuing with API startup."
}

# Do not create a second API process if Cedar is already healthy.
$ApiReady = $false
try {
    $Health = Invoke-RestMethod "http://127.0.0.1:8080/ready" -TimeoutSec 3
    if ($Health.service -eq "cedar") { $ApiReady = $true }
} catch {}

if (-not $ApiReady) {
    $Port = Get-NetTCPConnection -LocalPort 8080 -State Listen -ErrorAction SilentlyContinue
    if ($Port) {
        Log "Port 8080 is occupied but Cedar health check failed. Not killing an unknown process."
        exit 2
    }

    if (!(Test-Path $Python)) {
        Log "ERROR: Python virtual environment is missing."
        exit 3
    }

    Log "Starting Cedar API."
    $Server = Start-Process -PassThru -FilePath $Python `
        -ArgumentList "-m uvicorn api.server:app --host 127.0.0.1 --port 8080" `
        -WorkingDirectory $Root `
        -WindowStyle Hidden `
        -RedirectStandardOutput (Join-Path $Data "server.out.log") `
        -RedirectStandardError (Join-Path $Data "server.err.log")

    if ($Server) { Set-Content (Join-Path $Data "server.pid") $Server.Id }
    for ($i = 0; $i -lt 60; $i++) {
        Start-Sleep -Seconds 2
        try {
            $Health = Invoke-RestMethod "http://127.0.0.1:8080/ready" -TimeoutSec 3
            if ($Health.service -eq "cedar") {
                $ApiReady = $true
                break
            }
        } catch {}
    }
}

if ($ApiReady) {
    Log "Cedar API is healthy."
    # One-time sign-in code (2 min, single use) so the dashboard opens signed in.
    $Bytes = New-Object byte[] 32
    [Security.Cryptography.RandomNumberGenerator]::Create().GetBytes($Bytes)
    $Code = -join ($Bytes | ForEach-Object { $_.ToString("x2") })
    $Expires = [DateTimeOffset]::UtcNow.ToUnixTimeSeconds() + 120
    Set-Content -Path (Join-Path $Data "login_code.json") -Encoding utf8 `
        -Value ('{"code": "' + $Code + '", "expires": ' + $Expires + '}')
    Start-Process ("http://127.0.0.1:8080/auth/open?code=" + $Code)
} else {
    Log "ERROR: Cedar API did not become healthy. Check server.err.log."
    exit 4
}
