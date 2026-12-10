"""Adaptador para los modelos Claude con el SDK oficial ``anthropic``.

Una sesión guarda el historial en el formato nativo de la API y devuelve cada respuesta completa
(incluidos los bloques de razonamiento) en la siguiente petición, como exige la API.

Notas de la API vigente que este adaptador respeta:
- No se fuerza ``tool_choice``: los modelos actuales lo rechazan. El motor pide por instrucciones
  que el modelo termine con ``entregar_diagnostico`` y lo vuelve a pedir si no lo hace.
- No se envían ``temperature`` ni presupuestos de razonamiento: la profundidad se regula con
  ``output_config.effort``.
- ``cache_control`` de nivel superior activa la caché automática del prefijo (instrucciones,
  herramientas e historial), que es lo que abarata un ciclo de varias vueltas.
- En la API directa de Anthropic se activa ``fallbacks="default"``: si el modelo declina por una
  política de seguridad, la misma llamada se reintenta en el modelo de respaldo. En Bedrock, Vertex y
  Foundry ese parámetro no existe y se omite.
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any

from agente_diagnostico.proveedores.base import (
    DefinicionHerramienta,
    Entrada,
    ErrorProveedor,
    LlamadaHerramienta,
    MotivoFin,
    RespuestaModelo,
    ResultadoHerramienta,
    Uso,
)

BETA_FALLBACK = "server-side-fallback-2026-07-01"

_MOTIVOS = {
    "tool_use": MotivoFin.HERRAMIENTA,
    "end_turn": MotivoFin.FIN,
    "stop_sequence": MotivoFin.FIN,
    "max_tokens": MotivoFin.LIMITE_TOKENS,
    "refusal": MotivoFin.RECHAZO,
}


def crear_cliente(
    plataforma: str = "anthropic",
    *,
    tiempo_espera_s: float = 300.0,
    region: str | None = None,
    proyecto: str | None = None,
    recurso: str | None = None,
) -> Any:
    """Crea el cliente del SDK según la plataforma contratada.

    Las credenciales se toman del entorno (por ejemplo ``ANTHROPIC_API_KEY``), nunca del código.
    El SDK respeta ``HTTPS_PROXY`` y los certificados del sistema.
    """
    import anthropic  # importación perezosa: el SDK solo se instala si se usa este proveedor

    if plataforma == "anthropic":
        return anthropic.Anthropic(timeout=tiempo_espera_s)
    if plataforma == "bedrock":
        if not region:
            raise ValueError("Bedrock requiere AGENTE_REGION_NUBE")
        return anthropic.AnthropicBedrockMantle(aws_region=region, timeout=tiempo_espera_s)
    if plataforma == "vertex":
        if not (region and proyecto):
            raise ValueError("Vertex requiere AGENTE_REGION_NUBE y AGENTE_PROYECTO_NUBE")
        return anthropic.AnthropicVertex(project_id=proyecto, region=region, timeout=tiempo_espera_s)
    if plataforma == "foundry":
        if not recurso:
            raise ValueError("Foundry requiere AGENTE_RECURSO_FOUNDRY")
        return anthropic.AnthropicFoundry(resource=recurso, timeout=tiempo_espera_s)
    raise ValueError(f"Plataforma no soportada: {plataforma}")


def _a_error(exc: Exception) -> ErrorProveedor:
    """Traduce las excepciones del SDK, de la más específica a la más general."""
    try:
        import anthropic
    except ImportError:  # pragma: no cover - solo ocurre con clientes de prueba
        return ErrorProveedor(f"{type(exc).__name__}: {exc}")
    if isinstance(exc, anthropic.RateLimitError):
        return ErrorProveedor("El proveedor limitó las peticiones (429)", reintentable=True)
    if isinstance(exc, anthropic.AuthenticationError | anthropic.PermissionDeniedError):
        return ErrorProveedor("Credenciales del proveedor inválidas o sin permiso")
    if isinstance(exc, anthropic.NotFoundError):
        return ErrorProveedor("Modelo o recurso no encontrado en el proveedor")
    if isinstance(exc, anthropic.BadRequestError):
        return ErrorProveedor(f"Petición rechazada por el proveedor: {exc.message}")
    if isinstance(exc, anthropic.APIStatusError):
        return ErrorProveedor(f"Error del proveedor ({exc.status_code})", reintentable=exc.status_code >= 500)
    if isinstance(exc, anthropic.APIConnectionError):
        return ErrorProveedor("No se pudo conectar con el proveedor", reintentable=True)
    return ErrorProveedor(f"{type(exc).__name__}: {exc}")


class SesionAnthropic:
    def __init__(
        self,
        cliente: Any,
        *,
        modelo: str,
        sistema: str,
        herramientas: Sequence[DefinicionHerramienta],
        esfuerzo: str,
        max_tokens: int,
        usar_fallbacks: bool,
    ) -> None:
        self._cliente = cliente
        self._modelo = modelo
        self._sistema = sistema
        self._herramientas = [
            {"name": h.nombre, "description": h.descripcion, "input_schema": h.esquema} for h in herramientas
        ]
        self._esfuerzo = esfuerzo
        self._max_tokens = max_tokens
        self._usar_fallbacks = usar_fallbacks
        self._mensajes: list[dict[str, Any]] = []

    @staticmethod
    def _contenido_usuario(entradas: Sequence[Entrada]) -> list[dict[str, Any]]:
        # Todos los resultados de herramientas van juntos y primero, en un solo mensaje de usuario.
        resultados: list[dict[str, Any]] = []
        textos: list[dict[str, Any]] = []
        for entrada in entradas:
            if isinstance(entrada, ResultadoHerramienta):
                bloque: dict[str, Any] = {
                    "type": "tool_result",
                    "tool_use_id": entrada.id_llamada,
                    "content": entrada.contenido,
                }
                if entrada.es_error:
                    bloque["is_error"] = True
                resultados.append(bloque)
            else:
                textos.append({"type": "text", "text": entrada.texto})
        return [*resultados, *textos]

    def enviar(self, entradas: Sequence[Entrada]) -> RespuestaModelo:
        self._mensajes.append({"role": "user", "content": self._contenido_usuario(entradas)})
        parametros: dict[str, Any] = {
            "model": self._modelo,
            "max_tokens": self._max_tokens,
            "system": self._sistema,
            "tools": self._herramientas,
            "messages": self._mensajes,
            "output_config": {"effort": self._esfuerzo},
            "cache_control": {"type": "ephemeral"},
        }
        try:
            if self._usar_fallbacks:
                respuesta = self._cliente.beta.messages.create(
                    betas=[BETA_FALLBACK], fallbacks="default", **parametros
                )
            else:
                respuesta = self._cliente.messages.create(**parametros)
        except Exception as exc:
            self._mensajes.pop()  # la petición no entró: el historial queda como estaba
            raise _a_error(exc) from exc

        # Se devuelve el contenido íntegro en la siguiente petición (razonamiento incluido).
        self._mensajes.append({"role": "assistant", "content": respuesta.content})

        textos: list[str] = []
        llamadas: list[LlamadaHerramienta] = []
        for bloque in respuesta.content:
            if bloque.type == "text":
                textos.append(bloque.text)
            elif bloque.type == "tool_use":
                llamadas.append(
                    LlamadaHerramienta(id=bloque.id, nombre=bloque.name, argumentos=dict(bloque.input))
                )

        uso = respuesta.usage
        detalle = None
        motivo = _MOTIVOS.get(respuesta.stop_reason or "", MotivoFin.OTRO)
        if motivo is MotivoFin.RECHAZO:
            detalles = getattr(respuesta, "stop_details", None)
            detalle = getattr(detalles, "category", None) or "sin categoría"
        return RespuestaModelo(
            texto="\n".join(textos),
            llamadas=llamadas,
            uso=Uso(
                entrada=getattr(uso, "input_tokens", 0) or 0,
                salida=getattr(uso, "output_tokens", 0) or 0,
                cache_lectura=getattr(uso, "cache_read_input_tokens", 0) or 0,
                cache_escritura=getattr(uso, "cache_creation_input_tokens", 0) or 0,
            ),
            motivo_fin=motivo,
            modelo=getattr(respuesta, "model", self._modelo),
            detalle=detalle,
        )


class ProveedorAnthropic:
    nombre = "anthropic"

    def __init__(
        self,
        *,
        modelo: str = "claude-opus-5-5",
        esfuerzo: str = "high",
        max_tokens: int = 16000,
        plataforma: str = "anthropic",
        usar_fallbacks: bool = True,
        cliente: Any | None = None,
        **opciones_cliente: Any,
    ) -> None:
        self.modelo = modelo
        self._esfuerzo = esfuerzo
        self._max_tokens = max_tokens
        # El respaldo del lado del servidor solo existe en la API directa de Anthropic.
        self._usar_fallbacks = usar_fallbacks and plataforma == "anthropic"
        self._cliente = cliente if cliente is not None else crear_cliente(plataforma, **opciones_cliente)

    def crear_sesion(self, *, sistema: str, herramientas: Sequence[DefinicionHerramienta]) -> SesionAnthropic:
        return SesionAnthropic(
            self._cliente,
            modelo=self.modelo,
            sistema=sistema,
            herramientas=herramientas,
            esfuerzo=self._esfuerzo,
            max_tokens=self._max_tokens,
            usar_fallbacks=self._usar_fallbacks,
        )
