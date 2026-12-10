"""Lectura acotada de bitácoras (archivos de logs) sobre SFTP, común al conector real y al simulado.

La sesión recorre la carpeta de bitácoras de la app, tramo por tramo del patrón del catálogo, y solo lee
archivos regulares que ella misma listó:
- no sube a carpetas superiores: la carpeta y el patrón se validan, y un nombre listado nunca lleva «/»;
- la carpeta del catálogo tiene que ser su ruta real: si ella, o una carpeta que la contiene, es un enlace
  simbólico, no se recorre;
- los enlaces que aparecen en el listado se saltan. Antes de entrar a una subcarpeta o de abrir un archivo, se
  revisa con lstat que cada tramo siga siendo una carpeta o un archivo regular, no un enlace ni una tubería, y
  lo que se abrió tiene que coincidir con lo revisado en tipo, permisos, dueño y grupo;
- tiene topes de entradas por carpeta (el listado se deja de leer al pasarlo), de subcarpetas por tramo, de
  archivos listados y de bytes leídos.

Es una defensa de mejor esfuerzo. SFTP (versión 3) no permite abrir sin seguir enlaces, así que entre la
revisión y la apertura queda una ventana. Contra alguien que puede escribir en la carpeta de bitácoras, la
protección completa está en el servidor: que TI confine la cuenta a esa carpeta (``ChrootDirectory``) y en solo
lectura (``internal-sftp -R``).

Los nombres ilegibles, o con espacios, comillas, «<», «>», «\\» o acento grave, no se listan. Esos nombres
llegan al modelo, y así no pueden imitar etiquetas ni formar frases. El contenido se decodifica como UTF-8 y, si
no lo es, como Windows-1252 (Latin-1), la codificación de muchas aplicaciones viejas en español.

Del cliente SFTP solo se usan ``listar_carpeta``, ``lstat``, ``normalize`` y ``open`` en modo lectura: nada
escribe, borra ni ejecuta comandos.
"""

from __future__ import annotations

import codecs
import errno
import io
import posixpath
import stat
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass
from fnmatch import fnmatchcase
from typing import Any, Protocol, TypeGuard

from agente_diagnostico.catalogo import partes_patron_bitacoras, validar_carpeta_bitacoras
from agente_diagnostico.conectores.base import ArchivoBitacora, ErrorConector

MAX_ENTRADAS_POR_CARPETA = 20_000
MAX_SUBCARPETAS_POR_TRAMO = 10  # en los tramos intermedios del patrón, solo las subcarpetas más recientes
MAX_LARGO_NOMBRE = 255
# Un nombre de bitácora no puede llevar estos caracteres: llega al modelo y no debe poder cerrar una etiqueta
# <evidencia>, abrir una cita ni pasar por otra cosa que un nombre.
_PROHIBIDOS_EN_NOMBRE = frozenset("<>\"'`\\")


class ClienteSftp(Protocol):
    """Lo único que la sesión usa de un cliente SFTP. Lo cumplen ``ClienteParamiko`` (el conector real) y
    ``SftpEnMemoria`` (el simulado y las pruebas)."""

    def listar_carpeta(self, ruta: str, tope: int) -> list[Any]:
        """Hasta ``tope + 1`` entradas de la carpeta, con los atributos del listado (lstat), sin «.» ni «..»."""
        ...

    def lstat(self, ruta: str) -> Any: ...

    def normalize(self, ruta: str) -> str:
        """La ruta real, sin enlaces, como la resuelve el servidor."""
        ...

    def open(self, ruta: str, mode: str = "r") -> Any: ...


def _validar(carpeta: str, patron: str | None = None) -> tuple[str, list[str]]:
    try:
        base = validar_carpeta_bitacoras(carpeta)
        tramos = partes_patron_bitacoras(patron) if patron is not None else []
    except ValueError as exc:
        raise ErrorConector(f"Carpeta o patrón de bitácoras no válido: {exc}") from None
    return base, tramos


def nombre_valido(nombre: object) -> TypeGuard[str]:
    """Un nombre de una sola carpeta o archivo, legible y que solo pueda leerse como un nombre: sin «/»,
    espacios, comillas, «<», «>», «\\», acento grave ni caracteres de control o no decodificables."""
    return (
        isinstance(nombre, str)
        and nombre not in ("", ".", "..")
        and len(nombre) <= MAX_LARGO_NOMBRE
        and "/" not in nombre
        and nombre.isprintable()
        and not any(c.isspace() or c in _PROHIBIDOS_EN_NOMBRE for c in nombre)
    )


def _modo(atributos: Any) -> int:
    return getattr(atributos, "st_mode", None) or 0


def _mismo_archivo(revisado: Any, abierto: Any) -> bool:
    """¿Lo que se abrió es el archivo regular que se revisó con lstat? Compara tipo, permisos, dueño y grupo;
    no el tamaño ni la fecha, que cambian mientras la app escribe."""
    modo = getattr(abierto, "st_mode", None)
    if modo is None or not stat.S_ISREG(modo):
        return False
    for campo in ("st_mode", "st_uid", "st_gid"):
        antes, despues = getattr(revisado, campo, None), getattr(abierto, campo, None)
        if antes is not None and despues is not None and antes != despues:
            return False
    return True


def _desde_linea_completa(datos: bytes, recortado: bool) -> bytes:
    """Quita la línea partida del inicio.

    Si la lectura se recortó, ``datos`` empieza un byte antes del corte. Si ese byte es un salto de línea, la
    ventana ya empezaba en una línea completa y solo se quita ese byte.
    """
    if not recortado:
        return datos
    corte = datos.find(b"\n")
    if corte != -1:
        return datos[corte + 1 :]
    # Una sola línea más larga que la ventana: se queda, sin el byte de más ni un carácter UTF-8 partido.
    resto = datos[1:]
    for _ in range(3):
        if resto[:1] and 0x80 <= resto[0] <= 0xBF:
            resto = resto[1:]
    return resto


def decodificar(datos: bytes) -> str:
    """UTF-8 si el texto lo es; si no, Windows-1252, la codificación de muchas aplicaciones viejas en español.

    Un carácter partido al final (el archivo se está escribiendo) no cuenta como error y se descarta. Un texto
    casi todo UTF-8 con algún byte dañado se queda como UTF-8.
    """
    try:
        return codecs.getincrementaldecoder("utf-8")("strict").decode(datos, final=False)
    except UnicodeDecodeError:
        pass
    como_utf8 = datos.decode("utf-8", errors="replace")
    danados = como_utf8.count("�")
    validos = sum(1 for c in como_utf8 if c > "\x7f" and c != "�")
    if validos > danados:
        return como_utf8
    return datos.decode("cp1252", errors="replace")


class SesionSftp:
    """Lecturas acotadas sobre un cliente SFTP ya conectado y autenticado."""

    def __init__(self, sftp: ClienteSftp) -> None:
        self._sftp = sftp
        self._listados: set[tuple[str, str]] = set()  # (carpeta, ruta) que esta sesión puede leer
        self._bases: set[str] = set()  # carpetas del catálogo ya revisadas: son su ruta real

    def listar(self, carpeta: str, patron: str, limite: int) -> list[ArchivoBitacora]:
        base, tramos = _validar(carpeta, patron)
        self._revisar_base(base)
        carpetas = [""]  # rutas relativas a la carpeta base que se recorren en el tramo actual
        archivos: list[ArchivoBitacora] = []
        for nivel, tramo in enumerate(tramos):
            ultimo = nivel == len(tramos) - 1
            subcarpetas: list[tuple[float, str]] = []
            for relativa in carpetas:
                for entrada in self._entradas(base, relativa):
                    nombre = getattr(entrada, "filename", None)
                    if not nombre_valido(nombre) or not fnmatchcase(nombre, tramo):
                        continue
                    modo = _modo(entrada)
                    modificado = float(getattr(entrada, "st_mtime", None) or 0)
                    ruta = f"{relativa}/{nombre}" if relativa else nombre
                    if ultimo and stat.S_ISREG(modo):
                        tamano = int(getattr(entrada, "st_size", None) or 0)
                        archivos.append(ArchivoBitacora(ruta, tamano, modificado))
                    elif not ultimo and stat.S_ISDIR(modo):
                        subcarpetas.append((modificado, ruta))
            subcarpetas.sort(reverse=True)
            carpetas = [ruta for _, ruta in subcarpetas[:MAX_SUBCARPETAS_POR_TRAMO]]
        archivos.sort(key=lambda archivo: (archivo.modificado, archivo.ruta), reverse=True)
        seleccion = archivos[: max(0, limite)]
        self._listados.update((base, archivo.ruta) for archivo in seleccion)
        return seleccion

    def leer_final(self, carpeta: str, ruta: str, max_bytes: int) -> str:
        base, _ = _validar(carpeta)
        if (base, ruta) not in self._listados:
            raise ErrorConector("Solo se leen bitácoras que la misma consulta listó")
        if max_bytes < 1:
            raise ValueError("max_bytes debe ser mayor que cero")
        try:
            revisado = self._revisar_camino(base, ruta)
            with self._sftp.open(posixpath.join(base, ruta), "r") as archivo:
                abierto = archivo.stat()
                if not _mismo_archivo(revisado, abierto):
                    raise ErrorConector(
                        f"La bitácora «{ruta}» cambió entre la revisión y la lectura: no se leyó"
                    )
                tamano = int(getattr(abierto, "st_size", None) or 0)
                inicio = max(0, tamano - max_bytes)
                desde = max(0, inicio - 1)  # un byte antes, para saber si el corte cae al inicio de una línea
                archivo.seek(desde)
                datos = bytes(archivo.read(max_bytes + inicio - desde))
        except ErrorConector:
            raise
        except FileNotFoundError as exc:
            raise ErrorConector(f"La bitácora «{ruta}» ya no existe: pudo rotar") from exc
        except PermissionError as exc:
            raise ErrorConector(f"La cuenta no puede leer la bitácora «{ruta}»") from exc
        except Exception as exc:  # red, sesión cerrada, respuesta inesperada
            raise ErrorConector(f"No se pudo leer la bitácora «{ruta}»: {type(exc).__name__}") from exc
        return decodificar(_desde_linea_completa(datos, inicio > 0))

    def _revisar_base(self, base: str) -> None:
        """La carpeta del catálogo tiene que ser su ruta real: ni ella ni una carpeta que la contiene son enlaces."""
        if base in self._bases:
            return
        try:
            real = self._sftp.normalize(base)
        except FileNotFoundError as exc:
            raise ErrorConector("La carpeta de bitácoras de la app no existe en el servidor") from exc
        except PermissionError as exc:
            raise ErrorConector("La carpeta de bitácoras de la app no se puede leer") from exc
        except Exception as exc:  # red, sesión cerrada, respuesta inesperada
            raise ErrorConector(f"No se pudo revisar la carpeta de bitácoras: {type(exc).__name__}") from exc
        if real != base:
            raise ErrorConector(
                "La carpeta de bitácoras de la app es un enlace simbólico o está dentro de uno, y no se sigue. En "
                "el catálogo va su ruta real, que muestra agente-probar-bitacoras"
            )
        self._bases.add(base)

    def _revisar_camino(self, base: str, ruta: str) -> Any:
        """lstat de cada subcarpeta de la ruta y del archivo, que se devuelve. Al abrir, el servidor seguiría
        un enlace puesto después del listado, así que ningún tramo puede serlo."""
        partes = ruta.split("/")
        actual = base
        for parte in partes[:-1]:
            actual = f"{actual}/{parte}"
            if not stat.S_ISDIR(_modo(self._sftp.lstat(actual))):
                raise ErrorConector(
                    f"Una subcarpeta de la bitácora «{ruta}» ya no es una carpeta: no se leyó"
                )
        atributos = self._sftp.lstat(f"{actual}/{partes[-1]}")
        if not stat.S_ISREG(_modo(atributos)):
            raise ErrorConector(f"La bitácora «{ruta}» ya no es un archivo regular: no se leyó")
        return atributos

    def _entradas(self, base: str, relativa: str) -> list[Any]:
        ruta = posixpath.join(base, relativa) if relativa else base
        try:
            # La subcarpeta se lista por nombre y el servidor seguiría un enlace: tiene que seguir siendo una
            # carpeta, no un enlace puesto después del listado anterior.
            if relativa and not stat.S_ISDIR(_modo(self._sftp.lstat(ruta))):
                return []
            entradas = self._sftp.listar_carpeta(ruta, MAX_ENTRADAS_POR_CARPETA)
        except (FileNotFoundError, PermissionError) as exc:
            if relativa:  # una subcarpeta que rotó o que la cuenta no puede leer: se salta
                return []
            motivo = "no existe en el servidor" if isinstance(exc, FileNotFoundError) else "no se puede leer"
            raise ErrorConector(f"La carpeta de bitácoras de la app {motivo}") from exc
        except Exception as exc:  # red, sesión cerrada, respuesta inesperada
            raise ErrorConector(f"No se pudo listar la carpeta de bitácoras: {type(exc).__name__}") from exc
        if len(entradas) > MAX_ENTRADAS_POR_CARPETA:
            if relativa:
                raise ErrorConector(
                    f"La subcarpeta «{relativa}» tiene más de {MAX_ENTRADAS_POR_CARPETA} entradas: es demasiado "
                    "grande para recorrerla"
                )
            raise ErrorConector(
                f"La carpeta de bitácoras de la app tiene más de {MAX_ENTRADAS_POR_CARPETA} entradas: en el "
                "catálogo apunta a una carpeta más específica"
            )
        return entradas


@dataclass(frozen=True)
class AtributosEnMemoria:
    filename: str
    st_mode: int
    st_size: int
    st_mtime: float
    st_uid: int = 1000
    st_gid: int = 1000


class _ArchivoEnMemoria(io.BytesIO):
    def __init__(self, contenido: bytes, atributos: AtributosEnMemoria) -> None:
        super().__init__(contenido)
        self._atributos = atributos

    def stat(self) -> AtributosEnMemoria:
        return self._atributos


ArchivoEnMemoria = tuple[bytes, float] | tuple[bytes, float, int]


class SftpEnMemoria:
    """Un servidor SFTP de solo lectura en memoria, para el conector simulado y las pruebas.

    Se comporta como sftp-server de OpenSSH: el listado y lstat no siguen enlaces; normalize y la apertura de
    carpetas y de archivos sí.
    - ``archivos``: ruta absoluta -> (contenido, modificado) o (contenido, modificado, dueño). Las carpetas salen
      de las rutas y su fecha es la del archivo más reciente que contienen.
    - ``enlaces``: ruta absoluta -> destino (None es un enlace roto). También se acepta una lista de rutas, que
      serán enlaces rotos.
    - ``especiales``: rutas de tuberías (FIFO). Abrir una dejaría al servidor esperando, así que aquí se agota
      el tiempo.
    - ``al_abrir``: se llama con la ruta justo antes de abrir un archivo. Las pruebas lo usan para cambiar el
      archivo entre la revisión y la apertura.
    """

    def __init__(
        self,
        archivos: Mapping[str, ArchivoEnMemoria],
        enlaces: Mapping[str, str | None] | Iterable[str] = (),
        especiales: Iterable[str] = (),
    ) -> None:
        self.archivos: dict[str, ArchivoEnMemoria] = dict(archivos)
        self.enlaces: dict[str, str | None] = (
            dict(enlaces) if isinstance(enlaces, Mapping) else dict.fromkeys(enlaces)
        )
        self.especiales = set(especiales)
        self.al_abrir: Callable[[str], None] | None = None
        self.operaciones: list[tuple[str, str]] = []  # (operación, ruta) para verificar en pruebas

    def listar_carpeta(self, ruta: str, tope: int) -> list[AtributosEnMemoria]:
        self.operaciones.append(("listar_carpeta", ruta))
        hijos = self._hijos(self._resolver(ruta, seguir_ultimo=True))
        if not hijos:
            raise FileNotFoundError(errno.ENOENT, "No such file")
        return list(hijos.values())[: tope + 1]

    def lstat(self, ruta: str) -> AtributosEnMemoria:
        self.operaciones.append(("lstat", ruta))
        return self._atributos(self._resolver(ruta, seguir_ultimo=False))

    def normalize(self, ruta: str) -> str:
        self.operaciones.append(("normalize", ruta))
        real = self._resolver(ruta, seguir_ultimo=True)
        self._atributos(real)  # tiene que existir
        return real

    def open(self, ruta: str, mode: str = "r") -> _ArchivoEnMemoria:
        self.operaciones.append(("open", ruta))
        if mode not in ("r", "rb"):
            raise PermissionError(errno.EACCES, "Permission denied")
        if self.al_abrir is not None:
            self.al_abrir(ruta)
        real = self._resolver(ruta, seguir_ultimo=True)
        if real in self.especiales:
            raise TimeoutError("el servidor se quedó esperando al abrir una tubería")
        if real not in self.archivos:
            raise FileNotFoundError(errno.ENOENT, "No such file")
        return _ArchivoEnMemoria(self.archivos[real][0], self._atributos_de_archivo(real))

    def _resolver(self, ruta: str, *, seguir_ultimo: bool) -> str:
        """La ruta sin enlaces, como la resuelve el servidor; sin ``seguir_ultimo``, el último tramo queda tal
        cual (lstat)."""
        pendientes = [parte for parte in ruta.split("/") if parte not in ("", ".")]
        actual = ""
        saltos = 0
        while pendientes:
            parte = pendientes.pop(0)
            if parte == "..":
                actual = actual.rpartition("/")[0]
                continue
            candidato = f"{actual}/{parte}"
            if candidato in self.enlaces and (pendientes or seguir_ultimo):
                destino = self.enlaces[candidato]
                saltos += 1
                if destino is None or saltos > 40:
                    raise FileNotFoundError(errno.ENOENT, "No such file")
                destino = posixpath.join(actual or "/", destino)  # un destino relativo parte de la carpeta
                pendientes = [p for p in destino.split("/") if p not in ("", ".")] + pendientes
                actual = ""
                continue
            actual = candidato
        return actual or "/"

    def _atributos_de_archivo(self, ruta: str) -> AtributosEnMemoria:
        datos = self.archivos[ruta]
        dueno = datos[2] if len(datos) > 2 else 1000
        nombre = ruta.rpartition("/")[2]
        return AtributosEnMemoria(nombre, stat.S_IFREG | 0o444, len(datos[0]), datos[1], dueno, dueno)

    def _hijos(self, carpeta: str) -> dict[str, AtributosEnMemoria]:
        prefijo = carpeta.rstrip("/") + "/"
        hijos: dict[str, AtributosEnMemoria] = {}
        for camino, datos in self.archivos.items():
            if not camino.startswith(prefijo):
                continue
            nombre, _, resto = camino[len(prefijo) :].partition("/")
            if resto:
                previo = hijos.get(nombre)
                reciente = max(datos[1], previo.st_mtime) if previo else datos[1]
                hijos[nombre] = AtributosEnMemoria(nombre, stat.S_IFDIR | 0o555, 0, reciente)
            else:
                hijos[nombre] = self._atributos_de_archivo(camino)
        otros = [(camino, stat.S_IFLNK | 0o777) for camino in self.enlaces]
        otros += [(camino, stat.S_IFIFO | 0o444) for camino in self.especiales]
        for camino, modo in otros:
            if not camino.startswith(prefijo):
                continue
            nombre, _, resto = camino[len(prefijo) :].partition("/")
            if resto:
                hijos.setdefault(nombre, AtributosEnMemoria(nombre, stat.S_IFDIR | 0o555, 0, 0.0))
            else:
                hijos[nombre] = AtributosEnMemoria(nombre, modo, 0, 0.0)
        return hijos

    def _atributos(self, ruta: str) -> AtributosEnMemoria:
        if ruta in self.enlaces:
            return AtributosEnMemoria(ruta.rpartition("/")[2], stat.S_IFLNK | 0o777, 0, 0.0)
        if ruta in self.especiales:
            return AtributosEnMemoria(ruta.rpartition("/")[2], stat.S_IFIFO | 0o444, 0, 0.0)
        if ruta in self.archivos:
            return self._atributos_de_archivo(ruta)
        hijos = self._hijos(ruta)
        if ruta == "/" or hijos:
            reciente = max((hijo.st_mtime for hijo in hijos.values()), default=0.0)
            return AtributosEnMemoria(ruta.rpartition("/")[2], stat.S_IFDIR | 0o555, 0, reciente)
        raise FileNotFoundError(errno.ENOENT, "No such file")
