"""Prueba la conexión a la base Oracle de QA antes de usar el conector real (fase 5 del plan).

``agente-probar-oracle`` entra con la cuenta que entregó TI y no lee ningún dato: abre la sesión, toma la
versión de la base y la cierra. Así comprueba en un solo paso:
- la red (la VPN);
- el servidor, el puerto y el nombre de la base;
- el usuario y la contraseña;
- que la base funcione con el modo Thin de python-oracledb.

No consulta datos ni metadatos, así que no pasa por ``RegistroHerramientas``: ese camino es para las
lecturas de evidencia, que sigue haciendo solo el conector.

Uso::

    agente-probar-oracle --servidor HOST --puerto PUERTO --base NOMBRE --usuario CUENTA

La contraseña se pide al correr el comando y no se ve al escribirla: nunca va en la línea de comandos ni
en un archivo.
- El nombre de la base se prueba primero como nombre de servicio y, si el listener no lo conoce, como SID.
- Ante cualquier otro error no se reintenta: con una contraseña equivocada, cada intento acerca la cuenta
  al bloqueo.

Si conecta, imprime las líneas para ``.env`` sin la contraseña. Termina en 0 si conectó, en 1 si no y en 2
si faltan datos o no está instalado el soporte de Oracle. Lo corre una persona, no Claude Code.
"""

from __future__ import annotations

import argparse
import getpass
import re
import sys
from dataclasses import dataclass
from typing import Any

from agente_diagnostico.herramientas_cli import escapar_caracteres_no_codificables

SIN_CODIGO = "sin código"

# Explicación de los códigos más comunes al conectar por primera vez. El texto original del error no se
# imprime: puede traer nombres internos.
EXPLICACIONES = {
    SIN_CODIGO: "el error no trae un código reconocible",
    "ORA-01017": "usuario o contraseña incorrectos, o la cuenta no existe en esta base",
    "ORA-01045": "la cuenta no tiene permiso para iniciar sesión (CREATE SESSION)",
    "ORA-28000": "la cuenta está bloqueada: pide a TI que la desbloquee",
    "ORA-28001": "la contraseña caducó: pide a TI una nueva",
    "ORA-12514": "el listener no conoce ese nombre de servicio",
    "ORA-12505": "el listener no conoce ese SID",
    "DPY-6000": (
        "el listener rechazó la conexión: la base puede estar detenida o sin capacidad; pide a TI que revise "
        "el listener"
    ),
    "DPY-6001": "el listener no conoce ese nombre de servicio",
    "DPY-6003": "el listener no conoce ese SID",
    "DPY-6005": (
        "no se pudo abrir la conexión: revisa que la VPN esté conectada y que el servidor y el puerto "
        "sean correctos"
    ),
    "DPY-3001": (
        "la base exige el cifrado nativo de Oracle (NNE), que el modo Thin no soporta: hay que pasar el "
        "conector al modo Thick"
    ),
    "DPY-3010": (
        "la base es anterior a la versión 12.1, que el modo Thin no soporta: hay que pasar el conector al "
        "modo Thick"
    ),
    "DPY-3015": (
        "la contraseña de la cuenta usa un formato antiguo que el modo Thin no soporta: pide a TI que la "
        "restablezca"
    ),
}
# Solo con estos códigos se prueba la otra forma del nombre: el listener respondió sin revisar la cuenta.
SERVICIO_DESCONOCIDO = frozenset({"ORA-12514", "DPY-6001"})
SIN_EXPLICACION = "error no previsto: búscalo por su código"

# Forma de un código de Oracle o de python-oracledb. Un código con otra forma no se imprime: oracledb arma
# full_code con lo que hay antes del primer «:» del mensaje del servidor, y sin TCPS cualquiera en medio de la
# red decide ese texto, que podría traer secuencias de escape para la terminal o nombres internos.
_CODIGO = re.compile(r"(?:ORA|DPY|DPI|TNS)-\d{4,5}")
# Tope de la cadena de causas que se recorre, por si alguna vez fuera circular.
MAX_CAUSAS = 10

# Lo que entra en el descriptor de conexión no puede traer paréntesis, espacios ni signos de igual.
_SERVIDOR = re.compile(r"[A-Za-z0-9][A-Za-z0-9.-]*")
_BASE = re.compile(r"[A-Za-z][A-Za-z0-9_.$#]*")
_USUARIO = re.compile(r"[A-Za-z][A-Za-z0-9_$#]*")


@dataclass(frozen=True)
class Intento:
    forma: str  # "nombre de servicio" o "SID"
    dsn: str
    codigo: str | None = None  # None: conectó
    version: str | None = None


def dsn_servicio(servidor: str, puerto: int, base: str) -> str:
    return f"{servidor}:{puerto}/{base}"


def dsn_sid(servidor: str, puerto: int, base: str) -> str:
    return (
        f"(DESCRIPTION=(ADDRESS=(PROTOCOL=TCP)(HOST={servidor})(PORT={puerto}))(CONNECT_DATA=(SID={base})))"
    )


def texto_env(valor: str) -> str:
    """El valor entre comillas simples, como lo lee ``.env`` (python-dotenv): «#» y los espacios quedan tal cual
    y solo «\\» y «'» se escapan. Aun entre comillas, dotenv sustituye ``${VAR}``: los valores que se imprimen
    aquí no lo llevan, porque las validaciones no aceptan «$» seguido de «{»."""
    return "'" + valor.replace("\\", "\\\\").replace("'", "\\'") + "'"


AVISO_CLAVE_ENV = (
    "La contraseña la escribes tú, entre comillas simples. Si lleva una comilla simple, ponla como \\'; si lleva "
    "una diagonal invertida, como \\\\. Si lleva «${», no la pongas en .env (ahí se alteraría): pide ayuda."
)


def _codigo_propio(exc: BaseException) -> str | None:
    detalle = exc.args[0] if exc.args else None
    codigo = getattr(detalle, "full_code", None)
    if isinstance(codigo, str) and _CODIGO.fullmatch(codigo):
        return codigo
    return None


def _codigo(exc: BaseException) -> str:
    """El código válido del error más interno de la cadena.

    En modo Thin, python-oracledb envuelve en DPY-6005 los errores de la primera fase de la conexión (la
    respuesta del listener, la versión de la base, el cifrado) y deja el error original en ``__cause__``. Si
    la causa no trae código, como un error de red, se queda DPY-6005.
    """
    codigo = None
    actual: BaseException | None = exc
    for _ in range(MAX_CAUSAS):
        if actual is None:
            break
        codigo = _codigo_propio(actual) or codigo
        actual = actual.__cause__
    return codigo or SIN_CODIGO


def probar(
    oracledb: Any, *, servidor: str, puerto: int, base: str, usuario: str, clave: str, tiempo_s: float
) -> list[Intento]:
    """Conecta como nombre de servicio y, solo si el listener no lo conoce, como SID. No lee datos."""
    intentos: list[Intento] = []
    formas = (
        ("nombre de servicio", dsn_servicio(servidor, puerto, base)),
        ("SID", dsn_sid(servidor, puerto, base)),
    )
    for forma, dsn in formas:
        try:
            with oracledb.connect(
                user=usuario, password=clave, dsn=dsn, tcp_connect_timeout=tiempo_s
            ) as conexion:
                intentos.append(Intento(forma, dsn, version=str(conexion.version)))
            return intentos
        except oracledb.Error as exc:
            intentos.append(Intento(forma, dsn, codigo=_codigo(exc)))
            if intentos[-1].codigo not in SERVICIO_DESCONOCIDO:
                return intentos
    return intentos


def _problemas(args: argparse.Namespace) -> list[str]:
    problemas = []
    if not _SERVIDOR.fullmatch(args.servidor):
        problemas.append("--servidor: solo letras, números, puntos y guiones")
    if not 1 <= args.puerto <= 65535:
        problemas.append("--puerto: debe estar entre 1 y 65535")
    if not _BASE.fullmatch(args.base):
        problemas.append("--base: empieza con letra; luego letras, números, puntos, _, $ o #")
    if not _USUARIO.fullmatch(args.usuario):
        problemas.append("--usuario: empieza con letra; luego letras, números, _, $ o #")
    if not 1 <= args.tiempo <= 120:
        problemas.append("--tiempo: entre 1 y 120 segundos")
    return problemas


def main(argv: list[str] | None = None) -> int:
    escapar_caracteres_no_codificables()
    parser = argparse.ArgumentParser(
        prog="agente-probar-oracle",
        description="Prueba la conexión a Oracle con la cuenta que entregó TI, sin leer datos",
    )
    parser.add_argument("--servidor", required=True, help="IP o nombre del servidor de la base")
    parser.add_argument("--puerto", required=True, type=int, help="puerto del listener")
    parser.add_argument(
        "--base",
        required=True,
        help="nombre de la base: se prueba como nombre de servicio y, si no, como SID",
    )
    parser.add_argument("--usuario", required=True, help="usuario de Oracle")
    parser.add_argument(
        "--tiempo",
        type=float,
        default=15.0,
        help="segundos de espera para abrir la conexión (15 por omisión)",
    )
    args = parser.parse_args(argv)

    problemas = _problemas(args)
    if problemas:
        for problema in problemas:
            print(problema, file=sys.stderr)
        return 2
    try:
        import oracledb
    except ImportError:
        print('Falta el soporte de Oracle. Instálalo con: uv pip install -e ".[oracle]"', file=sys.stderr)
        return 2

    clave = getpass.getpass("Contraseña de Oracle (no se ve al escribirla): ")
    if not clave:
        print("No se escribió la contraseña; no se intentó conectar.", file=sys.stderr)
        return 2

    intentos = probar(
        oracledb,
        servidor=args.servidor,
        puerto=args.puerto,
        base=args.base,
        usuario=args.usuario,
        clave=clave,
        tiempo_s=args.tiempo,
    )
    for intento in intentos:
        if intento.codigo is not None:
            explicacion = EXPLICACIONES.get(intento.codigo, SIN_EXPLICACION)
            print(f"Como {intento.forma}: {intento.codigo}, {explicacion}.")
    final = intentos[-1]
    if final.codigo is not None:
        print("\nNo se pudo conectar. No se leyó ningún dato.")
        return 1

    print(f"Conexión correcta, con «{args.base}» como {final.forma}. No se leyó ningún dato.")
    print(f"Versión de la base: {final.version}")
    print("\nPara que el agente use esta cuenta, agrega estas líneas al archivo .env del proyecto:\n")
    print("AGENTE_CONECTOR_ORACLE=real")
    print(f"AGENTE_ORACLE_USUARIO={texto_env(args.usuario)}")
    print(f"AGENTE_ORACLE_DSN={texto_env(final.dsn)}")
    print("AGENTE_ORACLE_CLAVE='aquí tu contraseña'")
    print(f"\n{AVISO_CLAVE_ENV}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
