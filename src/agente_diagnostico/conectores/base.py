"""Contratos de los conectores de solo lectura.

Ningún conector expone operaciones de escritura, ejecución de comandos ni SQL libre (secciones 2 y 4
del documento). Los conectores reales y los simulados cumplen el mismo contrato.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Protocol


class ErrorConector(Exception):
    """Falla esperada de un conector (sin acceso, recurso inexistente, tiempo agotado)."""


@dataclass(frozen=True)
class InfoPod:
    nombre: str
    fase: str = "Running"
    reinicios: int = 0
    imagen: str | None = None
    inicio: str | None = None
    etiquetas: dict[str, str] = field(default_factory=dict)


@dataclass(frozen=True)
class EventoK8s:
    tipo: str
    razon: str
    objeto: str
    mensaje: str
    ultima_vez: str | None = None
    conteo: int = 1


@dataclass(frozen=True)
class ColumnaOracle:
    nombre: str
    tipo: str
    nulo: bool = True


class ConectorKubernetes(Protocol):
    def listar_pods(self, namespace: str, selector: str | None) -> list[InfoPod]: ...

    def leer_logs(
        self, namespace: str, pod: str, contenedor: str | None, lineas: int, desde_segundos: int | None
    ) -> str: ...

    def listar_eventos(self, namespace: str, limite: int) -> list[EventoK8s]: ...

    def leer_configmap(self, namespace: str, nombre: str) -> dict[str, str]: ...


class ConectorOracle(Protocol):
    def columnas(self, esquema: str, tabla: str) -> list[ColumnaOracle] | None:
        """Columnas de una tabla o vista. ``None`` si el objeto no existe en ese esquema; ``[]`` si
        existe pero no se ven sus columnas (no se puede verificar)."""
        ...
