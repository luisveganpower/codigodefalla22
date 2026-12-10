"""Motor del agente (sección 4, inciso b): instrucciones, herramientas, límites y control del consumo.

Flujo (sección 3 del documento):
1. Se identifica la aplicación y su ámbito permitido.
2. Recolección inicial determinista de evidencias.
3. Ciclo con el modelo: pide consultas acotadas, el motor las valida y las ejecuta.
4. El modelo entrega el diagnóstico; el motor verifica que cada hallazgo cite evidencias reales.
5. Todo queda registrado: evidencias, auditoría de lecturas y consumo.

Sin proveedor configurado, el motor se detiene en el paso 2 (modo sin IA): nada sale de la institución.
"""

from __future__ import annotations

import logging
from typing import Any

from pydantic import ValidationError

from agente_diagnostico.almacenamiento import Almacen
from agente_diagnostico.catalogo import AppCatalogo, Catalogo
from agente_diagnostico.config import Ajustes
from agente_diagnostico.herramientas import Conectores, ContextoEjecucion, RegistroHerramientas
from agente_diagnostico.modelos import (
    Diagnostico,
    EstadoIncidencia,
    ResultadoDiagnostico,
    SolicitudIncidencia,
    ahora,
)
from agente_diagnostico.motor.instrucciones import (
    AVISO_ULTIMO_CICLO,
    DEFINICION_ENTREGA,
    NOMBRE_ENTREGA,
    RECORDATORIO_ENTREGA,
    SISTEMA,
    mensaje_inicial,
)
from agente_diagnostico.motor.presupuesto import Presupuesto
from agente_diagnostico.motor.recoleccion import planear_recoleccion
from agente_diagnostico.proveedores.base import (
    Entrada,
    ErrorProveedor,
    LlamadaHerramienta,
    MotivoFin,
    ProveedorIA,
    ResultadoHerramienta,
    TextoUsuario,
)
from agente_diagnostico.seguridad import Depurador

log = logging.getLogger(__name__)

CAMPOS_INCIDENCIA = ("metodo", "url", "estatus_http", "codigo_error", "mensaje_error")


class MotorDiagnostico:
    def __init__(
        self,
        *,
        ajustes: Ajustes,
        catalogo: Catalogo,
        almacen: Almacen,
        registro: RegistroHerramientas,
        conectores: Conectores,
        depurador: Depurador,
        proveedor: ProveedorIA | None = None,
    ) -> None:
        self.ajustes = ajustes
        self.catalogo = catalogo
        self.almacen = almacen
        self.registro = registro
        self.conectores = conectores
        self.depurador = depurador
        self.proveedor = proveedor

    # ------------------------------------------------------------------ registro de la incidencia
    def registrar(self, solicitud: SolicitudIncidencia) -> str:
        """Depura y guarda la incidencia. Lanza ``AppDesconocida`` si la aplicación no está en el catálogo."""
        self.catalogo.obtener(solicitud.app)
        datos: dict[str, Any] = {}
        for campo in CAMPOS_INCIDENCIA:
            valor = getattr(solicitud, campo)
            if valor is not None:
                datos[campo] = self.depurador.depurar(valor).texto if isinstance(valor, str) else valor
        return self.almacen.crear_incidencia(
            app=solicitud.app,
            titulo=self.depurador.depurar(solicitud.titulo).texto,
            descripcion=self.depurador.depurar(solicitud.descripcion).texto,
            datos=datos,
            reportada_por=(
                self.depurador.depurar(solicitud.reportada_por).texto if solicitud.reportada_por else None
            ),
        )

    # ------------------------------------------------------------------ diagnóstico
    def diagnosticar(self, incidencia_id: str) -> ResultadoDiagnostico:
        incidencia = self.almacen.obtener_incidencia(incidencia_id)
        if incidencia is None:
            raise KeyError(incidencia_id)
        self.almacen.actualizar_estado(incidencia_id, EstadoIncidencia.EN_PROCESO)
        presupuesto = Presupuesto(self.ajustes)
        observaciones: list[str] = []
        try:
            resultado = self._ejecutar(incidencia, presupuesto, observaciones)
        except ErrorProveedor as exc:
            resultado = self._resultado(
                incidencia_id,
                EstadoIncidencia.ERROR,
                presupuesto,
                observaciones,
                mensaje=f"Falla del proveedor de IA: {exc}",
            )
        except Exception:  # la incidencia no debe quedarse "en proceso" si algo falla
            log.exception("Falla inesperada al diagnosticar %s", incidencia_id)
            resultado = self._resultado(
                incidencia_id,
                EstadoIncidencia.ERROR,
                presupuesto,
                observaciones,
                mensaje="Error interno del agente",
            )
        self.almacen.guardar_resultado(resultado)
        self.almacen.actualizar_estado(incidencia_id, resultado.estado, resultado.mensaje)
        return resultado

    def _resultado(
        self,
        incidencia_id: str,
        estado: EstadoIncidencia,
        presupuesto: Presupuesto,
        observaciones: list[str],
        *,
        diagnostico: Diagnostico | None = None,
        verificado: bool = False,
        referencias_invalidas: list[str] | None = None,
        mensaje: str | None = None,
    ) -> ResultadoDiagnostico:
        return ResultadoDiagnostico(
            incidencia_id=incidencia_id,
            estado=estado,
            diagnostico=diagnostico,
            verificado=verificado,
            referencias_invalidas=referencias_invalidas or [],
            observaciones=list(dict.fromkeys(observaciones)),
            evidencias=[e.id for e in self.almacen.evidencias(incidencia_id)],
            consumo=presupuesto.consumo,
            ciclos=presupuesto.ciclos,
            llamadas_herramienta=presupuesto.llamadas_herramienta,
            duracion_s=round(presupuesto.segundos, 3),
            mensaje=mensaje,
        )

    def _validar_entrega(
        self, argumentos: dict[str, Any], incidencia_id: str, ambito: dict[str, AppCatalogo]
    ) -> tuple[Diagnostico | None, list[str], list[str]]:
        """Devuelve (diagnóstico, problemas, referencias inválidas)."""
        try:
            diagnostico = Diagnostico.model_validate(argumentos)
        except ValidationError as exc:
            detalle = "; ".join(f"{'.'.join(str(p) for p in e['loc'])}: {e['msg']}" for e in exc.errors()[:6])
            return None, [f"El diagnóstico no cumple el formato: {detalle}"], []
        validas = {e.id for e in self.almacen.evidencias(incidencia_id)}
        invalidas = sorted({ref for h in diagnostico.hallazgos for ref in h.evidencias if ref not in validas})
        problemas: list[str] = []
        if invalidas:
            disponibles = ", ".join(sorted(validas)) or "ninguna"
            problemas.append(
                f"Estas evidencias no existen: {', '.join(invalidas)}. Cita solo ids recibidos: {disponibles}."
            )
        if diagnostico.componente.app not in ambito:
            problemas.append(
                f"componente.app debe ser una aplicación del ámbito: {', '.join(sorted(ambito))}."
            )
        return diagnostico, problemas, invalidas

    def _ejecutar(
        self, incidencia: dict[str, Any], presupuesto: Presupuesto, observaciones: list[str]
    ) -> ResultadoDiagnostico:
        incidencia_id = incidencia["id"]
        ambito = self.catalogo.ambito(incidencia["app"])
        ctx = ContextoEjecucion(
            incidencia_id=incidencia_id,
            app_principal=incidencia["app"],
            apps_permitidas=ambito,
            conectores=self.conectores,
            ajustes=self.ajustes,
            presupuesto=presupuesto,
        )

        # 1. Recolección inicial determinista (también auditada).
        evidencia_inicial: list[str] = []
        for numero, (nombre, argumentos) in enumerate(planear_recoleccion(incidencia, ambito), start=1):
            llamada = LlamadaHerramienta(id=f"inicial-{numero}", nombre=nombre, argumentos=argumentos)
            salida = self.registro.ejecutar(llamada, ctx, origen="recoleccion_inicial")
            observaciones.extend(salida.senales)
            if not salida.resultado.es_error:
                evidencia_inicial.append(salida.resultado.contenido)

        # 2. Modo sin IA: se entregan evidencias y señales; nada se envía a un tercero.
        if self.proveedor is None:
            return self._resultado(
                incidencia_id,
                EstadoIncidencia.EVIDENCIAS_RECOLECTADAS,
                presupuesto,
                observaciones,
                mensaje="Modo sin IA: se recolectaron evidencias y señales; no se llamó a ningún modelo.",
            )

        # 3. Presupuesto mensual.
        hoy = ahora()
        if self.almacen.costo_mes(hoy.year, hoy.month) >= self.ajustes.max_usd_mes:
            return self._resultado(
                incidencia_id,
                EstadoIncidencia.LIMITE_ALCANZADO,
                presupuesto,
                observaciones,
                mensaje=f"Se alcanzó el presupuesto mensual de USD {self.ajustes.max_usd_mes:.2f}.",
            )

        # 4. Ciclo con el modelo.
        sesion = self.proveedor.crear_sesion(
            sistema=SISTEMA, herramientas=[*self.registro.definiciones(), DEFINICION_ENTREGA]
        )
        entradas: list[Entrada] = [
            TextoUsuario(
                mensaje_inicial(
                    incidencia, ambito, self.ajustes, evidencia_inicial, list(dict.fromkeys(observaciones))
                )
            )
        ]
        recordatorios = 0
        reparaciones = 0
        while True:
            motivo = presupuesto.motivo_agotado()
            if motivo:
                return self._resultado(
                    incidencia_id,
                    EstadoIncidencia.LIMITE_ALCANZADO,
                    presupuesto,
                    observaciones,
                    mensaje=f"Sin diagnóstico: {motivo}.",
                )
            if presupuesto.es_ultimo_ciclo():
                entradas = [*entradas, TextoUsuario(AVISO_ULTIMO_CICLO)]
            presupuesto.ciclos += 1

            respuesta = sesion.enviar(entradas)
            costo = presupuesto.sumar_uso(
                entrada=respuesta.uso.entrada,
                salida=respuesta.uso.salida,
                cache_lectura=respuesta.uso.cache_lectura,
                cache_escritura=respuesta.uso.cache_escritura,
            )
            self.almacen.registrar_consumo(
                incidencia_id,
                proveedor=self.proveedor.nombre,
                modelo=respuesta.modelo,
                entrada=respuesta.uso.entrada,
                salida=respuesta.uso.salida,
                cache_lectura=respuesta.uso.cache_lectura,
                cache_escritura=respuesta.uso.cache_escritura,
                costo_usd=costo,
            )

            if respuesta.motivo_fin is MotivoFin.RECHAZO:
                return self._resultado(
                    incidencia_id,
                    EstadoIncidencia.RECHAZADA,
                    presupuesto,
                    observaciones,
                    mensaje=f"El proveedor declinó la petición ({respuesta.detalle or 'sin detalle'}).",
                )

            if not respuesta.llamadas:
                if recordatorios >= 1:
                    return self._resultado(
                        incidencia_id,
                        EstadoIncidencia.SIN_DIAGNOSTICO,
                        presupuesto,
                        observaciones,
                        mensaje="El modelo no entregó el diagnóstico con la herramienta indicada.",
                    )
                recordatorios += 1
                entradas = [TextoUsuario(RECORDATORIO_ENTREGA)]
                continue

            entradas = []
            entregado: Diagnostico | None = None
            problemas_entrega: list[str] = []
            invalidas: list[str] = []
            for llamada in respuesta.llamadas:
                if llamada.nombre != NOMBRE_ENTREGA:
                    salida = self.registro.ejecutar(llamada, ctx)
                    observaciones.extend(salida.senales)
                    entradas.append(salida.resultado)
                    continue
                diagnostico, problemas, referencias = self._validar_entrega(
                    llamada.argumentos, incidencia_id, ambito
                )
                if diagnostico is not None and not problemas:
                    entregado, problemas_entrega, invalidas = diagnostico, [], []
                    entradas.append(ResultadoHerramienta(llamada.id, "Diagnóstico recibido."))
                elif reparaciones < 1:
                    # Una oportunidad de corregir: el error vuelve al modelo como resultado de la herramienta.
                    reparaciones += 1
                    entradas.append(ResultadoHerramienta(llamada.id, " ".join(problemas), es_error=True))
                elif diagnostico is not None:
                    # Segunda entrega con problemas: se conserva, marcada como no verificada.
                    entregado, problemas_entrega, invalidas = diagnostico, problemas, referencias
                    entradas.append(
                        ResultadoHerramienta(llamada.id, "Diagnóstico recibido con observaciones.")
                    )
                else:
                    return self._resultado(
                        incidencia_id,
                        EstadoIncidencia.SIN_DIAGNOSTICO,
                        presupuesto,
                        observaciones,
                        mensaje=" ".join(problemas),
                    )

            if entregado is not None:
                return self._resultado(
                    incidencia_id,
                    EstadoIncidencia.DIAGNOSTICADA,
                    presupuesto,
                    observaciones,
                    diagnostico=entregado,
                    verificado=not problemas_entrega,
                    referencias_invalidas=invalidas,
                    mensaje=" ".join(problemas_entrega) or None,
                )
