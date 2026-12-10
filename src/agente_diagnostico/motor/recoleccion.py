"""Recolección inicial determinista.

Antes de llamar al modelo, el motor hace unas pocas consultas fijas según los datos de la incidencia.
Ventajas: menos ciclos (menos costo y tiempo), una base de evidencia igual en cada corrida y un modo
sin IA que ya entrega evidencias y señales útiles. Estas consultas pasan por el mismo registro que
las del modelo: mismas reglas de ámbito, depuración y auditoría.
"""

from __future__ import annotations

import re
from typing import Any

from agente_diagnostico.catalogo import AppCatalogo
from agente_diagnostico.conectores.repositorio import normalizar_ruta

MAX_CONSULTAS_INICIALES = 5
_ORA_00904 = re.compile(r"ORA-00904", re.I)
_IDENTIFICADOR = re.compile(r'"([A-Za-z][A-Za-z0-9_$#]*)"')


def identificador_invalido(mensaje: str | None) -> str | None:
    """De ``ORA-00904: "C"."COLUMNA": invalid identifier`` devuelve ``COLUMNA``."""
    if not mensaje:
        return None
    tramo = mensaje.split("ORA-00904", 1)[-1] if "ORA-00904" in mensaje.upper() else mensaje
    nombres = _IDENTIFICADOR.findall(tramo.split("\n", 1)[0])
    return nombres[-1] if nombres else None


def planear_recoleccion(
    incidencia: dict[str, Any], ambito: dict[str, AppCatalogo]
) -> list[tuple[str, dict[str, Any]]]:
    datos = incidencia.get("datos", {})
    principal = incidencia["app"]
    url, metodo = datos.get("url"), datos.get("metodo")
    codigo, mensaje = datos.get("codigo_error") or "", datos.get("mensaje_error") or ""
    plan: list[tuple[str, dict[str, Any]]] = []
    apps_con_logs: list[str] = []
    pista: str | None = codigo or None

    if url and metodo:
        camino = normalizar_ruta(url)
        backends = [a for a in ambito.values() if a.tipo == "backend" and a.repositorio]
        coincidentes = [
            a
            for a in backends
            if a.prefijo_api
            and (camino == a.prefijo_api.rstrip("/") or camino.startswith(a.prefijo_api.rstrip("/") + "/"))
        ]
        for app in (coincidentes or backends)[:2]:
            plan.append(("buscar_endpoint", {"app": app.nombre, "metodo": metodo, "ruta": camino}))
            apps_con_logs.append(app.nombre)
        pista = pista or camino

    if _ORA_00904.search(codigo) or _ORA_00904.search(mensaje):
        identificador = identificador_invalido(mensaje)
        if identificador and ambito[principal].repositorio:
            plan.append(("localizar_funcion", {"app": principal, "contiene": identificador}))
        pista = "ORA-00904"

    if principal not in apps_con_logs:
        apps_con_logs.insert(0, principal)
    for nombre in apps_con_logs:
        if ambito[nombre].namespace or ambito[nombre].bitacoras is not None:
            argumentos: dict[str, Any] = {"app": nombre, "lineas": 100}
            if pista:
                argumentos["contiene"] = pista[:200]
            plan.append(("obtener_logs", argumentos))
    return plan[:MAX_CONSULTAS_INICIALES]
