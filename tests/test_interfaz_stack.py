"""La sección «Stack técnico» de la interfaz describe el código: si el código cambia y la sección no, estas pruebas fallan.

Los datos de la sección viven en js/vistas/stack/datos.js. Aquí se leen como texto (no hay Node en las pruebas) y se
comparan con las tablas de SQLAlchemy, los estados, las dependencias de pyproject.toml, las rutas de la API y los
valores por omisión de los ajustes. Ninguna prueba instancia `Ajustes` ni lee `.env`.
"""

import re
import tomllib
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from agente_diagnostico.almacenamiento.tablas import Base
from agente_diagnostico.api import crear_app
from agente_diagnostico.api.app import CARPETA_INTERFAZ
from agente_diagnostico.config import Ajustes
from agente_diagnostico.modelos import EstadoIncidencia

DATOS = CARPETA_INTERFAZ / "js" / "vistas" / "stack" / "datos.js"
RAIZ = Path(__file__).resolve().parent.parent


@pytest.fixture(scope="module")
def js() -> str:
    return DATOS.read_text(encoding="utf-8")


def _bloque(js: str, nombre: str) -> str:
    """El texto de `export const NOMBRE = ...;` hasta el cierre de su lista u objeto."""
    inicio = js.index(f"export const {nombre} =")
    siguiente = js.find("\nexport const ", inicio + 1)
    return js[inicio : siguiente if siguiente != -1 else len(js)]


def _normalizar(nombre: str) -> str:
    return re.sub(r"[-_.]+", "-", nombre).lower()


def test_los_archivos_de_la_seccion_existen():
    carpeta = CARPETA_INTERFAZ / "js" / "vistas"
    for ruta in (
        carpeta / "stack.js",
        carpeta / "stack" / "datos.js",
        carpeta / "stack" / "diagramas.js",
        carpeta / "stack" / "svg.js",
        CARPETA_INTERFAZ / "css" / "stack.css",
    ):
        assert ruta.is_file(), ruta.name


def test_la_seccion_esta_en_el_menu_y_en_las_rutas():
    indice = (CARPETA_INTERFAZ / "index.html").read_text(encoding="utf-8")
    assert 'href="#/stack"' in indice and 'data-seccion="stack"' in indice
    assert 'href="css/stack.css"' in indice
    aplicacion = (CARPETA_INTERFAZ / "js" / "app.js").read_text(encoding="utf-8")
    assert "vistas/stack.js" in aplicacion and "clave: 'stack'" in aplicacion


def test_la_interfaz_sirve_los_archivos_de_la_seccion():
    cliente = TestClient(crear_app(_deps()))
    for ruta in (
        "js/vistas/stack.js",
        "js/vistas/stack/datos.js",
        "js/vistas/stack/diagramas.js",
        "css/stack.css",
    ):
        assert cliente.get(f"/ui/{ruta}").status_code == 200, ruta


def _deps():
    from agente_diagnostico.fabrica import construir  # noqa: PLC0415
    from tests.conftest import crear_ajustes  # noqa: PLC0415  (importación diferida: es una utilidad de pruebas)

    return construir(crear_ajustes(proveedor="ninguno"))


def test_las_tablas_y_columnas_coinciden_con_la_base(js):
    bloque = _bloque(js, "TABLAS")
    en_js: dict[str, list[str]] = {}
    for parte in re.split(r"\n  \{\n    nombre: ", bloque)[1:]:
        nombre = re.match(r"'([a-z_]+)'", parte).group(1)
        columnas = re.findall(r"\{ n: '([a-z_]+)'", parte)
        en_js[nombre] = columnas
    en_codigo = {nombre: [c.name for c in tabla.columns] for nombre, tabla in Base.metadata.tables.items()}
    assert set(en_js) == set(en_codigo)
    for nombre, columnas in en_codigo.items():
        assert en_js[nombre] == columnas, nombre


def test_las_marcas_de_llave_primaria_coinciden_con_la_base(js):
    bloque = _bloque(js, "TABLAS")
    for parte in re.split(r"\n  \{\n    nombre: ", bloque)[1:]:
        nombre = re.match(r"'([a-z_]+)'", parte).group(1)
        marcadas = {
            m[0]
            for m in re.findall(r"\{ n: '([a-z_]+)', t: '[^']*', f: \[([^\]]*)\]", parte)
            if "'pk'" in m[1]
        }
        reales = {c.name for c in Base.metadata.tables[nombre].primary_key.columns}
        assert marcadas == reales, nombre


def test_las_relaciones_apuntan_a_tablas_que_existen(js):
    hijas = set(re.findall(r"hija: '([a-z_]+)'", _bloque(js, "RELACIONES")))
    assert hijas == set(Base.metadata.tables) - {"agente_incidencias"}


def test_los_estados_son_los_del_codigo(js):
    codigo = {e.value for e in EstadoIncidencia}
    formato = (CARPETA_INTERFAZ / "js" / "formato.js").read_text(encoding="utf-8")
    assert set(re.findall(r"^  ([a-z_]+): \{ texto:", formato, re.M)) == codigo
    destinos = set(re.findall(r"a: '([a-z_]+)'", _bloque(js, "TRANSICIONES")))
    assert destinos == codigo - {"recibida", "en_proceso"}


def test_las_dependencias_coinciden_con_pyproject(js):
    proyecto = tomllib.loads((RAIZ / "pyproject.toml").read_text(encoding="utf-8"))["project"]
    esperadas: dict[tuple[str, str], str] = {}

    def anotar(grupo: str, requisitos: list[str]) -> None:
        for requisito in requisitos:
            nombre = re.split(r"[<>=!~\[ ]", requisito, maxsplit=1)[0]
            esperadas[(grupo, _normalizar(nombre))] = requisito

    anotar("nucleo", proyecto["dependencies"])
    for grupo, requisitos in proyecto["optional-dependencies"].items():
        anotar(grupo, requisitos)

    en_js = {
        (grupo, _normalizar(re.sub(r"\[.*\]", "", paquete))): version
        for paquete, version, grupo in re.findall(
            r"\{ paquete: '([^']+)', version: '([^']*)', grupo: '([a-z0-9]+)'", _bloque(js, "DEPENDENCIAS")
        )
    }
    assert set(en_js) == set(esperadas)
    for clave, requisito in esperadas.items():
        minimo = re.search(r"(>=|==|~=|>|<=|<)\s*[\d.]+", requisito)
        assert en_js[clave] == (minimo.group(0).replace(" ", "") if minimo else ""), clave


def test_los_comandos_son_los_de_pyproject(js):
    scripts = tomllib.loads((RAIZ / "pyproject.toml").read_text(encoding="utf-8"))["project"].get(
        "scripts", {}
    )
    en_js = set(re.findall(r"nombre: '(agente-[a-z-]+)'", _bloque(js, "COMANDOS")))
    assert en_js == set(scripts)


def test_los_endpoints_son_los_de_la_api(js):
    rutas = crear_app(_deps()).openapi()["paths"]
    reales = {(metodo.upper(), ruta) for ruta, ops in rutas.items() for metodo in ops}
    en_js = set(re.findall(r"metodo: '([A-Z]+)', ruta: '([^']+)'", _bloque(js, "ENDPOINTS")))
    assert en_js == reales


def test_los_ajustes_documentados_existen_y_su_valor_es_el_del_codigo(js):
    campos = Ajustes.model_fields
    for nombre, defecto in re.findall(
        r"nombre: 'AGENTE_([A-Z_]+)', defecto: '([^']*)'", _bloque(js, "AJUSTES")
    ):
        assert nombre.lower() in campos, nombre
        valor = campos[nombre.lower()].default
        esperado = (
            str(valor).lower()
            if isinstance(valor, bool)
            else f"{valor:g}"
            if isinstance(valor, float)
            else str(valor).replace("\\", "/")
        )
        assert defecto == esperado, nombre


def test_los_secretos_son_los_del_ejemplo_de_kubernetes(js):
    manifiesto = (RAIZ / "despliegue" / "k8s" / "03-secretos.ejemplo.yaml").read_text(encoding="utf-8")
    en_manifiesto = set(re.findall(r"^\s+([A-Z][A-Z0-9_]+):", manifiesto, re.M))
    en_js = set(re.findall(r"'([A-Z][A-Z0-9_]+)'", _bloque(js, "SECRETOS")))
    assert en_js == en_manifiesto


def test_las_herramientas_son_las_registradas(js):
    cliente = TestClient(crear_app(_deps()))
    herramientas = cliente.get("/salud").json()["herramientas"]
    nombres = {h["nombre"] if isinstance(h, dict) else h for h in herramientas}
    en_js = set(re.findall(r"nombre: '([a-z_]+)', fuente:", _bloque(js, "HERRAMIENTAS")))
    assert en_js <= nombres
    assert nombres - en_js <= {"entregar_diagnostico"}


def test_los_campos_del_catalogo_son_los_del_modelo(js):
    from agente_diagnostico.catalogo import AppCatalogo  # noqa: PLC0415

    en_js = re.findall(r"\{ campo: '([a-z_]+)'", _bloque(js, "CAMPOS_DEL_CATALOGO"))
    assert en_js == list(AppCatalogo.model_fields)


def test_la_seccion_no_lleva_datos_reales_ni_direcciones(js):
    # Regla 4 del proyecto: nada de nombres de sistemas, direcciones ni cuentas.
    assert not re.search(r"\b\d{1,3}(?:\.\d{1,3}){3}\b", js)
    assert not re.search(r"https?://", js)
    assert not re.search(r"[\w.]+@[\w.]+\.[a-z]{2,}", js)
