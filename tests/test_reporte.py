import re

from fastapi.testclient import TestClient

from agente_diagnostico.api import crear_app
from agente_diagnostico.reporte import construir_reporte
from tests.conftest import INCIDENCIA_404, registrar

CLAVE = {"X-API-Key": "clave-de-prueba"}


def entrega(evidencias, app="portal-firma", pendientes=None):
    return {
        "causa_probable": "El portal llama a una ruta que no existe en el servicio de documentos.",
        "confianza": 0.9,
        "componente": {
            "app": app,
            "archivo": "frontend/src/app/services/documentos.service.ts",
            "funcion": "descargarDocumento",
        },
        "hallazgos": [{"afirmacion": "La ruta pedida no existe en el backend.", "evidencias": evidencias}],
        "accion_correctiva": "Usar la ruta /recursos/publico.",
        "pendientes": pendientes or [],
    }


def test_reporte_de_diagnostico_completo(armar):
    guion = [{"entregar": entrega(["@0"], pendientes=["Confirmar la versión desplegada."])}]
    deps = armar(guion)
    incidencia = registrar(deps, INCIDENCIA_404)
    deps.motor.diagnosticar(incidencia)
    md = construir_reporte(
        deps.almacen.obtener_incidencia(incidencia),
        deps.almacen.obtener_resultado(incidencia),
        deps.almacen.evidencias(incidencia),
        deps.almacen.auditoria(incidencia),
    )
    assert md.startswith(f"# Diagnóstico de la incidencia {incidencia}")
    assert "## Causa probable" in md and "no existe en el servicio de documentos" in md
    assert "**Confianza:** 90%" in md
    assert "`descargarDocumento`" in md
    assert "*Evidencias:* EV-0001" in md
    assert "## Acción correctiva propuesta" in md and "/recursos/publico" in md
    assert "Confirmar la versión desplegada." in md
    assert "## Lecturas realizadas (auditoría)" in md and "buscar_endpoint" in md
    assert "### EV-0001" in md
    assert "Aviso:" not in md  # el diagnóstico está verificado


def test_reporte_marca_diagnostico_no_verificado(armar):
    deps = armar([{"entregar": entrega(["EV-9999"])}, {"entregar": entrega(["EV-9999"])}])
    incidencia = registrar(deps, INCIDENCIA_404)
    resultado = deps.motor.diagnosticar(incidencia)
    assert not resultado.verificado
    md = construir_reporte(
        deps.almacen.obtener_incidencia(incidencia),
        resultado,
        deps.almacen.evidencias(incidencia),
        deps.almacen.auditoria(incidencia),
    )
    assert "no pasó la verificación automática" in md and "EV-9999" in md


def test_reporte_modo_sin_ia(armar):
    deps = armar(sin_ia=True)
    incidencia = registrar(deps, INCIDENCIA_404)
    deps.motor.diagnosticar(incidencia)
    md = construir_reporte(
        deps.almacen.obtener_incidencia(incidencia),
        deps.almacen.obtener_resultado(incidencia),
        deps.almacen.evidencias(incidencia),
        deps.almacen.auditoria(incidencia),
    )
    assert "modo sin IA" in md
    assert "No se llamó a ningún modelo de IA" in md
    assert "`ruta_no_existe`" in md
    assert "## Causa probable" not in md  # sin IA no hay causa


def test_reporte_depurado_no_filtra_secretos(armar):
    deps = armar(sin_ia=True, dominios_internos=["ejemplo.test"])
    datos = dict(INCIDENCIA_404)
    datos["descripcion"] = "Falla con Authorization: Bearer abcdefghijklmnop12345 y RFC XAXX010101000"
    incidencia = registrar(deps, datos)
    deps.motor.diagnosticar(incidencia)
    md = construir_reporte(
        deps.almacen.obtener_incidencia(incidencia),
        deps.almacen.obtener_resultado(incidencia),
        deps.almacen.evidencias(incidencia),
        deps.almacen.auditoria(incidencia),
    )
    for secreto in ("abcdefghijklmnop12345", "XAXX010101000", "ejemplo.test"):
        assert secreto not in md
    assert "[RFC_OMITIDO]" in md


def test_ruta_de_reporte_en_la_api(armar):
    cliente = TestClient(crear_app(armar(sin_ia=True)))
    creado = cliente.post("/incidencias?esperar=true", json=INCIDENCIA_404, headers=CLAVE).json()
    respuesta = cliente.get(f"/incidencias/{creado['id']}/reporte", headers=CLAVE)
    assert respuesta.status_code == 200
    assert respuesta.headers["content-type"].startswith("text/markdown")
    assert respuesta.text.startswith("# Diagnóstico de la incidencia")
    assert cliente.get("/incidencias/INC-NOEXISTE/reporte", headers=CLAVE).status_code == 404
    assert cliente.get(f"/incidencias/{creado['id']}/reporte").status_code == 401


def test_tabla_de_auditoria_resiste_barras_y_saltos_de_linea():
    incidencia = {
        "id": "INC-1",
        "titulo": "Prueba",
        "app": "portal-firma",
        "estado": "evidencias_recolectadas",
    }
    auditoria = [
        {
            "origen": "modelo",
            "herramienta": "obtener_logs",
            "argumentos": {"app": "portal-firma", "contiene": "GET|POST"},
            "permitido": True,
            "motivo": "error: línea 1\nlínea 2",
            "evidencias": [],
        }
    ]
    fila = next(
        x for x in construir_reporte(incidencia, None, [], auditoria).splitlines() if x.startswith("| 1 |")
    )
    assert len(re.findall(r"(?<!\\)\|", fila)) == 7  # seis columnas: siete separadores
    assert "GET\\|POST" in fila and "línea 1 línea 2" in fila
