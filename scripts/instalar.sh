#!/usr/bin/env bash
# Instala el proyecto en Linux, macOS o WSL: entorno virtual, dependencias, pruebas y revisión.
# Uso, desde cualquier carpeta:  bash scripts/instalar.sh
set -euo pipefail
cd "$(dirname "$0")/.."

if ! command -v uv >/dev/null 2>&1; then
  echo "Falta uv. Instálalo con el instalador oficial y vuelve a correr este script:"
  echo "  curl -LsSf https://astral.sh/uv/install.sh | sh"
  exit 1
fi

echo "1/4 Entorno virtual (.venv)"
if [ ! -d .venv ]; then
  uv venv --python ">=3.11" .venv
else
  echo "    Ya existe; se reutiliza."
fi

echo "2/4 Instalando el proyecto y sus herramientas de desarrollo"
VIRTUAL_ENV="$PWD/.venv" uv pip install -e ".[dev]"

echo "3/4 Pruebas"
.venv/bin/python -m pytest -q

echo "4/4 Revisión del código"
.venv/bin/ruff check .

cat <<'FIN'

Listo. Siguientes pasos:
  Abrir en VS Code:  code .
  API local:         AGENTE_API_KEY=demo-local .venv/bin/uvicorn agente_diagnostico.api.app:crear_app --factory
                     y abrir http://127.0.0.1:8000/docs
  Evaluación:        .venv/bin/agente-evaluar evaluacion/casos
FIN
