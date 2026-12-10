#!/usr/bin/env bash
# Arranca el agente en modo demostración: conectores simulados, datos ficticios y proveedor simulado (un guion
# fijo; no interviene ningún modelo de IA ni sale nada de este equipo). Sirve para enseñar la interfaz.
#
# Uso: bash scripts/demo.sh [PUERTO]        (8000 por omisión). Después abre http://127.0.0.1:PUERTO/ui/
#
# No usa el archivo .env ni el catálogo real: corre desde una carpeta temporal y con su propia base, que se
# borra al terminar. Se detiene con Ctrl+C.
set -euo pipefail

PUERTO="${1:-8000}"
RAIZ="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"

PYTHON="$RAIZ/.venv/bin/python"
[ -x "$PYTHON" ] || PYTHON="$RAIZ/.venv/Scripts/python.exe"
if [ ! -x "$PYTHON" ]; then
  echo "No encuentro el entorno del proyecto (.venv). Instálalo primero con: bash scripts/instalar.sh" >&2
  exit 1
fi

DATOS="$(mktemp -d)"
trap 'rm -rf "$DATOS"' EXIT

export AGENTE_AMBIENTE=local
export AGENTE_PROVEEDOR=simulado
export AGENTE_CONECTOR_KUBERNETES=simulado
export AGENTE_CONECTOR_ORACLE=simulado
export AGENTE_CONECTOR_BITACORAS=simulado
export AGENTE_CATALOGO_APPS="$RAIZ/ejemplos/apps.yaml"
export AGENTE_DATOS_SIMULADOS="$RAIZ/ejemplos/datos_simulados.yaml"
export AGENTE_CASOS_DEMOSTRACION="$RAIZ/evaluacion/casos"
export AGENTE_BD_URL="sqlite:///$DATOS/demo.db"
export AGENTE_INTERFAZ_WEB=true
export AGENTE_API_KEY=""   # en local y sin clave, la interfaz no pide credencial

echo "Modo demostración: todo es ficticio y no se usa ningún modelo de IA."
echo "Abre http://127.0.0.1:$PUERTO/ui/   (Ctrl+C para detener)"

cd "$DATOS"   # fuera del proyecto: así no se carga ningún .env
"$PYTHON" -m uvicorn agente_diagnostico.api.app:crear_app --factory --host 127.0.0.1 --port "$PUERTO"
