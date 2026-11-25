"""Depuración de información (sección 8 del documento).

Todo fragmento pasa por aquí antes de guardarse o de enviarse al modelo. Se eliminan tokens,
contraseñas, secretos, datos personales (RFC, CURP, correos) y, si se configura, direcciones IP y
nombres de host internos. El reporte guarda cuántos datos se quitaron por regla, nunca los valores.

La depuración automática reduce el riesgo; no sustituye la clasificación institucional de los datos.
"""

from __future__ import annotations

import re
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field

MARCA_SECRETO = "[SECRETO_OMITIDO]"
MARCA_TOKEN = "[TOKEN_OMITIDO]"
MARCA_ENCABEZADO = "[ENCABEZADO_OMITIDO]"
MARCA_LLAVE = "[LLAVE_PRIVADA_OMITIDA]"
MARCA_RFC = "[RFC_OMITIDO]"
MARCA_CURP = "[CURP_OMITIDA]"
MARCA_CORREO = "[CORREO_OMITIDO]"
MARCA_IP = "[IP_OMITIDA]"
MARCA_HOST = "[HOST_INTERNO]"
MARCA_BLOQUE = "[BLOQUE_CODIFICADO_OMITIDO]"

_LLAVE_PRIVADA = re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----.*?-----END [A-Z ]*PRIVATE KEY-----", re.S)
_CADENA_CONEXION = re.compile(r"(?i)\b([a-z][a-z0-9+.-]{1,20}://[^\s:/@]+):([^\s@/]+)@")
_BEARER = re.compile(r"(?i)\b(bearer|basic)\s+[A-Za-z0-9._~+/=-]{8,}")
_JWT = re.compile(r"\beyJ[A-Za-z0-9_-]{5,}\.[A-Za-z0-9_-]{5,}\.[A-Za-z0-9_-]{5,}")
_CLAVE_VALOR = re.compile(
    r"""(?ix)
    (?P<clave>
        (?<![A-Za-z0-9_])
        (?:[A-Za-z0-9]+[_-])*     # prefijos como db_password, csrf_token o x-auth-token
        (?:password|passwd|pwd|contrase(?:n|ñ)a|secret|token|api[_-]?key|apikey|clave|private_key|
           session(?:id)?|[a-z]*sess(?:ion)?id|csrf(?:token)?|xsrf(?:token)?|connect\.sid)  # y cookies de sesión
        (?![A-Za-z0-9_])
        ["']?\s*[:=]\s*
    )
    (?P<valor>"[^"\n]*"|'[^'\n]*'|[^\s"',;&\[\]{}]+)
    """
)
_CURP = re.compile(r"(?<![A-Za-z0-9])[A-Za-z]{4}\d{6}[HMhm][A-Za-z]{5}[A-Za-z0-9]\d(?![A-Za-z0-9])")
_RFC = re.compile(r"(?<![A-Za-z0-9])[A-Za-zÑñ&]{3,4}(?P<fecha>\d{6})[A-Za-z0-9]{3}(?![A-Za-z0-9])")
_CORREO = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)+")
_IPV4 = re.compile(r"(?<![\d.])(\d{1,3})\.(\d{1,3})\.(\d{1,3})\.(\d{1,3})(?![\d.])")
_BLOQUE = re.compile(r"(?<![A-Za-z0-9+/_-])[A-Za-z0-9+/_-]{80,}={0,2}(?![A-Za-z0-9+/_=-])")
_LITERALES_SIN_SECRETO = {"none", "null", "true", "false", "undefined", '""', "''"}
# Un valor sin comillas con forma de llamada es código, no un secreto literal: obtener_clave(),
# get_token(usuario) u os.getenv( (el valor se corta en la comilla del argumento).
_LLAMADA = re.compile(r"[A-Za-z_][\w.]*\([\w.]*\)?")
_SOLO_MARCA = re.compile(r"\[[A-Z_]+\]")
# Las cookies separan sus valores con «;»: se ocultan completas, hasta el final de la línea.
_ENCABEZADOS_COOKIE = {"cookie", "set-cookie"}
_MARCA_TIEMPO = re.compile(
    r"^\s*(?:\[[^\]]{1,120}\]\s*)?\d{4}-\d{2}-\d{2}[T ][0-9:.,]+(?:Z|[+-]\d{2}:?\d{2})?\s*"
)

Reemplazo = str | Callable[[re.Match[str]], str]


@dataclass
class ResultadoDepuracion:
    texto: str
    conteos: dict[str, int] = field(default_factory=dict)

    @property
    def total(self) -> int:
        return sum(self.conteos.values())


def _clave_valor(m: re.Match[str]) -> str:
    valor = m.group("valor")
    if valor.lower() in _LITERALES_SIN_SECRETO:
        return m.group(0)
    comilla = valor[0] if valor[0] in "\"'" else ""
    # Entre comillas siempre es un literal; sin comillas, solo se respeta una llamada completa.
    if not comilla and _LLAMADA.fullmatch(valor):
        return m.group(0)
    return f"{m.group('clave')}{comilla}{MARCA_SECRETO}{comilla}"


def _rfc(m: re.Match[str]) -> str:
    fecha = m.group("fecha")
    mes, dia = int(fecha[2:4]), int(fecha[4:6])
    return MARCA_RFC if 1 <= mes <= 12 and 1 <= dia <= 31 else m.group(0)


def _ip(m: re.Match[str]) -> str:
    return MARCA_IP if all(int(octeto) <= 255 for octeto in m.groups()) else m.group(0)


def _bloque(m: re.Match[str]) -> str:
    texto = m.group(0)
    separadores = sum(texto.count(c) for c in "/-_")
    mezcla = (
        any(c.islower() for c in texto)
        and any(c.isupper() for c in texto)
        and any(c.isdigit() for c in texto)
    )
    # Una ruta de archivos larga tiene muchos separadores; un token codificado, casi ninguno.
    return MARCA_BLOQUE if mezcla and separadores / len(texto) <= 0.06 else texto


class Depurador:
    """Aplica las reglas en orden fijo y cuenta cuántos datos quitó cada una."""

    def __init__(
        self,
        *,
        dominios_internos: Iterable[str] = (),
        encabezados_sensibles: Iterable[str] = (),
        enmascarar_ips: bool = True,
        patrones_extra: Iterable[tuple[str, str]] = (),
    ) -> None:
        reglas: list[tuple[str, re.Pattern[str], Reemplazo]] = [
            ("llave_privada", _LLAVE_PRIVADA, MARCA_LLAVE),
            ("cadena_conexion", _CADENA_CONEXION, rf"\1:{MARCA_SECRETO}@"),
            ("token_bearer", _BEARER, lambda m: f"{m.group(1)} {MARCA_TOKEN}"),
            ("token_jwt", _JWT, MARCA_TOKEN),
        ]
        encabezados = sorted({e.strip().lower() for e in encabezados_sensibles if e.strip()})
        grupos = (
            ([e for e in encabezados if e not in _ENCABEZADOS_COOKIE], r"[^\s,;]+"),
            ([e for e in encabezados if e in _ENCABEZADOS_COOKIE], r"[^\r\n]+"),
        )
        for nombres, valor_sin_comillas in grupos:
            if not nombres:
                continue
            alternativas = "|".join(re.escape(e) for e in nombres)
            patron = re.compile(
                rf"""(?i)(?P<clave>["']?(?<![A-Za-z0-9_-])(?:{alternativas})(?![A-Za-z0-9_-])["']?\s*[:=]\s*)"""
                rf"""(?P<valor>"[^"\n]*"|'[^'\n]*'|{valor_sin_comillas})"""
            )
            reglas.append(("encabezado", patron, self._encabezado))
        reglas += [
            ("clave_valor", _CLAVE_VALOR, _clave_valor),
            ("curp", _CURP, MARCA_CURP),
            ("rfc", _RFC, _rfc),
            ("correo", _CORREO, MARCA_CORREO),
        ]
        if enmascarar_ips:
            reglas.append(("ip", _IPV4, _ip))
        for dominio in dominios_internos:
            sufijo = dominio.strip().lstrip(".").lower()
            if sufijo:
                patron = re.compile(
                    rf"(?i)(?<![A-Za-z0-9-])(?:[a-z0-9-]+\.)*{re.escape(sufijo)}(?![A-Za-z0-9-])"
                )
                reglas.append(("host_interno", patron, MARCA_HOST))
        reglas.append(("bloque_codificado", _BLOQUE, _bloque))
        for nombre, expresion in patrones_extra:
            reglas.append((nombre, re.compile(expresion), MARCA_SECRETO))
        self._reglas = reglas

    @staticmethod
    def _encabezado(m: re.Match[str]) -> str:
        valor = m.group("valor")
        if _SOLO_MARCA.fullmatch(valor.strip("\"'")):  # ya lo depuró otra regla
            return m.group(0)
        comilla = valor[0] if valor[0] in "\"'" else ""
        return f"{m.group('clave')}{comilla}{MARCA_ENCABEZADO}{comilla}"

    def depurar(self, texto: str) -> ResultadoDepuracion:
        conteos: dict[str, int] = {}
        for nombre, patron, reemplazo in self._reglas:
            cambios = 0

            def _sustituir(m: re.Match[str], reemplazo: Reemplazo = reemplazo) -> str:
                nonlocal cambios
                nuevo = reemplazo(m) if callable(reemplazo) else m.expand(reemplazo)
                if nuevo != m.group(0):
                    cambios += 1
                return nuevo

            texto = patron.sub(_sustituir, texto)
            if cambios:
                conteos[nombre] = conteos.get(nombre, 0) + cambios
        return ResultadoDepuracion(texto=texto, conteos=conteos)

    def depurar_valor(self, valor: object) -> object:
        """Depura cadenas dentro de estructuras simples (para auditar argumentos)."""
        if isinstance(valor, str):
            return self.depurar(valor).texto
        if isinstance(valor, dict):
            return {k: self.depurar_valor(v) for k, v in valor.items()}
        if isinstance(valor, list):
            return [self.depurar_valor(v) for v in valor]
        return valor


def _colapsar_repetidas(lineas: list[str]) -> list[str]:
    """Une líneas consecutivas iguales (sin contar la marca de tiempo) para ahorrar contenido."""
    salida: list[str] = []
    anterior: str | None = None
    repetidas = 0
    for linea in lineas:
        clave = _MARCA_TIEMPO.sub("", linea)
        if clave == anterior and clave.strip():
            repetidas += 1
            continue
        if repetidas:
            salida.append(f"⟪línea anterior repetida {repetidas} veces más⟫")
        salida.append(linea)
        anterior, repetidas = clave, 0
    if repetidas:
        salida.append(f"⟪línea anterior repetida {repetidas} veces más⟫")
    return salida


def reducir(texto: str, max_bytes: int) -> tuple[str, bool]:
    """Reduce el contenido a ``max_bytes``. Devuelve el texto y si hubo que recortar.

    Conserva el inicio (contexto) y, sobre todo, el final (donde suelen estar los errores).
    """
    lineas = _colapsar_repetidas(texto.splitlines())
    compacto = "\n".join(lineas)
    if len(compacto.encode("utf-8")) <= max_bytes:
        return compacto, False

    presupuesto_cabeza = int(max_bytes * 0.4)
    presupuesto_cola = max(max_bytes - presupuesto_cabeza - 80, 0)
    cabeza: list[str] = []
    usados = 0
    for linea in lineas:
        tamano = len(linea.encode("utf-8")) + 1
        if usados + tamano > presupuesto_cabeza:
            break
        cabeza.append(linea)
        usados += tamano
    cola: list[str] = []
    usados = 0
    for linea in reversed(lineas[len(cabeza) :]):
        tamano = len(linea.encode("utf-8")) + 1
        if usados + tamano > presupuesto_cola:
            break
        cola.append(linea)
        usados += tamano
    cola.reverse()

    if not cabeza and not cola:  # una sola línea enorme: corte duro por bytes
        recorte = compacto.encode("utf-8")[: max(max_bytes - 60, 0)].decode("utf-8", errors="ignore")
        return recorte + "\n⟪… contenido recortado por límite de tamaño …⟫", True

    omitidas = len(lineas) - len(cabeza) - len(cola)
    marca = f"⟪… {omitidas} líneas omitidas por límite de tamaño …⟫"
    return "\n".join([*cabeza, marca, *cola]), True
