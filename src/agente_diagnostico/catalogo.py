"""Catálogo de aplicaciones y ámbito permitido.

El catálogo dice qué puede consultar el agente de cada aplicación: su namespace, sus bitácoras, su
repositorio, sus esquemas Oracle y sus configuraciones permitidas. Lo que no está aquí no se puede consultar.

También dice de dónde copia ``agente-sincronizar`` el código de cada app (``origen_codigo``) y qué revisión
del código corresponde a cada imagen desplegada (``revision_por_imagen``). Las credenciales nunca van aquí.
"""

from __future__ import annotations

import ipaddress
import re
from pathlib import Path
from typing import Literal
from urllib.parse import urlsplit

import yaml
from pydantic import BaseModel, ConfigDict, Field, ValidationInfo, field_validator, model_validator

ESQUEMAS_PERMITIDOS: dict[str, tuple[str, ...]] = {
    "svn": ("https", "http", "svn", "svn+ssh", "file"),
    "git": ("https", "http", "ssh", "git", "file"),
}
# Forma corta de git por ssh: usuario@servidor:grupo/repositorio.git o usuario@servidor:/ruta/absoluta.git. Ni el
# usuario, ni el servidor ni la ruta empiezan con «-»: ssh los tomaría como opciones (-oProxyCommand=…). El
# servidor lleva dos caracteres o más: «C:/repos/app» es una ruta de Windows, no un servidor.
_URL_SCP = re.compile(r"(?:[A-Za-z0-9][A-Za-z0-9._-]*@)?[A-Za-z0-9][A-Za-z0-9.-]+:(?!-)[A-Za-z0-9._~/-]+")
# El servidor y el usuario de una dirección con esquema: empiezan con letra o número, sin «%», «=» ni espacios.
_SERVIDOR = re.compile(r"[A-Za-z0-9](?:[A-Za-z0-9._-]*[A-Za-z0-9])?")
_USUARIO_SSH = re.compile(r"[A-Za-z0-9][A-Za-z0-9._~-]*")
_REVISION_SVN = re.compile(r"(?i)(?:HEAD|r?\d+)")
# Rama, etiqueta o commit: empieza con letra o número; sin espacios, «..», «//» ni final en «/» o «.».
_REVISION_GIT = re.compile(r"(?!.*\.\.)(?!.*//)[A-Za-z0-9][A-Za-z0-9._/-]{0,199}(?<![./])")
# En revision_por_imagen solo sirven revisiones que se puedan comparar con el .revision de la copia: un número de
# svn (1234 o r1234) o un commit de git de 7 caracteres o más. Una rama, una etiqueta o HEAD no dicen qué código es.
_REVISION_IMAGEN_SVN = re.compile(r"(?i)r?\d+")
_REVISION_IMAGEN_GIT = re.compile(r"[0-9a-fA-F]{7,64}")
# Bitácoras: cada tramo de la carpeta lleva letras, números, «.», «_» o «-» y no empieza con «.» (así quedan fuera
# «.» y «..»). Los tramos del patrón son comodines de fnmatch (*, ?, [abc], [!abc]) que no cruzan carpetas.
_TRAMO_CARPETA = re.compile(r"[A-Za-z0-9_][A-Za-z0-9._-]{0,254}")
_TRAMO_PATRON = re.compile(r"[A-Za-z0-9._*?!\[\]-]{1,255}")
MAX_TRAMOS_PATRON = 4


class AppDesconocida(KeyError):
    """La aplicación no está en el catálogo."""


class ConfiguracionPermitida(BaseModel):
    model_config = ConfigDict(extra="forbid")

    nombre: str
    tipo: Literal["configmap"] = "configmap"
    claves: list[str] = Field(default_factory=list)  # vacío = todas las claves del recurso


def _servidor_valido(servidor: str) -> bool:
    if _SERVIDOR.fullmatch(servidor):
        return True
    try:
        ipaddress.ip_address(servidor)  # una IPv6 entre corchetes llega aquí sin ellos
    except ValueError:
        return False
    return True


def validar_url(tipo: str, url: str) -> None:
    """Lanza ``ValueError`` si la dirección no sirve para ``tipo`` (svn o git) o si lleva credenciales."""
    if not url or any(caracter.isspace() for caracter in url):
        raise ValueError("la dirección no puede estar vacía ni llevar espacios")
    if "?" in url or "#" in url:
        raise ValueError("la dirección no puede llevar parámetros (?…) ni fragmentos (#…)")
    if "://" not in url:
        if tipo == "git" and _URL_SCP.fullmatch(url):
            return
        raise ValueError(f"no es una dirección de {tipo} válida; por ejemplo https://servidor/repositorio")
    try:
        partes = urlsplit(url)
        usuario, clave, servidor = partes.username, partes.password, partes.hostname
        _ = partes.port  # un puerto que no es número lanza ValueError
    except ValueError:
        raise ValueError(f"no es una dirección de {tipo} válida") from None
    esquema = partes.scheme.lower()
    if esquema not in ESQUEMAS_PERMITIDOS[tipo]:
        permitidos = ", ".join(f"{e}://" for e in ESQUEMAS_PERMITIDOS[tipo])
        raise ValueError(f"el esquema {esquema}:// no se acepta para {tipo}; se espera {permitidos}")
    # Con ssh, el usuario es parte de la dirección y no es secreto; una contraseña nunca va aquí.
    if clave is not None or (usuario is not None and not esquema.endswith("ssh")):
        raise ValueError(
            "la dirección no puede llevar usuario ni contraseña: se usan las credenciales que ya guarda "
            f"{tipo} en el equipo"
        )
    # El «--» de los argumentos protege a svn y a git, pero no a ssh: un servidor o un usuario que empieza con
    # «-» (o con %2D, que svn decodifica) llegaría a ssh como una opción.
    if usuario is not None and not _USUARIO_SSH.fullmatch(usuario):
        raise ValueError(
            "el usuario de la dirección no es válido: empieza con letra o número y lleva solo letras, números, "
            "«.», «_», «~» o «-»"
        )
    if servidor and not _servidor_valido(servidor):
        raise ValueError(
            "el servidor de la dirección no es válido: empieza con letra o número y lleva solo letras, números, "
            "«.», «_» o «-»"
        )
    if esquema != "file" and not servidor:
        raise ValueError("a la dirección le falta el servidor")
    if not partes.path.strip("/"):
        raise ValueError("a la dirección le falta la ruta del repositorio")
    if tipo == "svn" and "@" in partes.path:
        raise ValueError("la revisión va en el campo revision, no con @ en la dirección")


class OrigenCodigo(BaseModel):
    """De dónde copia ``agente-sincronizar`` el código de la app.

    Las credenciales nunca van aquí: se usan las que ya guardan svn (su caché de autenticación) y git (el
    credential helper) en el equipo donde corre el comando.
    """

    model_config = ConfigDict(extra="forbid")

    tipo: Literal["svn", "git"]
    url: str = Field(min_length=1, max_length=2000)
    # svn: HEAD o un número; git: rama, etiqueta o commit completo (HEAD o sin revisión: la rama por omisión)
    revision: str | None = None
    ruta: str | None = None  # subcarpeta que se copia, por ejemplo "backend"; sin ella, todo el repositorio
    excluir: list[str] = Field(default_factory=list)  # patrones glob que tampoco se copian

    @field_validator("url")
    @classmethod
    def _url_valida(cls, valor: str, info: ValidationInfo) -> str:
        url = valor.strip()
        tipo = info.data.get("tipo")
        if tipo is not None:  # si el tipo no es válido, su propio error basta
            validar_url(tipo, url)
        return url

    @field_validator("revision", mode="before")
    @classmethod
    def _revision_como_texto(cls, valor: object) -> object:
        if isinstance(valor, int) and not isinstance(valor, bool):
            return str(valor)  # una revisión de svn escrita sin comillas
        if isinstance(valor, str):
            return valor.strip() or None
        return valor

    @field_validator("revision")
    @classmethod
    def _revision_valida(cls, valor: str | None, info: ValidationInfo) -> str | None:
        tipo = info.data.get("tipo")
        if valor is None or tipo is None:
            return valor
        if tipo == "svn":
            if not _REVISION_SVN.fullmatch(valor):
                raise ValueError("en svn la revisión es HEAD o un número, por ejemplo 1234")
            return "HEAD" if valor.upper() == "HEAD" else valor.lstrip("rR")
        if valor.upper() == "HEAD":
            # git clone --branch HEAD falla: sin revisión, git trae la rama por omisión, que es lo que pide HEAD.
            return None
        if not _REVISION_GIT.fullmatch(valor):
            raise ValueError(
                "en git la revisión es una rama, una etiqueta o un commit; empieza con letra o número y no "
                "lleva espacios ni «..»"
            )
        return valor

    @field_validator("ruta")
    @classmethod
    def _ruta_relativa(cls, valor: str | None) -> str | None:
        if valor is None:
            return None
        texto = valor.strip().replace("\\", "/").strip("/")
        if not texto:
            return None  # "" o "/" es todo el repositorio
        partes = texto.split("/")
        if ":" in texto or any(parte in ("", ".", "..") for parte in partes):
            raise ValueError("debe ser una subcarpeta del repositorio, sin «..» ni «:», por ejemplo backend")
        return "/".join(partes)

    @field_validator("excluir")
    @classmethod
    def _patrones_sin_blancos(cls, valor: list[str]) -> list[str]:
        return [patron.strip() for patron in valor if patron.strip()]


def validar_carpeta_bitacoras(carpeta: str) -> str:
    """La carpeta normalizada (``/srv/bitacoras/app``) o ``ValueError``.

    Es una ruta absoluta del servidor de bitácoras, con «/»: sin «.», «..», tramos vacíos ni la raíz sola.
    """
    texto = carpeta.strip()
    if not texto.startswith("/") or "\\" in texto:
        raise ValueError("debe ser una ruta absoluta del servidor, con «/», por ejemplo /srv/bitacoras/app")
    tramos = texto.strip("/").split("/")
    if not all(_TRAMO_CARPETA.fullmatch(tramo) for tramo in tramos):
        raise ValueError(
            "cada tramo de la carpeta lleva solo letras, números, «.», «_» o «-» y no empieza con «.»; no puede "
            "ser la raíz «/» ni llevar «..» o «//»"
        )
    return "/" + "/".join(tramos)


def partes_patron_bitacoras(patron: str) -> list[str]:
    """Los tramos del patrón o ``ValueError``.

    El patrón es relativo a la carpeta de bitácoras y tiene de 1 a 4 tramos separados por «/». Cada tramo es un
    comodín de fnmatch que se compara con un solo nombre, así que «*» no cruza carpetas.
    """
    texto = patron.strip()
    tramos = texto.split("/")
    if texto.startswith("/") or "\\" in texto or len(tramos) > MAX_TRAMOS_PATRON:
        raise ValueError(
            f"debe ser relativo a la carpeta, con «/» y hasta {MAX_TRAMOS_PATRON} tramos, por ejemplo "
            "*.log o */app-*.log"
        )
    for tramo in tramos:
        if not _TRAMO_PATRON.fullmatch(tramo) or set(tramo) <= {"."}:
            raise ValueError(
                "cada tramo del patrón lleva letras, números, «.», «_», «-» y los comodines * ? [ ] !; sin tramos "
                "vacíos, «.» ni «..»"
            )
    return tramos


class BitacorasApp(BaseModel):
    """Archivos de logs de la app en el servidor de bitácoras, que ``obtener_logs`` lee por SFTP.

    El agente solo lee archivos regulares de ``carpeta`` cuyo camino relativo coincide con ``patron``, y no sube
    a carpetas superiores. ``carpeta`` tiene que ser la ruta real, sin enlaces simbólicos (la muestra
    ``agente-probar-bitacoras``); los enlaces del listado se saltan. En los tramos intermedios del patrón solo
    recorre las 10 subcarpetas más recientes. El servidor, el usuario y la contraseña van en los ajustes
    (``AGENTE_BITACORAS_*``), nunca aquí.
    """

    model_config = ConfigDict(extra="forbid")

    carpeta: str = Field(min_length=2, max_length=1000)
    patron: str = Field(default="*.log", min_length=1, max_length=300)

    @field_validator("carpeta")
    @classmethod
    def _carpeta_valida(cls, valor: str) -> str:
        return validar_carpeta_bitacoras(valor)

    @field_validator("patron")
    @classmethod
    def _patron_valido(cls, valor: str) -> str:
        return "/".join(partes_patron_bitacoras(valor))


class AppCatalogo(BaseModel):
    model_config = ConfigDict(extra="forbid")

    nombre: str = Field(pattern=r"^[a-z0-9][a-z0-9-]{0,62}$")
    descripcion: str = ""
    tipo: Literal["backend", "frontend", "otro"] = "backend"
    namespace: str | None = None
    selector_pods: str | None = None
    contenedor: str | None = None
    bitacoras: BitacorasApp | None = None  # logs en archivos del servidor de bitácoras, fuera de Kubernetes
    repositorio: Path | None = None
    prefijo_api: str | None = None
    esquemas_oracle: list[str] = Field(default_factory=list)
    configuraciones: list[ConfiguracionPermitida] = Field(default_factory=list)
    relacionadas: list[str] = Field(default_factory=list)
    origen_codigo: OrigenCodigo | None = None
    # Etiqueta de la imagen desplegada (lo que va después de «:») -> revisión del código con que se construyó.
    revision_por_imagen: dict[str, str] = Field(default_factory=dict)

    @field_validator("repositorio", mode="before")
    @classmethod
    def _repositorio_en_blanco(cls, valor: object) -> object:
        # Un texto en blanco no declara repositorio. Como ruta, "" se resolvería a la carpeta del catálogo.
        if isinstance(valor, str) and not valor.strip():
            return None
        return valor

    @field_validator("revision_por_imagen", mode="before")
    @classmethod
    def _revisiones_como_texto(cls, valor: object) -> object:
        if valor is None:
            return {}
        if not isinstance(valor, dict):
            return valor  # pydantic explica que debe ser un objeto con campos
        convertido: dict[str, object] = {}
        for etiqueta, revision in valor.items():
            if not isinstance(etiqueta, str):
                # YAML lee 1.10 como el número 1.1 y 010 como 8: la etiqueta original ya no se puede recuperar.
                raise ValueError(f"la etiqueta {etiqueta!r} debe ir entre comillas: YAML la leyó como número")
            if isinstance(revision, int) and not isinstance(revision, bool):
                revision = str(revision)  # una revisión de svn escrita sin comillas
            if isinstance(revision, str) and not revision.strip():
                raise ValueError(f"la etiqueta {etiqueta!r} no tiene revisión")
            convertido[etiqueta.strip()] = revision.strip() if isinstance(revision, str) else revision
        return convertido

    @model_validator(mode="after")
    def _origen_con_repositorio(self) -> AppCatalogo:
        if self.origen_codigo is not None and self.repositorio is None:
            raise ValueError("origen_codigo necesita repositorio: la carpeta donde queda la copia del código")
        return self

    @model_validator(mode="after")
    def _revisiones_que_se_pueden_comparar(self) -> AppCatalogo:
        # obtener_logs compara estas revisiones con el .revision de la copia. Una que no se puede comparar daría
        # una señal falsa, así que se rechaza al cargar el catálogo.
        tipo = self.origen_codigo.tipo if self.origen_codigo is not None else None
        for etiqueta, revision in self.revision_por_imagen.items():
            es_svn = bool(_REVISION_IMAGEN_SVN.fullmatch(revision))
            es_git = bool(_REVISION_IMAGEN_GIT.fullmatch(revision))
            if tipo == "svn" and not es_svn:
                esperado = "en svn es el número de revisión, por ejemplo 1234"
            elif tipo == "git" and not es_git:
                esperado = "en git es el commit, con 7 caracteres hexadecimales o más"
            elif not (es_svn or es_git):
                esperado = "es un número de revisión de svn o un commit de git de 7 caracteres o más"
            else:
                continue
            raise ValueError(
                f"revision_por_imagen: la revisión de la etiqueta {etiqueta!r} {esperado}; HEAD, una rama o una "
                "etiqueta no dicen qué código se desplegó"
            )
        return self


class Catalogo(BaseModel):
    model_config = ConfigDict(extra="forbid")

    apps: list[AppCatalogo]

    @model_validator(mode="after")
    def _validar_referencias(self) -> Catalogo:
        nombres = [a.nombre for a in self.apps]
        if len(nombres) != len(set(nombres)):
            raise ValueError("Hay nombres de aplicación repetidos en el catálogo")
        for app in self.apps:
            faltantes = [r for r in app.relacionadas if r not in nombres]
            if faltantes:
                raise ValueError(f"{app.nombre}: aplicaciones relacionadas que no existen: {faltantes}")
        return self

    def obtener(self, nombre: str) -> AppCatalogo:
        for app in self.apps:
            if app.nombre == nombre:
                return app
        raise AppDesconocida(nombre)

    def ambito(self, nombre: str) -> dict[str, AppCatalogo]:
        """La aplicación de la incidencia y sus relacionadas: lo único que el agente puede consultar."""
        principal = self.obtener(nombre)
        permitido = {principal.nombre: principal}
        for relacionada in principal.relacionadas:
            permitido[relacionada] = self.obtener(relacionada)
        return permitido

    @classmethod
    def cargar(cls, ruta: Path) -> Catalogo:
        datos = yaml.safe_load(Path(ruta).read_text(encoding="utf-8")) or {}
        catalogo = cls.model_validate(datos)
        base = Path(ruta).resolve().parent
        for app in catalogo.apps:
            # Las rutas de repositorio relativas se resuelven desde la carpeta del catálogo.
            if app.repositorio is not None and not app.repositorio.is_absolute():
                app.repositorio = (base / app.repositorio).resolve()
        return catalogo
