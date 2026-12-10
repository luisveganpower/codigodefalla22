"""Modelos de dominio: incidencia, evidencia y diagnóstico."""

from __future__ import annotations

from datetime import UTC, datetime
from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field

PATRON_ID_EVIDENCIA = r"^EV-\d{4}$"


def ahora() -> datetime:
    return datetime.now(UTC)


class TipoEvidencia(StrEnum):
    LOG = "log"
    EVENTO = "evento"
    CODIGO = "codigo"
    RUTA = "ruta"
    ORACLE = "oracle"
    CONFIGURACION = "configuracion"


class EstadoIncidencia(StrEnum):
    RECIBIDA = "recibida"
    EN_PROCESO = "en_proceso"
    EVIDENCIAS_RECOLECTADAS = "evidencias_recolectadas"  # modo sin IA
    DIAGNOSTICADA = "diagnosticada"
    SIN_DIAGNOSTICO = "sin_diagnostico"
    LIMITE_ALCANZADO = "limite_alcanzado"
    RECHAZADA = "rechazada"
    ERROR = "error"


class SolicitudIncidencia(BaseModel):
    """Lo que registra el usuario en la API."""

    model_config = ConfigDict(extra="forbid")

    app: str = Field(min_length=1, max_length=63, description="Nombre de la aplicación en el catálogo")
    titulo: str = Field(min_length=3, max_length=200)
    descripcion: str = Field(min_length=3, max_length=8000)
    metodo: str | None = Field(default=None, pattern=r"^(GET|POST|PUT|PATCH|DELETE|OPTIONS|HEAD)$")
    url: str | None = Field(default=None, max_length=2000, description="URL o ruta de la petición que falla")
    estatus_http: int | None = Field(default=None, ge=100, le=599)
    codigo_error: str | None = Field(default=None, max_length=40, description="Por ejemplo ORA-00904")
    mensaje_error: str | None = Field(default=None, max_length=4000)
    reportada_por: str | None = Field(default=None, max_length=120)


class EvidenciaCruda(BaseModel):
    """Lo que devuelve un conector, antes de depurar y reducir."""

    tipo: TipoEvidencia
    app: str
    origen: str
    contenido: str


class Evidencia(BaseModel):
    """Fragmento ya depurado, con identificador citable."""

    id: str = Field(pattern=PATRON_ID_EVIDENCIA)
    incidencia_id: str
    tipo: TipoEvidencia
    app: str
    origen: str
    contenido: str
    bytes_originales: int
    truncada: bool = False
    depuraciones: dict[str, int] = Field(default_factory=dict)
    creada: datetime


class Hallazgo(BaseModel):
    model_config = ConfigDict(extra="forbid")

    afirmacion: str = Field(
        min_length=5, max_length=1500, description="Qué se concluye, en una o dos oraciones"
    )
    evidencias: list[str] = Field(
        min_length=1, description="Ids de las evidencias que sostienen la afirmación, por ejemplo EV-0001"
    )


class Componente(BaseModel):
    model_config = ConfigDict(extra="forbid")

    app: str = Field(description="Aplicación donde está la causa")
    archivo: str | None = Field(default=None, description="Archivo y línea, si se conoce")
    funcion: str | None = Field(default=None, description="Función, método o endpoint involucrado")


class Diagnostico(BaseModel):
    """Resultado esperado (sección 1 del documento): causa, evidencias, componente y corrección propuesta."""

    model_config = ConfigDict(extra="forbid")

    causa_probable: str = Field(min_length=10, max_length=3000)
    confianza: float = Field(ge=0.0, le=1.0, description="De 0 a 1")
    componente: Componente
    hallazgos: list[Hallazgo] = Field(min_length=1)
    accion_correctiva: str = Field(
        min_length=5, max_length=4000, description="Propuesta; el agente no la aplica"
    )
    pendientes: list[str] = Field(default_factory=list, description="Lo que faltó confirmar")


class Consumo(BaseModel):
    tokens_entrada: int = 0
    tokens_salida: int = 0
    tokens_cache_lectura: int = 0
    tokens_cache_escritura: int = 0
    costo_usd: float = 0.0
    llamadas_modelo: int = 0

    @property
    def tokens_totales(self) -> int:
        return (
            self.tokens_entrada + self.tokens_salida + self.tokens_cache_lectura + self.tokens_cache_escritura
        )


class ResultadoDiagnostico(BaseModel):
    incidencia_id: str
    estado: EstadoIncidencia
    diagnostico: Diagnostico | None = None
    verificado: bool = False
    referencias_invalidas: list[str] = Field(default_factory=list)
    observaciones: list[str] = Field(default_factory=list)  # señales deterministas de las herramientas
    evidencias: list[str] = Field(default_factory=list)  # ids recolectados
    consumo: Consumo = Field(default_factory=Consumo)
    ciclos: int = 0
    llamadas_herramienta: int = 0
    duracion_s: float = 0.0
    mensaje: str | None = None
