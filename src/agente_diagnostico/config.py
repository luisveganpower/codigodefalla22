"""Ajustes del agente.

Todo se configura con variables de entorno ``AGENTE_*`` o con un archivo ``.env``.
Los valores por omisión permiten correr el agente en una laptop, sin QA y sin proveedor de IA.
"""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

# Archivo de llaves conocidas propio del agente: solo confía en los servidores de bitácoras registrados ahí con
# agente-probar-bitacoras. Va fuera del proyecto, así que nunca se sube al repositorio.
RUTA_HOSTS_CONOCIDOS = Path("~/.ssh/known_hosts_agente")

ENCABEZADOS_SENSIBLES_BASE = [
    "authorization",
    "proxy-authorization",
    "cookie",
    "set-cookie",
    "x-api-key",
    "x-auth-token",
    "x-token",
    "x-key",
]


class Ajustes(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="AGENTE_", env_file=".env", env_file_encoding="utf-8", extra="ignore"
    )

    # --- General ---
    ambiente: Literal["local", "qa"] = "local"
    catalogo_apps: Path = Path("ejemplos/apps.yaml")
    bd_url: str = "sqlite:///./agente.db"

    # --- Interfaz web y demostración ---
    # La interfaz son archivos estáticos que sirve este mismo servicio en /ui. Usa la API con la misma credencial
    # y no agrega permisos: lo que no se puede pedir por la API tampoco se puede pedir desde la interfaz.
    interfaz_web: bool = True
    # Casos ficticios de causa conocida (los de agente-evaluar). La interfaz los ofrece como ejemplos y, con el
    # proveedor simulado, cada uno aporta el guion que sigue el «modelo». Si la carpeta no existe, no hay ejemplos.
    casos_demostracion: Path | None = Path("evaluacion/casos")

    # --- Proveedor de IA (sección 6 del documento: adaptador de proveedor) ---
    # "ninguno" = modo sin IA: solo recolecta evidencias. Nada sale de la institución.
    proveedor: Literal["ninguno", "simulado", "anthropic"] = "ninguno"
    modelo: str = "claude-opus-5-5"
    esfuerzo: Literal["low", "medium", "high", "xhigh", "max"] = "high"
    plataforma_anthropic: Literal["anthropic", "bedrock", "vertex", "foundry"] = "anthropic"
    fallbacks_anthropic: bool = True
    region_nube: str | None = None
    proyecto_nube: str | None = None
    recurso_foundry: str | None = None
    max_tokens_respuesta: int = Field(default=16000, ge=1024, le=128000)
    tiempo_espera_modelo_s: float = Field(default=300.0, gt=0)

    # --- Conectores ---
    conector_kubernetes: Literal["simulado", "real"] = "simulado"
    conector_oracle: Literal["simulado", "real"] = "simulado"
    datos_simulados: Path | None = Path("ejemplos/datos_simulados.yaml")
    kubernetes_en_cluster: bool = True
    kubeconfig: Path | None = None
    oracle_usuario: str | None = None
    oracle_clave: str | None = None
    oracle_dsn: str | None = None
    # Servidor de bitácoras: archivos de logs fuera de Kubernetes, leídos por SFTP (solo lectura).
    conector_bitacoras: Literal["simulado", "real"] = "simulado"
    bitacoras_servidor: str | None = None
    bitacoras_puerto: int = Field(default=22, ge=1, le=65535)
    bitacoras_usuario: str | None = None
    bitacoras_clave: str | None = None
    bitacoras_hosts_conocidos: Path = RUTA_HOSTS_CONOCIDOS

    # --- Límites por diagnóstico (sección 5: tiempo, volumen de datos y gasto) ---
    max_ciclos: int = Field(default=12, ge=1, le=50)
    max_llamadas_herramienta: int = Field(default=24, ge=1, le=200)
    max_tokens_totales: int = Field(default=400_000, ge=1000)
    max_segundos: int = Field(default=600, ge=10)
    max_bytes_por_resultado: int = Field(default=12_000, ge=500)
    max_bytes_evidencia: int = Field(default=200_000, ge=1000)
    max_usd_por_diagnostico: float = Field(default=1.5, gt=0)
    max_usd_mes: float = Field(default=100.0, gt=0)

    # --- Precios en USD por millón de tokens. Verificar la tarifa vigente del modelo elegido. ---
    precio_entrada_usd_mtok: float = Field(default=4.0, ge=0)
    precio_salida_usd_mtok: float = Field(default=20.0, ge=0)
    precio_cache_lectura_usd_mtok: float = Field(default=0.20, ge=0)
    precio_cache_escritura_usd_mtok: float = Field(default=5.0, ge=0)

    # --- Seguridad ---
    autenticacion: Literal["api_key", "ninguna"] = "api_key"
    api_key: str | None = None
    dominios_internos: list[str] = Field(default_factory=list)
    encabezados_sensibles: list[str] = Field(default_factory=lambda: list(ENCABEZADOS_SENSIBLES_BASE))
    enmascarar_ips: bool = True

    def costo_usd(
        self, *, entrada: int, salida: int, cache_lectura: int = 0, cache_escritura: int = 0
    ) -> float:
        """Costo estimado de una llamada al modelo con los precios configurados."""
        total = (
            entrada * self.precio_entrada_usd_mtok
            + salida * self.precio_salida_usd_mtok
            + cache_lectura * self.precio_cache_lectura_usd_mtok
            + cache_escritura * self.precio_cache_escritura_usd_mtok
        )
        return total / 1_000_000


@lru_cache
def obtener_ajustes() -> Ajustes:
    return Ajustes()
