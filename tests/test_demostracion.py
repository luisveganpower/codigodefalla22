"""Casos de demostración: ejemplos ficticios para la interfaz y guiones del proveedor simulado."""

import logging

import yaml
from fastapi.testclient import TestClient

from agente_diagnostico.almacenamiento import Almacen
from agente_diagnostico.api import crear_app
from agente_diagnostico.catalogo import Catalogo
from agente_diagnostico.demostracion import CasoDemostracion, cargar_casos_demostracion
from agente_diagnostico.fabrica import construir
from agente_diagnostico.modelos import EstadoIncidencia, SolicitudIncidencia
from agente_diagnostico.proveedores.simulado import GuionCondicional
from tests.conftest import EJEMPLOS, INCIDENCIA_404, INCIDENCIA_ORA, RAIZ, crear_ajustes

CASOS = RAIZ / "evaluacion" / "casos"
CLAVE = {"X-API-Key": "clave-de-prueba"}


def _catalogo() -> Catalogo:
    return Catalogo.cargar(EJEMPLOS / "apps.yaml")


def _demo(**cambios):
    ajustes = crear_ajustes(proveedor="simulado", casos_demostracion=CASOS, **cambios)
    return construir(ajustes, almacen=Almacen("sqlite://"))


def test_se_cargan_los_casos_cuya_app_esta_en_el_catalogo(tmp_path):
    casos = cargar_casos_demostracion(CASOS, _catalogo())
    assert [c.id for c in casos] == ["01-ruta-inexistente-404", "02-columna-inexistente-ora-00904"]
    assert casos[0].incidencia.app == "portal-firma" and casos[0].guion
    assert casos[0].pistas() == ("/svc-docs/documentos",)
    assert casos[1].pistas() == ("ORA-00904", "/svc-contratos/contratos/vigentes")

    ajeno = yaml.safe_load((CASOS / "01-ruta-inexistente-404.yaml").read_text(encoding="utf-8"))
    ajeno["incidencia"]["app"] = "app-de-otro-catalogo"
    (tmp_path / "ajeno.yaml").write_text(yaml.safe_dump(ajeno, allow_unicode=True), encoding="utf-8")
    assert cargar_casos_demostracion(tmp_path, _catalogo()) == []


def test_sin_carpeta_no_hay_casos(tmp_path):
    assert cargar_casos_demostracion(None, _catalogo()) == []
    assert cargar_casos_demostracion(tmp_path / "no-existe", _catalogo()) == []
    assert cargar_casos_demostracion(tmp_path, _catalogo()) == []


def test_un_caso_ilegible_se_omite_sin_volcar_su_contenido(tmp_path, caplog):
    (tmp_path / "a-roto.yaml").write_text("incidencia: [esto: no", encoding="utf-8")
    (tmp_path / "b-sin-incidencia.yaml").write_text("id: sin-incidencia\n", encoding="utf-8")
    (tmp_path / "c-lista.yaml").write_text("- no es un caso\n", encoding="utf-8")
    (tmp_path / "d-campo-de-mas.yaml").write_text(
        yaml.safe_dump({"incidencia": {**INCIDENCIA_404, "comando": "dato-que-no-debe-salir"}}),
        encoding="utf-8",
    )
    (tmp_path / "e-guion-malo.yaml").write_text(
        yaml.safe_dump({"incidencia": INCIDENCIA_404, "guion": "no es una lista"}), encoding="utf-8"
    )
    (tmp_path / "f-bueno.yaml").write_text(yaml.safe_dump({"incidencia": INCIDENCIA_ORA}), encoding="utf-8")
    # Miles de niveles anidados agotan la pila del lector: se omite como cualquier otro archivo ilegible.
    (tmp_path / "g-anidado.yaml").write_text("incidencia: " + "[" * 5000 + "]" * 5000, encoding="utf-8")
    (tmp_path / "h-texto.yaml").write_text("solo un texto\n", encoding="utf-8")
    with caplog.at_level(logging.WARNING):
        casos = cargar_casos_demostracion(tmp_path, _catalogo())
    assert [c.id for c in casos] == ["f-bueno"] and casos[0].guion == []
    omitidos = [r.getMessage() for r in caplog.records]
    assert len(omitidos) == 7 and all("se omite" in m for m in omitidos)
    assert "dato-que-no-debe-salir" not in caplog.text


def test_el_guion_condicional_aplica_por_app_y_pistas():
    guion = GuionCondicional("servicio-contratos", ("ORA-00904", "/contratos/vigentes"), [{"texto": "x"}])
    base = (
        "INCIDENCIA INC-1\nAplicación: servicio-contratos\nTítulo: t\nPetición que falla: GET {url}\n{extra}\n"
        "\nÁMBITO PERMITIDO (solo estas aplicaciones):\n- servicio-contratos (backend)\n{evidencia}"
    )
    vigentes = "/svc-contratos/contratos/vigentes?anio=2026"
    assert guion.aplica(base.format(url=vigentes, extra="Código de error: ora-00904", evidencia=""))
    assert not guion.aplica(base.format(url=vigentes, extra="Código de error: ORA-00942", evidencia=""))
    assert not guion.aplica(base.format(url="/otra/ruta", extra="Código de error: ORA-00904", evidencia=""))
    # Las pistas se buscan en los datos de la incidencia, no en la evidencia inicial: los logs de QA mencionan
    # las direcciones y los errores de otras incidencias.
    en_logs = "EVIDENCIA INICIAL\nGET /svc-contratos/contratos/vigentes 500 ORA-00904"
    assert not guion.aplica(base.format(url="/otra/ruta", extra="", evidencia=en_logs))
    # La aplicación es la que puso el motor, no una línea que alguien escribió en la descripción.
    ajena = "INCIDENCIA INC-1\nAplicación: portal-firma\nDescripción: x\nAplicación: servicio-contratos\n"
    assert not guion.aplica(ajena + "ORA-00904 /contratos/vigentes")


def test_con_el_proveedor_simulado_cada_ejemplo_llega_a_un_diagnostico_verificado():
    deps = _demo()
    assert len(deps.casos_demostracion) == 2
    for caso in deps.casos_demostracion:
        incidencia = deps.motor.registrar(caso.incidencia)
        resultado = deps.motor.diagnosticar(incidencia)
        assert resultado.estado is EstadoIncidencia.DIAGNOSTICADA, (caso.id, resultado.mensaje)
        assert resultado.verificado and not resultado.referencias_invalidas, caso.id
        assert resultado.diagnostico is not None
        assert resultado.diagnostico.componente.app == caso.incidencia.app
        assert resultado.consumo.llamadas_modelo >= 2


def test_cada_incidencia_sigue_su_propio_guion_aunque_lleguen_mezcladas():
    deps = _demo()
    primero, segundo = deps.casos_demostracion
    ids = [deps.motor.registrar(c.incidencia) for c in (segundo, primero, segundo)]
    causas = [deps.motor.diagnosticar(i).diagnostico.causa_probable for i in ids]
    assert "FECHA_PUBLICACION_DOF" in causas[0] and "recursos/publico" in causas[1]
    assert causas[2] == causas[0]


def test_una_incidencia_sin_guion_queda_sin_diagnostico_pero_con_evidencias():
    deps = _demo()
    otra = SolicitudIncidencia.model_validate(
        {**INCIDENCIA_404, "url": "/svc-docs/otra/ruta", "titulo": "Otra incidencia distinta"}
    )
    resultado = deps.motor.diagnosticar(deps.motor.registrar(otra))
    assert resultado.estado is EstadoIncidencia.SIN_DIAGNOSTICO and resultado.diagnostico is None
    assert resultado.evidencias  # la recolección inicial sí corrió


def test_los_ejemplos_se_ofrecen_por_la_api():
    cliente = TestClient(crear_app(_demo()))
    assert cliente.get("/ejemplos").status_code == 401
    ejemplos = cliente.get("/ejemplos", headers=CLAVE).json()
    assert [e["id"] for e in ejemplos] == ["01-ruta-inexistente-404", "02-columna-inexistente-ora-00904"]
    assert set(ejemplos[0]) == {"id", "incidencia"}  # el guion y la respuesta esperada no salen
    assert "guion" not in str(ejemplos) and "causa_probable" not in str(ejemplos)
    assert cliente.get("/configuracion", headers=CLAVE).json()["ejemplos"] == 2

    # Un ejemplo se puede mandar tal cual y llega a un diagnóstico.
    enviada = cliente.post("/incidencias?esperar=true", json=ejemplos[1]["incidencia"], headers=CLAVE)
    assert enviada.status_code == 202 and enviada.json()["estado"] == "diagnosticada"
    listado = cliente.get("/incidencias?estado=diagnosticada", headers=CLAVE).json()
    assert listado["total"] == 1 and listado["incidencias"][0]["id"] == enviada.json()["id"]


def test_sin_casos_la_lista_de_ejemplos_viene_vacia(armar):
    cliente = TestClient(crear_app(armar(sin_ia=True)))
    assert cliente.get("/ejemplos", headers=CLAVE).json() == []


def test_un_caso_no_guarda_mas_que_la_incidencia_y_el_guion():
    caso = CasoDemostracion(id="x", incidencia=SolicitudIncidencia.model_validate(INCIDENCIA_404))
    assert caso.guion == [] and caso.pistas() == ("/svc-docs/documentos",)
