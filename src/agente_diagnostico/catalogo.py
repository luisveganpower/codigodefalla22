"""Catálogo de aplicaciones y ámbito permitido.

El catálogo dice qué puede consultar el agente de cada aplicación: su namespace, su repositorio,
sus esquemas Oracle y sus configuraciones permitidas. Lo que no está aquí no se puede consultar.
"""

from __future__ import annotations

from pathlib import Path
from typing import Literal

import yaml
from pydantic import BaseModel, ConfigDict, Field, model_validator


class AppDesconocida(KeyError):
    """La aplicación no está en el catálogo."""


class ConfiguracionPermitida(BaseModel):
    model_config = ConfigDict(extra="forbid")

    nombre: str
    tipo: Literal["configmap"] = "configmap"
    claves: list[str] = Field(default_factory=list)  # vacío = todas las claves del recurso


class AppCatalogo(BaseModel):
    model_config = ConfigDict(extra="forbid")

    nombre: str = Field(pattern=r"^[a-z0-9][a-z0-9-]{0,62}$")
    descripcion: str = ""
    tipo: Literal["backend", "frontend", "otro"] = "backend"
    namespace: str | None = None
    selector_pods: str | None = None
    contenedor: str | None = None
    repositorio: Path | None = None
    prefijo_api: str | None = None
    esquemas_oracle: list[str] = Field(default_factory=list)
    configuraciones: list[ConfiguracionPermitida] = Field(default_factory=list)
    relacionadas: list[str] = Field(default_factory=list)


class Catalogo(BaseModel):
    model_config = ConfigDict(extra="forbid")

    apps: list[AppCatalogo]

    @model_validator(mode="after")
    def _validar_referencias(self) -> Catalogo:
        nombres = [a.nombre for a in self.apps]
        if len(nombres) != len(set(nombres)):
            raise ValueError("Hay nombres de aplicación repetidos en el catálogo")
        for app in self.apps:
            faltantes = [r for r in app.relacionadas if r not in nombres]
            if faltantes:
                raise ValueError(f"{app.nombre}: aplicaciones relacionadas que no existen: {faltantes}")
        return self

    def obtener(self, nombre: str) -> AppCatalogo:
        for app in self.apps:
            if app.nombre == nombre:
                return app
        raise AppDesconocida(nombre)

    def ambito(self, nombre: str) -> dict[str, AppCatalogo]:
        """La aplicación de la incidencia y sus relacionadas: lo único que el agente puede consultar."""
        principal = self.obtener(nombre)
        permitido = {principal.nombre: principal}
        for relacionada in principal.relacionadas:
            permitido[relacionada] = self.obtener(relacionada)
        return permitido

    @classmethod
    def cargar(cls, ruta: Path) -> Catalogo:
        datos = yaml.safe_load(Path(ruta).read_text(encoding="utf-8")) or {}
        catalogo = cls.model_validate(datos)
        base = Path(ruta).resolve().parent
        for app in catalogo.apps:
            # Las rutas de repositorio relativas se resuelven desde la carpeta del catálogo.
            if app.repositorio is not None and not app.repositorio.is_absolute():
                app.repositorio = (base / app.repositorio).resolve()
        return catalogo
