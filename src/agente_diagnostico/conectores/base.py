"""Contratos de los conectores de solo lectura.

Ningún conector expone operaciones de escritura, ejecución de comandos ni SQL libre (secciones 2 y 4
del documento). Los conectores reales y los simulados cumplen el mismo contrato.
"""

from __future__ import annotations

from contextlib import AbstractContextManager
from dataclasses import dataclass, field
from typing import Protocol


class ErrorConector(Exception):
    """Falla esperada de un conector (sin acceso, recurso inexistente, tiempo agotado)."""


@dataclass(frozen=True)
class InfoPod:
    nombre: str
    fase: str = "Running"
    reinicios: int = 0
    imagen: str | None = None  # la del contenedor principal: el que kubectl logs lee si no se indica otro
    inicio: str | None = None
    etiquetas: dict[str, str] = field(default_factory=dict)
    imagenes: dict[str, str] = field(
        default_factory=dict
    )  # nombre del contenedor -> imagen; vacío si no se sabe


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


@dataclass(frozen=True)
class ArchivoBitacora:
    ruta: str  # relativa a la carpeta de bitácoras de la app, con «/»
    tamano: int  # bytes
    modificado: float  # segundos desde 1970, en UTC


class SesionBitacoras(Protocol):
    """Una conexión al servidor de bitácoras, abierta para las lecturas de una sola consulta."""

    def listar(self, carpeta: str, patron: str, limite: int) -> list[ArchivoBitacora]:
        """Los archivos regulares de ``carpeta`` que coinciden con ``patron``, del más reciente al más antiguo."""
        ...

    def leer_final(self, carpeta: str, ruta: str, max_bytes: int) -> str:
        """Hasta ``max_bytes`` del final de un archivo que ``listar`` devolvió en esta misma sesión.

        Empieza en una línea completa: si el corte cae a la mitad de una línea, esa línea se descarta.
        """
        ...


class ConectorBitacoras(Protocol):
    def abrir(self) -> AbstractContextManager[SesionBitacoras]:
        """Abre una sesión de solo lectura; al salir del ``with`` se cierra la conexión."""
        ...
