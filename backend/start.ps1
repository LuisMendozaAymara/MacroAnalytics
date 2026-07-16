$ApiPort = 8000
$BackendDir = $PSScriptRoot

function Stop-ListeningPort {
    param([int]$Port)
    $connections = netstat -ano | Select-String (":$Port\s") | Select-String "LISTENING"
    foreach ($line in $connections) {
        $procId = ($line -split '\s+')[-1]
        if ($procId -match '^\d+$' -and $procId -ne '0') {
            Write-Host "Liberando puerto $Port (PID $procId)..." -ForegroundColor Yellow
            taskkill /PID $procId /F /T 2>$null
            Start-Sleep -Seconds 1
        }
    }
}

function Resolve-Python {
    $candidates = @(
        (Join-Path $BackendDir ".venv\Scripts\python.exe"),
        (Join-Path $BackendDir "venv\Scripts\python.exe"),
        (Join-Path (Split-Path $BackendDir -Parent) "env\Scripts\python.exe")
    )
    foreach ($candidate in $candidates) {
        if (Test-Path $candidate) { return $candidate }
    }
    Write-Host "No se detecto entorno virtual; usando python del PATH." -ForegroundColor Yellow
    return "python"
}

Write-Host "MacroAnalytics - Backend" -ForegroundColor Cyan
Set-Location $BackendDir

$python = Resolve-Python
Stop-ListeningPort -Port $ApiPort

Write-Host "Iniciando API en puerto $ApiPort..." -ForegroundColor Green
Write-Host ('  API: http://127.0.0.1:' + $ApiPort) -ForegroundColor Green

& $python -m uvicorn main:app --host 127.0.0.1 --port $ApiPort --reload
