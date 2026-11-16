"""Herramientas acotadas del agente (sección 4 del documento).

El modelo solo puede pedir estas operaciones. No hay terminal ni ejecutor genérico de SQL.
"""

from agente_diagnostico.almacenamiento import Almacen
from agente_diagnostico.herramientas.base import (
    Conectores,
    ContextoEjecucion,
    ErrorHerramienta,
    Herramienta,
    ResultadoEjecucion,
    esquema_plano,
)
from agente_diagnostico.herramientas.codigo import BuscarEndpoint, LocalizarFuncion
from agente_diagnostico.herramientas.datos import ConsultarConfiguracion, VerificarColumna
from agente_diagnostico.herramientas.logs import ObtenerLogs
from agente_diagnostico.herramientas.registro import (
    RegistroHerramientas,
    SalidaHerramienta,
    formatear_evidencia,
)
from agente_diagnostico.seguridad import Depurador


def registro_estandar(almacen: Almacen, depurador: Depurador) -> RegistroHerramientas:
    """Las cinco herramientas que nombra el documento."""
    registro = RegistroHerramientas(almacen, depurador)
    for herramienta in (
        ObtenerLogs(),
        BuscarEndpoint(),
        LocalizarFuncion(),
        VerificarColumna(),
        ConsultarConfiguracion(),
    ):
        registro.registrar(herramienta)
    return registro


__all__ = [
    "Conectores",
    "ContextoEjecucion",
    "ErrorHerramienta",
    "Herramienta",
    "RegistroHerramientas",
    "ResultadoEjecucion",
    "SalidaHerramienta",
    "esquema_plano",
    "formatear_evidencia",
    "registro_estandar",
]
