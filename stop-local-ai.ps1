# Stop only the Cedar server launched by this installation. Ollama may be shared.
$PidPath = Join-Path $PSScriptRoot "data\server.pid"
if (Test-Path $PidPath) {
    $ServerId = [int](Get-Content $PidPath -Raw)
    $Server = Get-Process -Id $ServerId -ErrorAction SilentlyContinue
    if ($Server -and $Server.Path -eq (Join-Path $PSScriptRoot ".venv\Scripts\python.exe")) {
        Stop-Process -Id $ServerId
    }
}
