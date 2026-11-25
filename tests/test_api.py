import pytest
from fastapi.testclient import TestClient

from agente_diagnostico.api import crear_app
from tests.conftest import INCIDENCIA_404

CLAVE = {"X-API-Key": "clave-de-prueba"}


@pytest.fixture
def cliente(armar):
    return TestClient(crear_app(armar(sin_ia=True)))


def test_salud_no_pide_credencial(cliente):
    cuerpo = cliente.get("/salud").json()
    assert cuerpo["estado"] == "ok" and cuerpo["proveedor"] == "ninguno"
    assert "portal-firma" in cuerpo["apps"] and len(cuerpo["herramientas"]) == 5


def test_sin_credencial_no_entra(cliente):
    assert cliente.post("/incidencias", json=INCIDENCIA_404).status_code == 401
    assert cliente.post("/incidencias", json=INCIDENCIA_404, headers={"X-API-Key": "otra"}).status_code == 401
    assert cliente.get("/incidencias/INC-X/auditoria").status_code == 401


def test_flujo_completo_en_modo_sin_ia(cliente):
    respuesta = cliente.post("/incidencias?esperar=true", json=INCIDENCIA_404, headers=CLAVE)
    assert respuesta.status_code == 202
    cuerpo = respuesta.json()
    assert cuerpo["estado"] == "evidencias_recolectadas"
    assert "ruta_no_existe" in cuerpo["resultado"]["observaciones"]
    incidencia = cuerpo["id"]

    detalle = cliente.get(f"/incidencias/{incidencia}", headers=CLAVE).json()
    assert detalle["estado"] == "evidencias_recolectadas" and detalle["consumo"]["llamadas_modelo"] == 0
    assert "[IP_OMITIDA]" not in detalle["descripcion"]

    evidencias = cliente.get(f"/incidencias/{incidencia}/evidencias", headers=CLAVE).json()
    assert [e["id"] for e in evidencias] == ["EV-0001", "EV-0002"] and evidencias[0]["tipo"] == "ruta"

    auditoria = cliente.get(f"/incidencias/{incidencia}/auditoria", headers=CLAVE).json()
    assert len(auditoria) == 3 and auditoria[0]["herramienta"] == "buscar_endpoint"

    opinion = cliente.post(
        f"/incidencias/{incidencia}/retroalimentacion",
        json={"correcto": True, "comentario": "Coincide"},
        headers=CLAVE,
    )
    assert opinion.status_code == 201


def test_en_segundo_plano(cliente):
    respuesta = cliente.post("/incidencias", json=INCIDENCIA_404, headers=CLAVE)
    assert respuesta.status_code == 202 and respuesta.json()["estado"] == "recibida"
    # TestClient ejecuta las tareas en segundo plano antes de devolver el control.
    detalle = cliente.get(f"/incidencias/{respuesta.json()['id']}", headers=CLAVE).json()
    assert detalle["estado"] == "evidencias_recolectadas"


def test_validaciones(cliente):
    desconocida = cliente.post("/incidencias", json={**INCIDENCIA_404, "app": "no-existe"}, headers=CLAVE)
    assert desconocida.status_code == 422 and "catálogo" in desconocida.json()["detail"]
    campo_extra = cliente.post("/incidencias", json={**INCIDENCIA_404, "comando": "rm -rf /"}, headers=CLAVE)
    assert campo_extra.status_code == 422
    assert cliente.get("/incidencias/INC-NOEXISTE", headers=CLAVE).status_code == 404


def test_consumo_mensual(cliente):
    cuerpo = cliente.get("/consumo?anio=2026&mes=11", headers=CLAVE).json()
    assert cuerpo == {"anio": 2026, "mes": 11, "costo_usd": 0.0, "limite_usd": 100.0}


def test_qa_exige_autenticacion(armar):
    with pytest.raises(RuntimeError):
        crear_app(armar(sin_ia=True, ambiente="qa", autenticacion="ninguna"))
    with pytest.raises(RuntimeError):
        crear_app(armar(sin_ia=True, ambiente="qa", api_key=None))


def test_retroalimentacion_se_guarda_depurada(armar):
    deps = armar(sin_ia=True)
    cliente = TestClient(crear_app(deps))
    creado = cliente.post("/incidencias?esperar=true", json=INCIDENCIA_404, headers=CLAVE).json()
    respuesta = cliente.post(
        f"/incidencias/{creado['id']}/retroalimentacion",
        json={
            "correcto": False,
            "comentario": "Lo probé con Authorization: Bearer abcdefghijklmnop12345",
            "autor": "juan.perez@ejemplo.mx",
        },
        headers=CLAVE,
    )
    assert respuesta.status_code == 201
    guardada = deps.almacen.retroalimentacion(creado["id"])[0]
    assert "abcdefghijklmnop12345" not in guardada["comentario"]
    assert guardada["autor"] == "[CORREO_OMITIDO]"
