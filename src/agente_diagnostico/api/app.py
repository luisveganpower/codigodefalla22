"""API de diagnóstico (sección 4, inciso a). Se prueba con Swagger en ``/docs`` y se usa desde la interfaz
web en ``/ui``.

Arranque local::

    uvicorn agente_diagnostico.api.app:crear_app --factory --reload
"""

from __future__ import annotations

import hmac
import logging
from datetime import datetime
from pathlib import Path
from typing import Annotated, Any, Literal

from fastapi import BackgroundTasks, Depends, FastAPI, Header, HTTPException, Query, status
from fastapi.responses import PlainTextResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, ConfigDict, Field
from starlette.datastructures import MutableHeaders
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from agente_diagnostico import __version__
from agente_diagnostico.catalogo import AppCatalogo, AppDesconocida
from agente_diagnostico.fabrica import Dependencias, construir
from agente_diagnostico.modelos import (
    Consumo,
    EstadoIncidencia,
    Evidencia,
    ResultadoDiagnostico,
    SolicitudIncidencia,
)
from agente_diagnostico.reporte import construir_reporte

log = logging.getLogger(__name__)

DESCRIPCION = (
    "Registra incidencias y devuelve un diagnóstico fundamentado: causa probable, evidencias, componente y "
    "acción correctiva propuesta. Opera en solo lectura sobre QA; cada lectura queda auditada."
)

# Archivos estáticos de la interfaz web: HTML, CSS y JavaScript propios, sin dependencias ni recursos externos.
CARPETA_INTERFAZ = Path(__file__).resolve().parent.parent / "interfaz"
RUTA_INTERFAZ = "/ui"

# La interfaz muestra texto que viene de logs y de código de QA. Esta política impide que el navegador ejecute
# o cargue cualquier cosa que no sean los archivos propios del servicio: sin scripts ni estilos en línea, sin
# recursos de otros sitios y sin poder incrustarse en otra página.
CSP_INTERFAZ = (
    "default-src 'none'; script-src 'self'; style-src 'self'; img-src 'self' data:; font-src 'self'; "
    "connect-src 'self'; base-uri 'none'; form-action 'none'; frame-ancestors 'none'"
)
ENCABEZADOS_SEGUROS = {
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "no-referrer",
}


class EncabezadosSeguros:
    """Agrega encabezados de seguridad a todas las respuestas.

    En la interfaz va además la política de contenido. El resto (diagnósticos, evidencias, auditoría) lleva
    ``no-store`` para que el navegador no lo guarde en disco. Es ASGI puro para no interferir con las tareas en
    segundo plano.
    """

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        camino = scope.get("path", "")
        es_interfaz = camino == RUTA_INTERFAZ or camino.startswith(RUTA_INTERFAZ + "/")

        async def enviar(mensaje: Message) -> None:
            if mensaje["type"] == "http.response.start":
                encabezados = MutableHeaders(scope=mensaje)
                for nombre, valor in ENCABEZADOS_SEGUROS.items():
                    encabezados[nombre] = valor
                if es_interfaz:
                    encabezados["Content-Security-Policy"] = CSP_INTERFAZ
                    encabezados["Cache-Control"] = (
                        "no-cache"  # siempre revalida: una versión nueva se ve al recargar
                    )
                elif "cache-control" not in encabezados:
                    encabezados["Cache-Control"] = "no-store"
            await send(mensaje)

        await self.app(scope, receive, enviar)


class IncidenciaCreada(BaseModel):
    id: str
    estado: EstadoIncidencia
    resultado: ResultadoDiagnostico | None = None


class ResumenIncidencia(BaseModel):
    id: str
    app: str
    titulo: str
    estado: EstadoIncidencia
    creada: datetime
    actualizada: datetime


class ListaIncidencias(BaseModel):
    total: int = Field(description="Cuántas incidencias cumplen el filtro, sin contar la paginación")
    incidencias: list[ResumenIncidencia]


class DetalleIncidencia(BaseModel):
    id: str
    app: str
    titulo: str
    descripcion: str
    datos: dict[str, Any]
    estado: EstadoIncidencia
    mensaje_estado: str | None
    resultado: ResultadoDiagnostico | None
    consumo: Consumo
    reportada_por: str | None = None
    creada: datetime | None = None
    actualizada: datetime | None = None


class Retroalimentacion(BaseModel):
    model_config = ConfigDict(extra="forbid")

    correcto: bool
    comentario: str | None = Field(default=None, max_length=2000)
    autor: str | None = Field(default=None, max_length=120)


class RetroalimentacionRegistrada(BaseModel):
    momento: datetime
    correcto: bool
    comentario: str | None
    autor: str | None


class FuentesApp(BaseModel):
    """Qué puede consultar el agente de la aplicación. Solo dice si hay o no: los detalles no salen del servicio."""

    codigo: bool
    logs: bool
    bitacoras: bool
    oracle: bool
    configuracion: bool


class AppPublica(BaseModel):
    nombre: str
    descripcion: str
    tipo: Literal["backend", "frontend", "otro"]
    prefijo_api: str | None
    relacionadas: list[str]
    fuentes: FuentesApp


class CatalogoPublico(BaseModel):
    apps: list[AppPublica]


class EjemploIncidencia(BaseModel):
    id: str
    incidencia: SolicitudIncidencia


def _app_publica(app: AppCatalogo) -> AppPublica:
    # Sin namespace, selector, carpetas, esquemas, direcciones del repositorio ni revisiones: son detalles
    # internos de QA que la interfaz no necesita.
    return AppPublica(
        nombre=app.nombre,
        descripcion=app.descripcion,
        tipo=app.tipo,
        prefijo_api=app.prefijo_api,
        relacionadas=list(app.relacionadas),
        fuentes=FuentesApp(
            codigo=app.repositorio is not None,
            logs=bool(app.namespace),
            bitacoras=app.bitacoras is not None,
            oracle=bool(app.esquemas_oracle),
            configuracion=bool(app.configuraciones),
        ),
    )


def crear_app(dependencias: Dependencias | None = None) -> FastAPI:
    deps = dependencias or construir()
    ajustes = deps.ajustes
    if ajustes.autenticacion == "ninguna" and ajustes.ambiente != "local":
        raise RuntimeError("La API sin autenticación solo se permite en ambiente local")
    if ajustes.autenticacion == "api_key" and not ajustes.api_key and ajustes.ambiente != "local":
        raise RuntimeError("Falta AGENTE_API_KEY")

    app = FastAPI(title="Agente de diagnóstico de incidencias", version=__version__, description=DESCRIPCION)
    app.state.deps = deps
    app.add_middleware(EncabezadosSeguros)

    def verificar_acceso(x_api_key: Annotated[str | None, Header()] = None) -> None:
        if ajustes.autenticacion == "ninguna" or (ajustes.ambiente == "local" and not ajustes.api_key):
            return
        esperado = ajustes.api_key or ""
        if not x_api_key or not hmac.compare_digest(x_api_key.encode(), esperado.encode()):
            raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Credencial inválida o ausente")

    protegido = [Depends(verificar_acceso)]

    def _existe(incidencia_id: str) -> dict[str, Any]:
        incidencia = deps.almacen.obtener_incidencia(incidencia_id)
        if incidencia is None:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "No existe la incidencia")
        return incidencia

    @app.get("/salud", tags=["sistema"])
    def salud() -> dict[str, Any]:
        return {
            "estado": "ok",
            "version": __version__,
            "ambiente": ajustes.ambiente,
            "proveedor": ajustes.proveedor if deps.proveedor is not None else "ninguno",
            "apps": [a.nombre for a in deps.catalogo.apps],
            "herramientas": deps.registro.nombres(),
        }

    @app.get("/catalogo", response_model=CatalogoPublico, dependencies=protegido, tags=["sistema"])
    def consultar_catalogo() -> CatalogoPublico:
        """Las aplicaciones que el agente puede diagnosticar y qué fuentes tiene de cada una."""
        return CatalogoPublico(apps=[_app_publica(a) for a in deps.catalogo.apps])

    @app.get("/configuracion", dependencies=protegido, tags=["sistema"])
    def consultar_configuracion() -> dict[str, Any]:
        """Cómo está operando el servicio: modo, conectores, límites y herramientas. Sin secretos ni direcciones."""
        proveedor = deps.proveedor
        return {
            "version": __version__,
            "ambiente": ajustes.ambiente,
            "proveedor": {
                "nombre": proveedor.nombre if proveedor is not None else "ninguno",
                "modelo": proveedor.modelo if proveedor is not None else None,
            },
            "conectores": {
                "kubernetes": ajustes.conector_kubernetes,
                "oracle": ajustes.conector_oracle,
                "bitacoras": ajustes.conector_bitacoras,
            },
            "limites": {
                "max_ciclos": ajustes.max_ciclos,
                "max_llamadas_herramienta": ajustes.max_llamadas_herramienta,
                "max_tokens_totales": ajustes.max_tokens_totales,
                "max_segundos": ajustes.max_segundos,
                "max_bytes_por_resultado": ajustes.max_bytes_por_resultado,
                "max_bytes_evidencia": ajustes.max_bytes_evidencia,
                "max_usd_por_diagnostico": ajustes.max_usd_por_diagnostico,
                "max_usd_mes": ajustes.max_usd_mes,
            },
            "herramientas": [
                {"nombre": d.nombre, "descripcion": d.descripcion} for d in deps.registro.definiciones()
            ],
            "apps": len(deps.catalogo.apps),
            "ejemplos": len(deps.casos_demostracion),
        }

    @app.get("/ejemplos", response_model=list[EjemploIncidencia], dependencies=protegido, tags=["sistema"])
    def consultar_ejemplos() -> list[EjemploIncidencia]:
        """Incidencias ficticias de causa conocida para probar el servicio. En QA la lista viene vacía."""
        return [EjemploIncidencia(id=c.id, incidencia=c.incidencia) for c in deps.casos_demostracion]

    @app.post(
        "/incidencias",
        response_model=IncidenciaCreada,
        status_code=status.HTTP_202_ACCEPTED,
        dependencies=protegido,
        tags=["incidencias"],
    )
    def registrar_incidencia(
        solicitud: SolicitudIncidencia,
        tareas: BackgroundTasks,
        esperar: Annotated[bool, Query(description="Esperar el diagnóstico en la misma respuesta")] = False,
    ) -> IncidenciaCreada:
        try:
            incidencia_id = deps.motor.registrar(solicitud)
        except AppDesconocida:
            conocidas = ", ".join(a.nombre for a in deps.catalogo.apps)
            raise HTTPException(
                422, f"La aplicación no está en el catálogo. Disponibles: {conocidas}"
            ) from None
        if esperar:
            resultado = deps.motor.diagnosticar(incidencia_id)
            return IncidenciaCreada(id=incidencia_id, estado=resultado.estado, resultado=resultado)
        tareas.add_task(deps.motor.diagnosticar, incidencia_id)
        return IncidenciaCreada(id=incidencia_id, estado=EstadoIncidencia.RECIBIDA)

    @app.get("/incidencias", response_model=ListaIncidencias, dependencies=protegido, tags=["incidencias"])
    def listar_incidencias(
        limite: Annotated[int, Query(ge=1, le=200)] = 50,
        desplazamiento: Annotated[int, Query(ge=0, le=1_000_000)] = 0,
        app: Annotated[str | None, Query(max_length=63)] = None,
        estado: EstadoIncidencia | None = None,
    ) -> ListaIncidencias:
        """Resumen de las incidencias registradas, de la más reciente a la más antigua."""
        total, filas = deps.almacen.listar_incidencias(
            limite=limite, desplazamiento=desplazamiento, app=app, estado=estado.value if estado else None
        )
        return ListaIncidencias(total=total, incidencias=[ResumenIncidencia(**fila) for fila in filas])

    @app.get(
        "/incidencias/{incidencia_id}",
        response_model=DetalleIncidencia,
        dependencies=protegido,
        tags=["incidencias"],
    )
    def consultar_incidencia(incidencia_id: str) -> DetalleIncidencia:
        incidencia = _existe(incidencia_id)
        return DetalleIncidencia(
            id=incidencia["id"],
            app=incidencia["app"],
            titulo=incidencia["titulo"],
            descripcion=incidencia["descripcion"],
            datos=incidencia["datos"],
            estado=EstadoIncidencia(incidencia["estado"]),
            mensaje_estado=incidencia["mensaje_estado"],
            resultado=deps.almacen.obtener_resultado(incidencia_id),
            consumo=deps.almacen.consumo_incidencia(incidencia_id),
            reportada_por=incidencia["reportada_por"],
            creada=incidencia["creada"],
            actualizada=incidencia["actualizada"],
        )

    @app.get(
        "/incidencias/{incidencia_id}/evidencias",
        response_model=list[Evidencia],
        dependencies=protegido,
        tags=["incidencias"],
    )
    def consultar_evidencias(incidencia_id: str) -> list[Evidencia]:
        _existe(incidencia_id)
        return deps.almacen.evidencias(incidencia_id)

    @app.get("/incidencias/{incidencia_id}/auditoria", dependencies=protegido, tags=["incidencias"])
    def consultar_auditoria(incidencia_id: str) -> list[dict[str, Any]]:
        _existe(incidencia_id)
        return deps.almacen.auditoria(incidencia_id)

    @app.get(
        "/incidencias/{incidencia_id}/reporte",
        response_class=PlainTextResponse,
        dependencies=protegido,
        tags=["incidencias"],
    )
    def consultar_reporte(incidencia_id: str) -> PlainTextResponse:
        incidencia = _existe(incidencia_id)
        reporte = construir_reporte(
            incidencia,
            deps.almacen.obtener_resultado(incidencia_id),
            deps.almacen.evidencias(incidencia_id),
            deps.almacen.auditoria(incidencia_id),
        )
        return PlainTextResponse(reporte, media_type="text/markdown; charset=utf-8")

    @app.post(
        "/incidencias/{incidencia_id}/retroalimentacion",
        status_code=status.HTTP_201_CREATED,
        dependencies=protegido,
        tags=["incidencias"],
    )
    def registrar_retroalimentacion(incidencia_id: str, cuerpo: Retroalimentacion) -> dict[str, str]:
        _existe(incidencia_id)

        def _depurado(texto: str | None) -> str | None:  # lo que se guarda en la base va depurado
            return deps.depurador.depurar(texto).texto if texto else texto

        deps.almacen.registrar_retroalimentacion(
            incidencia_id,
            correcto=cuerpo.correcto,
            comentario=_depurado(cuerpo.comentario),
            autor=_depurado(cuerpo.autor),
        )
        return {"estado": "registrada"}

    @app.get(
        "/incidencias/{incidencia_id}/retroalimentacion",
        response_model=list[RetroalimentacionRegistrada],
        dependencies=protegido,
        tags=["incidencias"],
    )
    def consultar_retroalimentacion(incidencia_id: str) -> list[dict[str, Any]]:
        _existe(incidencia_id)
        return deps.almacen.retroalimentacion(incidencia_id)

    @app.get("/consumo", dependencies=protegido, tags=["sistema"])
    def consumo_mensual(
        anio: Annotated[int, Query(ge=2024, le=2100)], mes: Annotated[int, Query(ge=1, le=12)]
    ) -> dict[str, Any]:
        gastado = deps.almacen.costo_mes(anio, mes)
        return {"anio": anio, "mes": mes, "costo_usd": round(gastado, 4), "limite_usd": ajustes.max_usd_mes}

    if ajustes.interfaz_web:
        if CARPETA_INTERFAZ.is_dir():
            # Solo archivos estáticos: la interfaz llama a la API de arriba con la credencial que escribe la
            # persona. No hay sesión del lado del servidor ni permisos adicionales.
            app.mount(RUTA_INTERFAZ, StaticFiles(directory=CARPETA_INTERFAZ, html=True), name="interfaz")

            @app.get("/", include_in_schema=False)
            def inicio() -> RedirectResponse:
                return RedirectResponse(RUTA_INTERFAZ.lstrip("/") + "/")
        else:  # una instalación incompleta no debe impedir que la API arranque
            log.warning("No se encontraron los archivos de la interfaz web; la API sigue disponible")

    return app
