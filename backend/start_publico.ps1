# MacroAnalytics - backend publico desde este PC (tunel rapido de Cloudflare).
#
# Por que desde el PC: la API de BCRPData (tras Imperva) responde 403 a servidores en la
# nube como Render; desde una conexion normal en Peru responde. Ver docs/despliegue.md.
#
# Uso:
#   .\backend\start_publico.ps1 -FrontendOrigin https://macroanalytics.vercel.app
#
# Abre dos ventanas: la API (modo produccion, limites de uso activos) y el tunel. La URL
# publica https://<algo>.trycloudflare.com aparece en la ventana del tunel; cambia en cada
# arranque, asi que hay que copiarla en NEXT_PUBLIC_API_URL de Vercel y redesplegar.
param(
    [string]$FrontendOrigin = "http://localhost:3000",
    [int]$Port = 8000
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

Start-Process powershell -ArgumentList "-NoExit", "-Command", "& '$cloudflared' tunnel --no-autoupdate --url http://127.0.0.1:$Port" -WindowStyle Normal
Write-Host "Tunel arrancando: busca la URL https://...trycloudflare.com en su ventana." -ForegroundColor Cyan
