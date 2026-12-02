# MacroAnalytics - backend publico desde este PC (tunel rapido de Cloudflare).
#
# Por que desde el PC: la API de BCRPData (tras Imperva) responde 403 a servidores en la
# nube como Render; desde una conexion normal en Peru responde. Ver docs/despliegue.md.
#
# Uso:
#   .\backend\start_publico.ps1 -FrontendOrigin https://macroanalytics.vercel.app
#
# Abre dos ventanas: la API (modo produccion, limites de uso activos) y el tunel. La URL
# publica https://<algo>.trycloudflare.com cambia en cada arranque; el script la escribe en el
# gist cuyo id se indica con -Gist, la variable MACROANALYTICS_GIST o el archivo
# backend\.tunel_gist (ignorado por git). El frontend la lee de ahi (BACKEND_URL_GIST en Vercel),
# asi que no hace falta redesplegar. Requiere gh con sesion iniciada.
param(
    [string]$FrontendOrigin = "http://localhost:3000",
    [int]$Port = 8000,
    [string]$Gist = $env:MACROANALYTICS_GIST,
    [int]$MetricsPort = 20241
)

$BackendDir = $PSScriptRoot
$Python = @(
    (Join-Path $BackendDir ".venv\Scripts\python.exe"),
    (Join-Path $BackendDir "venv\Scripts\python.exe"),
    (Join-Path (Split-Path $BackendDir -Parent) "env\Scripts\python.exe")
) | Where-Object { Test-Path $_ } | Select-Object -First 1
if (-not $Python) { $Python = "python" }

$cloudflared = (Get-Command cloudflared -ErrorAction SilentlyContinue).Source
if (-not $cloudflared) {
    $cloudflared = "C:\Program Files (x86)\cloudflared\cloudflared.exe"
    if (-not (Test-Path $cloudflared)) {
        Write-Host "Instala cloudflared: winget install --id Cloudflare.cloudflared" -ForegroundColor Red
        exit 1
    }
}

# Configuracion de produccion (los secretos siguen viniendo de backend\.env).
$envBlock = @"
`$env:APP_ENV='production'
`$env:CORS_ORIGINS='$FrontendOrigin'
`$env:RATE_LIMIT_ENABLED='1'
`$env:RATE_LIMIT_IP_HEADER='cf-connecting-ip'
`$env:RATE_LIMIT_QUERY_PER_MIN='6'
`$env:RATE_LIMIT_QUERY_PER_DAY='60'
`$env:RATE_LIMIT_GLOBAL_PER_DAY='600'
# Sin tareas programadas en el servicio publico: la actualizacion de catalogos externos y
# la ingesta de documentos bloquean la API mientras corren. Se lanzan a mano cuando haga falta.
`$env:SOURCES_CATALOG_INTERVAL_HOURS='0'
`$env:DOC_INGEST_INTERVAL_HOURS='0'
`$env:INEI_MICRODATOS='0'
"@

$apiCmd = "$envBlock`nSet-Location '$BackendDir'`n& '$Python' -m uvicorn main:app --host 127.0.0.1 --port $Port"
Start-Process powershell -ArgumentList "-NoExit", "-Command", $apiCmd -WindowStyle Normal
Write-Host "API arrancando en http://127.0.0.1:$Port (CORS: $FrontendOrigin)" -ForegroundColor Cyan

Start-Process powershell -ArgumentList "-NoExit", "-Command", "& '$cloudflared' tunnel --no-autoupdate --metrics 127.0.0.1:$MetricsPort --url http://127.0.0.1:$Port" -WindowStyle Normal
Write-Host "Tunel arrancando..." -ForegroundColor Cyan

$url = $null
for ($i = 0; $i -lt 60 -and -not $url; $i++) {
    Start-Sleep -Seconds 2
    try {
        $info = Invoke-RestMethod "http://127.0.0.1:$MetricsPort/quicktunnel" -TimeoutSec 3
        if ($info.hostname) { $url = "https://$($info.hostname)" }
    } catch { }
}
if (-not $url) {
    Write-Host "No se obtuvo la URL del tunel; revisala en su ventana." -ForegroundColor Red
    exit 1
}
Write-Host "URL publica: $url" -ForegroundColor Green

if (-not $Gist) {
    $archivoGist = Join-Path $BackendDir ".tunel_gist"
    if (Test-Path $archivoGist) { $Gist = (Get-Content $archivoGist -Raw).Trim() }
}
if (-not $Gist) {
    Write-Host "Sin gist configurado: copia la URL en NEXT_PUBLIC_API_URL de Vercel y redespliega." -ForegroundColor Yellow
    exit 0
}

$tmp = Join-Path ([IO.Path]::GetTempPath()) "macroanalytics_tunel"
New-Item -ItemType Directory -Force $tmp | Out-Null
Set-Content -Path (Join-Path $tmp "backend.json") -Value "{`"url`": `"$url`"}" -Encoding ascii
Push-Location $tmp
try {
    gh gist edit $Gist backend.json
    if ($LASTEXITCODE -eq 0) {
        Write-Host "Gist actualizado: la web usara la nueva URL en un par de minutos." -ForegroundColor Green
    } else {
        Write-Host "No se pudo actualizar el gist (revisa gh auth status)." -ForegroundColor Red
    }
} finally {
    Pop-Location
}
