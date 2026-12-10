"""Tipos comunes de las herramientas acotadas."""

from __future__ import annotations

from abc import ABC, abstractmethod
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any, ClassVar

from pydantic import BaseModel, ConfigDict, Field

from agente_diagnostico.catalogo import AppCatalogo
from agente_diagnostico.conectores.base import ConectorBitacoras, ConectorKubernetes, ConectorOracle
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
    bitacoras: ConectorBitacoras | None = None
    _analizadores: dict[str, AnalizadorRepositorio] = field(default_factory=dict)
    fabrica_analizador: Callable[[AppCatalogo], AnalizadorRepositorio] | None = None

    def repositorio(self, app: AppCatalogo) -> AnalizadorRepositorio:
        """El analizador del código de la app.

        Se crea otro cuando la copia cambia (alguien volvió a sincronizar con el servicio arriba): así el índice
        de rutas y la revisión que obtener_logs compara con la imagen son siempre de la misma copia.
        """
        if app.repositorio is None:
            raise ErrorHerramienta(f"La aplicación {app.nombre} no tiene repositorio en el catálogo")
        analizador = self._analizadores.get(app.nombre)
        if analizador is None or not analizador.vigente(app.repositorio):
            vencido = analizador
            try:
                fabrica = self.fabrica_analizador or (lambda a: AnalizadorRepositorio(a.repositorio))  # type: ignore[arg-type]
                nuevo = fabrica(app)
            except OSError as exc:  # no existe, no es una carpeta o no se puede leer
                if vencido is not None and self._analizadores.get(app.nombre) is vencido:
                    self._analizadores.pop(app.nombre, None)
                raise ErrorHerramienta(f"El repositorio de {app.nombre} no está disponible") from exc
            if vencido is None:
                # setdefault es atómico: si otro diagnóstico lo creó primero, todos usan el mismo analizador.
                analizador = self._analizadores.setdefault(app.nombre, nuevo)
            else:
                # La copia cambió: el nuevo reemplaza al vencido. Si dos diagnósticos lo detectan a la vez, cada
                # uno crea el suyo y ambos son de la copia nueva; queda guardado el último.
                analizador = self._analizadores[app.nombre] = nuevo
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
