"""Casos de demostración: incidencias ficticias de causa conocida.

Son los mismos archivos que usa ``agente-evaluar`` (``evaluacion/casos``). Sirven para dos cosas:

- la interfaz web los ofrece como ejemplos para llenar el formulario (``GET /ejemplos``);
- con el proveedor simulado, cada caso aporta el guion que sigue el «modelo» cuando llega su incidencia. Así se
  puede mostrar el flujo completo, con diagnóstico y referencias verificadas, sin llamar a ningún modelo.

Solo se cargan los casos cuya aplicación está en el catálogo. La carpeta no va en la imagen del servicio, así
que en QA no hay ejemplos ni guiones.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

import yaml
from pydantic import ValidationError

from agente_diagnostico.catalogo import Catalogo
from agente_diagnostico.modelos import SolicitudIncidencia

log = logging.getLogger(__name__)

MAX_CASOS = 20
MAX_BYTES_CASO = 200_000


@dataclass(frozen=True)
class CasoDemostracion:
    id: str
    incidencia: SolicitudIncidencia
    guion: list[dict[str, Any]] = field(default_factory=list)

    def pistas(self) -> tuple[str, ...]:
        """Textos que distinguen a esta incidencia de otras de la misma aplicación: el código de error y el
        camino de la dirección que falla. El proveedor simulado los busca en el primer mensaje."""
        pistas: list[str] = []
        if self.incidencia.codigo_error:
            pistas.append(self.incidencia.codigo_error)
        if self.incidencia.url:
            try:
                camino = urlsplit(self.incidencia.url).path
            except ValueError:
                camino = ""
            if camino.strip("/"):
                pistas.append(camino)
        return tuple(pistas)


def _leer_caso(ruta: Path) -> CasoDemostracion:
    if ruta.stat().st_size > MAX_BYTES_CASO:
        raise ValueError("archivo demasiado grande")
    datos = yaml.safe_load(ruta.read_text(encoding="utf-8"))
    incidencia = SolicitudIncidencia.model_validate(datos["incidencia"])
    guion = datos.get("guion") or []
    if not isinstance(guion, list) or not all(isinstance(paso, dict) for paso in guion):
        raise ValueError("el guion debe ser una lista de pasos")
    return CasoDemostracion(id=str(datos.get("id") or ruta.stem)[:80], incidencia=incidencia, guion=guion)


def cargar_casos_demostracion(carpeta: Path | None, catalogo: Catalogo) -> list[CasoDemostracion]:
    """Los casos de ``carpeta`` cuya aplicación está en el catálogo. Un caso ilegible se omite con un aviso."""
    if carpeta is None or not Path(carpeta).is_dir():
        return []
    apps = {app.nombre for app in catalogo.apps}
    casos: list[CasoDemostracion] = []
    for ruta in sorted(Path(carpeta).glob("*.y*ml"))[:MAX_CASOS]:
        try:
            caso = _leer_caso(ruta)
        except (
            OSError,
            UnicodeDecodeError,
            yaml.YAMLError,
            ValidationError,
            KeyError,
            TypeError,
            ValueError,
            AttributeError,  # el archivo no es un objeto con campos
            RecursionError,  # un YAML con miles de niveles anidados
        ):
            # Solo el nombre del archivo: el contenido de un caso no va al log del servicio.
            log.warning("Caso de demostración ilegible, se omite: %s", ruta.name)
            continue
        if caso.incidencia.app in apps:
            casos.append(caso)
    return casos
