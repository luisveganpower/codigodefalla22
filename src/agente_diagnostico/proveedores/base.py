"""Interfaz neutral del proveedor de IA (sección 6 del documento: adaptador de proveedor).

El motor solo conoce estos tipos. Cada adaptador traduce hacia y desde el SDK oficial de su
proveedor y guarda dentro de su sesión el historial en el formato nativo. Así se puede cambiar de
modelo sin tocar el motor, las herramientas ni los conectores.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, field
from enum import StrEnum
from typing import Any, Protocol


@dataclass(frozen=True)
class DefinicionHerramienta:
    nombre: str
    descripcion: str
    esquema: dict[str, Any]  # JSON Schema de los argumentos, sin referencias ($ref)


@dataclass(frozen=True)
class LlamadaHerramienta:
    id: str
    nombre: str
    argumentos: dict[str, Any]


@dataclass(frozen=True)
class ResultadoHerramienta:
    id_llamada: str
    contenido: str
    es_error: bool = False


@dataclass(frozen=True)
class TextoUsuario:
    texto: str


Entrada = TextoUsuario | ResultadoHerramienta


@dataclass
class Uso:
    entrada: int = 0
    salida: int = 0
    cache_lectura: int = 0
    cache_escritura: int = 0


class MotivoFin(StrEnum):
    HERRAMIENTA = "herramienta"
    FIN = "fin"
    LIMITE_TOKENS = "limite_tokens"
    RECHAZO = "rechazo"
    OTRO = "otro"


@dataclass
class RespuestaModelo:
    texto: str
    llamadas: list[LlamadaHerramienta]
    uso: Uso
    motivo_fin: MotivoFin
    modelo: str
    detalle: str | None = None
    extra: dict[str, Any] = field(default_factory=dict)


class ErrorProveedor(Exception):
    """Falla al llamar al modelo. ``reintentable`` indica si conviene intentar más tarde."""

    def __init__(self, mensaje: str, *, reintentable: bool = False) -> None:
        super().__init__(mensaje)
        self.reintentable = reintentable


class SesionModelo(Protocol):
    """Una conversación con el modelo. Guarda el historial en el formato del proveedor."""

    def enviar(self, entradas: Sequence[Entrada]) -> RespuestaModelo: ...


class ProveedorIA(Protocol):
    nombre: str
    modelo: str

    def crear_sesion(
        self, *, sistema: str, herramientas: Sequence[DefinicionHerramienta]
    ) -> SesionModelo: ...
