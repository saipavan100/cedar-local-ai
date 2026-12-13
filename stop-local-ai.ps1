# Stop Local AI stack

Write-Host "Stopping Local AI stack..."

# FastAPI server
$fastapi = Get-Process -Name python -ErrorAction SilentlyContinue
if ($fastapi) {
    Get-Process -Id $fastapi.Id -ErrorAction SilentlyContinue | Where-Object { $_.Path -eq "C:\LocalAI\.venv\Scripts\python.exe" } | Stop-Process -Force
}

# Ollama
$ollama = Get-Process -Name ollama -ErrorAction SilentlyContinue
if ($ollama) { Stop-Process -Id $ollama.Id -Force }

Write-Host "Stopped."