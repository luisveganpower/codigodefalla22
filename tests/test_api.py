from datetime import datetime

import pytest
from fastapi.testclient import TestClient

from agente_diagnostico.api import crear_app
from tests.conftest import INCIDENCIA_404, INCIDENCIA_ORA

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


def test_lista_de_incidencias_con_filtros_y_paginas(cliente):
    assert cliente.get("/incidencias").status_code == 401
    assert cliente.get("/incidencias", headers=CLAVE).json() == {"total": 0, "incidencias": []}

    primera = cliente.post("/incidencias?esperar=true", json=INCIDENCIA_404, headers=CLAVE).json()["id"]
    segunda = cliente.post("/incidencias?esperar=true", json=INCIDENCIA_ORA, headers=CLAVE).json()["id"]

    cuerpo = cliente.get("/incidencias", headers=CLAVE).json()
    assert cuerpo["total"] == 2 and {i["id"] for i in cuerpo["incidencias"]} == {primera, segunda}
    assert set(cuerpo["incidencias"][0]) == {"id", "app", "titulo", "estado", "creada", "actualizada"}
    # De la más reciente a la más antigua, y con zona horaria: el navegador no tiene que adivinarla.
    fechas = [datetime.fromisoformat(i["creada"]) for i in cuerpo["incidencias"]]
    assert fechas == sorted(fechas, reverse=True) and all(f.tzinfo is not None for f in fechas)

    solo_portal = cliente.get("/incidencias?app=portal-firma", headers=CLAVE).json()
    assert solo_portal["total"] == 1 and solo_portal["incidencias"][0]["id"] == primera
    assert cliente.get("/incidencias?estado=diagnosticada", headers=CLAVE).json()["total"] == 0
    assert cliente.get("/incidencias?estado=evidencias_recolectadas", headers=CLAVE).json()["total"] == 2

    paginas = [
        cliente.get(f"/incidencias?limite=1&desplazamiento={n}", headers=CLAVE).json() for n in (0, 1, 2)
    ]
    assert [p["total"] for p in paginas] == [2, 2, 2]
    assert [len(p["incidencias"]) for p in paginas] == [1, 1, 0]
    assert {p["incidencias"][0]["id"] for p in paginas[:2]} == {primera, segunda}

    assert cliente.get("/incidencias?limite=0", headers=CLAVE).status_code == 422
    assert cliente.get("/incidencias?limite=201", headers=CLAVE).status_code == 422
    assert cliente.get("/incidencias?estado=inventado", headers=CLAVE).status_code == 422


def test_el_detalle_lleva_fechas_con_zona_y_quien_reporta(cliente):
    datos = {**INCIDENCIA_404, "reportada_por": "Mesa de ayuda"}
    incidencia = cliente.post("/incidencias?esperar=true", json=datos, headers=CLAVE).json()["id"]
    detalle = cliente.get(f"/incidencias/{incidencia}", headers=CLAVE).json()
    assert detalle["reportada_por"] == "Mesa de ayuda"
    creada, actualizada = (datetime.fromisoformat(detalle[c]) for c in ("creada", "actualizada"))
    assert creada.tzinfo is not None and actualizada >= creada
    evidencias = cliente.get(f"/incidencias/{incidencia}/evidencias", headers=CLAVE).json()
    auditoria = cliente.get(f"/incidencias/{incidencia}/auditoria", headers=CLAVE).json()
    assert datetime.fromisoformat(evidencias[0]["creada"]).tzinfo is not None
    assert datetime.fromisoformat(auditoria[0]["momento"]).tzinfo is not None


def test_la_retroalimentacion_se_puede_consultar(cliente):
    incidencia = cliente.post("/incidencias?esperar=true", json=INCIDENCIA_404, headers=CLAVE).json()["id"]
    assert cliente.get(f"/incidencias/{incidencia}/retroalimentacion").status_code == 401
    assert cliente.get(f"/incidencias/{incidencia}/retroalimentacion", headers=CLAVE).json() == []
    cliente.post(
        f"/incidencias/{incidencia}/retroalimentacion",
        json={"correcto": False, "comentario": "Faltó revisar el proxy", "autor": "Revisora"},
        headers=CLAVE,
    )
    opiniones = cliente.get(f"/incidencias/{incidencia}/retroalimentacion", headers=CLAVE).json()
    assert len(opiniones) == 1 and opiniones[0]["correcto"] is False
    assert opiniones[0]["comentario"] == "Faltó revisar el proxy" and opiniones[0]["autor"] == "Revisora"
    assert datetime.fromisoformat(opiniones[0]["momento"]).tzinfo is not None
    assert cliente.get("/incidencias/INC-NOEXISTE/retroalimentacion", headers=CLAVE).status_code == 404


def test_catalogo_publico_sin_detalles_internos(cliente):
    assert cliente.get("/catalogo").status_code == 401
    respuesta = cliente.get("/catalogo", headers=CLAVE)
    apps = {a["nombre"]: a for a in respuesta.json()["apps"]}
    assert set(apps) == {"portal-firma", "servicio-documentos", "servicio-contratos"}
    assert apps["servicio-contratos"]["fuentes"] == {
        "codigo": True,
        "logs": True,
        "bitacoras": True,
        "oracle": True,
        "configuracion": False,
    }
    assert apps["servicio-documentos"]["fuentes"]["configuracion"] is True
    assert apps["portal-firma"]["tipo"] == "frontend"
    assert apps["portal-firma"]["relacionadas"] == ["servicio-documentos"]
    assert apps["servicio-documentos"]["prefijo_api"] == "/svc-docs"
    # El namespace, los esquemas, las carpetas y las rutas del equipo no salen del servicio.
    for interno in ("qa-contratos", "ESQ_CONTRATOS", "/srv/bitacoras", "repos", "nginx", "selector"):
        assert interno not in respuesta.text


def test_configuracion_sin_secretos(armar):
    deps = armar(
        sin_ia=True,
        oracle_usuario="usuario_de_lectura",
        oracle_clave="clave-oracle-secreta",
        oracle_dsn="bd.interna.test:1521/qa",
        bitacoras_servidor="bitacoras.interna.test",
        bitacoras_usuario="lector_bitacoras",
        bitacoras_clave="clave-sftp-secreta",
        dominios_internos=["interna.test"],
    )
    cliente = TestClient(crear_app(deps))
    assert cliente.get("/configuracion").status_code == 401
    respuesta = cliente.get("/configuracion", headers=CLAVE)
    cuerpo = respuesta.json()
    assert cuerpo["proveedor"] == {"nombre": "ninguno", "modelo": None}
    assert cuerpo["conectores"] == {"kubernetes": "simulado", "oracle": "simulado", "bitacoras": "simulado"}
    assert cuerpo["limites"]["max_ciclos"] == 12 and cuerpo["limites"]["max_usd_mes"] == 100.0
    assert [h["nombre"] for h in cuerpo["herramientas"]] == sorted(deps.registro.nombres())
    assert all(h["descripcion"] for h in cuerpo["herramientas"])
    assert cuerpo["apps"] == 3 and cuerpo["ejemplos"] == 0
    for secreto in (
        "clave-de-prueba",
        "clave-oracle-secreta",
        "clave-sftp-secreta",
        "usuario_de_lectura",
        "lector_bitacoras",
        "interna.test",
    ):
        assert secreto not in respuesta.text


def test_configuracion_dice_que_proveedor_esta_activo(armar):
    cliente = TestClient(crear_app(armar()))  # con el proveedor simulado
    cuerpo = cliente.get("/configuracion", headers=CLAVE).json()
    assert cuerpo["proveedor"] == {"nombre": "simulado", "modelo": "simulado-1"}
