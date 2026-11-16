"""Límites por diagnóstico (sección 5 del documento): ciclos, consultas, tokens, tiempo, volumen y gasto."""

from __future__ import annotations

import time
from dataclasses import dataclass, field

from agente_diagnostico.config import Ajustes
from agente_diagnostico.modelos import Consumo


@dataclass
class Presupuesto:
    ajustes: Ajustes
    ciclos: int = 0
    llamadas_herramienta: int = 0
    bytes_evidencia: int = 0
    consumo: Consumo = field(default_factory=Consumo)
    _inicio: float = field(default_factory=time.monotonic)

    @property
    def segundos(self) -> float:
        return time.monotonic() - self._inicio

    def sumar_uso(self, *, entrada: int, salida: int, cache_lectura: int, cache_escritura: int) -> float:
        costo = self.ajustes.costo_usd(
            entrada=entrada, salida=salida, cache_lectura=cache_lectura, cache_escritura=cache_escritura
        )
        self.consumo.tokens_entrada += entrada
        self.consumo.tokens_salida += salida
        self.consumo.tokens_cache_lectura += cache_lectura
        self.consumo.tokens_cache_escritura += cache_escritura
        self.consumo.costo_usd += costo
        self.consumo.llamadas_modelo += 1
        return costo

    def motivo_agotado(self) -> str | None:
        """Devuelve por qué ya no se puede llamar al modelo, o ``None`` si aún hay presupuesto."""
        a = self.ajustes
        if self.ciclos >= a.max_ciclos:
            return f"se alcanzó el máximo de {a.max_ciclos} ciclos"
        if self.consumo.tokens_totales >= a.max_tokens_totales:
            return f"se alcanzó el máximo de {a.max_tokens_totales} tokens"
        if self.consumo.costo_usd >= a.max_usd_por_diagnostico:
            return f"se alcanzó el gasto máximo de USD {a.max_usd_por_diagnostico:.2f} por diagnóstico"
        if self.segundos >= a.max_segundos:
            return f"se alcanzó el tiempo máximo de {a.max_segundos} segundos"
        return None

    def es_ultimo_ciclo(self) -> bool:
        return self.ciclos >= self.ajustes.max_ciclos - 1

    def resumen(self) -> str:
        a = self.ajustes
        return (
            f"ciclos {self.ciclos}/{a.max_ciclos}, consultas {self.llamadas_herramienta}/{a.max_llamadas_herramienta}, "
            f"gasto USD {self.consumo.costo_usd:.2f}/{a.max_usd_por_diagnostico:.2f}"
        )
