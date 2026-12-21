param([switch]$WithRecommendedModel)
$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot
if (!(Test-Path ".venv\Scripts\python.exe")) {
    python -m venv .venv
    if ($LASTEXITCODE) { throw "Install Python 3.12 and retry." }
}
& .\.venv\Scripts\python.exe -m pip install -r requirements.txt
if ($LASTEXITCODE) { throw "Dependency installation failed." }
if ($WithRecommendedModel) {
    ollama pull qwen3:4b-instruct-2507-q4_K_M
    if ($LASTEXITCODE) { throw "Model download failed. Start Ollama and retry." }
}
& .\desktop\build-desktop.cmd
if ($LASTEXITCODE) { throw "Cedar desktop build failed." }
Copy-Item -LiteralPath .\desktop\Cedar.exe -Destination .\Cedar.exe -Force
Write-Host "Setup complete. Double-click Cedar.exe to open Cedar."
