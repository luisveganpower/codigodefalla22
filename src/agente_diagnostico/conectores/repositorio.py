"""Análisis estático de un repositorio, en solo lectura y sin ejecutar su código.

Responde dos preguntas del documento (sección 4, inciso d):

- ¿Existe este endpoint? Se arma la tabla de rutas del backend FastAPI leyendo los decoradores
  (``@router.get('/x')``) y resolviendo los prefijos de ``include_router`` hasta la aplicación.
- ¿Dónde está esta función o este SQL? Se localizan funciones por nombre o por un texto que contengan,
  en Python (con ``ast``) y en TypeScript o JavaScript (por patrones).

Además localiza las llamadas HTTP del frontend (``this.http.get``, ``fetch``, ``axios``…) con la dirección que
arman, para compararla con la tabla de rutas del backend, y lee el archivo ``.revision`` que deja
``agente-sincronizar`` junto a la copia del código.

El analizador solo recorre archivos bajo la raíz del repositorio, no sigue enlaces simbólicos ni uniones de
Windows y nunca recibe rutas del modelo.
"""

from __future__ import annotations

import ast
import bisect
import os
import re
import stat
import threading
import warnings
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

from agente_diagnostico.conectores.base import ErrorConector

DIRECTORIOS_EXCLUIDOS = {
    ".git", ".svn", ".hg", "node_modules", "venv", ".venv", "env", "__pycache__", "dist", "build",
    "site-packages", ".angular", ".tox", ".mypy_cache", ".pytest_cache", "coverage", "htmlcov",
}  # fmt: skip
EXTENSIONES_TYPESCRIPT = {".ts", ".tsx", ".mts", ".cts"}
EXTENSIONES_FRONT = EXTENSIONES_TYPESCRIPT | {".js", ".jsx", ".mjs", ".cjs"}
# Las llamadas HTTP también se buscan en los bloques <script> de los componentes de Vue.
EXTENSIONES_LLAMADAS = EXTENSIONES_FRONT | {".vue"}
# Pruebas, declaraciones de tipos y archivos minificados: no son el código que se despliega tal cual.
_NO_SE_ANALIZAN = re.compile(r"\.(?:spec|test)\.[cm]?[jt]sx?$|\.d\.[cm]?ts$|\.min\.[cm]?js$", re.IGNORECASE)
MAX_BYTES_ARCHIVO = 800_000
MAX_ARCHIVOS = 8000
METODOS_HTTP = ("get", "post", "put", "delete", "patch", "options", "head")
RUTA_DINAMICA = "<ruta dinámica>"
PREFIJO_DESCONOCIDO = "<prefijo sin resolver>"
ARCHIVO_REVISION = ".revision"  # lo escribe agente-sincronizar junto a la copia del código
MAX_BYTES_REVISION = 4096

_DECLARACION_TS = re.compile(
    r"^\s*(?:export\s+)?(?:(?:public|private|protected|static|async|override)\s+)*(?:function\s+)?"
    r"(?P<nombre>[A-Za-z_$][\w$]*)\s*(?:<[^>]*>)?\s*\([^;]*\)\s*(?::\s*[^{;=]+)?\s*\{\s*$"
)
_FLECHA_TS = re.compile(
    r"^\s*(?:export\s+)?(?:const|let|var)\s+(?P<nombre>[A-Za-z_$][\w$]*)\s*=\s*(?:async\s*)?"
    r"(?:\([^)]*\)|[A-Za-z_$][\w$]*)\s*(?::\s*[^=]+)?=>"
)
_NO_SON_FUNCIONES = {"if", "for", "while", "switch", "catch", "else", "return", "function", "do", "try"}


@dataclass(frozen=True)
class RutaBackend:
    metodo: str
    ruta: str  # ruta completa si los prefijos se resolvieron; si no, el tramo conocido
    archivo: str
    linea: int
    funcion: str
    prefijos_resueltos: bool


@dataclass(frozen=True)
class UbicacionCodigo:
    archivo: str
    nombre: str
    lenguaje: str
    linea_inicio: int
    linea_fin: int
    linea_coincidencia: int | None
    fragmento: str


@dataclass(frozen=True)
class LlamadaHttp:
    archivo: str
    linea: int
    funcion: str  # la función o el método que hace la llamada; "<archivo>" si no se reconoce
    cliente: str  # cómo se hace la llamada: this.http.get, fetch, axios…
    metodo: str  # GET, POST…; "?" si no se puede saber leyendo el código
    expresion: str  # la dirección tal como está escrita en la llamada
    direccion: str  # la dirección armada; lo que no se pudo resolver queda como ${…}
    ruta: str | None  # el camino para buscar_endpoint, si se pudo deducir
    definiciones: tuple[tuple[int, str], ...]  # (línea, código) de los valores que se usaron para armarla
    fragmento: str  # las líneas de la llamada, numeradas


@dataclass
class ResultadoEndpoint:
    metodo: str
    ruta: str
    total_rutas: int
    exactas: list[RutaBackend] = field(default_factory=list)
    otro_metodo: list[RutaBackend] = field(default_factory=list)
    por_sufijo: list[tuple[RutaBackend, str]] = field(default_factory=list)  # (ruta, prefijo sobrante)
    hijas: list[RutaBackend] = field(default_factory=list)
    mismo_final: list[RutaBackend] = field(default_factory=list)  # a la petición le falta un tramo intermedio
    cercanas: list[RutaBackend] = field(default_factory=list)


@dataclass
class _Modulo:
    archivo: str
    nombre: str
    routers: dict[str, str | None] = field(default_factory=dict)  # variable -> prefijo propio
    # Prefijos de APIRouter que no son literales (una constante, un f-string): se resuelven al final.
    prefijos_router: dict[str, ast.expr] = field(default_factory=dict)
    apps: set[str] = field(default_factory=set)
    rutas: list[tuple[str, str, str, int, str]] = field(default_factory=list)
    includes: list[tuple[str, ast.expr, ast.expr | None]] = field(default_factory=list)
    importados: dict[str, tuple[str, str | None]] = field(default_factory=dict)


def _analizar(texto: str) -> ast.Module:
    """``ast.parse`` sin los avisos de sintaxis del código analizado (no es código nuestro)."""
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", SyntaxWarning)
        return ast.parse(texto)


def normalizar_ruta(url_o_ruta: str) -> str:
    """Deja solo el camino: sin esquema, host, parámetros ni diagonal final."""
    texto = url_o_ruta.strip()
    if "://" in texto:
        # Se separa a mano: el host puede venir depurado (por ejemplo "[HOST_INTERNO]").
        resto = texto.split("://", 1)[1]
        texto = "/" + resto.split("/", 1)[1] if "/" in resto else "/"
    camino = texto.split("?", 1)[0].split("#", 1)[0]
    return re.sub(r"/{2,}", "/", "/" + camino.strip("/"))


def _segmentos(ruta: str) -> list[str]:
    return [s for s in ruta.split("/") if s]


def _es_parametro(segmento: str) -> bool:
    return segmento.startswith("{") and segmento.endswith("}")


def _coincide(patron: list[str], pedido: list[str]) -> bool:
    for i, segmento in enumerate(patron):
        if _es_parametro(segmento):
            if ":path" in segmento:
                return len(pedido) > i
            if i >= len(pedido):
                return False
            continue
        if i >= len(pedido) or pedido[i] != segmento:
            return False
    return len(patron) == len(pedido)


def _unir(*partes: str) -> str:
    return normalizar_ruta("/".join(p.strip("/") for p in partes if p and p.strip("/")))


def _numerar(lineas: list[str], primera: int) -> str:
    return "\n".join(f"{primera + i:>5}: {linea}" for i, linea in enumerate(lineas))


# ---------------------------------------------------------------------- enlaces
_ETIQUETAS_DE_ENLACE = frozenset(
    {
        getattr(stat, "IO_REPARSE_TAG_SYMLINK", 0xA000000C),
        getattr(stat, "IO_REPARSE_TAG_MOUNT_POINT", 0xA0000003),  # las uniones (junctions) de Windows
    }
)


def es_enlace(ruta: str | os.PathLike[str]) -> bool:
    """¿Es un enlace simbólico o una unión (junction) de Windows? Lo que no existe no es un enlace.

    ``Path.is_symlink()`` no reconoce las uniones, que cualquier usuario de Windows crea sin privilegios, y
    ``os.walk(followlinks=False)`` entra en ellas: por eso se revisa también la etiqueta del punto de reanálisis.
    """
    try:
        info = os.lstat(ruta)
    except OSError:
        return False
    return stat.S_ISLNK(info.st_mode) or getattr(info, "st_reparse_tag", 0) in _ETIQUETAS_DE_ENLACE


# ---------------------------------------------------------------------- versión de la copia del código
def leer_texto_revision(raiz: Path) -> str | None:
    """El texto del archivo ``.revision`` de una copia; ``None`` si no hay, si es un enlace o si es grande.

    No sigue enlaces ni lee archivos grandes: la copia puede no venir del sincronizador.
    """
    ruta = Path(raiz) / ARCHIVO_REVISION
    try:
        if es_enlace(ruta) or not ruta.is_file() or ruta.stat().st_size > MAX_BYTES_REVISION:
            return None
        return ruta.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return None


def interpretar_revision(texto: str) -> dict[str, str]:
    """Los datos de un ``.revision`` (texto «clave: valor»). Se ignoran los comentarios y las líneas sin «:»."""
    datos: dict[str, str] = {}
    for linea in texto.splitlines():
        linea = linea.strip()
        if not linea or linea.startswith("#") or ":" not in linea:
            continue
        clave, _, valor = linea.partition(":")
        datos[clave.strip().lower()] = valor.strip()
    return datos


def leer_revision(raiz: Path) -> dict[str, str] | None:
    """Los datos del archivo ``.revision`` de una copia (texto «clave: valor»); ``None`` si no hay."""
    texto = leer_texto_revision(raiz)
    return None if texto is None else interpretar_revision(texto)


@dataclass(frozen=True)
class FirmaCopia:
    """Lo que cambia cuando se reemplaza la copia del código: la carpeta misma y su ``.revision``."""

    carpeta: tuple[int, int]  # (st_ino, st_mtime_ns) de la carpeta de la copia
    revision: str | None  # el texto del .revision; None si no hay


def firma_de_copia(raiz: Path) -> FirmaCopia:
    """La firma de la copia que está en ``raiz``. Lanza ``OSError`` si la carpeta no existe o no se puede leer.

    agente-sincronizar reemplaza la carpeta completa y escribe un ``.revision`` nuevo, con la fecha: la firma
    cambia en cada sincronización.
    """
    info = os.stat(raiz)
    return FirmaCopia((info.st_ino, info.st_mtime_ns), leer_texto_revision(raiz))


_NUMERO_SVN = re.compile(r"[0-9]+")
_COMMIT_GIT = re.compile(r"[0-9a-f]{7,64}")


def _normalizar_revision(revision: str) -> str:
    texto = revision.strip().lower()
    return texto[1:] if re.fullmatch(r"r[0-9]+", texto) else texto  # r1234 es la revisión 1234 de svn


def _forma_comparable(pedida: str, copia: str, tipo: str | None) -> str | None:
    """Cómo se comparan dos revisiones ya normalizadas: ``"svn"``, ``"git"`` o ``None`` si no se puede."""
    if tipo != "git" and _NUMERO_SVN.fullmatch(pedida) and _NUMERO_SVN.fullmatch(copia):
        return "svn"
    if tipo != "svn" and _COMMIT_GIT.fullmatch(pedida) and _COMMIT_GIT.fullmatch(copia):
        return "git"
    return None


def revisiones_comparables(esperada: str, revision: str, tipo: str | None = None) -> bool:
    """¿Se pueden comparar? Sí, si son dos números de svn o dos commits de git de 7 caracteres o más.

    Una etiqueta (``v1.0``), una rama (``main``), ``HEAD`` o un número contra un commit no se pueden comparar
    leyendo solo el ``.revision``. ``tipo`` es el de la copia (svn o git), si se sabe.
    """
    return _forma_comparable(_normalizar_revision(esperada), _normalizar_revision(revision), tipo) is not None


def revision_corresponde(
    esperada: str, revision: str, exportada: str | None = None, tipo: str | None = None
) -> bool | None:
    """¿El código de la revisión ``esperada`` (la de la imagen) es el mismo que el de la copia?

    En svn, ``revision`` es la última que cambió la carpeta copiada y ``exportada`` la de la rama al copiar:
    el código es el mismo en todas las revisiones entre las dos. En git se compara el commit; se aceptan
    identificadores abreviados de al menos 7 caracteres.

    Devuelve ``None`` cuando no se puede saber: la esperada es posterior a la exportada (falta volver a
    copiar) o los formatos no se pueden comparar (ver ``revisiones_comparables``).
    """
    pedida, copia = _normalizar_revision(esperada), _normalizar_revision(revision)
    forma = _forma_comparable(pedida, copia, tipo)
    if forma == "svn":
        hasta = _normalizar_revision(exportada) if exportada else copia
        tope = max(int(copia), int(hasta)) if _NUMERO_SVN.fullmatch(hasta) else int(copia)
        if int(copia) <= int(pedida) <= tope:
            return True
        return False if int(pedida) < int(copia) else None
    if forma == "git":
        return copia.startswith(pedida) or pedida.startswith(copia)
    return None


# ---------------------------------------------------------------------- llamadas HTTP del frontend
_LLAMADA_METODO = re.compile(
    r"\??\.\s*(?P<metodo>get|post|put|delete|patch|head|options|request|ajax)\s*(?:<[^()]*>)?\s*\("
)
_LLAMADA_FUNCION = re.compile(
    r"(?<![\w$.])(?:(?:window|globalThis|self)\s*\.\s*)?(?P<funcion>fetch|axios)\s*(?:<[^()]*>)?\s*\("
)
_PISTA_HTTP = re.compile(
    r"\.\s*(?:get|post|put|delete|patch|head|options|request|ajax)\s*(?:<[^()]*>)?\s*\(|\bfetch\s*\(|\baxios\b"
)
# El último tramo del objeto que llama: http, this.httpClient, axios, api, documentosApi, $ (jQuery)…
_CLIENTE_HTTP = re.compile(r"(?i)http|axios|^api|api$|apiservice|client|cliente|^\$$|^jquery$")
_NO_ES_CLIENTE = re.compile(r"(?i)(?:params|headers|options|context|response|cache|map)$")
_COMENTARIO_O_CADENA = re.compile(
    r"//[^\n]*|/\*.*?\*/|'(?:\\.|[^'\\\n])*'|\"(?:\\.|[^\"\\\n])*\"|`(?:\\.|[^`\\])*`", re.S
)
_REFERENCIA_JS = re.compile(r"[A-Za-z_$][\w$]*(?:\s*\??\.\s*[A-Za-z_$][\w$]*)*")
_IDENTIFICADOR_JS = re.compile(r"[A-Za-z_$][\w$]*")
_DEF_VARIABLE = re.compile(
    r"^(?P<sangria>\s*)(?:export\s+)?(?:const|let|var)\s+(?P<nombre>[A-Za-z_$][\w$]*)\s*(?::[^=]+)?"
    r"=(?![=>])\s*(?P<valor>[^;]+?)\s*;?\s*$"
)
_DEF_CAMPO = re.compile(
    r"^\s*(?:(?:public|private|protected|readonly|static|override|declare)\s+)*(?:this\.)?"
    r"(?P<nombre>[A-Za-z_$][\w$]*)\s*[?!]?\s*(?::[^=]+)?=(?![=>])\s*(?P<valor>[^;]+?)\s*;?\s*$"
)
_DEF_PROPIEDAD = re.compile(
    r"""^\s*(?P<nombre>[A-Za-z_$][\w$]*|'[^']+'|"[^"]+")\s*:\s*(?P<valor>.+?)\s*,?\s*$"""
)
_DECLARACION_TRAS_PARENTESIS = re.compile(r"\s*(?:\{|:\s*[\w$<>\[\]., |]+\{)")
_METODOS_MAYUSCULAS = frozenset(m.upper() for m in METODOS_HTTP)
MAX_LINEAS_LLAMADA = 8
_MAX_PROFUNDIDAD_ARMADO = 4

_Pieza = tuple[str, bool]  # (texto, ¿literal?); lo que no es literal es una expresión que no se resolvió


@dataclass(frozen=True)
class _Definicion:
    linea: int
    clase: str  # "variable" (const, let, var), "campo" (de una clase o this.x =) o "propiedad" (de un objeto)
    valor: str
    nivel_superior: bool  # una constante del módulo: declarada sin sangría


def _sin_comentarios(texto: str) -> str:
    """El código con los comentarios cambiados por espacios. Las posiciones y los saltos de línea no cambian."""

    def _blanquear(m: re.Match[str]) -> str:
        fragmento = m.group(0)
        if fragmento.startswith(("//", "/*")):
            return re.sub(r"[^\n]", " ", fragmento)
        return fragmento  # las cadenas se conservan

    return _COMENTARIO_O_CADENA.sub(_blanquear, texto)


def _fin_cadena(texto: str, i: int) -> int:
    """La posición después de la cadena que abre en ``i``: comillas simples, dobles o plantilla."""
    comilla, i, n = texto[i], i + 1, len(texto)
    while i < n:
        c = texto[i]
        if c == "\\":
            i += 2
        elif c == comilla:
            return i + 1
        elif comilla == "`" and texto.startswith("${", i):
            i = _fin_expresion(texto, i + 2)
        elif c == "\n" and comilla != "`":
            return i  # cadena sin cerrar
        else:
            i += 1
    return n


def _fin_expresion(texto: str, i: int) -> int:
    """La posición después de la «}» que cierra un ``${`` cuya expresión empieza en ``i``."""
    profundidad, n = 0, len(texto)
    while i < n:
        c = texto[i]
        if c in "'\"`":
            i = _fin_cadena(texto, i)
            continue
        if c == "{":
            profundidad += 1
        elif c == "}":
            if profundidad == 0:
                return i + 1
            profundidad -= 1
        i += 1
    return n


def _partir(texto: str, separador: str) -> list[str]:
    """Parte ``texto`` en cada ``separador`` que no esté dentro de cadenas, paréntesis, corchetes o llaves."""
    partes: list[str] = []
    profundidad, desde, i = 0, 0, 0
    while i < len(texto):
        c = texto[i]
        if c in "'\"`":
            i = _fin_cadena(texto, i)
            continue
        if c in "([{":
            profundidad += 1
        elif c in ")]}":
            profundidad -= 1
        elif c == separador and profundidad == 0:
            partes.append(texto[desde:i].strip())
            desde = i + 1
        i += 1
    partes.append(texto[desde:].strip())
    return [p for p in partes if p]


def _argumentos(texto: str, inicio: int, limite: int = 4000) -> tuple[list[str], int]:
    """Los argumentos de la llamada cuyo «(» termina en ``inicio`` y la posición del «)» que la cierra."""
    profundidad, i, fin = 0, inicio, min(len(texto), inicio + limite)
    while i < fin:
        c = texto[i]
        if c in "'\"`":
            i = _fin_cadena(texto, i)
            continue
        if c in "([{":
            profundidad += 1
        elif c in ")]}":
            if profundidad == 0:
                return _partir(texto[inicio:i], ","), i
            profundidad -= 1
        i += 1
    return _partir(texto[inicio:i], ","), i


def _receptor(texto: str, punto: int) -> tuple[str, int]:
    """El objeto que hace la llamada («this.http» en «this.http.get(») y la posición donde empieza."""
    partes: list[str] = []
    i = inicio = punto
    while True:
        j = i
        while j > 0 and texto[j - 1] in " \t\r\n":
            j -= 1
        k = j
        while k > 0 and (texto[k - 1].isalnum() or texto[k - 1] in "_$"):
            k -= 1
        if k == j:
            break
        partes.append(texto[k:j])
        inicio = k
        m = k
        while m > 0 and texto[m - 1] in " \t\r\n":
            m -= 1
        if m > 0 and texto[m - 1] == ".":
            i = m - 1 - (1 if m > 1 and texto[m - 2] == "?" else 0)  # también «?.»
            continue
        break
    return ".".join(reversed(partes)), inicio


def _texto_literal(expresion: str) -> str | None:
    """El contenido de una cadena sin variables ('x', "x" o `x`); ``None`` si la expresión es otra cosa."""
    e = expresion.strip()
    if len(e) >= 2 and e[0] in "'\"`" and _fin_cadena(e, 0) == len(e) and not (e[0] == "`" and "${" in e):
        return e[1:-1]
    return None


def _propiedades(objeto: str) -> dict[str, str]:
    """Las propiedades de primer nivel de un objeto literal: ``{ url: x, method: 'POST' }``."""
    texto = objeto.strip()
    if not (texto.startswith("{") and texto.endswith("}")):
        return {}
    salida: dict[str, str] = {}
    for parte in _partir(texto[1:-1], ","):
        clave, dos_puntos, valor = parte.partition(":")
        clave = clave.strip().strip("'\"")
        if _IDENTIFICADOR_JS.fullmatch(clave):
            salida[clave] = valor.strip() if dos_puntos else clave  # { url } equivale a { url: url }
    return salida


def _metodo_en(propiedades: dict[str, str], omision: str) -> str:
    valor = propiedades.get("method") or propiedades.get("type")
    if valor is None:
        return omision
    literal = _texto_literal(valor)
    return literal.upper() if literal and literal.upper() in _METODOS_MAYUSCULAS else "?"


def _es_objeto(texto: str) -> bool:
    return texto.startswith("{") and texto.endswith("}")


def _metodo_del_objeto(objeto: str) -> str:
    """El método de un objeto de opciones o de configuración: ``{ method: 'POST' }``. Sin ``method`` (ni
    ``type``, el de jQuery) es GET, salvo que el objeto copie otro (``{ ...base }``): entonces no se sabe."""
    propiedades = _propiedades(objeto)
    if "method" in propiedades or "type" in propiedades:
        return _metodo_en(propiedades, "GET")
    expande_otro = any(parte.startswith("...") for parte in _partir(objeto.strip()[1:-1], ","))
    return "?" if expande_otro else "GET"


# Recibe una expresión (por ejemplo, el nombre de una variable) y devuelve el objeto literal que vale, si se sabe.
_Resolutor = Callable[[str], str | None]


def _metodo_de_las_opciones(opciones: str | None, resolver: _Resolutor | None) -> str:
    """El método que fijan las opciones de fetch, axios o $.ajax. Sin opciones es GET; si las opciones vienen
    en una variable que no se puede leer en el archivo (o de una llamada), no se sabe."""
    if opciones is None:
        return "GET"
    texto = opciones.strip()
    if not _es_objeto(texto):
        texto = (resolver(texto) if resolver else None) or ""
    return _metodo_del_objeto(texto) if _es_objeto(texto) else "?"


def _url_y_metodo(
    llamado: str, argumentos: list[str], resolver: _Resolutor | None = None
) -> tuple[str | None, str]:
    """La expresión de la dirección y el método, según cómo se hace la llamada."""
    if not argumentos:
        return None, "?"
    primero = argumentos[0]
    if llamado in METODOS_HTTP:  # this.http.get(url, …), axios.post(url, …), $.get(url)
        return primero, llamado.upper()
    if llamado == "request":  # Angular: request('GET', url); axios: request({ url, method })
        literal = _texto_literal(primero)
        if literal is not None and literal.upper() in _METODOS_MAYUSCULAS:
            return (argumentos[1] if len(argumentos) > 1 else None), literal.upper()
        if _es_objeto(primero):
            return _propiedades(primero).get("url"), _metodo_del_objeto(primero)
        return primero, "?"
    # fetch(url, { method }), axios(url, config) o axios(config), $.ajax(url, config) o $.ajax(config)
    if _es_objeto(primero):
        return _propiedades(primero).get("url"), _metodo_del_objeto(primero)
    if llamado in ("axios", "ajax") and len(argumentos) == 1 and _REFERENCIA_JS.fullmatch(primero):
        objeto = resolver(primero) if resolver else None
        if objeto is not None:  # axios(config) con la configuración en una variable del archivo
            return _propiedades(objeto).get("url"), _metodo_del_objeto(objeto)
        return primero, "?"  # la variable puede ser la dirección o toda la configuración
    return primero, _metodo_de_las_opciones(argumentos[1] if len(argumentos) > 1 else None, resolver)


def _definiciones(lineas: list[str]) -> dict[str, list[_Definicion]]:
    """Las asignaciones del archivo que pueden armar una dirección: llevan texto o son una referencia."""
    tabla: dict[str, list[_Definicion]] = {}
    for numero, linea in enumerate(lineas, start=1):
        for patron, clase in (
            (_DEF_VARIABLE, "variable"),
            (_DEF_CAMPO, "campo"),
            (_DEF_PROPIEDAD, "propiedad"),
        ):
            m = patron.match(linea)
            if m is None:
                continue
            valor = m.group("valor").strip()
            con_texto = any(c in valor for c in "'\"`")
            if con_texto or (clase != "propiedad" and _REFERENCIA_JS.fullmatch(valor)):
                definicion = _Definicion(numero, clase, valor, m.groupdict().get("sangria") == "")
                tabla.setdefault(m.group("nombre").strip("'\""), []).append(definicion)
            break  # una línea define a lo más una cosa
    return tabla


def _marcador(expresion: str) -> _Pieza:
    return " ".join(expresion.split())[:120], False


def _nombre_parametro(expresion: str) -> str:
    """Cómo se muestra en el camino un valor que no se resolvió: ``${this.doc.id}`` -> ``{id}``."""
    nombres = _IDENTIFICADOR_JS.findall(expresion)
    return nombres[-1] if nombres else "valor"


def _texto_armado(piezas: list[_Pieza]) -> str:
    return "".join(texto if literal else "${" + texto + "}" for texto, literal in piezas)


def _ruta_de(piezas: list[_Pieza]) -> str | None:
    """El camino que se puede verificar con buscar_endpoint: sin servidor, sin parámetros y sin la base
    que no se pudo resolver. Lo que no se resolvió dentro del camino queda como ``{nombre}``."""
    texto = "".join(t if literal else f"\x00{_nombre_parametro(t)}\x00" for t, literal in piezas)
    texto = re.split(r"[?#]", texto, maxsplit=1)[0]
    if "://" in texto or texto.startswith("//"):
        resto = texto.split("//", 1)[1]
        texto = resto[resto.index("/") :] if "/" in resto else ""
    texto = re.sub(r"^(?:\x00[^\x00]*\x00)+", "", texto)  # la base de la dirección, que no se resolvió
    camino = re.sub(r"\x00([^\x00]*)\x00", r"{\1}", texto)
    return normalizar_ruta(camino) if camino.strip("/") else None


def _ruta_compatible(ruta: str, pedida: str) -> int:
    """¿La llamada arma la dirección pedida? Devuelve cuántos tramos literales coinciden; 0 si no la arma.

    Lo que no se resolvió coincide con cualquier tramo y a la llamada le puede faltar el principio (la base
    que no se pudo resolver). Una llamada sin ningún tramo literal, como ``${this.url}/${id}``, no cuenta:
    coincidiría con cualquier dirección.
    """
    if "/" not in pedida:
        return 0
    propia, pedido = _segmentos(ruta), _segmentos(normalizar_ruta(pedida))
    if not propia or len(propia) > len(pedido):
        return 0
    cola = pedido[len(pedido) - len(propia) :]
    if not all(_es_parametro(a) or a == b for a, b in zip(propia, cola, strict=True)):
        return 0
    return sum(1 for a in propia if not _es_parametro(a))


def _puntaje(llamada: LlamadaHttp, nombre: str | None, contiene: str | None) -> int | None:
    """``None`` si la llamada no cumple el filtro; si lo cumple, cuántos tramos literales de la dirección
    pedida coinciden (las que coinciden en más tramos van primero)."""
    if nombre and llamada.funcion != nombre:
        return None
    if not contiene:
        return 0
    tramos = _ruta_compatible(llamada.ruta, contiene) if llamada.ruta is not None else 0
    if tramos:
        return tramos
    aguja = contiene.lower()
    campos = (llamada.expresion, llamada.direccion, llamada.ruta or "", llamada.cliente)
    return 0 if any(aguja in campo.lower() for campo in campos) else None


class _Armador:
    """Arma la dirección de una llamada con lo que se puede leer en el mismo archivo."""

    def __init__(
        self, tabla: dict[str, list[_Definicion]], lineas: list[str], desde: int, hasta: int
    ) -> None:
        self._tabla = tabla
        self._lineas = lineas  # las originales: muestran de dónde salió cada valor
        self._desde, self._hasta = desde, hasta  # las líneas de la función que hace la llamada
        self.usadas: dict[int, str] = {}

    def armar(self, expresion: str, profundidad: int = 0) -> list[_Pieza]:
        piezas: list[_Pieza] = []
        for operando in _partir(expresion, "+"):
            piezas.extend(self._operando(operando, profundidad))
        return piezas

    def _operando(self, operando: str, profundidad: int) -> list[_Pieza]:
        texto = re.sub(r"\s+as\s+[\w$.<>\[\]]+$", "", operando.strip())  # quita «as string» de TypeScript
        # Paréntesis que envuelven todo el operando; en «(a) + (b)» ya se partió antes por el «+».
        while texto.startswith("(") and _argumentos(texto, 1)[1] == len(texto) - 1:
            texto = texto[1:-1].strip()
        literal = _texto_literal(texto)
        if literal is not None:
            return [(literal, True)]
        if texto.startswith("`") and _fin_cadena(texto, 0) == len(texto):
            return self._plantilla(texto, profundidad)
        if _REFERENCIA_JS.fullmatch(texto):
            return self._referencia(texto, profundidad)
        return [_marcador(texto)]

    def _plantilla(self, plantilla: str, profundidad: int) -> list[_Pieza]:
        piezas: list[_Pieza] = []
        literal: list[str] = []
        i, fin = 1, len(plantilla) - 1
        while i < fin:
            if plantilla.startswith("${", i):
                cierre = _fin_expresion(plantilla, i + 2)
                if literal:
                    piezas.append(("".join(literal), True))
                    literal = []
                piezas.extend(self.armar(plantilla[i + 2 : cierre - 1], profundidad))
                i = cierre
            elif plantilla[i] == "\\" and i + 1 < fin:
                literal.append(plantilla[i + 1])
                i += 2
            else:
                literal.append(plantilla[i])
                i += 1
        if literal:
            piezas.append(("".join(literal), True))
        return piezas

    def _referencia(self, referencia: str, profundidad: int) -> list[_Pieza]:
        partes = [p.strip() for p in referencia.replace("?.", ".").split(".")]
        definicion = self._buscar(partes)
        if definicion is None or profundidad >= _MAX_PROFUNDIDAD_ARMADO:
            return [_marcador(".".join(partes))]
        self.usadas[definicion.linea] = self._lineas[definicion.linea - 1].strip()
        return self.armar(definicion.valor, profundidad + 1)

    def objeto(self, expresion: str) -> str | None:
        """El objeto literal que vale una referencia (``opciones``, ``this.opciones``), si se define en el
        mismo archivo con un solo valor y en una línea; ``None`` si no se sabe."""
        texto = expresion.strip()
        if not _REFERENCIA_JS.fullmatch(texto):
            return None
        definicion = self._buscar([p.strip() for p in texto.replace("?.", ".").split(".")])
        if definicion is None or not _es_objeto(definicion.valor.strip()):
            return None
        self.usadas[definicion.linea] = self._lineas[definicion.linea - 1].strip()
        return definicion.valor.strip()

    def _buscar(self, partes: list[str]) -> _Definicion | None:
        candidatas = self._tabla.get(partes[-1], [])
        if len(partes) == 1:
            # Una variable de la misma función, antes de la llamada; si no, una constante del módulo.
            locales = [
                d for d in candidatas if d.clase == "variable" and self._desde <= d.linea <= self._hasta
            ]
            if locales:
                return locales[-1]
            candidatas = [d for d in candidatas if d.clase == "variable" and d.nivel_superior]
        else:  # this.url, environment.apiUrl: un campo de la clase o una propiedad de un objeto
            candidatas = [d for d in candidatas if d.clase in ("campo", "propiedad")]
        return candidatas[0] if len({d.valor for d in candidatas}) == 1 else None


def _en_blanco(texto: str) -> str:
    return re.sub(r"[^\n]", " ", texto)


_BLOQUE_SCRIPT = re.compile(r"<script\b[^>]*>(.*?)</script\s*>", re.IGNORECASE | re.DOTALL)


def _solo_scripts(texto: str) -> str:
    """El código de los bloques ``<script>`` de un componente de Vue; lo demás queda en blanco, sin cambiar los
    números de línea."""
    partes: list[str] = []
    desde = 0
    for m in _BLOQUE_SCRIPT.finditer(texto):
        partes += [_en_blanco(texto[desde : m.start(1)]), m.group(1)]
        desde = m.end(1)
    partes.append(_en_blanco(texto[desde:]))
    return "".join(partes)


class AnalizadorRepositorio:
    def __init__(self, raiz: Path) -> None:
        self.raiz = Path(raiz).resolve()
        if not self.raiz.is_dir():
            raise FileNotFoundError(f"No existe el repositorio: {self.raiz}")
        # La copia que se analiza. El índice de rutas y la revisión que obtener_logs compara con la imagen son
        # de esta copia; si alguien vuelve a sincronizar, la firma cambia y hay que crear otro analizador.
        self.firma = firma_de_copia(self.raiz)
        self._revision = None if self.firma.revision is None else interpretar_revision(self.firma.revision)
        self._modulos: dict[str, _Modulo] | None = None
        self._constantes: dict[str, set[str]] = {}
        self._rutas: list[RutaBackend] | None = None
        self._padres: dict[tuple[str, str], list[tuple[tuple[str, str], str | None]]] = {}
        # El analizador se comparte entre diagnósticos simultáneos de la misma app.
        self._candado = threading.Lock()

    def vigente(self, raiz: Path | None = None) -> bool:
        """¿La copia sigue siendo la que se analiza? Es falso si se volvió a sincronizar (cambió la carpeta o su
        ``.revision``) o si ``raiz``, la carpeta que dice el catálogo, ya es otra."""
        try:
            if raiz is not None and Path(raiz).resolve() != self.raiz:
                return False
            return firma_de_copia(self.raiz) == self.firma
        except OSError:
            return False

    # ------------------------------------------------------------------ archivos
    def _archivos(self, extensiones: set[str]) -> list[Path]:
        encontrados: list[Path] = []
        for carpeta, subcarpetas, archivos in os.walk(self.raiz, followlinks=False):
            subcarpetas[:] = sorted(
                d
                for d in subcarpetas
                if d not in DIRECTORIOS_EXCLUIDOS
                and not d.startswith("instantclient")
                and not es_enlace(os.path.join(carpeta, d))  # os.walk sí entra a las uniones de Windows
            )
            for nombre in sorted(archivos):
                ruta = Path(carpeta) / nombre
                if ruta.suffix.lower() not in extensiones or es_enlace(ruta):
                    continue
                try:
                    if ruta.stat().st_size > MAX_BYTES_ARCHIVO:
                        continue
                except OSError:
                    continue
                encontrados.append(ruta)
                if len(encontrados) >= MAX_ARCHIVOS:
                    return encontrados
        return encontrados

    def _relativa(self, ruta: Path) -> str:
        return ruta.relative_to(self.raiz).as_posix()

    def revision(self) -> dict[str, str] | None:
        """Qué código hay en la copia que se analiza, según su ``.revision`` (el que dejó agente-sincronizar),
        leído al crear el analizador; ``None`` si no hay."""
        return None if self._revision is None else dict(self._revision)

    @staticmethod
    def _leer(ruta: Path) -> str | None:
        try:
            return ruta.read_text(encoding="utf-8", errors="replace")
        except OSError:
            return None

    # ------------------------------------------------------------------ índice de rutas
    def _valor_texto(self, expr: ast.expr | None) -> str | None:
        """Texto de una expresión si es literal o una constante conocida; ``None`` si no se sabe."""
        if expr is None:
            return ""
        if isinstance(expr, ast.Constant) and isinstance(expr.value, str):
            return expr.value
        nombre = (
            expr.attr if isinstance(expr, ast.Attribute) else expr.id if isinstance(expr, ast.Name) else None
        )
        if nombre is not None:
            valores = self._constantes.get(nombre, set())
            return next(iter(valores)) if len(valores) == 1 else None
        if isinstance(expr, ast.JoinedStr):
            partes: list[str] = []
            for valor in expr.values:
                texto = self._valor_texto(valor.value if isinstance(valor, ast.FormattedValue) else valor)
                if texto is None:
                    return None
                partes.append(texto)
            return "".join(partes)
        return None

    def _indexar_modulo(self, ruta: Path) -> _Modulo | None:
        texto = self._leer(ruta)
        if texto is None:
            return None
        try:
            arbol = _analizar(texto)
        except (SyntaxError, ValueError):
            return None
        relativa = self._relativa(ruta)
        nombre = relativa[:-3].replace("/", ".")
        if nombre.endswith(".__init__"):
            nombre = nombre[: -len(".__init__")]
        modulo = _Modulo(archivo=relativa, nombre=nombre)
        paquete = nombre.split(".")[:-1]

        for nodo in ast.walk(arbol):
            if isinstance(nodo, ast.Import):
                for alias in nodo.names:
                    if alias.asname:
                        modulo.importados[alias.asname] = (alias.name, None)
                    else:
                        modulo.importados[alias.name.split(".")[0]] = (alias.name.split(".")[0], None)
            elif isinstance(nodo, ast.ImportFrom):
                base = nodo.module or ""
                if nodo.level:
                    ancla = paquete[: len(paquete) - (nodo.level - 1)] if nodo.level > 1 else paquete
                    base = ".".join([*ancla, base] if base else ancla)
                for alias in nodo.names:
                    modulo.importados[alias.asname or alias.name] = (base, alias.name)
            elif isinstance(nodo, ast.Assign | ast.AnnAssign):
                objetivos = nodo.targets if isinstance(nodo, ast.Assign) else [nodo.target]
                valor = nodo.value
                if len(objetivos) != 1 or not isinstance(objetivos[0], ast.Name) or valor is None:
                    continue
                variable = objetivos[0].id
                if isinstance(valor, ast.Constant) and isinstance(valor.value, str) and variable.isupper():
                    self._constantes.setdefault(variable, set()).add(valor.value)
                elif isinstance(valor, ast.Call):
                    funcion = valor.func
                    llamado = (
                        funcion.attr if isinstance(funcion, ast.Attribute) else getattr(funcion, "id", "")
                    )
                    if llamado == "APIRouter":
                        prefijo = next((k.value for k in valor.keywords if k.arg == "prefix"), None)
                        # Aunque sea literal, se resuelve al final: puede ser una constante de otro módulo.
                        modulo.routers[variable] = "" if prefijo is None else None
                        if prefijo is not None:
                            modulo.prefijos_router[variable] = prefijo
                    elif llamado == "FastAPI":
                        modulo.apps.add(variable)
            elif isinstance(nodo, ast.FunctionDef | ast.AsyncFunctionDef):
                for decorador in nodo.decorator_list:
                    self._indexar_decorador(modulo, nodo, decorador)
            elif isinstance(nodo, ast.Call):
                funcion = nodo.func
                if (
                    isinstance(funcion, ast.Attribute)
                    and funcion.attr == "include_router"
                    and isinstance(funcion.value, ast.Name)
                    and nodo.args
                ):
                    prefijo = next((k.value for k in nodo.keywords if k.arg == "prefix"), None)
                    modulo.includes.append((funcion.value.id, nodo.args[0], prefijo))
        return modulo

    def _indexar_decorador(
        self, modulo: _Modulo, funcion: ast.FunctionDef | ast.AsyncFunctionDef, decorador: ast.expr
    ) -> None:
        if not (
            isinstance(decorador, ast.Call)
            and isinstance(decorador.func, ast.Attribute)
            and isinstance(decorador.func.value, ast.Name)
        ):
            return
        atributo = decorador.func.attr.lower()
        if atributo not in METODOS_HTTP and atributo != "api_route":
            return
        expr_ruta = (
            decorador.args[0]
            if decorador.args
            else next((k.value for k in decorador.keywords if k.arg == "path"), None)
        )
        ruta = (
            expr_ruta.value
            if isinstance(expr_ruta, ast.Constant) and isinstance(expr_ruta.value, str)
            else None
        )
        metodos = [atributo.upper()]
        if atributo == "api_route":
            lista = next((k.value for k in decorador.keywords if k.arg == "methods"), None)
            metodos = (
                [
                    e.value.upper()
                    for e in lista.elts
                    if isinstance(e, ast.Constant) and isinstance(e.value, str)
                ]
                if isinstance(lista, ast.List | ast.Tuple)
                else ["GET"]
            )
        for metodo in metodos:
            modulo.rutas.append(
                (
                    decorador.func.value.id,
                    metodo,
                    ruta if ruta is not None else RUTA_DINAMICA,
                    funcion.lineno,
                    funcion.name,
                )
            )

    def _buscar_modulo(self, nombre: str, desde: _Modulo) -> _Modulo | None:
        assert self._modulos is not None
        candidatos = [
            m for m in self._modulos.values() if m.nombre == nombre or m.nombre.endswith("." + nombre)
        ]
        if not candidatos:
            return None
        if len(candidatos) > 1:  # se prefiere el que comparte más carpetas con quien importa
            base = desde.archivo.split("/")

            def _compartidas(m: _Modulo) -> int:
                partes = m.archivo.split("/")
                return next(
                    (i for i, (a, b) in enumerate(zip(base, partes, strict=False)) if a != b),
                    min(len(base), len(partes)),
                )

            candidatos.sort(key=_compartidas, reverse=True)
        return candidatos[0]

    def _resolver_router(self, modulo: _Modulo, expr: ast.expr) -> tuple[_Modulo, str] | None:
        if isinstance(expr, ast.Name):
            if expr.id in modulo.routers or expr.id in modulo.apps:
                return modulo, expr.id
            importado = modulo.importados.get(expr.id)
            if importado and importado[1]:
                destino = self._buscar_modulo(importado[0], modulo)
                if destino and (importado[1] in destino.routers or importado[1] in destino.apps):
                    return destino, importado[1]
            return None
        if isinstance(expr, ast.Attribute) and isinstance(expr.value, ast.Name):
            importado = modulo.importados.get(expr.value.id)
            if importado:
                nombre = (
                    f"{importado[0]}.{importado[1]}"
                    if importado[1] and importado[0]
                    else importado[1] or importado[0]
                )
                destino = self._buscar_modulo(nombre, modulo)
                if destino and expr.attr in destino.routers:
                    return destino, expr.attr
        return None

    def _prefijos(self, nodo: tuple[str, str], profundidad: int = 0) -> list[tuple[str, bool]]:
        """Prefijos completos posibles de un router: (prefijo, ¿resuelto hasta la aplicación?)."""
        assert self._modulos is not None
        modulo = self._modulos[nodo[0]]
        if nodo[1] in modulo.apps:
            return [("", True)]
        propio = modulo.routers.get(nodo[1])
        enlaces = self._padres.get(nodo, [])
        if not enlaces or profundidad > 8:
            return [(propio or "", False)]
        salida: list[tuple[str, bool]] = []
        for padre, prefijo in enlaces:
            for prefijo_padre, resuelto in self._prefijos(padre, profundidad + 1):
                if prefijo is None or propio is None:
                    salida.append((propio or "", False))
                else:
                    salida.append((_unir(prefijo_padre, prefijo, propio), resuelto))
        return salida

    def _indexar(self) -> None:
        """Arma el índice una sola vez y lo publica solo cuando está completo.

        Dos diagnósticos simultáneos de la misma app comparten este analizador: el segundo espera
        al candado en vez de leer un índice a medias.
        """
        if self._rutas is not None:
            return
        with self._candado:
            if self._rutas is None:  # otro hilo pudo terminarlo mientras este esperaba
                self._rutas = self._construir_indice()

    def _construir_indice(self) -> list[RutaBackend]:
        self._modulos, self._constantes, self._padres = {}, {}, {}
        for ruta in self._archivos({".py"}):
            modulo = self._indexar_modulo(ruta)
            if modulo is not None:
                self._modulos[modulo.archivo] = modulo
        # Con todas las constantes cargadas ya se pueden resolver los prefijos propios de cada router.
        for modulo in self._modulos.values():
            for variable, expr in modulo.prefijos_router.items():
                modulo.routers[variable] = self._valor_texto(expr)
        for modulo in self._modulos.values():
            for variable_padre, expr_hijo, expr_prefijo in modulo.includes:
                if variable_padre not in modulo.routers and variable_padre not in modulo.apps:
                    continue
                hijo = self._resolver_router(modulo, expr_hijo)
                if hijo is None:
                    continue
                enlace = ((modulo.archivo, variable_padre), self._valor_texto(expr_prefijo))
                self._padres.setdefault((hijo[0].archivo, hijo[1]), []).append(enlace)

        rutas: list[RutaBackend] = []
        for modulo in self._modulos.values():
            for variable, metodo, ruta_local, linea, funcion in modulo.rutas:
                if variable in modulo.apps:
                    prefijos = [("", True)]
                elif variable in modulo.routers:
                    prefijos = self._prefijos((modulo.archivo, variable))
                else:
                    continue  # un decorador .get() que no es de un router conocido
                for prefijo, resuelto in dict.fromkeys(prefijos):
                    dinamica = ruta_local == RUTA_DINAMICA
                    completa = _unir(prefijo, "" if dinamica else ruta_local)
                    rutas.append(
                        RutaBackend(
                            metodo=metodo,
                            ruta=f"{completa.rstrip('/')}/{RUTA_DINAMICA}" if dinamica else completa,
                            archivo=modulo.archivo,
                            linea=linea,
                            funcion=funcion,
                            prefijos_resueltos=resuelto and not dinamica,
                        )
                    )
        if not self.vigente():
            # Se volvió a sincronizar mientras se leía: el índice podría mezclar dos copias. No se publica
            # (``_rutas`` sigue en ``None``) y la siguiente consulta crea otro analizador.
            self._modulos, self._constantes, self._padres = None, {}, {}
            raise ErrorConector(
                "La copia del código cambió mientras se leía (se volvió a sincronizar). Repite la consulta."
            )
        return sorted(set(rutas), key=lambda r: (r.ruta, r.metodo, r.archivo, r.linea))

    def rutas(self) -> list[RutaBackend]:
        self._indexar()
        assert self._rutas is not None
        return self._rutas

    # ------------------------------------------------------------------ búsqueda de endpoint
    def buscar_endpoint(self, metodo: str, ruta: str) -> ResultadoEndpoint:
        metodo = metodo.upper()
        camino = normalizar_ruta(ruta)
        pedido = _segmentos(camino)
        rutas = self.rutas()
        resultado = ResultadoEndpoint(metodo=metodo, ruta=camino, total_rutas=len(rutas))

        for r in rutas:
            if r.prefijos_resueltos and _coincide(_segmentos(r.ruta), pedido):
                (resultado.exactas if r.metodo == metodo else resultado.otro_metodo).append(r)
        if resultado.exactas:
            return resultado

        # Mismo final con otro prefijo: el ingress o el contexto pueden agregar tramos.
        for r in rutas:
            patron = _segmentos(r.ruta)
            if r.metodo != metodo or not patron or RUTA_DINAMICA in patron:
                continue
            inicio = 0 if not r.prefijos_resueltos else 1
            for k in range(inicio, len(pedido)):
                if _coincide(patron, pedido[k:]):
                    resultado.por_sufijo.append((r, "/" + "/".join(pedido[:k]) if k else ""))
                    break

        # Rutas que cuelgan de la dirección pedida: suele faltar un tramo en quien llama.
        vistos: set[RutaBackend] = set()
        for k in range(0, max(len(pedido), 1)):
            base = pedido[k:]
            if not base:
                break
            for r in rutas:
                patron = _segmentos(r.ruta)
                if len(patron) > len(base) and _coincide(patron[: len(base)], base) and r not in vistos:
                    if k == 0 or not r.prefijos_resueltos or len(base) >= 2:
                        resultado.hijas.append(r)
                        vistos.add(r)
            if resultado.hijas:
                break
        resultado.hijas.sort(key=lambda r: (r.metodo != metodo, r.ruta))

        # Rutas que terminan igual que la petición: a la petición puede faltarle un tramo intermedio.
        def _final_comun(r: RutaBackend) -> int:
            patron = _segmentos(r.ruta)
            literales = 0
            for a, b in zip(reversed(patron), reversed(pedido), strict=False):
                if _es_parametro(a):
                    continue
                if a != b:
                    break
                literales += 1
            return literales  # solo cuentan los tramos literales: un parámetro coincide con cualquier cosa

        ya_listadas = {r for r, _ in resultado.por_sufijo} | set(resultado.hijas) | set(resultado.otro_metodo)
        con_final = [
            r
            for r in rutas
            if r.metodo == metodo
            and r not in ya_listadas
            and RUTA_DINAMICA not in r.ruta
            and _final_comun(r) >= 2
        ]
        resultado.mismo_final = sorted(con_final, key=lambda r: (-_final_comun(r), len(r.ruta)))[:5]

        if not (resultado.otro_metodo or resultado.por_sufijo or resultado.hijas or resultado.mismo_final):

            def _comunes(r: RutaBackend) -> int:
                patron = _segmentos(r.ruta)
                return next(
                    (
                        i
                        for i, (a, b) in enumerate(zip(patron, pedido, strict=False))
                        if a != b and not _es_parametro(a)
                    ),
                    min(len(patron), len(pedido)),
                )

            candidatas = sorted(
                (r for r in rutas if _comunes(r) > 0), key=lambda r: (-_comunes(r), len(r.ruta))
            )
            resultado.cercanas = candidatas[:8]
        return resultado

    # ------------------------------------------------------------------ localizar funciones
    def localizar_funcion(
        self,
        nombre: str | None = None,
        contiene: str | None = None,
        max_resultados: int = 5,
        max_lineas: int = 60,
    ) -> list[UbicacionCodigo]:
        if not nombre and not contiene:
            raise ValueError("Indica el nombre de la función o un texto que contenga")
        resultados: list[UbicacionCodigo] = []
        for ruta in self._archivos({".py"} | EXTENSIONES_FRONT):
            if len(resultados) >= max_resultados:
                break
            if _NO_SE_ANALIZAN.search(ruta.name):
                continue
            texto = self._leer(ruta)
            if texto is None:
                continue
            if contiene and contiene.lower() not in texto.lower():
                continue
            if nombre and nombre.lower() not in texto.lower():
                continue
            lineas = texto.splitlines()
            relativa = self._relativa(ruta)
            if ruta.suffix == ".py":
                encontrados = self._buscar_python(relativa, texto, lineas, nombre, contiene, max_lineas)
            else:
                encontrados = self._buscar_front(relativa, lineas, nombre, contiene, max_lineas)
            resultados.extend(encontrados[: max_resultados - len(resultados)])
        return resultados

    @staticmethod
    def _recorte(
        lineas: list[str], inicio: int, fin: int, foco: int | None, max_lineas: int
    ) -> tuple[int, int, str]:
        """Devuelve (primera, última, texto numerado) sin pasar de ``max_lineas``."""
        if fin - inicio + 1 > max_lineas:
            centro = foco if foco is not None else inicio
            mitad = max_lineas // 2
            inicio_recorte = max(inicio, min(centro - mitad, fin - max_lineas + 1))
            inicio, fin = inicio_recorte, min(fin, inicio_recorte + max_lineas - 1)
        return inicio, fin, _numerar(lineas[inicio - 1 : fin], inicio)

    def _buscar_python(
        self,
        archivo: str,
        texto: str,
        lineas: list[str],
        nombre: str | None,
        contiene: str | None,
        max_lineas: int,
    ) -> list[UbicacionCodigo]:
        try:
            arbol = _analizar(texto)
        except (SyntaxError, ValueError):
            return []
        funciones: list[tuple[str, int, int]] = []
        for nodo in ast.walk(arbol):
            if isinstance(nodo, ast.FunctionDef | ast.AsyncFunctionDef):
                inicio = min([nodo.lineno, *(d.lineno for d in nodo.decorator_list)])
                funciones.append((nodo.name, inicio, nodo.end_lineno or nodo.lineno))

        salida: list[UbicacionCodigo] = []
        if contiene:
            aguja = contiene.lower()
            por_funcion: dict[tuple[str, int, int], int] = {}
            for numero, linea in enumerate(lineas, start=1):
                if aguja not in linea.lower():
                    continue
                envolventes = [f for f in funciones if f[1] <= numero <= f[2]]
                if nombre:
                    envolventes = [f for f in envolventes if f[0] == nombre]
                    if not envolventes:
                        continue
                # La función más interna que contiene la línea; si no hay, el módulo.
                clave = (
                    min(envolventes, key=lambda f: f[2] - f[1])
                    if envolventes
                    else ("<módulo>", max(1, numero - 10), min(len(lineas), numero + 10))
                )
                por_funcion.setdefault(clave, numero)
            for (nombre_funcion, inicio, fin), foco in por_funcion.items():
                a, b, fragmento = self._recorte(lineas, inicio, fin, foco, max_lineas)
                salida.append(UbicacionCodigo(archivo, nombre_funcion, "python", a, b, foco, fragmento))
            return salida

        exactas = [f for f in funciones if f[0] == nombre]
        candidatas = exactas or [f for f in funciones if nombre and nombre.lower() in f[0].lower()]
        for nombre_funcion, inicio, fin in candidatas:
            a, b, fragmento = self._recorte(lineas, inicio, fin, None, max_lineas)
            salida.append(UbicacionCodigo(archivo, nombre_funcion, "python", a, b, None, fragmento))
        return salida

    @staticmethod
    def _declaracion_front(linea: str) -> str | None:
        for patron in (_DECLARACION_TS, _FLECHA_TS):
            m = patron.match(linea)
            if m and m.group("nombre") not in _NO_SON_FUNCIONES:
                return m.group("nombre")
        return None

    @staticmethod
    def _fin_bloque(lineas: list[str], inicio: int, tope: int = 200) -> int:
        """Línea donde cierra el bloque que abre en ``inicio`` (conteo simple de llaves)."""
        profundidad = 0
        abierto = False
        for numero in range(inicio, min(len(lineas), inicio + tope) + 1):
            linea = lineas[numero - 1]
            profundidad += linea.count("{") - linea.count("}")
            abierto = abierto or "{" in linea
            if abierto and profundidad <= 0:
                return numero
        return min(len(lineas), inicio + tope)

    def _buscar_front(
        self, archivo: str, lineas: list[str], nombre: str | None, contiene: str | None, max_lineas: int
    ) -> list[UbicacionCodigo]:
        lenguaje = "typescript" if Path(archivo).suffix.lower() in EXTENSIONES_TYPESCRIPT else "javascript"
        salida: list[UbicacionCodigo] = []
        if contiene:
            aguja = contiene.lower()
            vistos: set[tuple[str, int]] = set()
            for numero, linea in enumerate(lineas, start=1):
                if aguja not in linea.lower():
                    continue
                nombre_funcion, inicio = "<archivo>", max(1, numero - 12)
                for anterior in range(numero, max(0, numero - 80), -1):
                    declarada = self._declaracion_front(lineas[anterior - 1])
                    if declarada:
                        nombre_funcion, inicio = declarada, anterior
                        break
                if nombre and nombre_funcion != nombre:
                    continue
                if (nombre_funcion, inicio) in vistos:
                    continue
                vistos.add((nombre_funcion, inicio))
                fin = (
                    self._fin_bloque(lineas, inicio)
                    if nombre_funcion != "<archivo>"
                    else min(len(lineas), numero + 12)
                )
                a, b, fragmento = self._recorte(lineas, inicio, max(fin, numero), numero, max_lineas)
                salida.append(UbicacionCodigo(archivo, nombre_funcion, lenguaje, a, b, numero, fragmento))
            return salida

        for numero, linea in enumerate(lineas, start=1):
            if self._declaracion_front(linea) == nombre:
                fin = self._fin_bloque(lineas, numero)
                a, b, fragmento = self._recorte(lineas, numero, fin, None, max_lineas)
                salida.append(UbicacionCodigo(archivo, nombre or "", lenguaje, a, b, None, fragmento))
        return salida

    # ------------------------------------------------------------------ llamadas HTTP del frontend
    def llamadas_http(
        self, nombre: str | None = None, contiene: str | None = None, max_resultados: int = 5
    ) -> tuple[list[LlamadaHttp], int]:
        """Las llamadas HTTP del frontend con la dirección que arman: las primeras y el total que coincide.

        ``nombre`` filtra por la función que hace la llamada. ``contiene`` filtra por un texto de la llamada
        o de la dirección armada, o por una dirección (``/svc/documentos/123``) que la llamada pueda armar;
        las que coinciden en más tramos de la dirección van primero.
        """
        coincidencias: list[tuple[int, int, LlamadaHttp]] = []  # (puntaje, orden en los archivos, llamada)
        for ruta in self._archivos(EXTENSIONES_LLAMADAS):
            if _NO_SE_ANALIZAN.search(ruta.name):
                continue
            texto = self._leer(ruta)
            if texto is None or not _PISTA_HTTP.search(texto):
                continue
            if ruta.suffix.lower() == ".vue":
                texto = _solo_scripts(texto)  # la plantilla y los estilos no hacen llamadas
            for llamada in self._llamadas_en_archivo(self._relativa(ruta), texto):
                puntaje = _puntaje(llamada, nombre, contiene)
                if puntaje is not None:
                    coincidencias.append((puntaje, len(coincidencias), llamada))
        coincidencias.sort(key=lambda c: (-c[0], c[1]))
        return [llamada for _, _, llamada in coincidencias[:max_resultados]], len(coincidencias)

    def _llamadas_en_archivo(self, archivo: str, texto: str) -> list[LlamadaHttp]:
        limpio = _sin_comentarios(texto)  # una llamada comentada no cuenta
        candidatas: list[tuple[int, str, str, int]] = []  # (inicio, cliente, llamado, posición tras «(»)
        for m in _LLAMADA_METODO.finditer(limpio):
            receptor, inicio = _receptor(limpio, m.start())
            ultimo = receptor.rsplit(".", 1)[-1]
            llamado = m.group("metodo").lower()
            if not ultimo or not _CLIENTE_HTTP.search(ultimo) or _NO_ES_CLIENTE.search(ultimo):
                continue  # form.get('campo'), params.get('id'), mapa.get(clave)…
            if llamado == "ajax" and ultimo.lower() not in ("$", "jquery"):
                continue
            candidatas.append((inicio, f"{receptor}.{llamado}", llamado, m.end()))
        for m in _LLAMADA_FUNCION.finditer(limpio):
            cliente = (
                re.sub(r"\s+", "", m.group(0)).split("<", 1)[0].rstrip("(")
            )  # fetch, window.fetch, axios
            candidatas.append((m.start(), cliente, m.group("funcion"), m.end()))
        if not candidatas:
            return []

        lineas = texto.split("\n")
        inicios = [0, *(m.end() for m in re.finditer("\n", limpio))]
        tabla = _definiciones(limpio.split("\n"))
        llamadas: list[LlamadaHttp] = []
        for inicio, cliente, llamado, abre in sorted(candidatas):
            argumentos, cierre = _argumentos(limpio, abre)
            if llamado in ("fetch", "axios") and _DECLARACION_TRAS_PARENTESIS.match(limpio, cierre + 1):
                continue  # la declaración de un método que se llama fetch, no una llamada
            linea = bisect.bisect_right(inicios, inicio)
            ultima = bisect.bisect_right(inicios, cierre)
            funcion, desde = self._funcion_de(lineas, linea)
            armador = _Armador(tabla, lineas, desde, linea)
            expresion, metodo = _url_y_metodo(llamado, argumentos, armador.objeto)
            if not expresion:
                continue
            piezas = armador.armar(expresion)
            fin = min(ultima, linea + MAX_LINEAS_LLAMADA - 1)
            fragmento = _numerar([t.rstrip("\r") for t in lineas[linea - 1 : fin]], linea)
            if fin < ultima:
                fragmento += "\n    ⋯"
            llamadas.append(
                LlamadaHttp(
                    archivo=archivo,
                    linea=linea,
                    funcion=funcion,
                    cliente=cliente,
                    metodo=metodo,
                    expresion=" ".join(expresion.split())[:300],
                    direccion=_texto_armado(piezas),
                    ruta=_ruta_de(piezas),
                    definiciones=tuple(sorted(armador.usadas.items())),
                    fragmento=fragmento,
                )
            )
        return llamadas

    def _funcion_de(self, lineas: list[str], numero: int) -> tuple[str, int]:
        """La función o el método que contiene la línea ``numero`` y la línea donde empieza."""
        for anterior in range(numero, max(0, numero - 80), -1):
            declarada = self._declaracion_front(lineas[anterior - 1])
            if declarada:
                return declarada, anterior
        return "<archivo>", max(1, numero - 12)
