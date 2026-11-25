"""Reporte legible del diagnóstico, en Markdown (sección 6 del plan).

Se arma solo con lo que ya está en la base del agente, que está depurado. No vuelve a consultar QA ni
llama al modelo. Pensado para que una persona lea el diagnóstico y verifique cada afirmación contra su
evidencia (sección 1 del documento: causa, evidencia y propuesta de corrección).
"""

from __future__ import annotations

from typing import Any

from agente_diagnostico.modelos import (
    Consumo,
    EstadoIncidencia,
    Evidencia,
    ResultadoDiagnostico,
)

_ESTADO_TEXTO = {
    EstadoIncidencia.RECIBIDA: "Recibida, aún sin procesar",
    EstadoIncidencia.EN_PROCESO: "En proceso",
    EstadoIncidencia.EVIDENCIAS_RECOLECTADAS: "Evidencias recolectadas (modo sin IA, sin llamar a ningún modelo)",
    EstadoIncidencia.DIAGNOSTICADA: "Diagnóstico entregado",
    EstadoIncidencia.SIN_DIAGNOSTICO: "Sin diagnóstico",
    EstadoIncidencia.LIMITE_ALCANZADO: "Se alcanzó un límite antes de concluir",
    EstadoIncidencia.RECHAZADA: "El proveedor de IA declinó la petición",
    EstadoIncidencia.ERROR: "Error durante el diagnóstico",
}


def _bloque(contenido: str) -> str:
    """Envuelve texto en una cerca de código, evitando que una cerca interna la cierre."""
    cerca = "```"
    while cerca in contenido:
        cerca += "`"
    return f"{cerca}\n{contenido}\n{cerca}"


def _datos_incidencia(datos: dict[str, Any]) -> list[str]:
    lineas: list[str] = []
    if datos.get("metodo") or datos.get("url"):
        estatus = f" → {datos['estatus_http']}" if datos.get("estatus_http") else ""
        peticion = f"{datos.get('metodo', '')} {datos.get('url', '')}".strip()
        lineas.append(f"- **Petición:** `{peticion}`{estatus}")
    elif datos.get("estatus_http"):
        lineas.append(f"- **Estatus HTTP:** {datos['estatus_http']}")
    if datos.get("codigo_error"):
        lineas.append(f"- **Código de error:** {datos['codigo_error']}")
    if datos.get("mensaje_error"):
        lineas.append(f"- **Mensaje de error:** {datos['mensaje_error']}")
    return lineas


def _consumo(consumo: Consumo) -> list[str]:
    if consumo.llamadas_modelo == 0:
        return ["No se llamó a ningún modelo de IA: nada salió de la institución."]
    return [
        f"- Llamadas al modelo: {consumo.llamadas_modelo}",
        f"- Tokens: {consumo.tokens_totales:,} "
        f"(entrada {consumo.tokens_entrada:,}, salida {consumo.tokens_salida:,}, "
        f"caché {consumo.tokens_cache_lectura:,})",
        f"- Costo estimado: USD {consumo.costo_usd:.4f}",
    ]


def _evidencias(evidencias: list[Evidencia]) -> list[str]:
    if not evidencias:
        return ["No se recolectaron evidencias."]
    lineas: list[str] = []
    for ev in evidencias:
        marca = " · *recortada por tamaño*" if ev.truncada else ""
        lineas.append(f"### {ev.id} · {ev.tipo.value} · {ev.app}")
        lineas.append(f"Origen: `{ev.origen}`{marca}")
        lineas.append("")
        lineas.append(_bloque(ev.contenido))
        lineas.append("")
    return lineas


def _celda(valor: object) -> str:
    """Texto seguro para una celda de tabla: un «|» o un salto de línea romperían la fila."""
    return " ".join(str(valor).splitlines()).replace("|", "\\|")


def _auditoria(auditoria: list[dict[str, Any]]) -> list[str]:
    if not auditoria:
        return ["No se registraron lecturas."]
    lineas = [
        "| # | Origen | Herramienta | Argumentos | Resultado | Evidencias |",
        "| --- | --- | --- | --- | --- | --- |",
    ]
    for i, a in enumerate(auditoria, start=1):
        args = ", ".join(f"{k}={v}" for k, v in a["argumentos"].items())
        resultado = "permitida" if a["permitido"] else "**denegada**"
        if a["permitido"] and a.get("motivo"):
            resultado = a["motivo"]  # por ejemplo "error: …"
        evs = ", ".join(a.get("evidencias") or []) or "—"
        celdas = " | ".join(_celda(c) for c in (a["origen"], a["herramienta"], args, resultado, evs))
        lineas.append(f"| {i} | {celdas} |")
    return lineas


def construir_reporte(
    incidencia: dict[str, Any],
    resultado: ResultadoDiagnostico | None,
    evidencias: list[Evidencia],
    auditoria: list[dict[str, Any]],
) -> str:
    """Devuelve el reporte en Markdown. Todo el contenido ya viene depurado de la base."""
    estado = EstadoIncidencia(resultado.estado) if resultado else EstadoIncidencia(incidencia["estado"])
    p: list[str] = [
        f"# Diagnóstico de la incidencia {incidencia['id']}",
        "",
        f"**{incidencia['titulo']}**",
        "",
        f"- **Aplicación:** {incidencia['app']}",
        f"- **Estado:** {_ESTADO_TEXTO.get(estado, estado.value)}",
    ]
    p += _datos_incidencia(incidencia.get("datos", {}))
    if incidencia.get("descripcion"):
        p += ["", "## Incidencia reportada", "", incidencia["descripcion"]]

    diagnostico = resultado.diagnostico if resultado else None
    if diagnostico is not None:
        if resultado and not resultado.verificado:
            invalidas = ", ".join(resultado.referencias_invalidas) or "—"
            p += [
                "",
                "> **Aviso:** este diagnóstico no pasó la verificación automática de referencias. "
                f"Revísalo con cuidado. Evidencias citadas que no existen: {invalidas}.",
            ]
        p += [
            "",
            "## Causa probable",
            "",
            diagnostico.causa_probable,
            "",
            f"**Confianza:** {diagnostico.confianza:.0%}",
            "",
            "## Componente",
            "",
            f"- **Aplicación:** {diagnostico.componente.app}",
        ]
        if diagnostico.componente.archivo:
            p.append(f"- **Archivo:** `{diagnostico.componente.archivo}`")
        if diagnostico.componente.funcion:
            p.append(f"- **Función o endpoint:** `{diagnostico.componente.funcion}`")
        p += ["", "## Hallazgos", ""]
        for i, h in enumerate(diagnostico.hallazgos, start=1):
            p.append(f"{i}. {h.afirmacion}  \n   *Evidencias:* {', '.join(h.evidencias)}")
        p += ["", "## Acción correctiva propuesta", ""]
        p.append("> El agente no aplica ningún cambio. Esto es una propuesta para que una persona la revise.")
        p += ["", diagnostico.accion_correctiva]
        if diagnostico.pendientes:
            p += ["", "## Pendiente de confirmar", ""]
            p += [f"- {x}" for x in diagnostico.pendientes]
    elif resultado and resultado.mensaje:
        p += ["", "## Resultado", "", resultado.mensaje]

    if resultado and resultado.observaciones:
        p += ["", "## Señales automáticas de las herramientas", ""]
        p += [f"- `{s}`" for s in resultado.observaciones]

    p += ["", "## Evidencias"]
    p += _evidencias(evidencias)

    p += ["", "## Lecturas realizadas (auditoría)", ""]
    p += _auditoria(auditoria)

    if resultado:
        p += ["", "## Consumo", ""]
        p += _consumo(resultado.consumo)
        p += [
            "",
            f"Ciclos: {resultado.ciclos} · consultas: {resultado.llamadas_herramienta} · "
            f"duración: {resultado.duracion_s:.1f} s",
        ]

    p += [
        "",
        "---",
        "",
        "*Reporte generado por el agente de diagnóstico. El contenido de las evidencias está depurado "
        "(sin tokens, contraseñas ni datos personales). Uso interno.*",
    ]
    return "\n".join(p) + "\n"
