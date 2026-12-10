"""Pruebas del adaptador de Anthropic sin red: con un cliente falso y, si el SDK está instalado, con el SDK real
sobre un transporte simulado (así se comprueba que el SDK acepta los parámetros que enviamos)."""

import json
from types import SimpleNamespace

import pytest

from agente_diagnostico.proveedores.adaptador_anthropic import BETA_FALLBACK, ProveedorAnthropic
from agente_diagnostico.proveedores.base import (
    DefinicionHerramienta,
    ErrorProveedor,
    MotivoFin,
    ResultadoHerramienta,
    TextoUsuario,
)

HERRAMIENTA = DefinicionHerramienta(
    nombre="obtener_logs",
    descripcion="Lee logs",
    esquema={
        "type": "object",
        "properties": {"app": {"type": "string"}},
        "required": ["app"],
        "additionalProperties": False,
    },
)


def respuesta_falsa(stop_reason="tool_use", **extra):
    contenido = [
        SimpleNamespace(type="thinking", thinking="", signature="firma"),
        SimpleNamespace(type="text", text="Reviso los logs."),
        SimpleNamespace(
            type="tool_use", id="toolu_1", name="obtener_logs", input={"app": "servicio-documentos"}
        ),
    ]
    uso = SimpleNamespace(
        input_tokens=120, output_tokens=30, cache_read_input_tokens=900, cache_creation_input_tokens=50
    )
    return SimpleNamespace(
        content=contenido, stop_reason=stop_reason, usage=uso, model="claude-opus-5-5", **extra
    )


class Mensajes:
    def __init__(self, respuesta=None, error=None):
        self.llamadas = []
        self._respuesta = respuesta or respuesta_falsa()
        self._error = error

    def create(self, **parametros):
        # Se copia la lista: el adaptador la sigue ampliando después de la llamada.
        self.llamadas.append({**parametros, "messages": list(parametros["messages"])})
        if self._error:
            raise self._error
        return self._respuesta


def cliente_falso(**kwargs):
    directo, beta = Mensajes(**kwargs), Mensajes(**kwargs)
    return SimpleNamespace(messages=directo, beta=SimpleNamespace(messages=beta)), directo, beta


def test_peticion_y_respuesta_con_respaldo():
    cliente, directo, beta = cliente_falso()
    sesion = ProveedorAnthropic(cliente=cliente, esfuerzo="high").crear_sesion(
        sistema="Eres…", herramientas=[HERRAMIENTA]
    )
    respuesta = sesion.enviar([TextoUsuario("INCIDENCIA 1")])

    assert not directo.llamadas and len(beta.llamadas) == 1
    enviado = beta.llamadas[0]
    assert enviado["betas"] == [BETA_FALLBACK] and enviado["fallbacks"] == "default"
    assert enviado["model"] == "claude-opus-5-5" and enviado["system"] == "Eres…"
    assert enviado["output_config"] == {"effort": "high"} and enviado["cache_control"] == {
        "type": "ephemeral"
    }
    assert enviado["tools"] == [
        {"name": "obtener_logs", "description": "Lee logs", "input_schema": HERRAMIENTA.esquema}
    ]
    assert enviado["messages"] == [{"role": "user", "content": [{"type": "text", "text": "INCIDENCIA 1"}]}]
    # Parámetros que los modelos actuales rechazan: no deben enviarse.
    assert not {"temperature", "top_p", "tool_choice", "thinking"} & set(enviado)

    assert respuesta.motivo_fin is MotivoFin.HERRAMIENTA and respuesta.texto == "Reviso los logs."
    assert [(c.id, c.nombre, c.argumentos) for c in respuesta.llamadas] == [
        ("toolu_1", "obtener_logs", {"app": "servicio-documentos"})
    ]
    assert (
        respuesta.uso.entrada,
        respuesta.uso.salida,
        respuesta.uso.cache_lectura,
        respuesta.uso.cache_escritura,
    ) == (120, 30, 900, 50)


def test_el_historial_devuelve_la_respuesta_integra_y_los_resultados_primero():
    cliente, _, beta = cliente_falso()
    sesion = ProveedorAnthropic(cliente=cliente).crear_sesion(sistema="s", herramientas=[HERRAMIENTA])
    primera = sesion.enviar([TextoUsuario("hola")])
    sesion.enviar([TextoUsuario("Último ciclo"), ResultadoHerramienta("toolu_1", "sin logs", es_error=True)])
    mensajes = beta.llamadas[1]["messages"]
    assert [m["role"] for m in mensajes] == ["user", "assistant", "user"]
    assert mensajes[1]["content"][0].type == "thinking"  # el razonamiento vuelve sin cambios
    assert mensajes[2]["content"] == [
        {"type": "tool_result", "tool_use_id": "toolu_1", "content": "sin logs", "is_error": True},
        {"type": "text", "text": "Último ciclo"},
    ]
    assert primera.llamadas[0].id == "toolu_1"


def test_sin_respaldo_en_nubes_y_cuando_se_apaga():
    cliente, directo, beta = cliente_falso()
    ProveedorAnthropic(cliente=cliente, plataforma="bedrock").crear_sesion(
        sistema="s", herramientas=[]
    ).enviar([TextoUsuario("x")])
    ProveedorAnthropic(cliente=cliente, usar_fallbacks=False).crear_sesion(
        sistema="s", herramientas=[]
    ).enviar([TextoUsuario("x")])
    assert len(directo.llamadas) == 2 and not beta.llamadas
    assert "fallbacks" not in directo.llamadas[0] and "betas" not in directo.llamadas[0]


def test_rechazo_y_limite():
    rechazo = respuesta_falsa("refusal", stop_details=SimpleNamespace(category="cyber", explanation="…"))
    cliente, _, _ = cliente_falso(respuesta=rechazo)
    respuesta = (
        ProveedorAnthropic(cliente=cliente)
        .crear_sesion(sistema="s", herramientas=[])
        .enviar([TextoUsuario("x")])
    )
    assert respuesta.motivo_fin is MotivoFin.RECHAZO and respuesta.detalle == "cyber"
    cliente, _, _ = cliente_falso(respuesta=respuesta_falsa("max_tokens"))
    respuesta = (
        ProveedorAnthropic(cliente=cliente)
        .crear_sesion(sistema="s", herramientas=[])
        .enviar([TextoUsuario("x")])
    )
    assert respuesta.motivo_fin is MotivoFin.LIMITE_TOKENS


def test_un_error_no_ensucia_el_historial():
    cliente, _, beta = cliente_falso(error=RuntimeError("sin red"))
    sesion = ProveedorAnthropic(cliente=cliente).crear_sesion(sistema="s", herramientas=[])
    with pytest.raises(ErrorProveedor):
        sesion.enviar([TextoUsuario("x")])
    assert sesion._mensajes == []


def test_con_el_sdk_real_sobre_transporte_simulado():
    anthropic = pytest.importorskip("anthropic")
    try:
        import httpx2 as httpx
    except ImportError:  # versiones 0.x del SDK
        import httpx

    peticiones = []

    def manejador(peticion):
        peticiones.append((peticion.url.path, dict(peticion.headers), json.loads(peticion.content)))
        cuerpo = {
            "id": "msg_01",
            "type": "message",
            "role": "assistant",
            "model": "claude-opus-5-5",
            "content": [
                {"type": "text", "text": "Reviso."},
                {
                    "type": "tool_use",
                    "id": "toolu_9",
                    "name": "obtener_logs",
                    "input": {"app": "servicio-documentos"},
                },
            ],
            "stop_reason": "tool_use",
            "stop_sequence": None,
            "usage": {
                "input_tokens": 10,
                "output_tokens": 5,
                "cache_read_input_tokens": 3,
                "cache_creation_input_tokens": 0,
            },
        }
        return httpx.Response(200, json=cuerpo)

    cliente = anthropic.Anthropic(
        api_key="clave-falsa",
        max_retries=0,
        http_client=anthropic.DefaultHttpxClient(transport=httpx.MockTransport(manejador)),
    )
    for respaldo in (False, True):
        sesion = ProveedorAnthropic(cliente=cliente, usar_fallbacks=respaldo).crear_sesion(
            sistema="s", herramientas=[HERRAMIENTA]
        )
        respuesta = sesion.enviar([TextoUsuario("hola")])
        assert (
            respuesta.motivo_fin is MotivoFin.HERRAMIENTA and respuesta.llamadas[0].nombre == "obtener_logs"
        )
        assert respuesta.uso.entrada == 10 and respuesta.uso.cache_lectura == 3
        # Segunda vuelta: el SDK debe aceptar de regreso sus propios bloques.
        sesion.enviar([ResultadoHerramienta("toolu_9", "sin logs")])

    ruta, encabezados, cuerpo = peticiones[0]
    assert ruta.endswith("/v1/messages")
    assert cuerpo["output_config"] == {"effort": "high"} and cuerpo["cache_control"] == {"type": "ephemeral"}
    assert cuerpo["tools"][0]["input_schema"]["required"] == ["app"]
    assert "fallbacks" not in cuerpo
    _, encabezados_beta, cuerpo_beta = peticiones[2]
    assert cuerpo_beta["fallbacks"] == "default" and BETA_FALLBACK in encabezados_beta.get(
        "anthropic-beta", ""
    )
    assert peticiones[1][2]["messages"][1]["role"] == "assistant"
