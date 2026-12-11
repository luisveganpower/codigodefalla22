#!/usr/bin/env bash
# Deja lista una copia de trabajo nueva (por ejemplo, la que Orca crea para cada agente): entorno virtual
# y dependencias. No corre las pruebas: eso lo hace quien trabaje en la copia.
# Uso, desde cualquier carpeta:  bash scripts/preparar-worktree.sh
# Compatible con bash 3.2 (el de macOS).
set -euo pipefail

# Trabajar siempre desde la raíz de la copia, sin importar desde dónde se llame.
cd "$(dirname "$0")/.."

# uv es obligatorio. Si la terminal no tiene ~/.local/bin en el PATH, se busca ahí también.
if ! command -v uv >/dev/null 2>&1; then
  if [ -x "$HOME/.local/bin/uv" ]; then
    PATH="$HOME/.local/bin:$PATH"
    export PATH
  else
    echo "Falta uv. Instálalo con el instalador oficial y vuelve a correr este script:" >&2
    echo "  curl -LsSf https://astral.sh/uv/install.sh | sh" >&2
    exit 1
  fi
fi

echo "Preparando la copia de trabajo en: $PWD"

echo "1/2 Entorno virtual (.venv)"
if [ ! -x .venv/bin/python ]; then
  uv venv --python ">=3.11" .venv
else
  echo "    Ya existe; se reutiliza."
fi

# bcrypt 5 no publica binario para macOS Intel anterior a la 14 y compilarlo falla; ahí se fija bcrypt<5.
# Se usa una variable de texto y no un arreglo: con «set -u», un arreglo vacío falla en bash 3.2.
restringir_bcrypt="no"
if [ "$(uname -s)" = "Darwin" ] && [ "$(uname -m)" = "x86_64" ]; then
  version_macos="$(sw_vers -productVersion)"
  mayor_macos="${version_macos%%.*}"
  if [ "$mayor_macos" -lt 14 ]; then
    restringir_bcrypt="si"
  fi
fi

echo "2/2 Instalando el proyecto con sus extras (dev, anthropic, oracle, sftp)"
if [ "$restringir_bcrypt" = "si" ]; then
  echo "    macOS Intel anterior a la 14: se agrega la restricción bcrypt<5."
  VIRTUAL_ENV="$PWD/.venv" uv pip install -e ".[dev,anthropic,oracle,sftp]" "bcrypt<5"
else
  VIRTUAL_ENV="$PWD/.venv" uv pip install -e ".[dev,anthropic,oracle,sftp]"
fi

echo "Listo. Para revisar la copia:  .venv/bin/python -m pytest -q  y  .venv/bin/ruff check ."
