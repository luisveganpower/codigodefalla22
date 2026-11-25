"""API de diagnóstico (sección 4, inciso a). Se prueba con Swagger en ``/docs``.

Arranque local::

    uvicorn agente_diagnostico.api.app:crear_app --factory --reload
"""

from __future__ import annotations

import hmac
from typing import Annotated, Any

from fastapi import BackgroundTasks, Depends, FastAPI, Header, HTTPException, Query, status
from fastapi.responses import PlainTextResponse
from pydantic import BaseModel, ConfigDict, Field

from agente_diagnostico import __version__
from agente_diagnostico.catalogo import AppDesconocida
from agente_diagnostico.fabrica import Dependencias, construir
from agente_diagnostico.modelos import (
    Consumo,
    EstadoIncidencia,
    Evidencia,
    ResultadoDiagnostico,
    SolicitudIncidencia,
)
from agente_diagnostico.reporte import construir_reporte

DESCRIPCION = (
    "Registra incidencias y devuelve un diagnóstico fundamentado: causa probable, evidencias, componente y "
    "acción correctiva propuesta. Opera en solo lectura sobre QA; cada lectura queda auditada."
)


class IncidenciaCreada(BaseModel):
    id: str
    estado: EstadoIncidencia
    resultado: ResultadoDiagnostico | None = None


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


class Retroalimentacion(BaseModel):
    model_config = ConfigDict(extra="forbid")

    correcto: bool
    comentario: str | None = Field(default=None, max_length=2000)
    autor: str | None = Field(default=None, max_length=120)


def crear_app(dependencias: Dependencias | None = None) -> FastAPI:
    deps = dependencias or construir()
    ajustes = deps.ajustes
    if ajustes.autenticacion == "ninguna" and ajustes.ambiente != "local":
        raise RuntimeError("La API sin autenticación solo se permite en ambiente local")
    if ajustes.autenticacion == "api_key" and not ajustes.api_key and ajustes.ambiente != "local":
        raise RuntimeError("Falta AGENTE_API_KEY")

    app = FastAPI(title="Agente de diagnóstico de incidencias", version=__version__, description=DESCRIPCION)
    app.state.deps = deps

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

    @app.get("/consumo", dependencies=protegido, tags=["sistema"])
    def consumo_mensual(
        anio: Annotated[int, Query(ge=2024, le=2100)], mes: Annotated[int, Query(ge=1, le=12)]
    ) -> dict[str, Any]:
        gastado = deps.almacen.costo_mes(anio, mes)
        return {"anio": anio, "mes": mes, "costo_usd": round(gastado, 4), "limite_usd": ajustes.max_usd_mes}

    return app
