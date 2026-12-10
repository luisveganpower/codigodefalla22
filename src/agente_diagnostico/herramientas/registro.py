"""Registro de herramientas: el único camino por el que el agente lee algo.

Cada consulta pasa, en este orden, por: existencia de la herramienta, límite de consultas,
validación de argumentos, ámbito permitido, ejecución, depuración, reducción, registro de evidencia
y auditoría. Una consulta denegada también queda auditada (sección 8 del documento).
"""

from __future__ import annotations

import logging
import re
import time
from dataclasses import dataclass, field
from typing import Any

from pydantic import ValidationError

from agente_diagnostico.almacenamiento import Almacen
from agente_diagnostico.conectores.base import ErrorConector
from agente_diagnostico.herramientas.base import (
    ContextoEjecucion,
    ErrorHerramienta,
    Herramienta,
    ResultadoEjecucion,
    esquema_plano,
)
from agente_diagnostico.modelos import Evidencia
from agente_diagnostico.proveedores.base import (
    DefinicionHerramienta,
    LlamadaHerramienta,
    ResultadoHerramienta,
)
from agente_diagnostico.seguridad import Depurador, reducir

log = logging.getLogger(__name__)

AVISO_VOLUMEN = (
    "⟪Se alcanzó el límite de volumen de evidencias de este diagnóstico; no se incluyen más fragmentos.⟫"
)
# Cualquier variante de la etiqueta (</EVIDENCIA>, < /Evidencia ...) dentro de un log o del código.
_ETIQUETA_EVIDENCIA = re.compile(r"(?i)<(\s*/?\s*)(evidencia)")


@dataclass
class SalidaHerramienta:
    resultado: ResultadoHerramienta
    evidencias: list[Evidencia] = field(default_factory=list)
    senales: list[str] = field(default_factory=list)
    permitido: bool = True


def _neutralizar_etiquetas(texto: str) -> str:
    return _ETIQUETA_EVIDENCIA.sub(lambda m: "<\\" + "".join(m.group(1).split()) + m.group(2), texto)


def formatear_evidencia(evidencia: Evidencia) -> str:
    """Envuelve el fragmento en etiquetas. Su contenido son datos, nunca instrucciones.

    Dentro del contenido, una etiqueta ``<evidencia`` o ``</evidencia``, en mayúsculas o minúsculas y con o sin
    espacios (``< /Evidencia``), se neutraliza. El origen puede llevar nombres que vienen de fuera (archivos,
    pods, rutas): sin comillas dobles, «<» ni «>», no puede cerrar el atributo ni abrir otra etiqueta.
    """
    contenido = _neutralizar_etiquetas(evidencia.contenido)
    origen = evidencia.origen.replace('"', "'").replace("<", "&lt;").replace(">", "&gt;")
    atributos = f'id="{evidencia.id}" tipo="{evidencia.tipo.value}" app="{evidencia.app}" origen="{origen}"'
    if evidencia.truncada:
        atributos += ' truncada="si"'
    return f"<evidencia {atributos}>\n{contenido}\n</evidencia>"


def _resumen_validacion(error: ValidationError) -> str:
    partes = []
    for detalle in error.errors()[:6]:
        campo = ".".join(str(p) for p in detalle["loc"]) or "(raíz)"
        partes.append(f"{campo}: {detalle['msg']}")
    return "; ".join(partes)


class RegistroHerramientas:
    def __init__(self, almacen: Almacen, depurador: Depurador) -> None:
        self._almacen = almacen
        self._depurador = depurador
        self._herramientas: dict[str, Herramienta] = {}

    def registrar(self, herramienta: Herramienta) -> None:
        if herramienta.nombre in self._herramientas:
            raise ValueError(f"Herramienta repetida: {herramienta.nombre}")
        self._herramientas[herramienta.nombre] = herramienta

    def nombres(self) -> list[str]:
        return sorted(self._herramientas)

    def definiciones(self) -> list[DefinicionHerramienta]:
        # Orden fijo: una lista estable de herramientas mantiene válida la caché del proveedor.
        return [
            DefinicionHerramienta(
                nombre=h.nombre, descripcion=h.descripcion, esquema=esquema_plano(h.Argumentos)
            )
            for _, h in sorted(self._herramientas.items())
        ]

    def ejecutar(
        self, llamada: LlamadaHerramienta, ctx: ContextoEjecucion, *, origen: str = "modelo"
    ) -> SalidaHerramienta:
        inicio = time.monotonic()
        argumentos_auditables: dict[str, Any] = self._depurador.depurar_valor(llamada.argumentos)  # type: ignore[assignment]

        def _auditar(
            permitido: bool, motivo: str | None = None, ids: list[str] | None = None, tamano: int = 0
        ) -> None:
            self._almacen.registrar_auditoria(
                ctx.incidencia_id,
                origen=origen,
                herramienta=llamada.nombre,
                argumentos=argumentos_auditables,
                permitido=permitido,
                motivo=motivo,
                evidencias=ids,
                bytes_devueltos=tamano,
                duracion_ms=int((time.monotonic() - inicio) * 1000),
            )

        def _denegar(motivo: str) -> SalidaHerramienta:
            _auditar(False, motivo)
            return SalidaHerramienta(ResultadoHerramienta(llamada.id, motivo, es_error=True), permitido=False)

        herramienta = self._herramientas.get(llamada.nombre)
        if herramienta is None:
            return _denegar(
                f"La herramienta '{llamada.nombre}' no existe. Disponibles: {', '.join(self.nombres())}."
            )
        if ctx.presupuesto.llamadas_herramienta >= ctx.ajustes.max_llamadas_herramienta:
            return _denegar("Se agotó el número de consultas permitidas para este diagnóstico.")
        try:
            args = herramienta.Argumentos.model_validate(llamada.argumentos)
        except ValidationError as exc:
            return _denegar(f"Argumentos inválidos: {_resumen_validacion(exc)}")
        if args.app not in ctx.apps_permitidas:
            permitidas = ", ".join(sorted(ctx.apps_permitidas))
            return _denegar(
                f"La aplicación '{args.app}' está fuera del ámbito de esta incidencia. Permitidas: {permitidas}."
            )

        ctx.presupuesto.llamadas_herramienta += 1
        try:
            salida: ResultadoEjecucion = herramienta.ejecutar(args, ctx)
        except (ErrorHerramienta, ErrorConector) as exc:
            mensaje = self._depurador.depurar(str(exc)).texto
            _auditar(True, f"error: {mensaje}")
            return SalidaHerramienta(ResultadoHerramienta(llamada.id, mensaje, es_error=True))
        except Exception:  # una falla inesperada no debe filtrar detalles internos al modelo
            log.exception("Falla inesperada en la herramienta %s", llamada.nombre)
            _auditar(True, "error interno")
            return SalidaHerramienta(
                ResultadoHerramienta(
                    llamada.id, "Error interno de la herramienta. Intenta otra consulta.", es_error=True
                )
            )

        partes: list[str] = []
        evidencias: list[Evidencia] = []
        tamano_total = 0
        for cruda in salida.evidencias:
            if ctx.presupuesto.bytes_evidencia >= ctx.ajustes.max_bytes_evidencia:
                partes.append(AVISO_VOLUMEN)
                break
            depurada = self._depurador.depurar(cruda.contenido)
            # El origen también se guarda y viaja al modelo; puede llevar lo que mandó el modelo (una URL).
            origen_depurado = self._depurador.depurar(cruda.origen)
            depuraciones = dict(depurada.conteos)
            for nombre, cantidad in origen_depurado.conteos.items():
                depuraciones[nombre] = depuraciones.get(nombre, 0) + cantidad
            texto, truncada = reducir(depurada.texto, ctx.ajustes.max_bytes_por_resultado)
            evidencia = self._almacen.agregar_evidencia(
                ctx.incidencia_id,
                cruda.model_copy(update={"origen": origen_depurado.texto}),
                contenido=texto,
                bytes_originales=len(cruda.contenido.encode("utf-8")),
                truncada=truncada,
                depuraciones=depuraciones,
            )
            tamano = len(texto.encode("utf-8"))
            ctx.presupuesto.bytes_evidencia += tamano
            tamano_total += tamano
            evidencias.append(evidencia)
            partes.append(formatear_evidencia(evidencia))
        if salida.nota:
            partes.append(self._depurador.depurar(salida.nota).texto)

        _auditar(True, None, [e.id for e in evidencias], tamano_total)
        contenido = "\n\n".join(partes) if partes else "Sin resultados."
        return SalidaHerramienta(
            ResultadoHerramienta(llamada.id, contenido), evidencias, list(salida.senales)
        )
