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
& .\Start-Cedar.ps1
