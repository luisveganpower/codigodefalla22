"""Comandos de apoyo para preparar el agente.

``agente-catalogo`` revisa el catálogo de aplicaciones antes de usarlo (fase 1 del plan): imprime una
fila por app y marca lo que le falta para que el agente pueda consultarla. ``agente-sincronizar`` (en
``sincronizador.py``) usa la misma forma de encontrar y cargar el catálogo.

Uso::

    agente-catalogo --catalogo ejemplos/apps.yaml      # el catálogo de ejemplo
    agente-catalogo                                    # el de AGENTE_CATALOGO_APPS (variable o .env)
    agente-catalogo --catalogo config/apps.local.yaml  # tiene prioridad sobre la variable

Con el catálogo real lo corre una persona, no Claude Code: la salida lleva los nombres internos de las
apps y las rutas de sus repositorios. En la laptop eso incluye la forma sin ``--catalogo``, porque el
``.env`` apunta al catálogo real.

Termina en 0 si no hay problemas, en 1 si los hay y en 2 si el catálogo no se puede cargar. Solo lee el
catálogo y comprueba si existe la carpeta de cada repositorio: no recorre ni lee su contenido.
"""

from __future__ import annotations

import argparse
import os
import re
import sys
from collections.abc import Sequence
from pathlib import Path

import yaml
from pydantic import ValidationError
from pydantic_core import ErrorDetails
from pydantic_settings import SettingsError

from agente_diagnostico.catalogo import AppCatalogo, Catalogo
from agente_diagnostico.config import Ajustes

SIN_DATO = "—"
COLUMNAS = (
    "nombre",
    "tipo",
    "namespace",
    "bitacoras",
    "repositorio",
    "esquemas",
    "configuraciones",
    "relacionadas",
)

# Los errores de validación más comunes del catálogo y de los ajustes, en español. Las llaves se llenan con
# el contexto del error (por ejemplo, el mínimo permitido). Los demás conservan el texto de pydantic.
_ERRORES_VALIDACION = {
    "missing": "falta este campo",
    "extra_forbidden": "campo no permitido",
    "string_type": "debe ser un texto",
    "list_type": "debe ser una lista",
    "model_type": "debe ser un objeto con campos",
    "dict_type": "debe ser un objeto con campos",
    "path_type": "debe ser una ruta",
    "int_parsing": "debe ser un número entero",
    "float_parsing": "debe ser un número",
    "bool_parsing": "debe ser true o false",
    "greater_than": "debe ser mayor que {gt}",
    "greater_than_equal": "debe ser mayor o igual que {ge}",
    "less_than_equal": "debe ser menor o igual que {le}",
}

# pydantic-settings no entrega el campo como dato: solo viene en el texto del error.
_AJUSTE_ILEGIBLE = re.compile(r'for field "(?P<campo>[^"]+)" from source "(?P<fuente>[^"]+)"')


class CatalogoNoCargado(Exception):
    """El catálogo no se pudo leer o no es válido."""


def explicar_error(error: ErrorDetails) -> str:
    """Un error de validación en una línea: dónde está (``apps[0].tipo``) y qué falla, en español."""
    contexto = error.get("ctx") or {}
    if error["type"] == "value_error":
        texto = str(contexto.get("error", error["msg"]))
    elif error["type"] == "literal_error":
        texto = f"valor no permitido; se espera {contexto.get('expected')}".replace(" or ", " o ")
    elif error["type"] == "string_pattern_mismatch":
        texto = f"no cumple el formato {contexto.get('pattern')}"
    else:
        plantilla = _ERRORES_VALIDACION.get(error["type"])
        try:
            texto = plantilla.format(**contexto) if plantilla else error["msg"]
        except KeyError:  # el contexto no trae el dato que la plantilla espera
            texto = error["msg"]
    lugar = ""
    for parte in error["loc"]:
        if isinstance(parte, int):
            lugar += f"[{parte}]"
        else:
            lugar += f".{parte}" if lugar else str(parte)
    return f"{lugar}: {texto}" if lugar else texto


def _detalle(exc: Exception) -> str:
    if isinstance(exc, ValidationError):
        return "\n".join(f"  - {explicar_error(error)}" for error in exc.errors())
    return f"  - {exc}"


def _detalle_ajustes(exc: ValueError) -> str:
    """Por qué no se pudieron leer los ajustes, en español y sin repetir ningún valor."""
    if isinstance(exc, UnicodeDecodeError):
        return "  - el archivo .env no está guardado en UTF-8"
    if isinstance(exc, SettingsError):
        ilegible = _AJUSTE_ILEGIBLE.search(str(exc))
        variable = f"AGENTE_{ilegible['campo'].upper()}" if ilegible else "una variable AGENTE_*"
        donde = " del .env" if ilegible and "DotEnv" in ilegible["fuente"] else ""
        return f'  - no se pudo interpretar {variable}{donde}: las listas van en JSON, por ejemplo ["a", "b"]'
    return _detalle(exc)


def _motivo(exc: OSError) -> str:
    """Por qué falló una consulta al disco, sin repetir la ruta."""
    if isinstance(exc, PermissionError):
        return "permiso denegado"
    return f"error del sistema: {exc.strerror or type(exc).__name__}"


def cargar_catalogo(ruta: Path) -> Catalogo:
    """Carga el catálogo. Si no se puede, lanza ``CatalogoNoCargado`` con la causa en español."""
    try:
        return Catalogo.cargar(ruta)
    except FileNotFoundError:
        raise CatalogoNoCargado(f"No existe el archivo del catálogo: {ruta}") from None
    except OSError as exc:
        # os.path.isdir no lanza errores: si la ruta tampoco se puede consultar, queda el motivo original.
        causa = "es una carpeta, no un archivo" if os.path.isdir(ruta) else _motivo(exc)
        raise CatalogoNoCargado(f"No se pudo leer el catálogo {ruta}: {causa}") from None
    except UnicodeDecodeError:
        raise CatalogoNoCargado(f"El catálogo {ruta} no está guardado en UTF-8") from None
    except yaml.YAMLError as exc:
        marca = getattr(exc, "problem_mark", None)
        donde = f" (línea {marca.line + 1}, columna {marca.column + 1})" if marca else ""
        causa = getattr(exc, "problem", None) or str(exc)
        pista = "\n  - hay un tabulador donde YAML solo acepta espacios" if "'\\t'" in causa else ""
        raise CatalogoNoCargado(
            f"El catálogo {ruta} no es un YAML válido{donde}:{pista}\n  - detalle del lector YAML: {causa}"
        ) from None
    except ValueError as exc:  # la validación de pydantic y las reglas propias del catálogo
        raise CatalogoNoCargado(f"El catálogo {ruta} no es válido:\n{_detalle(exc)}") from None


def obtener_catalogo(ruta: Path | None) -> tuple[Path, Catalogo]:
    """La ruta absoluta del catálogo y el catálogo: el de ``ruta`` o, sin ella, el de AGENTE_CATALOGO_APPS.

    Lanza ``CatalogoNoCargado`` con la causa en español si los ajustes o el catálogo no sirven.
    """
    if ruta is None:
        try:
            # Ajustes nuevos en cada corrida, no los de obtener_ajustes(): el entorno se lee ahora.
            ruta = Ajustes().catalogo_apps
        except ValueError as exc:
            raise CatalogoNoCargado(
                f"Los ajustes del agente no son válidos (variables AGENTE_* o .env):\n{_detalle_ajustes(exc)}"
            ) from None
    ruta = ruta.resolve()  # la misma forma de ruta que el catálogo usa para los repositorios
    return ruta, cargar_catalogo(ruta)


def _declarado(valor: str | None) -> bool:
    return bool(valor and valor.strip())


def _si_no(valor: bool) -> str:
    return "sí" if valor else "no"


def revisar_repositorio(ruta: Path) -> tuple[str, str | None]:
    """La celda de la columna ``repositorio`` y, si la carpeta no sirve, el problema."""
    try:
        if ruta.is_dir():
            return "sí", None
        return "no", f"el repositorio {'no es una carpeta' if ruta.exists() else 'no existe en disco'}"
    except OSError as exc:  # pathlib solo calla que la ruta no exista; un permiso denegado llega aquí
        return "sin acceso", f"no se puede consultar el repositorio ({_motivo(exc)})"


def fila(app: AppCatalogo) -> tuple[str, ...]:
    """Lo que declara la app, en el orden de ``COLUMNAS``."""
    repositorio = SIN_DATO if app.repositorio is None else revisar_repositorio(app.repositorio)[0]
    return (
        app.nombre,
        app.tipo,
        _si_no(_declarado(app.namespace)),
        _si_no(app.bitacoras is not None),
        repositorio,
        str(len(app.esquemas_oracle)),
        str(len(app.configuraciones)),
        ", ".join(app.relacionadas) or SIN_DATO,
    )


def tabla(filas: Sequence[Sequence[str]]) -> list[str]:
    """Los encabezados y las filas en columnas alineadas."""
    anchos = [max(map(len, columna)) for columna in zip(COLUMNAS, *filas, strict=True)]
    return [
        "  ".join(celda.ljust(ancho) for celda, ancho in zip(celdas, anchos, strict=True)).rstrip()
        for celdas in (COLUMNAS, *filas)
    ]


def revisar(catalogo: Catalogo) -> list[str]:
    """Lo que impide consultar bien cada app, uno por línea y con el nombre de la app."""
    if not catalogo.apps:
        return ["el catálogo no declara ninguna aplicación"]
    problemas: list[str] = []
    for app in catalogo.apps:
        if app.repositorio is not None:
            _, problema = revisar_repositorio(app.repositorio)
            if problema:
                problemas.append(f"{app.nombre}: {problema}: {app.repositorio}")
        if app.tipo == "backend" and not _declarado(app.prefijo_api):
            problemas.append(f"{app.nombre}: es backend y no declara prefijo_api")
        if not _declarado(app.namespace) and app.bitacoras is None:
            problemas.append(
                f"{app.nombre}: no declara namespace ni bitácoras: obtener_logs no tiene de dónde leer"
            )
    return problemas


def escapar_caracteres_no_codificables() -> None:
    """Que un carácter que la salida no puede codificar salga escapado (``\\u0151``) y no tumbe el comando.

    En Windows, con la salida a una tubería o a un archivo, Python escribe en cp1252 con el manejador
    ``surrogateescape``, que no cubre los caracteres que cp1252 no tiene: una ruta con uno de ellos lanzaría
    ``UnicodeEncodeError`` y el comando terminaría en 1, el mismo código que «hay problemas».
    """
    for flujo in (sys.stdout, sys.stderr):
        reconfigurar = getattr(flujo, "reconfigure", None)
        if reconfigurar is not None:
            reconfigurar(errors="backslashreplace")


def main(argv: list[str] | None = None) -> int:
    escapar_caracteres_no_codificables()
    parser = argparse.ArgumentParser(
        prog="agente-catalogo",
        description="Revisa el catálogo de aplicaciones del agente y marca lo que le falta a cada app",
    )
    parser.add_argument(
        "--catalogo",
        type=Path,
        metavar="RUTA",
        help=(
            "Catálogo a revisar. Sin esta opción se usa AGENTE_CATALOGO_APPS (variable o .env, que en la laptop "
            "apunta al catálogo real) y, si no está definida, ejemplos/apps.yaml"
        ),
    )
    args = parser.parse_args(argv)

    try:
        ruta, catalogo = obtener_catalogo(args.catalogo)
    except CatalogoNoCargado as exc:
        print(exc, file=sys.stderr)
        return 2

    print(f"Catálogo: {ruta}\n")
    for linea in tabla([fila(app) for app in catalogo.apps]):
        print(linea)
    problemas = revisar(catalogo)
    if problemas:
        print(f"\nProblemas ({len(problemas)}):")
        for problema in problemas:
            print(f"  - {problema}")
        return 1
    total = len(catalogo.apps)
    print(f"\nSin problemas: {total} {'app revisada' if total == 1 else 'apps revisadas'}.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
