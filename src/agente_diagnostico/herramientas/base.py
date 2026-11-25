"""Tipos comunes de las herramientas acotadas."""

from __future__ import annotations

from abc import ABC, abstractmethod
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any, ClassVar

from pydantic import BaseModel, ConfigDict, Field

from agente_diagnostico.catalogo import AppCatalogo
from agente_diagnostico.conectores.base import ConectorKubernetes, ConectorOracle
from agente_diagnostico.conectores.repositorio import AnalizadorRepositorio
from agente_diagnostico.config import Ajustes
from agente_diagnostico.modelos import EvidenciaCruda
from agente_diagnostico.motor.presupuesto import Presupuesto


class ErrorHerramienta(Exception):
    """Error esperado: se devuelve al modelo como resultado con error para que corrija su consulta."""


class ArgumentosBase(BaseModel):
    """Toda herramienta recibe la aplicación; no se aceptan campos desconocidos."""

    model_config = ConfigDict(extra="forbid")

    app: str = Field(
        min_length=1, max_length=63, description="Aplicación a consultar, tal como aparece en el ámbito"
    )


@dataclass
class ResultadoEjecucion:
    evidencias: list[EvidenciaCruda] = field(default_factory=list)
    senales: list[str] = field(default_factory=list)  # hechos deterministas, p. ej. "ruta_no_existe"
    nota: str | None = None


@dataclass
class Conectores:
    kubernetes: ConectorKubernetes | None = None
    oracle: ConectorOracle | None = None
    _analizadores: dict[str, AnalizadorRepositorio] = field(default_factory=dict)
    fabrica_analizador: Callable[[AppCatalogo], AnalizadorRepositorio] | None = None

    def repositorio(self, app: AppCatalogo) -> AnalizadorRepositorio:
        if app.repositorio is None:
            raise ErrorHerramienta(f"La aplicación {app.nombre} no tiene repositorio en el catálogo")
        analizador = self._analizadores.get(app.nombre)
        if analizador is None:
            try:
                fabrica = self.fabrica_analizador or (lambda a: AnalizadorRepositorio(a.repositorio))  # type: ignore[arg-type]
                nuevo = fabrica(app)
            except FileNotFoundError as exc:
                raise ErrorHerramienta(f"El repositorio de {app.nombre} no está disponible") from exc
            # setdefault es atómico: si otro diagnóstico lo creó primero, todos usan el mismo analizador.
            analizador = self._analizadores.setdefault(app.nombre, nuevo)
        return analizador


@dataclass
class ContextoEjecucion:
    incidencia_id: str
    app_principal: str
    apps_permitidas: dict[str, AppCatalogo]
    conectores: Conectores
    ajustes: Ajustes
    presupuesto: Presupuesto


class Herramienta(ABC):
    nombre: ClassVar[str]
    descripcion: ClassVar[str]
    Argumentos: ClassVar[type[ArgumentosBase]]

    @abstractmethod
    def ejecutar(self, args: Any, ctx: ContextoEjecucion) -> ResultadoEjecucion: ...


def esquema_plano(modelo: type[BaseModel]) -> dict[str, Any]:
    """JSON Schema del modelo sin ``$ref`` ni títulos, aceptado por cualquier proveedor."""
    esquema = modelo.model_json_schema()
    definiciones = esquema.pop("$defs", {})

    def _resolver(nodo: Any) -> Any:
        if isinstance(nodo, dict):
            if "$ref" in nodo:
                nombre = nodo["$ref"].rsplit("/", 1)[-1]
                resuelto = _resolver(dict(definiciones[nombre]))
                extras = {k: v for k, v in nodo.items() if k != "$ref"}
                return {**resuelto, **_resolver(extras)}
            return {k: _resolver(v) for k, v in nodo.items() if k != "title"}
        if isinstance(nodo, list):
            return [_resolver(v) for v in nodo]
        return nodo

    return _resolver(esquema)
