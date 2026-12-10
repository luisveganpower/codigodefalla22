"""Utilidades comunes de las pruebas. Todo corre con datos ficticios y sin red."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any

import pytest

from agente_diagnostico.almacenamiento import Almacen
from agente_diagnostico.config import Ajustes
from agente_diagnostico.fabrica import Dependencias, construir
from agente_diagnostico.herramientas import ContextoEjecucion
from agente_diagnostico.modelos import SolicitudIncidencia
from agente_diagnostico.motor.presupuesto import Presupuesto
from agente_diagnostico.proveedores.simulado import ProveedorSimulado

RAIZ = Path(__file__).resolve().parents[1]
EJEMPLOS = RAIZ / "ejemplos"

INCIDENCIA_404 = {
    "app": "portal-firma",
    "titulo": "Error al descargar un documento pendiente de firma",
    "descripcion": "La descarga del documento falla con 404 en el portal.",
    "metodo": "GET",
    "url": "https://servicios.ejemplo.test/svc-docs/documentos?id_documento=3f0c2a9e-1b7d-4c55-9e21-5a6b7c8d9e0f&user=svc_portal",
    "estatus_http": 404,
}

INCIDENCIA_ORA = {
    "app": "servicio-contratos",
    "titulo": "Error 500 al listar contratos vigentes",
    "descripcion": "La consulta de contratos vigentes responde 500.",
    "metodo": "GET",
    "url": "/svc-contratos/contratos/vigentes?anio=2026",
    "estatus_http": 500,
    "codigo_error": "ORA-00904",
    "mensaje_error": 'ORA-00904: "C"."FECHA_PUBLICACION_DOF": invalid identifier',
}


def crear_enlace_a_carpeta(enlace: Path, destino: Path) -> None:
    """Una unión de Windows (cualquier usuario la crea, sin privilegios) o un enlace simbólico en los demás.

    Así las pruebas de enlaces corren también en Windows sin modo de desarrollador.
    """
    if os.name == "nt":
        import _winapi

        _winapi.CreateJunction(str(destino), str(enlace))
    else:
        enlace.symlink_to(destino, target_is_directory=True)


def crear_ajustes(**cambios: Any) -> Ajustes:
    base: dict[str, Any] = {
        "catalogo_apps": EJEMPLOS / "apps.yaml",
        "datos_simulados": EJEMPLOS / "datos_simulados.yaml",
        "proveedor": "ninguno",
        "api_key": "clave-de-prueba",
        "casos_demostracion": None,  # las pruebas que los usan pasan la carpeta de forma explícita
        "_env_file": None,
    }
    base.update(cambios)
    return Ajustes(**base)


@pytest.fixture
def armar():
    """Construye el agente con base en memoria y proveedor simulado (o sin IA)."""

    def _armar(
        guion: list[dict[str, Any]] | None = None, *, sin_ia: bool = False, **cambios: Any
    ) -> Dependencias:
        proveedor = None if sin_ia else ProveedorSimulado(guion or [])
        return construir(crear_ajustes(**cambios), proveedor=proveedor, almacen=Almacen("sqlite://"))

    return _armar


def registrar(deps: Dependencias, datos: dict[str, Any]) -> str:
    return deps.motor.registrar(SolicitudIncidencia.model_validate(datos))


def contexto(deps: Dependencias, incidencia_id: str, app: str) -> ContextoEjecucion:
    return ContextoEjecucion(
        incidencia_id=incidencia_id,
        app_principal=app,
        apps_permitidas=deps.catalogo.ambito(app),
        conectores=deps.conectores,
        ajustes=deps.ajustes,
        presupuesto=Presupuesto(deps.ajustes),
    )
