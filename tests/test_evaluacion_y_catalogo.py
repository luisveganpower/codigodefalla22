from pathlib import Path

import pytest

from agente_diagnostico.catalogo import AppDesconocida, Catalogo
from agente_diagnostico.evaluacion.ejecutar import cargar_casos, ejecutar_caso, main, resumir
from tests.conftest import EJEMPLOS, RAIZ

CASOS = RAIZ / "evaluacion" / "casos"


def test_catalogo_de_ejemplo():
    catalogo = Catalogo.cargar(EJEMPLOS / "apps.yaml")
    assert set(catalogo.ambito("portal-firma")) == {"portal-firma", "servicio-documentos"}
    assert set(catalogo.ambito("servicio-contratos")) == {"servicio-contratos"}
    assert catalogo.obtener("servicio-documentos").repositorio.is_absolute()
    with pytest.raises(AppDesconocida):
        catalogo.obtener("no-existe")


def test_catalogo_rechaza_referencias_rotas(tmp_path: Path):
    archivo = tmp_path / "apps.yaml"
    archivo.write_text("apps:\n  - nombre: a\n    relacionadas: [b]\n", encoding="utf-8")
    with pytest.raises(ValueError, match="no existen"):
        Catalogo.cargar(archivo)
    archivo.write_text("apps:\n  - nombre: a\n    permiso_de_escritura: true\n", encoding="utf-8")
    with pytest.raises(ValueError):
        Catalogo.cargar(archivo)


def test_los_casos_de_ejemplo_cumplen_las_metas():
    resultados = [ejecutar_caso(ruta, caso) for ruta, caso in cargar_casos(CASOS)]
    assert len(resultados) == 2
    for r in resultados:
        assert r.estado == "diagnosticada" and r.acierto and r.trazable and r.senales_ok, r.detalle
    resumen = resumir(resultados)
    assert resumen["acierto"] == 1.0 and resumen["trazabilidad"] == 1.0 and resumen["cumple_metas"]


def test_un_diagnostico_equivocado_no_cuenta_como_acierto(tmp_path: Path):
    ruta, caso = cargar_casos(CASOS)[0]
    caso["guion"][-1]["entregar"]["causa_probable"] = "El token de seguridad caducó antes de la descarga."
    caso["guion"][-1]["entregar"]["accion_correctiva"] = "Renovar el token."
    resultado = ejecutar_caso(ruta, caso)
    assert resultado.estado == "diagnosticada" and not resultado.acierto and resultado.trazable


def test_linea_de_comandos(capsys):
    assert main([str(CASOS)]) == 0
    salida = capsys.readouterr().out
    assert "CUMPLE las metas" in salida and "01-ruta-inexistente-404" in salida
    assert main([str(CASOS / "no-existe")]) == 2
