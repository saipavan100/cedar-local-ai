# Health check for Local AI stack
Write-Host "=== Local AI Health Check ==="

$ollama = Get-Process -Name ollama -ErrorAction SilentlyContinue
if ($ollama) { Write-Host "Ollama: RUNNING (PID $($ollama.Id))" } else { Write-Host "Ollama: NOT RUNNING" }

try {
    $res = & curl.exe -s --max-time 5 http://localhost:11434/api/tags
    if ($res) {
        $models = $res | ConvertFrom-Json
        Write-Host "Ollama API: OK ($($models.models.Count) model(s))"
        $models.models | ForEach-Object { Write-Host "  - $($_.name): $([math]::Round($_.size/1GB,2)) GB" }
    } else { Write-Host "Ollama API: FAIL (no response)" }
} catch { Write-Host "Ollama API: FAIL - $($_.Exception.Message)" }

try {
    $res = & curl.exe -s --max-time 5 http://127.0.0.1:8080/health
    if ($res) { Write-Host "FastAPI: OK - $res" } else { Write-Host "FastAPI: FAIL (no response)" }
} catch { Write-Host "FastAPI: FAIL - $($_.Exception.Message)" }

$c = Get-PSDrive C
Write-Host "Disk C: $([math]::Round($c.Free/1GB,1)) GB free"

$ram = Get-CimInstance Win32_OperatingSystem
Write-Host "RAM: $([math]::Round(($ram.FreePhysicalMemory/1MB),1)) GB free of $([math]::Round(($ram.TotalVisibleMemorySize/1MB),1)) GB total"

Write-Host "=== Done ==="