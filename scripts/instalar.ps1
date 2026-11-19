# Instala el proyecto en Windows sin WSL: entorno virtual, dependencias, pruebas y revision.
# Uso, en PowerShell dentro de la carpeta del proyecto:
#   powershell -ExecutionPolicy Bypass -File scripts\instalar.ps1
$ErrorActionPreference = "Stop"
Set-Location (Join-Path $PSScriptRoot "..")

function Paso($comando) {
    & $comando[0] $comando[1..($comando.Length - 1)]
    if ($LASTEXITCODE -ne 0) {
        Write-Host "Fallo: $($comando -join ' ')" -ForegroundColor Red
        exit $LASTEXITCODE
    }
}

if (-not (Get-Command uv -ErrorAction SilentlyContinue)) {
    Write-Host "Falta uv. Instalalo con este comando y vuelve a correr el script:"
    Write-Host '  powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"'
    exit 1
}

Write-Host "1/4 Entorno virtual (.venv)"
if (-not (Test-Path ".venv")) {
    Paso @("uv", "venv", "--python", ">=3.11", ".venv")
} else {
    Write-Host "    Ya existe; se reutiliza."
}

Write-Host "2/4 Instalando el proyecto y sus herramientas de desarrollo"
$env:VIRTUAL_ENV = (Resolve-Path ".venv").Path
Paso @("uv", "pip", "install", "-e", ".[dev]")

Write-Host "3/4 Pruebas"
$env:PYTHONUTF8 = "1"
Paso @(".\.venv\Scripts\python.exe", "-m", "pytest", "-q")

Write-Host "4/4 Revision del codigo"
Paso @(".\.venv\Scripts\ruff.exe", "check", ".")

Write-Host ""
Write-Host "Listo. Siguientes pasos:"
Write-Host "  Abrir en VS Code:  code ."
Write-Host "  API local:         `$env:AGENTE_API_KEY='demo-local'; .\.venv\Scripts\uvicorn.exe agente_diagnostico.api.app:crear_app --factory"
Write-Host "                     y abrir http://127.0.0.1:8000/docs"
Write-Host "  Evaluacion:        .\.venv\Scripts\agente-evaluar.exe evaluacion/casos"
