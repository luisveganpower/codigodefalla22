"""Proveedor simulado: sigue un guion fijo. Sirve para pruebas y para evaluar sin gastar ni enviar datos.

Cada paso del guion es una respuesta del "modelo":

- ``{"llamadas": [{"nombre": "...", "argumentos": {...}}]}`` pide herramientas.
- ``{"entregar": {...}}`` llama a ``entregar_diagnostico`` con ese contenido.
- ``{"texto": "..."}`` responde solo con texto (para probar recordatorios).
- ``{"rechazo": "motivo"}`` simula una negativa del proveedor.

En los argumentos, ``"@3"`` se sustituye por el primer id de evidencia que devolvió la llamada
número 3 (contando desde 1, en el orden en que se pidieron), y ``"@3*"`` por todos sus ids.
"""

from __future__ import annotations

import re
from collections.abc import Sequence
from typing import Any

from agente_diagnostico.proveedores.base import (
    DefinicionHerramienta,
    Entrada,
    LlamadaHerramienta,
    MotivoFin,
    RespuestaModelo,
    ResultadoHerramienta,
    Uso,
)

_ID_EVIDENCIA = re.compile(r"EV-\d{4}")
_REFERENCIA = re.compile(r"^@(\d+)(\*?)$")


class SesionSimulada:
    def __init__(self, guion: list[dict[str, Any]], modelo: str) -> None:
        self._guion = list(guion)
        self._modelo = modelo
        self._paso = 0
        self._llamadas_hechas = 0
        self._ids_por_llamada: dict[str, int] = {}  # id de llamada -> número de llamada
        self._evidencias: dict[int, list[str]] = {}  # número de llamada -> ids de evidencia
        self.entradas_recibidas: list[list[Entrada]] = []

    def _registrar_resultados(self, entradas: Sequence[Entrada]) -> None:
        for entrada in entradas:
            if isinstance(entrada, ResultadoHerramienta):
                numero = self._ids_por_llamada.get(entrada.id_llamada)
                if numero is not None:
                    self._evidencias[numero] = list(dict.fromkeys(_ID_EVIDENCIA.findall(entrada.contenido)))
            elif not self._evidencias.get(0):
                # La recolección inicial llega como texto: se cita con "@0".
                self._evidencias[0] = list(dict.fromkeys(_ID_EVIDENCIA.findall(entrada.texto)))

    def _resolver(self, valor: Any) -> Any:
        if isinstance(valor, str):
            m = _REFERENCIA.match(valor)
            if not m:
                return valor
            ids = self._evidencias.get(int(m.group(1)), [])
            if m.group(2):
                return ids
            return ids[0] if ids else valor
        if isinstance(valor, list):
            salida: list[Any] = []
            for elemento in valor:
                resuelto = self._resolver(elemento)
                # "@n*" dentro de una lista se expande en lugar de anidarse.
                if isinstance(elemento, str) and elemento.endswith("*") and isinstance(resuelto, list):
                    salida.extend(resuelto)
                else:
                    salida.append(resuelto)
            return salida
        if isinstance(valor, dict):
            return {k: self._resolver(v) for k, v in valor.items()}
        return valor

    def _nueva_llamada(self, nombre: str, argumentos: dict[str, Any]) -> LlamadaHerramienta:
        self._llamadas_hechas += 1
        identificador = f"llamada-{self._llamadas_hechas:03d}"
        self._ids_por_llamada[identificador] = self._llamadas_hechas
        return LlamadaHerramienta(id=identificador, nombre=nombre, argumentos=self._resolver(argumentos))

    def enviar(self, entradas: Sequence[Entrada]) -> RespuestaModelo:
        self.entradas_recibidas.append(list(entradas))
        self._registrar_resultados(entradas)
        uso = Uso(entrada=1000, salida=200)
        if self._paso >= len(self._guion):
            return RespuestaModelo("(guion terminado)", [], uso, MotivoFin.FIN, self._modelo)
        paso = self._guion[self._paso]
        self._paso += 1

        if "rechazo" in paso:
            return RespuestaModelo("", [], uso, MotivoFin.RECHAZO, self._modelo, detalle=str(paso["rechazo"]))
        if "texto" in paso:
            return RespuestaModelo(str(paso["texto"]), [], uso, MotivoFin.FIN, self._modelo)
        llamadas = [
            self._nueva_llamada(c["nombre"], c.get("argumentos", {})) for c in paso.get("llamadas", [])
        ]
        if "entregar" in paso:
            llamadas.append(self._nueva_llamada("entregar_diagnostico", paso["entregar"]))
        return RespuestaModelo("", llamadas, uso, MotivoFin.HERRAMIENTA, self._modelo)


class ProveedorSimulado:
    nombre = "simulado"

    def __init__(self, guion: list[dict[str, Any]] | None = None, modelo: str = "simulado-1") -> None:
        self.modelo = modelo
        self._guion = guion or []
        self.sesiones: list[SesionSimulada] = []
        self.ultimo_sistema: str | None = None
        self.ultimas_herramientas: list[DefinicionHerramienta] = []

    def crear_sesion(self, *, sistema: str, herramientas: Sequence[DefinicionHerramienta]) -> SesionSimulada:
        self.ultimo_sistema = sistema
        self.ultimas_herramientas = list(herramientas)
        sesion = SesionSimulada(self._guion, self.modelo)
        self.sesiones.append(sesion)
        return sesion
