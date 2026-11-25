"""Análisis estático de un repositorio, en solo lectura y sin ejecutar su código.

Responde dos preguntas del documento (sección 4, inciso d):

- ¿Existe este endpoint? Se arma la tabla de rutas del backend FastAPI leyendo los decoradores
  (``@router.get('/x')``) y resolviendo los prefijos de ``include_router`` hasta la aplicación.
- ¿Dónde está esta función o este SQL? Se localizan funciones por nombre o por un texto que contengan,
  en Python (con ``ast``) y en TypeScript o JavaScript (por patrones).

El analizador solo recorre archivos bajo la raíz del repositorio y nunca recibe rutas del modelo.
"""

from __future__ import annotations

import ast
import os
import re
import threading
import warnings
from dataclasses import dataclass, field
from pathlib import Path

DIRECTORIOS_EXCLUIDOS = {
    ".git", ".svn", ".hg", "node_modules", "venv", ".venv", "env", "__pycache__", "dist", "build",
    "site-packages", ".angular", ".tox", ".mypy_cache", ".pytest_cache", "coverage", "htmlcov",
}  # fmt: skip
EXTENSIONES_FRONT = {".ts", ".js", ".mjs"}
MAX_BYTES_ARCHIVO = 800_000
MAX_ARCHIVOS = 8000
METODOS_HTTP = ("get", "post", "put", "delete", "patch", "options", "head")
RUTA_DINAMICA = "<ruta dinámica>"
PREFIJO_DESCONOCIDO = "<prefijo sin resolver>"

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


class AnalizadorRepositorio:
    def __init__(self, raiz: Path) -> None:
        self.raiz = Path(raiz).resolve()
        if not self.raiz.is_dir():
            raise FileNotFoundError(f"No existe el repositorio: {self.raiz}")
        self._modulos: dict[str, _Modulo] | None = None
        self._constantes: dict[str, set[str]] = {}
        self._rutas: list[RutaBackend] | None = None
        self._padres: dict[tuple[str, str], list[tuple[tuple[str, str], str | None]]] = {}
        # El analizador se comparte entre diagnósticos simultáneos de la misma app.
        self._candado = threading.Lock()

    # ------------------------------------------------------------------ archivos
    def _archivos(self, extensiones: set[str]) -> list[Path]:
        encontrados: list[Path] = []
        for carpeta, subcarpetas, archivos in os.walk(self.raiz, followlinks=False):
            subcarpetas[:] = sorted(
                d for d in subcarpetas if d not in DIRECTORIOS_EXCLUIDOS and not d.startswith("instantclient")
            )
            for nombre in sorted(archivos):
                ruta = Path(carpeta) / nombre
                if ruta.suffix.lower() not in extensiones or ruta.is_symlink():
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
            if ruta.name.endswith((".spec.ts", ".d.ts", ".min.js")):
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
        lenguaje = "typescript" if archivo.endswith(".ts") else "javascript"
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
