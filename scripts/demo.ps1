# Arranca el agente en modo demostración: conectores simulados, datos ficticios y proveedor simulado (un guion
# fijo; no interviene ningún modelo de IA ni sale nada de este equipo). Sirve para enseñar la interfaz.
#
# Uso: .\scripts\demo.ps1 [PUERTO]        (8000 por omisión). Después abre http://127.0.0.1:PUERTO/ui/
#
# No usa el archivo .env ni el catálogo real: corre desde una carpeta temporal y con su propia base, que se
# borra al terminar. Se detiene con Ctrl+C.
$ErrorActionPreference = "Stop"

$puerto = if ($args.Count -ge 1) { $args[0] } else { "8000" }
$raiz = Split-Path -Parent $PSScriptRoot

$python = Join-Path $raiz ".venv\Scripts\python.exe"
if (-not (Test-Path $python)) { $python = Join-Path $raiz ".venv/bin/python" }
if (-not (Test-Path $python)) {
    Write-Error "No encuentro el entorno del proyecto (.venv). Instálalo primero con: .\scripts\instalar.ps1"
    exit 1
}

$datos = Join-Path ([System.IO.Path]::GetTempPath()) ("agente-demo-" + [System.Guid]::NewGuid().ToString("N").Substring(0, 8))
New-Item -ItemType Directory -Path $datos | Out-Null

$env:AGENTE_AMBIENTE = "local"
$env:AGENTE_PROVEEDOR = "simulado"
$env:AGENTE_CONECTOR_KUBERNETES = "simulado"
$env:AGENTE_CONECTOR_ORACLE = "simulado"
$env:AGENTE_CONECTOR_BITACORAS = "simulado"
$env:AGENTE_CATALOGO_APPS = Join-Path $raiz "ejemplos\apps.yaml"
$env:AGENTE_DATOS_SIMULADOS = Join-Path $raiz "ejemplos\datos_simulados.yaml"
$env:AGENTE_CASOS_DEMOSTRACION = Join-Path $raiz "evaluacion\casos"
$env:AGENTE_BD_URL = "sqlite:///" + (($datos -replace "\\", "/") + "/demo.db")
$env:AGENTE_INTERFAZ_WEB = "true"
$env:AGENTE_API_KEY = ""   # en local y sin clave, la interfaz no pide credencial

Write-Host "Modo demostración: todo es ficticio y no se usa ningún modelo de IA."
Write-Host "Abre http://127.0.0.1:$puerto/ui/   (Ctrl+C para detener)"

$origen = Get-Location
try {
    Set-Location $datos   # fuera del proyecto: así no se carga ningún .env
    & $python -m uvicorn agente_diagnostico.api.app:crear_app --factory --host 127.0.0.1 --port $puerto
}
finally {
    Set-Location $origen
    Remove-Item -Recurse -Force $datos -ErrorAction SilentlyContinue
}
