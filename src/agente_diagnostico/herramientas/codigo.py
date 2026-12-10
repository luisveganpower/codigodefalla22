"""buscar_endpoint y localizar_funcion: análisis del código fuente (sección 4, inciso d)."""

from __future__ import annotations

import re
from typing import Literal

from pydantic import Field, model_validator

from agente_diagnostico.conectores.repositorio import (
    LlamadaHttp,
    ResultadoEndpoint,
    RutaBackend,
    normalizar_ruta,
)
from agente_diagnostico.herramientas.base import (
    ArgumentosBase,
    ContextoEjecucion,
    Herramienta,
    ResultadoEjecucion,
)
from agente_diagnostico.modelos import EvidenciaCruda, TipoEvidencia

NOTA_404 = (
    "Nota: una ruta que no existe responde 404 antes de ejecutar la lógica del endpoint (validaciones, "
    "autenticación del endpoint o consultas). Los middlewares globales, como filtros de origen o de "
    "autenticación, corren antes del enrutamiento y pueden responder otro código."
)


class ArgumentosEndpoint(ArgumentosBase):
    metodo: Literal["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS", "HEAD"]
    ruta: str = Field(
        min_length=1,
        max_length=2000,
        description="Ruta o URL completa de la petición. Lo que va después de '?' se ignora",
    )


def _linea(ruta: RutaBackend) -> str:
    parcial = "" if ruta.prefijos_resueltos else "  (prefijo sin resolver: se muestra el tramo conocido)"
    return f"  {ruta.metodo} {ruta.ruta}  ->  {ruta.archivo}:{ruta.linea} ({ruta.funcion}){parcial}"


def describir_endpoint(app: str, r: ResultadoEndpoint) -> tuple[str, list[str]]:
    """Texto del hallazgo y señales deterministas."""
    lineas = [
        f"Búsqueda de endpoint en {app}: {r.metodo} {r.ruta}",
        f"Rutas indexadas en el repositorio: {r.total_rutas}",
        "",
    ]
    senales: list[str] = []
    if r.exactas:
        senales.append("ruta_existe")
        lineas.append("RESULTADO: la ruta existe.")
        lineas += [_linea(x) for x in r.exactas]
        return "\n".join(lineas), senales

    senales.append("ruta_no_existe")
    lineas.append(f"RESULTADO: no existe una ruta {r.metodo} para esa dirección.")
    if r.otro_metodo:
        senales.append("ruta_existe_con_otro_metodo")
        lineas += ["", "La dirección existe con otro método:"] + [_linea(x) for x in r.otro_metodo]
    if r.por_sufijo:
        senales.append("ruta_con_prefijo_distinto")
        lineas += ["", "El final de la dirección coincide con estas rutas si cambia el prefijo:"]
        for ruta, sobrante in r.por_sufijo[:8]:
            extra = f"   (tramo sobrante en la petición: {sobrante})" if sobrante else ""
            lineas.append(_linea(ruta) + extra)
    if r.hijas:
        senales.append("hay_rutas_hijas")
        lineas += ["", "Rutas que cuelgan de esa dirección (a quien llama puede faltarle un tramo):"]
        lineas += [_linea(x) for x in r.hijas[:12]]
    if r.mismo_final:
        senales.append("ruta_con_mismo_final")
        lineas += ["", "Rutas que terminan igual (a la petición puede faltarle un tramo intermedio):"]
        lineas += [_linea(x) for x in r.mismo_final]
    if r.cercanas:
        lineas += ["", "Rutas parecidas:"] + [_linea(x) for x in r.cercanas]
    lineas += ["", NOTA_404]
    return "\n".join(lineas), senales


class BuscarEndpoint(Herramienta):
    nombre = "buscar_endpoint"
    descripcion = (
        "Verifica en el código del backend si existe un endpoint para un método y una ruta. "
        "Resuelve los prefijos de los routers y devuelve el archivo, la línea y la función. "
        "Si no existe, lista las rutas que cuelgan de esa dirección y las parecidas. "
        "Úsala primero ante un 404 o un 405."
    )
    Argumentos = ArgumentosEndpoint

    def ejecutar(self, args: ArgumentosEndpoint, ctx: ContextoEjecucion) -> ResultadoEjecucion:
        app = ctx.apps_permitidas[args.app]
        analizador = ctx.conectores.repositorio(app)
        resultado = analizador.buscar_endpoint(args.metodo, args.ruta)
        if resultado.total_rutas == 0:
            return ResultadoEjecucion(
                senales=["sin_rutas_backend"],
                nota=f"No se encontraron rutas de backend en el repositorio de {app.nombre}. ¿Es un frontend?",
            )
        texto, senales = describir_endpoint(app.nombre, resultado)
        evidencia = EvidenciaCruda(
            tipo=TipoEvidencia.RUTA,
            app=app.nombre,
            origen=f"rutas/{resultado.metodo} {resultado.ruta}",
            contenido=texto,
        )
        return ResultadoEjecucion(evidencias=[evidencia], senales=senales)


class ArgumentosFuncion(ArgumentosBase):
    nombre: str | None = Field(
        default=None, max_length=120, description="Nombre exacto de la función o método"
    )
    contiene: str | None = Field(
        default=None,
        min_length=3,
        max_length=200,
        description="Texto que aparece dentro: una columna, una tabla, un fragmento de SQL o de URL",
    )
    max_resultados: int = Field(default=5, ge=1, le=10)
    llamadas_http: bool = Field(
        default=False,
        description=(
            "true para listar las llamadas HTTP del frontend (http.get, this.http.post, fetch, axios…) con la "
            "dirección que arman y la ruta para verificarla con buscar_endpoint. 'contiene' filtra por un texto "
            "o por la dirección que falla; 'nombre', por la función que llama"
        ),
    )

    @model_validator(mode="after")
    def _al_menos_uno(self) -> ArgumentosFuncion:
        if not self.nombre and not self.contiene and not self.llamadas_http:
            raise ValueError("indica 'nombre', 'contiene' o 'llamadas_http'")
        return self


def _descripcion_filtro(args: ArgumentosFuncion) -> str:
    partes = [
        f"nombre «{args.nombre}»" if args.nombre else "",
        f"texto «{args.contiene}»" if args.contiene else "",
    ]
    return " y ".join(p for p in partes if p)


def _filtro_para_origen(args: ArgumentosFuncion) -> str:
    """El filtro, como parte del origen de la evidencia. De una dirección queda solo el camino, sin servidor ni
    parámetros; RegistroHerramientas depura además lo que quede, porque el origen se guarda y viaja al modelo."""
    if args.contiene:
        if re.search(r"://|[?#]", args.contiene):
            return normalizar_ruta(args.contiene).lstrip("/") or "/"
        return args.contiene
    return args.nombre or "todas"


def describir_llamadas(app: str, llamadas: list[LlamadaHttp], total: int, filtro: str) -> str:
    """Texto de la evidencia: cada llamada con su código, la dirección que arma y la ruta para compararla."""
    mostradas = f"; se muestran {len(llamadas)}" if total > len(llamadas) else ""
    con_filtro = f" con {filtro}" if filtro else ""
    lineas = [f"Llamadas HTTP en el código de {app}{con_filtro}: {total}{mostradas}.", ""]
    for numero, llamada in enumerate(llamadas, start=1):
        lineas += [
            f"{numero}. {llamada.archivo}:{llamada.linea} · función {llamada.funcion} · {llamada.cliente}",
            llamada.fragmento,
            f"   método: {llamada.metodo if llamada.metodo != '?' else 'no se puede saber leyendo el código'}",
            f"   dirección que arma: {llamada.direccion}",
        ]
        if llamada.ruta:
            metodo = llamada.metodo if llamada.metodo != "?" else "(método desconocido)"
            lineas.append(f"   para buscar_endpoint: {metodo} {llamada.ruta}")
        else:
            lineas.append("   para buscar_endpoint: no se pudo deducir el camino")
        lineas += [f"   valor tomado de la línea {n}: {codigo}" for n, codigo in llamada.definiciones]
        lineas.append("")
    if any("${" in llamada.direccion for llamada in llamadas):
        lineas.append(
            "Lo que aparece como ${…} no se pudo resolver leyendo el archivo: viene de otro archivo (por ejemplo "
            "environment) o se calcula al correr."
        )
    return "\n".join(lineas).rstrip()


class LocalizarFuncion(Herramienta):
    nombre = "localizar_funcion"
    descripcion = (
        "Localiza funciones en el repositorio de una aplicación, por nombre o por un texto que contengan "
        "(por ejemplo el nombre de una columna, un fragmento de SQL o la URL que arma el frontend). "
        "Devuelve archivo, líneas y el fragmento de código numerado. Sirve para Python y TypeScript. "
        "Con llamadas_http=true lista las llamadas HTTP del frontend con la dirección que arman, para "
        "compararla con buscar_endpoint."
    )
    Argumentos = ArgumentosFuncion

    def ejecutar(self, args: ArgumentosFuncion, ctx: ContextoEjecucion) -> ResultadoEjecucion:
        app = ctx.apps_permitidas[args.app]
        analizador = ctx.conectores.repositorio(app)
        if args.llamadas_http:
            llamadas, total = analizador.llamadas_http(args.nombre, args.contiene, args.max_resultados)
            filtro = _descripcion_filtro(args)
            if not llamadas:
                return ResultadoEjecucion(
                    senales=["llamada_http_no_encontrada"],
                    nota=f"No se encontraron llamadas HTTP{f' con {filtro}' if filtro else ''} en {app.nombre}.",
                )
            evidencia = EvidenciaCruda(
                tipo=TipoEvidencia.CODIGO,
                app=app.nombre,
                origen=f"llamadas_http/{_filtro_para_origen(args)}",
                contenido=describir_llamadas(app.nombre, llamadas, total, filtro),
            )
            return ResultadoEjecucion(evidencias=[evidencia])

        ubicaciones = analizador.localizar_funcion(args.nombre, args.contiene, args.max_resultados)
        if not ubicaciones:
            return ResultadoEjecucion(
                senales=["funcion_no_encontrada"],
                nota=f"No se encontró código con {_descripcion_filtro(args)} en {app.nombre}.",
            )
        evidencias = []
        for u in ubicaciones:
            coincidencia = (
                f" · coincidencia en la línea {u.linea_coincidencia}" if u.linea_coincidencia else ""
            )
            encabezado = f"{u.archivo} · {u.lenguaje} · función {u.nombre} · líneas {u.linea_inicio}-{u.linea_fin}{coincidencia}"
            evidencias.append(
                EvidenciaCruda(
                    tipo=TipoEvidencia.CODIGO,
                    app=app.nombre,
                    origen=f"{u.archivo}:{u.linea_inicio}-{u.linea_fin} ({u.nombre})",
                    contenido=encabezado + "\n" + u.fragmento,
                )
            )
        return ResultadoEjecucion(evidencias=evidencias)
