"""Sincronizador del código: deja una copia de solo lectura del código de cada app en su carpeta (fase 4).

Es el comando aparte ``agente-sincronizar``. No es un conector ni una herramienta del modelo: escribe archivos y
corre svn y git, así que vive fuera de ``conectores/`` y no va en la imagen del servicio (regla 1). El servicio
del agente nunca lo importa ni lo ejecuta: lo corre una persona antes de diagnosticar.

Para cada app con ``origen_codigo`` en el catálogo:

1. Trae la revisión pedida a la carpeta temporal del sistema: ``svn export`` (solo la subcarpeta ``ruta``) o
   ``git clone --depth 1``. Lo que se trae completo (``.git``, manifiestos, lo que está fuera de ``ruta``) nunca
   queda junto a las copias que lee el agente, ni siquiera si el proceso muere a medias.
2. Copia, a una carpeta temporal junto al destino, solo la subcarpeta ``ruta``, sin ``.git`` y sin lo excluido:
   los patrones de ``excluir`` y la lista base, que siempre aplica (``EXCLUSION_BASE`` y los manifiestos de
   Kubernetes con ``kind: Secret`` o ``secretGenerator``). Los enlaces simbólicos y las uniones de Windows no se
   copian ni se siguen. Lo que no se puede leer detiene la copia: una copia incompleta daría ``ruta_no_existe``
   falsos.
3. Escribe el archivo ``.revision`` y marca los archivos como solo lectura.
4. Al final reemplaza la copia anterior. Si algo falla antes, la anterior queda como estaba. Solo se reemplaza
   una carpeta vacía o una copia que dejó este comando (su ``.revision`` lleva la marca ``MARCA_REVISION``):
   nunca una carpeta ajena ni una copia de trabajo de svn o git.

Antes de copiar revisa que la carpeta de la app no comparta lugar con la de otra app del catálogo (ni dentro ni
encima) y que, si queda dentro de una copia de trabajo de git o svn, vaya en la carpeta ``repos/`` de su raíz y,
con git, que git la ignore: el código de las apps nunca debe quedar a un commit de subirse ni al alcance de
Claude Code.

Las credenciales nunca van en el catálogo ni en la línea de comandos: se usan las que ya guardan svn (su
caché de autenticación) y git (el credential helper), siempre en modo no interactivo. Si falta una
credencial, el comando falla en lugar de preguntar. Los subprocesos se llaman con lista de argumentos, sin
shell y sin las variables que apuntarían git a otro repositorio ni las del agente.

Uso::

    agente-sincronizar --catalogo RUTA          # tiene prioridad sobre AGENTE_CATALOGO_APPS
    agente-sincronizar                          # el catálogo de AGENTE_CATALOGO_APPS (variable o .env)
    agente-sincronizar --app nombre-de-la-app   # solo esa app (se puede repetir)

Con el catálogo real lo corre una persona, no Claude Code: la salida lleva nombres internos, direcciones y
rutas. En la laptop eso incluye la forma sin ``--catalogo``, porque el ``.env`` apunta al catálogo real.
Termina en 0 si todo se copió, en 1 si hubo problemas (también si quedó una carpeta temporal sin borrar) y en 2
si el catálogo no se puede cargar.
"""

from __future__ import annotations

import argparse
import codecs
import glob
import json
import locale
import os
import re
import shutil
import stat
import subprocess
import sys
import tempfile
import traceback
from collections.abc import Iterable, Iterator
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import quote

import yaml

from agente_diagnostico.catalogo import AppCatalogo, AppDesconocida, Catalogo, OrigenCodigo
from agente_diagnostico.conectores.repositorio import (
    ARCHIVO_REVISION,
    es_enlace,
    interpretar_revision,
    leer_texto_revision,
)
from agente_diagnostico.herramientas_cli import (
    CatalogoNoCargado,
    escapar_caracteres_no_codificables,
    obtener_catalogo,
)
from agente_diagnostico.modelos import ahora

TIEMPO_MAXIMO_S = 1800  # por cada llamada a svn o git
# Siempre se excluyen, aunque no estén en «excluir». Se comparan con el nombre, a cualquier profundidad.
EXCLUSION_BASE = (
    ".env", ".env.*", ".env-*", ".env_*", ".envrc", "*.env",      # variables de entorno (qa.env, secrets.env)
    "*.pem", "*.key", "*.p12", "*.pfx", "*.jks", "*.keystore",    # llaves, certificados y almacenes de llaves
    "*.sso", "*.kdbx",                                            # wallets de Oracle y bóvedas de KeePass
    ".npmrc", ".pypirc", ".netrc", "_netrc", ".git-credentials",  # archivos de credenciales
    "id_rsa", "id_dsa", "id_ecdsa", "id_ed25519", "*.ppk",        # llaves de ssh, también las de PuTTY
)  # fmt: skip
METADATOS_VCS = frozenset({".git", ".svn", ".hg"})  # no se copian ni cuentan como excluidos
# La primera línea del .revision que escribe este comando: así se reconoce una copia propia. Un .revision
# cualquiera (el que versiona un repositorio o el que alguien escribió a mano) no basta para reemplazar la carpeta.
MARCA_REVISION = "# Escrito por agente-sincronizar"
CLAVES_REVISION = frozenset({"tipo", "url", "revision", "fecha"})
ENTORNO_NO_INTERACTIVO = {
    "GIT_TERMINAL_PROMPT": "0",  # git no pide usuario ni contraseña en la terminal
    "GIT_ASKPASS": "",  # ni con el programa auxiliar de un editor
    "SSH_ASKPASS_REQUIRE": "never",  # ssh tampoco abre una ventana para preguntar
    "GCM_INTERACTIVE": "never",  # ni Git Credential Manager, el de Git para Windows
}
# Las variables con que git apunta a otro repositorio (las de «git rev-parse --local-env-vars»; git las exporta
# al correr sus ganchos). Heredadas, el clon escribiría su índice o sus archivos fuera de la carpeta temporal.
VARIABLES_LOCALES_GIT = frozenset(
    {
        "GIT_ALTERNATE_OBJECT_DIRECTORIES", "GIT_CONFIG", "GIT_CONFIG_PARAMETERS", "GIT_CONFIG_COUNT",
        "GIT_OBJECT_DIRECTORY", "GIT_DIR", "GIT_WORK_TREE", "GIT_IMPLICIT_WORK_TREE", "GIT_GRAFT_FILE",
        "GIT_INDEX_FILE", "GIT_NO_REPLACE_OBJECTS", "GIT_REPLACE_REF_BASE", "GIT_PREFIX", "GIT_SHALLOW_FILE",
        "GIT_COMMON_DIR", "GIT_NAMESPACE",
    }
)  # fmt: skip
# Tampoco pasan a svn ni a git: los valores de «git -c» (GIT_CONFIG_KEY_n…), las variables del agente (pueden
# llevar la clave de Oracle) y las del proveedor de IA.
PREFIJOS_QUE_NO_PASAN = ("GIT_CONFIG_KEY_", "GIT_CONFIG_VALUE_", "AGENTE_", "ANTHROPIC_")
SOLO_LECTURA = stat.S_IRUSR | stat.S_IRGRP | stat.S_IROTH
PREFIJO_DESCARGA = "agente-sincronizar-"  # las descargas completas, en la carpeta temporal del sistema
SUFIJO_TRABAJO = ".sincronizando-"  # la copia filtrada, junto al destino: .<carpeta>.sincronizando-xxxx

# kind: Secret en YAML o JSON: con comillas o sin ellas, con !!str y aunque el valor vaya en la línea siguiente.
# También kind: SecretGenerator, el generador de kustomize, que lleva los valores en claro.
_KINDS_SECRETOS = frozenset({"Secret", "SecretGenerator"})
_KIND_SECRET = re.compile(
    r"""(?:^|[\s{,\[])["']?kind["']?\s*:\s*(?:!!str\s+)?["']?Secret(?:Generator)?["']?\s*(?:[,}\]#]|$)""",
    re.MULTILINE,
)
# secretGenerator de un kustomization.yaml: sus literals llevan los valores en claro y no dicen kind: Secret.
_CLAVE_SECRET_GENERATOR = "secretGenerator"
_SECRET_GENERATOR = re.compile(r"""(?:^|[\s{,\[])["']?secretGenerator["']?\s*:""", re.MULTILINE)
_MANIFIESTOS = (".yaml", ".yml", ".json", ".tpl", ".j2", ".jinja")  # también las plantillas (Helm, Jinja)
# Un archivo más grande no se lee como YAML: si el patrón no lo resuelve y es candidato (menciona «Secret», aunque
# sea en un comentario, o lleva una etiqueta que puede valer !!binary), no se puede revisar y se trata como secreto.
MAX_BYTES_YAML = 2_000_000
MAX_NIVELES_YAML = 200  # ningún manifiesto anida tanto; con miles de niveles el lector de YAML agota la pila
# Una etiqueta de YAML que puede valer ``!!binary``: «!!» o «!<» en posición de etiqueta (también tras el BOM que
# libyaml se salta al inicio de cualquier línea) o una directiva %TAG, sin la cual ``!algo`` y ``!e!algo`` no
# llegan a tag:yaml.org,2002:binary. La palabra «Secret» puede ir codificada así: el texto se lee como YAML
# aunque no la mencione. Un «!=» o un «Bonjour !» no cuentan.
_POSIBLE_ETIQUETA = re.compile(r"(?:^|[\s\[{,:\ufeff])![!<]|%TAG", re.MULTILINE)
_NO_PERMITIDO = yaml.reader.Reader.NON_PRINTABLE  # los caracteres que el lector de YAML rechaza
_ETIQUETA_BINARIA = "tag:yaml.org,2002:binary"  # go-yaml v2, el de kubectl, la convierte en una cadena
# Los escapes con que YAML y JSON escriben una letra (\x53, \u0053, \U00000053) y el corte de línea con barra
# invertida de las comillas dobles de YAML (la barra, el fin de línea y la sangría que sigue).
_ESCAPE = re.compile(
    r"\\(?:x([0-9A-Fa-f]{2})|u([0-9A-Fa-f]{4})|U([0-9A-Fa-f]{8})|(?:\r\n|[\n\r\x85\u2028\u2029])[ \t]*)"
)
# kubectl parte un YAML por las líneas que empiezan con «---» antes de leer cada documento.
_SEPARADOR_DE_DOCUMENTOS = re.compile(r"^---.*(?:\n|\Z)", re.MULTILINE)
_ESPACIOS = re.compile(r"\s*")
_LLAVES_DE_JSON = re.compile(
    r'"[^"\\]*(?:\\.[^"\\]*)*"?|[\[\]{}]', re.DOTALL
)  # cadenas o «[]{}» fuera de ellas
_BOMS = (
    (codecs.BOM_UTF32_LE, "utf-32-le"),  # antes que el de UTF-16: empieza con los mismos dos bytes
    (codecs.BOM_UTF32_BE, "utf-32-be"),
    (codecs.BOM_UTF8, "utf-8"),
    (codecs.BOM_UTF16_LE, "utf-16-le"),
    (codecs.BOM_UTF16_BE, "utf-16-be"),
)
_BOMS_ANCHOS = (codecs.BOM_UTF32_LE, codecs.BOM_UTF32_BE, codecs.BOM_UTF16_LE, codecs.BOM_UTF16_BE)
# Sin las rutas largas de Windows (LongPathsEnabled), una ruta falla desde 260 caracteres y una carpeta desde 248.
LARGO_RUTA_WINDOWS = 248
_COMMIT_COMPLETO = re.compile(r"[0-9a-fA-F]{40}|[0-9a-fA-F]{64}")
_PARECE_COMMIT_CORTO = re.compile(r"[0-9a-fA-F]{7,39}")


class ErrorSincronizacion(Exception):
    """No se pudo copiar el código de una app. La copia anterior queda como estaba."""


class _AnteriorFueraDeLugar(ErrorSincronizacion):
    """Ni la copia nueva ni la anterior quedaron en su lugar: la anterior sigue en la carpeta temporal."""


@dataclass(frozen=True)
class ResultadoSincronizacion:
    app: str
    tipo: str
    revision: str  # la revisión real copiada: last-changed-revision de svn o el commit de git
    copiados: int
    excluidos: int
    destino: Path


# ---------------------------------------------------------------------- qué no se copia
def _glob_a_regex(patron: str) -> str:
    """Traduce un patrón glob: ``*`` y ``?`` no cruzan «/»; ``**`` abarca cualquier número de carpetas."""
    partes: list[str] = []
    i = 0
    while i < len(patron):
        if patron.startswith("**/", i):
            partes.append("(?:.*/)?")
            i += 3
        elif patron.startswith("**", i):
            partes.append(".*")
            i += 2
        else:
            partes.append({"*": "[^/]*", "?": "[^/]"}.get(patron[i], re.escape(patron[i])))
            i += 1
    return "".join(partes)


class Exclusiones:
    """Patrones glob de lo que no se copia; no distinguen mayúsculas.

    Sin «/», el patrón se compara con el nombre del archivo o la carpeta a cualquier profundidad
    (``*.log``, ``node_modules``, ``instantclient_*``). Con «/» al principio o en medio, con la ruta desde la
    raíz de la copia (``/tmp``, ``docs/*.pdf``, ``config/**/local.*``). Una carpeta excluida se salta completa.
    """

    def __init__(self, patrones: Iterable[str]) -> None:
        self._por_nombre: list[re.Pattern[str]] = []
        self._por_ruta: list[re.Pattern[str]] = []
        for patron in patrones:
            limpio = patron.strip().replace("\\", "/")
            desde_la_raiz = limpio.startswith(("/", "./"))
            while limpio.startswith("./"):
                limpio = limpio[2:]
            limpio = limpio.strip("/")
            if limpio:
                lista = self._por_ruta if desde_la_raiz or "/" in limpio else self._por_nombre
                lista.append(re.compile(_glob_a_regex(limpio), re.IGNORECASE))

    def excluye(self, relativa: str) -> bool:
        """¿Se excluye el archivo o la carpeta ``relativa`` (ruta con «/» desde la raíz de la copia)?"""
        nombre = relativa.rsplit("/", 1)[-1]
        return any(p.fullmatch(nombre) for p in self._por_nombre) or any(
            p.fullmatch(relativa) for p in self._por_ruta
        )


def _texto_de_manifiesto(datos: bytes) -> str | None:
    """El texto de un manifiesto en UTF-8, UTF-16 o UTF-32; ``None`` si no se puede leer con certeza.

    Con BOM se usa su codificación (Windows PowerShell 5.1 escribe UTF-16 con BOM al redirigir con «>»). Sin
    BOM, un byte nulo indica UTF-16 o UTF-32 sin BOM, o un archivo binario: no se adivina. Lo demás se lee como
    UTF-8; en una codificación compatible con ASCII (cp1252, latin-1) «kind» y «Secret» se leen igual.
    """
    for bom, codificacion in _BOMS:
        if datos.startswith(bom):
            try:
                return datos[len(bom) :].decode(codificacion)
            except UnicodeDecodeError:
                return None
    if b"\x00" in datos:
        return None
    return datos.decode("utf-8", errors="replace")


def _declara_secret(documento: yaml.Node | None) -> bool:
    """¿Algún objeto del documento, a cualquier profundidad (por ejemplo en ``items``), declara un Secret?

    Cuenta ``kind: Secret``, ``kind: SecretGenerator`` y la clave ``secretGenerator`` de kustomize. Recorre los
    nodos sin construir los valores: una etiqueta que PyYAML no sabe construir (``!!bool quizá``, ``!vault``)
    no impide revisar lo demás.

    Una clave con ``!!binary``, o un ``kind`` con ese valor, también cuenta: go-yaml v2, el que usa kubectl,
    convierte ``!!binary U2VjcmV0`` en la cadena «Secret», y aquí no se decodifica para revisarlo.
    """
    pendientes = [documento]
    vistos: set[int] = set()  # un alias de YAML repite el mismo nodo: se revisa una sola vez
    while pendientes:
        nodo = pendientes.pop()
        if nodo is None or id(nodo) in vistos:
            continue
        vistos.add(id(nodo))
        if isinstance(nodo, yaml.MappingNode):
            for clave, valor in nodo.value:
                if isinstance(clave, yaml.ScalarNode):
                    if clave.value == _CLAVE_SECRET_GENERATOR or clave.tag == _ETIQUETA_BINARIA:
                        return True
                    if (
                        clave.value == "kind"
                        and isinstance(valor, yaml.ScalarNode)
                        and (valor.value in _KINDS_SECRETOS or valor.tag == _ETIQUETA_BINARIA)
                    ):
                        return True
                pendientes.extend((clave, valor))
        elif isinstance(nodo, yaml.SequenceNode):
            pendientes.extend(nodo.value)
    return False


def _yaml_demasiado_anidado(texto: str, cargador: type) -> bool:
    """¿Algún documento anida listas u objetos más allá de ``MAX_NIVELES_YAML``?

    Armar los nodos es recursivo: con miles de niveles (bastan unos KB de «[[[[…»), la versión en C del lector
    agota la pila y tumba el proceso entero, sin una excepción que se pueda atrapar. Los eventos, en cambio, se
    entregan uno por uno: aquí solo se cuentan, y se corta en cuanto se rebasa el tope.

    El lector se adelanta al texto (hasta 1024 caracteres de una línea) antes de entregar cada evento, y puede
    detenerse ahí: por un error de sintaxis o, desde PyYAML 6.0.4, por su propio tope de anidamiento, que ya
    no tumba el proceso pero corta antes de que aquí se cuente nada. En ese tramo solo los «[» y «{» abren
    niveles: con ellos se acota por arriba lo que el lector alcanzó a anidar, para que un archivo con
    demasiados niveles se trate igual con cualquier versión.

    Un carácter no permitido (DEL, salto de página…) es otra cosa: lo rechaza el lector de caracteres, antes de
    que el escáner abra niveles, y al armar los nodos se detendrá en el mismo punto. Ahí no se cuenta nada: un
    JSON corriente con cientos de llaves y un carácter de control no está demasiado anidado.
    """
    nivel = 0
    contado = 0  # hasta qué carácter del texto llegan los eventos ya contados
    try:
        for evento in yaml.parse(texto, Loader=cargador):
            if isinstance(evento, yaml.CollectionStartEvent):
                nivel += 1
                if nivel > MAX_NIVELES_YAML:
                    return True
            elif isinstance(evento, yaml.CollectionEndEvent):
                nivel -= 1
            fin = _posicion(getattr(evento, "end_mark", None))
            if fin is not None and fin > contado:
                contado = fin
    except yaml.reader.ReaderError:
        return False
    except yaml.YAMLError as error:
        # Si la cota no rebasa el tope, al armar los nodos el lector se detiene en este mismo punto sin haber
        # anidado de más.
        desde = max(0, contado - _HOLGURA_DE_POSICION)
        hasta = _hasta_donde_leyo(error, len(texto)) + _HOLGURA_DE_POSICION
        tramo = texto[desde:hasta]
        return nivel + tramo.count("[") + tramo.count("{") > MAX_NIVELES_YAML
    return False


# Margen: el lector puede dar posiciones un carácter atrás (no cuenta el BOM). Es deliberadamente amplio y puede
# contar dos veces algún «[»: un YAML inválido con 185 a 200 niveles reales puede salir «demasiado anidado» y
# tratarse como secreto. Se queda así: el error va del lado seguro.
_HOLGURA_DE_POSICION = 8


def _indice(valor: object) -> int | None:
    """``valor`` si sirve como posición dentro de un texto; si no, ``None``."""
    if isinstance(valor, int) and not isinstance(valor, bool) and valor >= 0:
        return valor
    return None


def _posicion(marca: object) -> int | None:
    """El índice dentro del texto que trae una marca del lector de YAML, si lo trae."""
    return _indice(getattr(marca, "index", None))


def _hasta_donde_leyo(error: yaml.YAMLError, largo: int) -> int:
    """Hasta qué carácter había leído el lector cuando se detuvo; el final del texto si el error no lo dice.

    Los errores de sintaxis traen marcas. El de un carácter no permitido (``ReaderError``) no llega aquí.
    """
    conocidas = [
        posicion
        for posicion in (
            _posicion(getattr(error, "problem_mark", None)),
            _posicion(getattr(error, "context_mark", None)),
        )
        if posicion is not None
    ]
    return min(max(conocidas), largo) if conocidas else largo


def _documentos_con_secret(texto: str, cargador: type) -> bool:
    """¿Algún documento YAML del texto declara un Secret o anida de más? Deja pasar el ``YAMLError``.

    Con un carácter no permitido, el lector en C falla antes de entregar el primer documento (valida bloques de
    16 KB), pero go-yaml, el de kubectl, lee por partes y arma un documento cerrado con «...» sin llegar a ese
    carácter. Por eso también se revisan los documentos completos del texto que va antes de él.
    """
    try:
        if _yaml_demasiado_anidado(texto, cargador):
            return True
        return any(_declara_secret(documento) for documento in yaml.compose_all(texto, Loader=cargador))
    except yaml.reader.ReaderError:
        no_permitido = _NO_PERMITIDO.search(texto)
        if no_permitido is not None:
            try:
                if _documentos_con_secret(texto[: no_permitido.start()], cargador):
                    return True
            except yaml.YAMLError:
                pass  # el texto cortado no tiene por qué terminar en un documento completo
        raise


class _ObjetoJson(list[tuple[str, object]]):
    """Los pares (clave, valor) de un objeto JSON, en orden y con las claves repetidas."""


def _json_declara_secret(valor: object) -> bool:
    """Lo mismo que ``_declara_secret``, para un valor leído con ``json`` (objetos como ``_ObjetoJson``)."""
    pendientes = [valor]
    while pendientes:
        actual = pendientes.pop()
        if isinstance(actual, _ObjetoJson):
            for clave, contenido in actual:
                if clave == _CLAVE_SECRET_GENERATOR:
                    return True
                if clave == "kind" and isinstance(contenido, str) and contenido in _KINDS_SECRETOS:
                    return True
                pendientes.append(contenido)
        elif isinstance(actual, list):
            pendientes.extend(actual)
    return False


def _json_demasiado_anidado(texto: str) -> bool:
    """¿Los corchetes y llaves que están fuera de las cadenas anidan más de ``MAX_NIVELES_YAML``?

    El lector de JSON de Python es recursivo: antes de usarlo se acota la profundidad.
    """
    nivel = 0
    for pieza in _LLAVES_DE_JSON.finditer(texto):
        simbolo = pieza.group()
        if simbolo in "[{":
            nivel += 1
            if nivel > MAX_NIVELES_YAML:
                return True
        elif simbolo in "]}":
            nivel = max(0, nivel - 1)
    return False


def _secuencia_json_con_secret(texto: str) -> bool:
    """¿El texto empieza con «{» y alguno de sus objetos JSON, leídos uno tras otro, declara un Secret?

    kubectl lee así todo archivo que empieza con «{», no como YAML: aplica los objetos uno por uno y se detiene
    en el primero ilegible. Por eso una secuencia de objetos (un ConfigMap y después un Secret), que no es YAML
    válido, puede llevar un Secret. Una plantilla que empieza con «{{» falla en el primer objeto.
    """
    inicio = len(texto) - len(texto.lstrip())
    if not texto.startswith("{", inicio):
        return False
    if _json_demasiado_anidado(texto):
        return True
    # Los enteros quedan como texto: Python no convierte uno de más de 4300 cifras, y kubectl sí lo lee.
    decodificador = json.JSONDecoder(object_pairs_hook=_ObjetoJson, parse_int=str)
    while inicio < len(texto):
        try:
            objeto, fin = decodificador.raw_decode(texto, inicio)
        except json.JSONDecodeError:
            return False
        if _json_declara_secret(objeto):
            return True
        inicio = _ESPACIOS.match(texto, fin).end()  # «\s*» siempre coincide
    return False


def _trozos_con_secret(texto: str, cargador: type) -> bool:
    """¿Alguno de los trozos que separan las líneas «---» declara un Secret, leído por separado?

    kubectl parte el archivo por esas líneas antes de leer cada documento: aplica los primeros aunque uno
    posterior sea ilegible (por ejemplo, por una etiqueta mal escrita, que hace fallar todo el texto aquí).
    Un trozo ilegible se salta. Un trozo se lee solo, sin alias de otros: si no es candidato (ver
    ``_es_candidato``), no puede declarar un Secret y no se lee.
    """
    trozos = _SEPARADOR_DE_DOCUMENTOS.split(texto)
    if len(trozos) < 2:
        return False
    for trozo in trozos:
        if not _es_candidato(trozo, _variantes(trozo)):
            continue
        try:
            if _documentos_con_secret(trozo, cargador):
                return True
        except yaml.YAMLError:
            continue
    return False


def _yaml_con_secret(texto: str) -> bool:
    """¿Algún documento YAML (o JSON) del texto declara un Secret?

    Si el texto completo no es YAML válido, todavía se revisa como lo lee kubectl: como una secuencia de
    objetos JSON si empieza con «{» y por trozos entre las líneas «---». Lo que no se puede leer de ninguna de
    esas formas no cuenta: una plantilla de Helm no es YAML y basta el patrón. Un error inesperado al leerlo
    cuenta como Secret, igual que un documento con demasiados niveles: lo que no se pudo revisar no se copia.
    """
    cargador = getattr(yaml, "CSafeLoader", yaml.SafeLoader)
    try:
        try:
            return _documentos_con_secret(texto, cargador)
        except yaml.YAMLError:
            pass
        return _secuencia_json_con_secret(texto) or _trozos_con_secret(texto, cargador)
    except Exception:
        return True


def _reemplazo_de_escape(escape: re.Match[str]) -> str:
    """El carácter de un escape ``\\x``, ``\\u`` o ``\\U``; nada por un corte de línea; si no es válido, igual."""
    codigo = escape.group(1) or escape.group(2) or escape.group(3)
    if codigo is None:
        return ""
    valor = int(codigo, 16)
    return chr(valor) if valor <= sys.maxunicode else escape.group()


def _sin_escapes(texto: str) -> str:
    """El texto con los escapes de letras resueltos y sin los cortes de línea con barra invertida.

    ``kind: "\\u0053ecret"`` (o ``\\x53``, o «Sec\\» y «ret» en la línea siguiente) declara un Secret sin que la
    palabra aparezca escrita. Los escapes se resuelven en todo el texto, también donde YAML no los resuelve
    (entre comillas simples, sin comillas): si el patrón reconoce ahí ``kind: '\\x53ecret'``, el archivo se
    trata como secreto aunque no lo sea. Es un costo aceptado. Una barra doble (``\\\\x53``) en cambio no
    engaña al patrón, porque la barra que sobra queda delante de la palabra.
    """
    return _ESCAPE.sub(_reemplazo_de_escape, texto)


def _variantes(texto: str) -> list[str]:
    """El texto y, si tiene una barra invertida, también el texto sin escapes."""
    return [texto, _sin_escapes(texto)] if "\\" in texto else [texto]


def _es_candidato(texto: str, variantes: list[str]) -> bool:
    """¿Puede el texto declarar un Secret? Si menciona «Secret» o «secretGenerator» (tal cual o escritos con
    escapes) o lleva una etiqueta que puede valer ``!!binary``."""
    menciona = any("Secret" in variante or _CLAVE_SECRET_GENERATOR in variante for variante in variantes)
    return menciona or _POSIBLE_ETIQUETA.search(texto) is not None


def _texto_con_secret(texto: str, tamano: int) -> bool:
    """¿El texto de un manifiesto declara un Secret? Primero el patrón y, si no aparece, los documentos YAML.

    Solo se lee como YAML un texto candidato (ver ``_es_candidato``). El patrón se aplica al texto y al texto
    sin escapes. Un candidato que el patrón no resuelve y que pasa de ``MAX_BYTES_YAML`` no se puede revisar: se
    trata como secreto.
    """
    variantes = _variantes(texto)
    if not _es_candidato(texto, variantes):
        return False
    if any(_KIND_SECRET.search(variante) or _SECRET_GENERATOR.search(variante) for variante in variantes):
        return True
    return tamano > MAX_BYTES_YAML or _yaml_con_secret(texto)


def _variantes_de_fin_de_linea(datos: bytes) -> list[bytes]:
    """El archivo tal cual y, en UTF-16 o UTF-32 con los bytes 0x0D 0x0A juntos, también sin esos 0x0D.

    svn (con ``svn:eol-style``) y git (con el atributo ``eol=crlf``) cambian los fines de línea byte por byte:
    ponen un 0x0D antes de cada 0x0A. En UTF-16 o UTF-32 eso recorre un byte todo lo que sigue; si el largo
    sigue siendo múltiplo del ancho, el texto se decodifica sin error, pero ilegible, y «kind: Secret» ya no
    aparece. En un manifiesto en UTF-16 o UTF-32 sin convertir esos dos bytes no van juntos (el fin de línea es
    0D 00 0A 00): quitar los 0x0D agregados lo vuelve legible.
    """
    if datos.startswith(_BOMS_ANCHOS) and b"\r\n" in datos:
        return [datos, datos.replace(b"\r\n", b"\n")]
    return [datos]


def es_secreto_de_kubernetes(ruta: Path) -> bool:
    """¿Es un manifiesto con ``kind: Secret``? Revisa YAML (también con varios documentos), JSON y plantillas.

    Busca el patrón en el texto (también con los escapes resueltos) y, si no aparece, lee los documentos YAML:
    así también se reconocen ``kind: !!str Secret``, el valor en la línea siguiente, un alias o ``!!binary``.
    Si el texto completo no es YAML válido, se lee como lo hace kubectl: una secuencia de objetos JSON si
    empieza con «{» y cada trozo entre líneas «---» por separado. También cuenta el ``secretGenerator`` de
    kustomize. Lo que no se puede leer con certeza (un error del disco, UTF-16 sin BOM, un UTF-16 que svn o git
    dejaron con un largo impar al convertir los fines de línea, un candidato de más de ``MAX_BYTES_YAML``) se
    trata como secreto: no se copia.
    """
    if not any(extension in ruta.name.lower() for extension in _MANIFIESTOS):
        return False
    try:
        datos = ruta.read_bytes()
    except OSError:
        return True
    for variante in _variantes_de_fin_de_linea(datos):
        texto = _texto_de_manifiesto(variante)
        if texto is None or _texto_con_secret(texto, len(variante)):
            return True
    return False


# ---------------------------------------------------------------------- svn y git
def entorno_no_interactivo() -> dict[str, str]:
    """El entorno del equipo, con su configuración de credenciales, pero sin ninguna pregunta, sin las variables
    que apuntarían git a otro repositorio y sin las del agente ni las del proveedor de IA."""
    entorno = {
        nombre: valor
        for nombre, valor in os.environ.items()
        if nombre.upper() not in VARIABLES_LOCALES_GIT
        and not nombre.upper().startswith(PREFIJOS_QUE_NO_PASAN)
    }
    entorno.update(ENTORNO_NO_INTERACTIVO)
    entorno.pop("SSH_ASKPASS", None)
    return entorno


def _texto(datos: bytes) -> str:
    """La salida de svn o git: UTF-8 o, si no lo es (svn en Windows), la codificación del sistema."""
    try:
        return datos.decode("utf-8")
    except UnicodeDecodeError:
        return datos.decode(locale.getpreferredencoding(False), errors="replace")


def _correr(argumentos: list[str], tiempo_s: int = TIEMPO_MAXIMO_S) -> subprocess.CompletedProcess[bytes]:
    """Corre svn o git con una lista de argumentos, sin shell y sin preguntar nada."""
    programa = argumentos[0]
    try:
        return subprocess.run(
            argumentos,
            stdin=subprocess.DEVNULL,
            capture_output=True,
            env=entorno_no_interactivo(),
            timeout=tiempo_s,
            check=False,
            start_new_session=os.name != "nt",  # sin terminal de control: ssh tampoco puede preguntar
        )
    except FileNotFoundError:
        raise ErrorSincronizacion(
            f"no se encontró el programa {programa}: instálalo o agrégalo al PATH"
        ) from None
    except subprocess.TimeoutExpired:
        raise ErrorSincronizacion(f"{programa} no terminó en {tiempo_s} segundos") from None


def _ejecutar(argumentos: list[str]) -> str:
    """Corre svn o git y devuelve su salida. Lanza ``ErrorSincronizacion`` si termina con error."""
    proceso = _correr(argumentos)
    if proceso.returncode != 0:
        lineas = [linea.strip() for linea in _texto(proceso.stderr).splitlines() if linea.strip()]
        detalle = " / ".join(lineas[-3:]) or f"código de salida {proceso.returncode}"
        raise ErrorSincronizacion(f"{argumentos[0]} terminó con error: {detalle}")
    return _texto(proceso.stdout)


def _revision_svn(dato: str, objetivo: str) -> str:
    salida = _ejecutar(["svn", "info", "--non-interactive", "--show-item", dato, "--", objetivo]).strip()
    if not salida.isdigit():
        raise ErrorSincronizacion(f"svn info no devolvió un número de revisión ({dato})")
    return salida


def _exportar_svn(origen: OrigenCodigo, destino: Path) -> tuple[str, str]:
    """Exporta solo la subcarpeta ``ruta``. Devuelve (última revisión que la cambió, revisión exportada)."""
    url = origen.url.rstrip("/")
    if origen.ruta:
        url += "/" + quote(origen.ruta, safe="/")
    # Todo se fija a una revisión con número: un commit a media copia no cambia lo que se exporta.
    exportada = _revision_svn("revision", f"{url}@{origen.revision or 'HEAD'}")
    ultimo_cambio = _revision_svn("last-changed-revision", f"{url}@{exportada}")
    _ejecutar(
        [
            "svn",
            "export",
            "--non-interactive",
            "--quiet",
            "--ignore-externals",  # nada de otros repositorios que no se revisaron
            # Con svn:eol-style=native, svn en Windows convierte los fines de línea a CRLF byte por byte, lo que
            # desalinea un archivo en UTF-16. Con LF, la copia es la misma en Windows y en Linux.
            "--native-eol",
            "LF",
            "--",
            f"{url}@{exportada}",
            str(destino),
        ]
    )
    return ultimo_cambio, exportada


def _clonar_git(origen: OrigenCodigo, destino: Path) -> str:
    """Trae la rama, la etiqueta o el commit pedido con profundidad 1. Devuelve el commit."""
    revision = origen.revision
    try:
        if revision and _COMMIT_COMPLETO.fullmatch(revision):
            # git clone --branch no acepta commits: se trae solo ese commit a un repositorio vacío.
            _ejecutar(["git", "init", "--quiet", "--", str(destino)])
            _ejecutar(
                ["git", "-C", str(destino), "fetch", "--quiet", "--depth", "1", "--", origen.url, revision]
            )
            _ejecutar(["git", "-C", str(destino), "checkout", "--quiet", "FETCH_HEAD"])
        else:
            rama = ["--branch", revision] if revision else []
            _ejecutar(["git", "clone", "--quiet", "--depth", "1", *rama, "--", origen.url, str(destino)])
    except ErrorSincronizacion as exc:
        if revision and _PARECE_COMMIT_CORTO.fullmatch(revision):
            raise ErrorSincronizacion(
                f"{exc} (si {revision} es un commit, usa su identificador completo)"
            ) from None
        raise
    return _ejecutar(["git", "-C", str(destino), "rev-parse", "HEAD"]).strip()


# ---------------------------------------------------------------------- la copia
def _recorrer(raiz: Path) -> Iterator[tuple[str, list[str], list[str]]]:
    """``os.walk`` sin entrar a enlaces simbólicos ni a uniones de Windows (``os.walk`` sí entra a las uniones)."""
    for carpeta, subcarpetas, archivos in os.walk(raiz, followlinks=False):
        subcarpetas[:] = [d for d in subcarpetas if not es_enlace(os.path.join(carpeta, d))]
        yield carpeta, subcarpetas, archivos


def _sin_salir(carpeta: Path, raiz: Path, descripcion: str) -> Path:
    """``carpeta`` si no es un enlace y queda dentro de ``raiz``; si no, lanza ``ErrorSincronizacion``."""
    if es_enlace(carpeta) or not carpeta.resolve().is_relative_to(raiz.resolve()):
        raise ErrorSincronizacion(f"{descripcion} es un enlace: no se sigue fuera del repositorio")
    return carpeta


def _subcarpeta(raiz: Path, ruta: str | None) -> Path:
    """La subcarpeta ``ruta`` de lo que se trajo con git, sin salir de ahí por un enlace."""
    if not ruta:
        return raiz
    carpeta = _sin_salir(raiz.joinpath(*ruta.split("/")), raiz, f"la ruta {ruta}")
    if not carpeta.is_dir():
        raise ErrorSincronizacion(f"la ruta {ruta} no existe en el repositorio o no es una carpeta")
    return carpeta


def _contar_archivos(carpeta: Path) -> int:
    return sum(len(archivos) for _, _, archivos in _recorrer(carpeta))


def _no_se_pudo_leer(ruta: str | os.PathLike[str], exc: OSError) -> ErrorSincronizacion:
    """El error para algo de lo traído que no se pudo leer: la copia quedaría incompleta, así que no se hace."""
    texto = os.fspath(ruta)
    detalle = exc.strerror or str(exc)
    if os.name == "nt" and len(texto) >= LARGO_RUTA_WINDOWS:
        detalle += (
            f"; la ruta mide {len(texto)} caracteres: activa las rutas largas de Windows (LongPathsEnabled) o "
            "usa una carpeta temporal más corta (variable TMP)"
        )
    return ErrorSincronizacion(f"no se pudo leer {texto}: {detalle}")


def _info(ruta: Path) -> os.stat_result:
    """``os.lstat`` de lo traído; si falla, ``ErrorSincronizacion``. Nunca se cuenta como excluido algo que no
    se pudo leer (una ruta demasiado larga en Windows, un permiso): la copia saldría incompleta sin aviso."""
    try:
        return os.lstat(ruta)
    except OSError as exc:
        raise _no_se_pudo_leer(ruta, exc) from None


def _copiar_filtrado(origen: Path, destino: Path, exclusiones: Exclusiones) -> tuple[int, int]:
    """Copia el contenido de ``origen`` sin lo excluido. Devuelve (archivos copiados, excluidos).

    Lanza ``ErrorSincronizacion`` si una carpeta no se puede listar o un archivo no se puede leer.
    """
    if es_enlace(origen):  # os.walk recorrería el destino del enlace, fuera del repositorio
        raise ErrorSincronizacion("la carpeta del código es un enlace: no se sigue fuera del repositorio")

    def no_se_pudo_listar(exc: OSError) -> None:  # sin esto, os.walk se salta la carpeta sin avisar
        raise _no_se_pudo_leer(exc.filename or origen, exc)

    copiados = excluidos = 0
    destino.mkdir()
    for carpeta, subcarpetas, archivos in os.walk(origen, followlinks=False, onerror=no_se_pudo_listar):
        actual = Path(carpeta)
        base = actual.relative_to(origen)
        seguir: list[str] = []
        for nombre in sorted(subcarpetas):
            ruta, relativa = actual / nombre, (base / nombre).as_posix()
            if nombre.lower() in METADATOS_VCS:
                continue
            _info(ruta)
            if es_enlace(ruta):  # ni se copia ni se recorre
                excluidos += 1
            elif exclusiones.excluye(relativa):
                excluidos += _contar_archivos(ruta)
            else:
                (destino / relativa).mkdir()
                seguir.append(nombre)
        subcarpetas[:] = seguir
        for nombre in sorted(archivos):
            ruta, relativa = actual / nombre, (base / nombre).as_posix()
            if nombre.lower() in METADATOS_VCS:
                continue
            info = _info(ruta)
            if (
                relativa.lower()
                == ARCHIVO_REVISION  # el .revision lo escribe el sincronizador, no el repositorio
                or es_enlace(ruta)
                or not stat.S_ISREG(info.st_mode)  # un socket o una tubería con nombre tampoco se copia
                or exclusiones.excluye(relativa)
                or es_secreto_de_kubernetes(ruta)
            ):
                excluidos += 1
                continue
            shutil.copyfile(ruta, destino / relativa)
            copiados += 1
    return copiados, excluidos


def _escribir_revision(carpeta: Path, origen: OrigenCodigo, revision: str, exportada: str) -> None:
    lineas = [
        f"{MARCA_REVISION}: qué código hay en esta copia. No lo edites a mano.",
        f"tipo: {origen.tipo}",
        f"url: {origen.url}",
        f"ruta: {origen.ruta or '.'}",
        f"revision_solicitada: {origen.revision or 'HEAD'}",
        f"revision: {revision}",
        f"revision_exportada: {exportada}",
        f"fecha: {ahora().isoformat(timespec='seconds')}",
        "verificado_contra_imagen: no",
    ]
    (carpeta / ARCHIVO_REVISION).write_text("\n".join(lineas) + "\n", encoding="utf-8")


def es_copia_del_sincronizador(carpeta: Path) -> bool:
    """¿La carpeta tiene el ``.revision`` que escribe este comando? Un ``.revision`` cualquiera no basta."""
    texto = leer_texto_revision(carpeta)
    if texto is None or not texto.startswith(MARCA_REVISION + ":"):
        return False
    return CLAVES_REVISION <= interpretar_revision(texto).keys()


def _marcar_solo_lectura(raiz: Path) -> None:
    for carpeta, _, archivos in _recorrer(raiz):
        for nombre in archivos:
            ruta = os.path.join(carpeta, nombre)
            if not es_enlace(ruta):
                os.chmod(ruta, SOLO_LECTURA)


def _hacer_escribible(raiz: Path) -> None:
    """Devuelve el permiso de escritura para poder borrar: Windows no borra archivos de solo lectura."""
    for carpeta, subcarpetas, archivos in _recorrer(raiz):
        for nombre in (*subcarpetas, *archivos):
            ruta = os.path.join(carpeta, nombre)
            if es_enlace(ruta):
                continue  # cambiar el permiso de un enlace cambiaría el de su destino, que puede estar fuera
            try:
                if os.path.isdir(ruta):
                    os.chmod(ruta, os.stat(ruta).st_mode | stat.S_IRWXU)
                else:
                    os.chmod(ruta, stat.S_IRUSR | stat.S_IWUSR)
            except OSError:
                pass  # rmtree dirá si de verdad no se puede borrar


def _borrar(carpeta: Path) -> bool:
    """Borra una carpeta temporal. Devuelve ``False`` si quedó: quien llama lo informa como problema."""
    if not carpeta.exists():
        return True
    _hacer_escribible(carpeta)
    shutil.rmtree(carpeta, ignore_errors=True)  # no sigue enlaces ni entra a las uniones de Windows
    return not carpeta.exists()


def _revisar_destino(destino: Path) -> None:
    """Solo se reemplaza una carpeta vacía o una copia que dejó este comando; nunca una ajena."""
    if es_enlace(destino):
        raise ErrorSincronizacion(
            f"el repositorio {destino} es un enlace; apunta el catálogo a la carpeta real"
        )
    if not destino.exists():
        return
    if not destino.is_dir():
        raise ErrorSincronizacion(f"el repositorio {destino} existe y no es una carpeta")
    metadatos = sorted(nombre for nombre in METADATOS_VCS if (destino / nombre).exists())
    if metadatos:
        raise ErrorSincronizacion(
            f"la carpeta {destino} es una copia de trabajo ({', '.join(metadatos)}) y agente-sincronizar no la "
            "reemplaza; apunta el catálogo a otra carpeta"
        )
    if not any(destino.iterdir()) or es_copia_del_sincronizador(destino):
        return
    raise ErrorSincronizacion(
        f"la carpeta {destino} ya existe y no la dejó agente-sincronizar (no tiene su {ARCHIVO_REVISION}); "
        "revísala y muévela o bórrala a mano"
    )


def _raiz_de_git(carpeta: Path) -> Path | None:
    """La carpeta de la copia de trabajo de git que contiene a ``carpeta`` (la que tiene ``.git``), si hay."""
    return next((c for c in (carpeta, *carpeta.parents) if (c / ".git").exists()), None)


def _raiz_de_copia_de_trabajo(carpeta: Path) -> tuple[Path, str] | None:
    """La copia de trabajo de git o svn más cercana que contiene a ``carpeta``: su raíz y sus metadatos."""
    for actual in (carpeta, *carpeta.parents):
        for metadatos in (".git", ".svn"):
            if (actual / metadatos).exists():
                return actual, metadatos
    return None


def _revisar_que_quede_en_repos(destino: Path) -> None:
    """Dentro de una copia de trabajo de git o svn, como la del proyecto del agente, la copia va en la carpeta
    ``repos/`` de su raíz: la que ignoran git y svn y la que Claude Code tiene negada (``./repos/**``). Con un
    catálogo en ``config/`` y «repositorio: repos/app», la copia quedaría en ``config/repos/app``: git y svn la
    ignoran, pero Claude Code sí la lee."""
    real = destino.resolve()
    encontrada = _raiz_de_copia_de_trabajo(real.parent)
    if encontrada is None:
        return
    raiz, metadatos = encontrada
    repos = raiz / "repos"
    if real.parent.is_relative_to(repos):
        return
    raise ErrorSincronizacion(
        f"la carpeta {destino} queda dentro de la copia de trabajo {raiz} ({metadatos}) y fuera de su carpeta "
        "repos/: dentro de un proyecto, el código de las apps va solo en repos/ de la raíz, que ignoran git y "
        f"svn y que Claude Code no lee. Usa, por ejemplo, {repos / destino.name}, o una carpeta fuera del "
        "proyecto"
    )


def _revisar_que_git_la_ignore(destino: Path) -> None:
    """Si el destino queda dentro de una copia de trabajo de git, git debe ignorarlo: si no, el código de la app
    quedaría a un commit de subirse al repositorio de esa copia, que no es su lugar.

    git aplica un patrón de carpeta («/copias/») solo a lo que sabe que es una carpeta. Si el destino aún no
    existe, se crea vacío para la consulta (git no registra carpetas vacías) y se borra al terminar. No se
    consulta con una «/» al final: con un .gitignore en CRLF, git lee una línea en blanco como un patrón vacío
    que coincide con cualquier ruta que termina en «/».
    """
    real = destino.resolve()
    raiz = _raiz_de_git(real.parent)
    if raiz is None:
        return
    creadas = [carpeta for carpeta in (real, *real.parents) if not carpeta.exists()]
    try:
        real.mkdir(parents=True, exist_ok=True)
        codigo: int | None = _correr(
            ["git", "-C", str(raiz), "check-ignore", "--quiet", "--", str(real)], tiempo_s=60
        ).returncode
    except ErrorSincronizacion:
        codigo = None
    finally:
        for carpeta in creadas:  # de la más profunda a la más alta: solo se borran si siguen vacías
            try:
                carpeta.rmdir()
            except OSError:
                pass
    if codigo == 0:  # 0: lo ignora; 1: no lo ignora; otro: no se pudo comprobar
        return
    motivo = "git no la ignora" if codigo == 1 else "no se pudo comprobar con git check-ignore que la ignore"
    raise ErrorSincronizacion(
        f"la carpeta {destino} queda dentro de la copia de trabajo de git {raiz} y {motivo}: el código quedaría "
        "a un commit de subirse. Agrégala a .gitignore o usa una carpeta fuera del proyecto"
    )


def _reemplazar(nueva: Path, destino: Path, respaldo: Path) -> None:
    """Pone la copia nueva en su lugar. Si no se puede, la anterior vuelve a su lugar."""
    if not destino.exists():
        os.replace(nueva, destino)
        return
    os.replace(destino, respaldo)
    try:
        os.replace(nueva, destino)
    except OSError as exc:
        try:
            os.replace(respaldo, destino)
        except OSError:
            raise _AnteriorFueraDeLugar(
                f"no se pudo poner la copia nueva ({exc.strerror or exc}) ni devolver la anterior a su lugar: "
                f"la anterior quedó en {respaldo}; muévela a {destino} a mano"
            ) from None
        raise


def sincronizar_app(app: AppCatalogo, sin_borrar: list[Path] | None = None) -> ResultadoSincronizacion:
    """Copia el código de la app a su carpeta de repositorio. Lanza ``ErrorSincronizacion`` si no puede.

    Agrega a ``sin_borrar`` las carpetas temporales que no pudo borrar, haya copiado o no.
    """
    origen = app.origen_codigo
    if origen is None:
        raise ErrorSincronizacion("no declara origen_codigo; no hay de dónde copiar su código")
    if app.repositorio is None:  # el catálogo ya lo exige; esto cubre una app armada en código
        raise ErrorSincronizacion("no declara repositorio: la carpeta donde queda la copia")
    destino = app.repositorio
    try:
        _revisar_destino(destino)
        _revisar_que_quede_en_repos(destino)
        _revisar_que_git_la_ignore(destino)  # antes de crear las carpetas: si no pasa, no queda ninguna
        destino.parent.mkdir(parents=True, exist_ok=True)
        # Lo que se trae completo (.git, manifiestos con Secrets, lo que está fuera de ruta) va a la carpeta
        # temporal del sistema: si el proceso muere a medias, no queda junto a las copias que lee el agente.
        descarga = Path(tempfile.mkdtemp(prefix=PREFIJO_DESCARGA))
    except OSError as exc:
        raise ErrorSincronizacion(f"no se pudo preparar la carpeta {destino}: {exc}") from None
    trabajo: Path | None = None
    conservar_trabajo = False
    try:
        traido = descarga / "origen"
        if origen.tipo == "svn":
            revision, exportada = _exportar_svn(origen, traido)
            # svn export crea un enlace si la ruta es un nodo svn:special (en Unix): no se sigue.
            raiz_codigo = _sin_salir(traido, descarga, f"lo exportado de {origen.ruta or origen.url}")
        else:
            revision = exportada = _clonar_git(origen, traido)
            raiz_codigo = _subcarpeta(traido, origen.ruta)
        if not raiz_codigo.is_dir():  # svn exporta un archivo suelto si la dirección apunta a uno
            raise ErrorSincronizacion(f"{origen.ruta or origen.url} no es una carpeta")
        # Junto al destino va solo la copia filtrada: os.replace necesita que esté en el mismo disco.
        trabajo = Path(tempfile.mkdtemp(prefix=f".{destino.name}{SUFIJO_TRABAJO}", dir=destino.parent))
        copia = trabajo / "copia"
        exclusiones = Exclusiones([*EXCLUSION_BASE, *origen.excluir])
        copiados, excluidos = _copiar_filtrado(raiz_codigo, copia, exclusiones)
        if copiados == 0:  # una copia vacía no reemplaza a una buena
            raise ErrorSincronizacion("no quedó ningún archivo para copiar: revisa ruta y excluir")
        _escribir_revision(copia, origen, revision, exportada)
        _marcar_solo_lectura(copia)
        _revisar_destino(destino)  # otra vez, justo antes de reemplazar
        _reemplazar(copia, destino, trabajo / "anterior")
    except _AnteriorFueraDeLugar:
        conservar_trabajo = True  # ahí está la única copia anterior: no se borra
        raise
    except OSError as exc:
        raise ErrorSincronizacion(f"falló una operación con archivos: {exc}") from None
    finally:
        temporales = [descarga] if trabajo is None or conservar_trabajo else [descarga, trabajo]
        for carpeta in temporales:
            if not _borrar(carpeta) and sin_borrar is not None:
                sin_borrar.append(carpeta)
    return ResultadoSincronizacion(app.nombre, origen.tipo, revision, copiados, excluidos, destino)


# ---------------------------------------------------------------------- comando
def _plural(cantidad: int, singular: str, plural: str) -> str:
    return f"{cantidad} {singular if cantidad == 1 else plural}"


def describir(resultado: ResultadoSincronizacion) -> str:
    return (
        f"revisión {resultado.revision} · "
        f"{_plural(resultado.copiados, 'archivo copiado', 'archivos copiados')} · "
        f"{_plural(resultado.excluidos, 'excluido', 'excluidos')} · en {resultado.destino}"
    )


def _conflicto_de_carpeta(app: AppCatalogo, catalogo: Catalogo) -> str | None:
    """Por qué la carpeta de ``app`` no se puede reemplazar sin dañar la de otra app del catálogo; ``None`` si se
    puede. Dos apps con origen_codigo no comparten carpeta, y la de ninguna otra app queda dentro ni encima: al
    reemplazar la copia se borraría la otra, o su código se mezclaría en el análisis."""
    if app.repositorio is None:
        return None
    propia = app.repositorio.resolve()
    for otra in catalogo.apps:
        if otra.nombre == app.nombre or otra.repositorio is None:
            continue
        ajena = otra.repositorio.resolve()
        if propia == ajena:
            if otra.origen_codigo is not None:
                return (
                    f"su repositorio es la misma carpeta que el de {otra.nombre}; cada app con origen_codigo "
                    "necesita la suya"
                )
        elif propia.is_relative_to(ajena):
            return (
                f"su repositorio está dentro del de {otra.nombre}: su código se mezclaría con el de esa app; "
                "usa carpetas aparte"
            )
        elif ajena.is_relative_to(propia):
            return (
                f"el repositorio de {otra.nombre} está dentro del suyo y reemplazar la copia lo borraría; "
                "usa carpetas aparte"
            )
    return None


def elegir_apps(
    catalogo: Catalogo, nombres: list[str] | None, problemas: list[str]
) -> tuple[list[AppCatalogo], list[str]]:
    """Las apps que se van a copiar y las que se omiten por no tener origen_codigo."""
    apps: list[AppCatalogo] = []
    omitidas: list[str] = []
    if nombres:
        for nombre in dict.fromkeys(nombres):
            try:
                app = catalogo.obtener(nombre)
            except AppDesconocida:
                problemas.append(f"{nombre}: no está en el catálogo")
                continue
            if app.origen_codigo is None:
                problemas.append(f"{nombre}: no declara origen_codigo; no hay de dónde copiar su código")
                continue
            apps.append(app)
    else:
        apps = [app for app in catalogo.apps if app.origen_codigo is not None]
        omitidas = [app.nombre for app in catalogo.apps if app.origen_codigo is None]
        if not apps:
            problemas.append("ninguna aplicación del catálogo declara origen_codigo")
            omitidas = []
    # Se compara con todas las apps del catálogo, no solo con las elegidas: con --app también se borraría la otra.
    elegidas: list[AppCatalogo] = []
    for app in apps:
        conflicto = _conflicto_de_carpeta(app, catalogo)
        if conflicto:
            problemas.append(f"{app.nombre}: {conflicto}")
            continue
        elegidas.append(app)
    return elegidas, omitidas


def restos_de_corridas_anteriores(apps: Iterable[AppCatalogo]) -> list[Path]:
    """Carpetas que dejó una corrida interrumpida (corte de energía, consola cerrada): la copia filtrada junto al
    destino y la descarga completa en la carpeta temporal del sistema. Solo se avisan: una puede tener la única
    copia anterior de una app."""
    restos: set[Path] = set()
    for app in apps:
        if app.repositorio is not None and app.repositorio.parent.is_dir():
            patron = f".{glob.escape(app.repositorio.name)}{SUFIJO_TRABAJO}*"
            restos.update(app.repositorio.parent.glob(patron))
    restos.update(Path(tempfile.gettempdir()).glob(f"{PREFIJO_DESCARGA}*"))
    return sorted(restos)


def main(argv: list[str] | None = None) -> int:
    escapar_caracteres_no_codificables()
    parser = argparse.ArgumentParser(
        prog="agente-sincronizar",
        description=(
            "Copia en solo lectura el código de cada app con origen_codigo a la carpeta de su repositorio. "
            "Usa las credenciales que ya guardan svn y git, sin preguntar nada."
        ),
    )
    parser.add_argument(
        "--catalogo",
        type=Path,
        metavar="RUTA",
        help=(
            "Catálogo a usar. Sin esta opción se usa AGENTE_CATALOGO_APPS (variable o .env, que en la laptop "
            "apunta al catálogo real) y, si no está definida, ejemplos/apps.yaml"
        ),
    )
    parser.add_argument(
        "--app", action="append", metavar="NOMBRE", help="Copia solo esta app; se puede repetir"
    )
    args = parser.parse_args(argv)

    try:
        ruta, catalogo = obtener_catalogo(args.catalogo)
    except CatalogoNoCargado as exc:
        print(exc, file=sys.stderr)
        return 2

    print(f"Catálogo: {ruta}", flush=True)
    problemas: list[str] = []
    apps, omitidas = elegir_apps(catalogo, args.app, problemas)
    restos = restos_de_corridas_anteriores(apps)
    if restos:
        print(f"\nAvisos ({len(restos)}):")
        for resto in restos:
            print(
                f"  - quedó {resto} de una corrida interrumpida o de otra en curso: revísala y, si nadie la "
                "está usando, bórrala a mano"
            )
    if apps:
        print()
    copiadas = 0
    for app in apps:
        tipo = app.origen_codigo.tipo if app.origen_codigo else "?"
        print(f"{app.nombre}: copiando desde {tipo}…", flush=True)
        sin_borrar: list[Path] = []
        try:
            resultado = sincronizar_app(app, sin_borrar)
        except _AnteriorFueraDeLugar as exc:
            problemas.append(f"{app.nombre}: {exc}")
            print(
                f"{app.nombre}: no se copió y la copia anterior quedó fuera de su lugar, en una carpeta "
                "temporal; muévela a mano (el detalle está en Problemas).",
                flush=True,
            )
            continue
        except ErrorSincronizacion as exc:
            problemas.append(f"{app.nombre}: {exc}")
            print(f"{app.nombre}: no se copió; la copia anterior queda como estaba.", flush=True)
            continue
        except Exception as exc:  # un error inesperado en una app no detiene a las demás ni el resumen
            traceback.print_exc(file=sys.stderr)
            problemas.append(f"{app.nombre}: error inesperado ({type(exc).__name__}: {exc})")
            print(
                f"{app.nombre}: no se copió por un error inesperado (el detalle está en Problemas).",
                flush=True,
            )
            continue
        finally:
            problemas.extend(
                f"{app.nombre}: no se pudo borrar la carpeta temporal {carpeta}; bórrala a mano: tiene código "
                "traído del repositorio de la app"
                for carpeta in sin_borrar
            )
        copiadas += 1
        print(f"{app.nombre}: {describir(resultado)}", flush=True)

    if omitidas:
        print(f"\nSin origen_codigo, no se copian: {', '.join(omitidas)}")
    if problemas:
        print(f"\nProblemas ({len(problemas)}):")
        for problema in problemas:
            print(f"  - {problema}")
        return 1
    print(f"\nSin problemas: {_plural(copiadas, 'app copiada', 'apps copiadas')}.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
