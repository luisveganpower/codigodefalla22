"""Prueba la conexión al servidor de bitácoras y registra su llave, antes de usar el conector real (fase 3).

``agente-probar-bitacoras`` entra por SFTP con la cuenta que entregó TI y comprueba en un solo paso:
- la red (la VPN y la ruta hasta el servidor);
- la identidad del servidor (su llave);
- el usuario y la contraseña;
- que la cuenta pueda listar la carpeta de bitácoras.

La primera vez, el servidor no está en el archivo de llaves conocidas del agente: el comando muestra la huella de
su llave y pide confirmarla. Compárala con la que te dé TI o con la que mostró MobaXterm la primera vez que
entraste. Solo si escribes «si» la registra; desde entonces el agente rechaza un servidor con otra llave. La
contraseña se pide después de confirmar la llave, así que nunca se envía a un servidor sin verificar. Si la llave
cambió, no se conecta y lo avisa.

Solo lista la carpeta (nombres, tamaños y fechas): no lee el contenido de ningún archivo, no escribe en el
servidor y no ejecuta comandos. No pasa por ``RegistroHerramientas`` porque no es una lectura de evidencia: lo
corre una persona y lo que muestra no va al modelo ni a la base. Los nombres son datos de QA: no los pegues en un
chat de IA sin la autorización.

Si la carpeta es un enlace simbólico, o está dentro de uno, muestra su ruta real: el agente no sigue enlaces, así
que en el catálogo va esa ruta. También avisa cuántos nombres ignorará el agente (con espacios, comillas u otros
caracteres que no acepta) y si la carpeta pasa del tope de entradas.

Uso::

    agente-probar-bitacoras --servidor HOST --usuario CUENTA --carpeta /ruta/de/las/bitacoras

Termina en 0 si conectó y listó la carpeta, en 1 si no y en 2 si faltan datos o no está instalado el soporte de
SFTP. Lo corre una persona, no Claude Code.
"""

from __future__ import annotations

import argparse
import getpass
import re
import stat
import sys
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from agente_diagnostico.catalogo import validar_carpeta_bitacoras
from agente_diagnostico.conectores import bitacoras as modulo_bitacoras
from agente_diagnostico.conectores.bitacoras import nombre_valido
from agente_diagnostico.conectores.bitacoras_sftp import (
    CapturarLlave,
    LlaveNueva,
    abrir_sftp,
    conectar,
    explicar_error,
    huella,
    nombre_en_hosts,
)
from agente_diagnostico.config import RUTA_HOSTS_CONOCIDOS
from agente_diagnostico.herramientas_cli import escapar_caracteres_no_codificables
from agente_diagnostico.probar_oracle import AVISO_CLAVE_ENV, texto_env

MAX_MOSTRADAS = 10
CONFIRMACIONES = frozenset({"si", "sí"})
_SERVIDOR = re.compile(r"[A-Za-z0-9][A-Za-z0-9.-]*")
# También cuentas de dominio: usuario@dominio o DOMINIO\usuario, comunes en servidores unidos al directorio.
_USUARIO = re.compile(r"[A-Za-z0-9_][A-Za-z0-9._@\\-]{0,255}")


def legible(cantidad: int) -> str:
    """``1536`` -> ``1.5 KB``."""
    if cantidad < 1024:
        return f"{cantidad} bytes"
    valor = cantidad / 1024
    for unidad in ("KB", "MB", "GB"):
        if valor < 1024:
            return f"{valor:.1f} {unidad}"
        valor /= 1024
    return f"{valor:.1f} TB"


def _visible(nombre: object) -> str:
    """El nombre sin caracteres de control, que podrían alterar la terminal."""
    return "".join(c if c.isprintable() else "?" for c in str(nombre))


def _fecha(segundos: object) -> str:
    try:
        return datetime.fromtimestamp(float(segundos or 0), tz=UTC).strftime("%Y-%m-%d %H:%M UTC")
    except (OverflowError, OSError, ValueError):
        return "fecha desconocida"


def _problemas(args: argparse.Namespace) -> list[str]:
    problemas = []
    if not _SERVIDOR.fullmatch(args.servidor):
        problemas.append("--servidor: solo letras, números, puntos y guiones")
    if not 1 <= args.puerto <= 65535:
        problemas.append("--puerto: debe estar entre 1 y 65535")
    if not _USUARIO.fullmatch(args.usuario):
        problemas.append(
            "--usuario: letras, números, «.», «_», «-», «@» o «\\»; no empieza con «.», «-», «@» ni «\\»"
        )
    try:
        args.carpeta = validar_carpeta_bitacoras(args.carpeta)
    except ValueError as exc:
        problemas.append(f"--carpeta: {exc}")
    if not 1 <= args.tiempo <= 120:
        problemas.append("--tiempo: entre 1 y 120 segundos")
    return problemas


def registrar_llave(paramiko: Any, args: argparse.Namespace, ruta_hosts: Path) -> bool:
    """Muestra la huella de la llave del servidor y la registra si la persona la confirma. Sin contraseña."""
    nombre = nombre_en_hosts(args.servidor, args.puerto)
    try:
        cliente = conectar(
            paramiko,
            servidor=args.servidor,
            puerto=args.puerto,
            usuario=args.usuario,
            clave=None,
            hosts_conocidos=ruta_hosts,
            politica=CapturarLlave(),
            tiempo_s=args.tiempo,
            exigir_registrado=False,
        )
    except LlaveNueva as nueva:
        llave = nueva.llave
    except Exception as exc:
        print(f"No se pudo conectar: {explicar_error(paramiko, exc)}.")
        return False
    else:  # alguien registró la llave mientras tanto: no hay nada que confirmar
        cliente.close()
        return True

    print(f"El servidor {nombre} no está registrado en {ruta_hosts}.")
    print(f"Su llave es {_visible(llave.get_name())} con huella {huella(llave)}")
    print("Compárala con la que te dé TI o con la que mostró MobaXterm la primera vez que entraste.")
    try:
        respuesta = input("¿Coincide? Escribe «si» para registrarla: ").strip().lower()
    except EOFError:
        respuesta = ""
    if respuesta not in CONFIRMACIONES:
        print("No se registró la llave ni se envió la contraseña.")
        return False
    llaves = paramiko.HostKeys()
    if ruta_hosts.is_file():
        llaves.load(str(ruta_hosts))
    llaves.add(nombre, llave.get_name(), llave)
    ruta_hosts.parent.mkdir(parents=True, exist_ok=True)
    llaves.save(str(ruta_hosts))
    print(f"Llave registrada en {ruta_hosts}.\n")
    return True


def _ruta_para_catalogo(real: str) -> str | None:
    """La ruta real tal cual, si el catálogo la acepta sin cambiarla; si no, None."""
    try:
        valida = validar_carpeta_bitacoras(real)
    except ValueError:
        return None
    return valida if valida == real else None


def _listar(sftp: Any, carpeta: str) -> tuple[str, list[Any]] | None:
    """La ruta real de la carpeta y sus entradas, o None si no se pudo (ya se explicó en pantalla).

    Si la carpeta es un enlace simbólico, o está dentro de uno, avisa: el agente no sigue enlaces y rechazaría
    esa carpeta, así que en el catálogo va la ruta real.
    """
    try:
        real = sftp.normalize(carpeta)
        if real != carpeta:
            print(
                f"La carpeta {_visible(carpeta)} es un enlace simbólico o está dentro de uno. Su ruta real es "
                f"{_visible(real)}: el agente no sigue enlaces, así que en el catálogo va esa ruta."
            )
            if _ruta_para_catalogo(real) is None:
                print(
                    "Esa ruta real no se puede usar en el catálogo: lleva caracteres que el agente no acepta."
                )
                return None
        return real, sftp.listar_carpeta(real, modulo_bitacoras.MAX_ENTRADAS_POR_CARPETA)
    except FileNotFoundError:
        print("Entró, pero la carpeta no existe en el servidor.")
    except PermissionError:
        print("Entró, pero la cuenta no tiene permiso para leer la carpeta.")
    except TimeoutError:
        print("Entró, pero el servidor dejó de responder al listar la carpeta.")
    except Exception as exc:
        print(f"Entró, pero no pudo listar la carpeta por SFTP ({type(exc).__name__}).")
    return None


def _resumen(entradas: list[Any]) -> None:
    tope = modulo_bitacoras.MAX_ENTRADAS_POR_CARPETA
    if len(entradas) > tope:
        print(
            f"La carpeta tiene más de {tope} entradas: el agente no la recorrerá. En el catálogo apunta a una "
            f"subcarpeta más específica. Lo que sigue es de las primeras {tope}."
        )
        entradas = entradas[:tope]
    modos = [getattr(entrada, "st_mode", None) or 0 for entrada in entradas]
    archivos = sum(1 for modo in modos if stat.S_ISREG(modo))
    carpetas = sum(1 for modo in modos if stat.S_ISDIR(modo))
    print(
        f"La carpeta tiene {archivos} archivos, {carpetas} subcarpetas y {len(entradas) - archivos - carpetas} "
        "entradas de otro tipo (enlaces u otros)."
    )
    ignorados = sum(1 for entrada in entradas if not nombre_valido(getattr(entrada, "filename", None)))
    if ignorados:
        print(
            f"El agente ignorará {ignorados} nombres: llevan espacios, comillas, «<», «>», «\\», acento grave o "
            "caracteres que no se pueden leer."
        )
    recientes = sorted(entradas, key=lambda entrada: getattr(entrada, "st_mtime", None) or 0, reverse=True)
    if not recientes:
        return
    print(f"\nLo más reciente (hasta {MAX_MOSTRADAS}):")
    for entrada in recientes[:MAX_MOSTRADAS]:
        modo = getattr(entrada, "st_mode", None) or 0
        tipo = "carpeta" if stat.S_ISDIR(modo) else "archivo" if stat.S_ISREG(modo) else "otro"
        tamano = legible(int(getattr(entrada, "st_size", None) or 0))
        print(
            f"  {_fecha(getattr(entrada, 'st_mtime', None))}  {tipo:<7}  {tamano:>10}  {_visible(entrada.filename)}"
        )
    print(
        "\nEsos nombres son datos de QA: sirven para escribir «patron» en la sección bitacoras del catálogo real, "
        "pero no los pegues en un chat de IA sin la autorización."
    )


def main(argv: list[str] | None = None) -> int:
    escapar_caracteres_no_codificables()
    parser = argparse.ArgumentParser(
        prog="agente-probar-bitacoras",
        description="Prueba la conexión al servidor de bitácoras por SFTP y registra su llave, sin leer archivos",
    )
    parser.add_argument("--servidor", required=True, help="IP o nombre del servidor de bitácoras")
    parser.add_argument("--puerto", type=int, default=22, help="puerto de SSH (22 por omisión)")
    parser.add_argument("--usuario", required=True, help="cuenta de SSH que entregó TI")
    parser.add_argument(
        "--carpeta", required=True, help="carpeta de bitácoras en el servidor, por ejemplo /srv/bitacoras"
    )
    parser.add_argument(
        "--hosts-conocidos",
        type=Path,
        default=RUTA_HOSTS_CONOCIDOS,
        help=f"archivo de llaves conocidas del agente ({RUTA_HOSTS_CONOCIDOS} por omisión)",
    )
    parser.add_argument(
        "--tiempo", type=float, default=15.0, help="segundos de espera de la red (15 por omisión)"
    )
    args = parser.parse_args(argv)

    problemas = _problemas(args)
    if problemas:
        for problema in problemas:
            print(problema, file=sys.stderr)
        return 2
    try:
        import paramiko
    except ImportError:
        print('Falta el soporte de SFTP. Instálalo con: uv pip install -e ".[sftp]"', file=sys.stderr)
        return 2

    ruta_hosts = args.hosts_conocidos.expanduser()
    try:
        llaves = paramiko.HostKeys()
        if ruta_hosts.is_file():
            llaves.load(str(ruta_hosts))
    except Exception as exc:  # un archivo dañado o sin permiso de lectura
        print(f"No se pudo leer el archivo de llaves {ruta_hosts} ({type(exc).__name__}).", file=sys.stderr)
        return 2
    registrada = llaves.lookup(nombre_en_hosts(args.servidor, args.puerto)) is not None
    if not registrada and not registrar_llave(paramiko, args, ruta_hosts):
        return 1

    clave = getpass.getpass(f"Contraseña de {args.usuario} (no se ve al escribirla): ")
    if not clave:
        print("No se escribió la contraseña; no se intentó entrar.", file=sys.stderr)
        return 2
    try:
        cliente = conectar(
            paramiko,
            servidor=args.servidor,
            puerto=args.puerto,
            usuario=args.usuario,
            clave=clave,
            hosts_conocidos=ruta_hosts,
            politica=paramiko.RejectPolicy(),
            tiempo_s=args.tiempo,
            exigir_registrado=True,
        )
    except Exception as exc:
        print(f"No se pudo entrar: {explicar_error(paramiko, exc)}.")
        return 1
    try:
        try:
            sftp = abrir_sftp(paramiko, cliente, args.tiempo)
        except TimeoutError:
            print("Entró, pero el servidor no abrió SFTP a tiempo.")
            return 1
        except Exception as exc:
            print(f"Entró, pero el servidor no abrió SFTP para esta cuenta ({type(exc).__name__}).")
            return 1
        listado = _listar(sftp, args.carpeta)
    finally:
        cliente.close()
    if listado is None:
        return 1
    carpeta, entradas = listado

    print(
        "Conexión correcta: la llave del servidor coincide con la registrada y la cuenta entró por SFTP. No se "
        "leyó el contenido de ningún archivo."
    )
    _resumen(entradas)
    print("\nPara que el agente lea este servidor, agrega estas líneas al archivo .env del proyecto:\n")
    print("AGENTE_CONECTOR_BITACORAS=real")
    print(f"AGENTE_BITACORAS_SERVIDOR={texto_env(args.servidor)}")
    if args.puerto != 22:
        print(f"AGENTE_BITACORAS_PUERTO={args.puerto}")
    print(f"AGENTE_BITACORAS_USUARIO={texto_env(args.usuario)}")
    if ruta_hosts != RUTA_HOSTS_CONOCIDOS.expanduser():
        print(f"AGENTE_BITACORAS_HOSTS_CONOCIDOS={texto_env(str(ruta_hosts))}")
    print("AGENTE_BITACORAS_CLAVE='aquí tu contraseña'")
    print(f"\n{AVISO_CLAVE_ENV}")
    print("\nY en el catálogo real (config/apps.local.yaml), en la app que corresponda:\n")
    print("    bitacoras:")
    print(f"      carpeta: {carpeta}")
    print('      patron: "*.log"   # ajústalo a los nombres de sus archivos')
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
