import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest

from agente_diagnostico.conectores.repositorio import AnalizadorRepositorio, normalizar_ruta
from tests.conftest import EJEMPLOS


def analizador(app: str) -> AnalizadorRepositorio:
    return AnalizadorRepositorio(EJEMPLOS / "repos" / app)


def test_normaliza_rutas_y_urls():
    assert normalizar_ruta("https://host.test/svc-docs/documentos/?a=1#x") == "/svc-docs/documentos"
    assert normalizar_ruta("https://[HOST_INTERNO]/a//b?x=1") == "/a/b"
    assert normalizar_ruta("svc/x/") == "/svc/x"
    assert normalizar_ruta("https://host.test") == "/"


def test_resuelve_prefijos_hasta_la_aplicacion():
    rutas = analizador("servicio-documentos").rutas()
    assert {(r.metodo, r.ruta) for r in rutas} == {
        ("GET", "/svc-docs/documentos/recursos/interno"),
        ("GET", "/svc-docs/documentos/recursos/publico"),
        ("GET", "/svc-docs/documentos/recursos/publico/detalles"),
        ("POST", "/svc-docs/documentos/recursos/publico"),
        ("GET", "/svc-docs/documentos/formato-carga"),
    }
    assert all(r.prefijos_resueltos for r in rutas)
    publica = next(r for r in rutas if r.funcion == "descargar_publico")
    assert publica.archivo == "backend/endpoints/documentos.py" and publica.linea > 1


def test_ruta_inexistente_muestra_las_que_cuelgan():
    r = analizador("servicio-documentos").buscar_endpoint(
        "GET", "https://[HOST_INTERNO]/svc-docs/documentos?id_documento=1&user=x"
    )
    assert r.ruta == "/svc-docs/documentos" and not r.exactas and not r.otro_metodo
    assert {x.ruta for x in r.hijas} >= {
        "/svc-docs/documentos/recursos/publico",
        "/svc-docs/documentos/recursos/interno",
    }


def test_ruta_existente_y_otro_metodo():
    a = analizador("servicio-documentos")
    existe = a.buscar_endpoint("GET", "/svc-docs/documentos/recursos/publico")
    assert [x.funcion for x in existe.exactas] == ["descargar_publico"]
    otro = a.buscar_endpoint("DELETE", "/svc-docs/documentos/recursos/publico")
    assert not otro.exactas and {x.metodo for x in otro.otro_metodo} == {"GET", "POST"}


def test_prefijo_extra_del_ingress():
    r = analizador("servicio-documentos").buscar_endpoint("GET", "/gateway/svc-docs/documentos/formato-carga")
    assert not r.exactas
    assert [(ruta.funcion, sobrante) for ruta, sobrante in r.por_sufijo] == [("formato_carga", "/gateway")]


def test_localiza_sql_en_python_por_texto():
    ubicaciones = analizador("servicio-contratos").localizar_funcion(contiene="fecha_publicacion_dof")
    assert len(ubicaciones) == 1
    u = ubicaciones[0]
    assert (u.archivo, u.nombre, u.lenguaje) == ("backend/db/crud_contratos.py", "listar_vigentes", "python")
    assert "FECHA_PUBLICACION_DOF" in u.fragmento and u.linea_coincidencia is not None


def test_localiza_por_nombre():
    ubicaciones = analizador("servicio-documentos").localizar_funcion(nombre="descargar_publico")
    assert [u.nombre for u in ubicaciones] == ["descargar_publico"]
    assert "@router.get('/recursos/publico')" in ubicaciones[0].fragmento  # incluye el decorador


def test_localiza_llamada_del_frontend():
    ubicaciones = analizador("portal-firma").localizar_funcion(contiene="?id_documento=")
    assert [(u.nombre, u.lenguaje) for u in ubicaciones] == [("descargarDocumento", "typescript")]
    assert "this.urlDocumentos" in ubicaciones[0].fragmento


def test_parametros_de_ruta_y_decorador_en_la_app(tmp_path: Path):
    (tmp_path / "main.py").write_text(
        "from fastapi import FastAPI, APIRouter\n"
        "app = FastAPI()\n"
        "router = APIRouter(prefix='/v1')\n"
        "@app.get('/salud')\n"
        "def salud(): ...\n"
        "@router.get('/items/{item_id}')\n"
        "def item(item_id: int): ...\n"
        "@router.api_route('/archivos/{ruta:path}', methods=['GET', 'HEAD'])\n"
        "def archivo(ruta: str): ...\n"
        "suelto = APIRouter()\n"
        "@suelto.get('/huerfano')\n"
        "def huerfano(): ...\n"
        "app.include_router(router, prefix='/api')\n",
        encoding="utf-8",
    )
    a = AnalizadorRepositorio(tmp_path)
    assert a.buscar_endpoint("GET", "/salud").exactas
    assert a.buscar_endpoint("GET", "/api/v1/items/42").exactas[0].funcion == "item"
    assert a.buscar_endpoint("HEAD", "/api/v1/archivos/a/b/c.pdf").exactas[0].funcion == "archivo"
    # Un router que nadie incluye queda con prefijo sin resolver y solo coincide por sufijo.
    huerfano = a.buscar_endpoint("GET", "/lo-que-sea/huerfano")
    assert not huerfano.exactas and huerfano.por_sufijo[0][0].funcion == "huerfano"


def test_no_sale_de_la_raiz(tmp_path: Path):
    fuera = tmp_path / "fuera"
    fuera.mkdir()
    (fuera / "secreto.py").write_text("def secreto(): return 'no debe verse'\n", encoding="utf-8")
    raiz = tmp_path / "repo"
    raiz.mkdir()
    try:
        (raiz / "enlace.py").symlink_to(fuera / "secreto.py")
    except OSError:  # Windows sin modo de desarrollador no permite crear enlaces simbólicos
        pytest.skip("este sistema no permite crear enlaces simbólicos")
    (raiz / "bien.py").write_text("def visible(): return 1\n", encoding="utf-8")
    a = AnalizadorRepositorio(raiz)
    assert a.localizar_funcion(nombre="secreto") == []
    assert [u.nombre for u in a.localizar_funcion(nombre="visible")] == ["visible"]


def test_repositorio_inexistente():
    with pytest.raises(FileNotFoundError):
        AnalizadorRepositorio(Path("/no/existe"))


def test_falta_un_tramo_intermedio():
    # La petición omite "/documentos": la ruta real termina igual.
    r = analizador("servicio-documentos").buscar_endpoint("GET", "/svc-docs/recursos/publico/detalles")
    assert not r.exactas and not r.hijas
    assert [x.funcion for x in r.mismo_final][0] == "detalles_publico"


def test_no_muestra_avisos_del_codigo_analizado(tmp_path: Path, recwarn):
    # El archivo analizado tiene una secuencia de escape inválida ('\\d'): Python avisa al analizarlo.
    (tmp_path / "raro.py").write_text("MALO = '\\d'\ndef f(): return 1\n", encoding="utf-8")
    assert [u.nombre for u in AnalizadorRepositorio(tmp_path).localizar_funcion(nombre="f")] == ["f"]
    assert not [w for w in recwarn.list if issubclass(w.category, SyntaxWarning)]


def test_prefijo_del_router_en_una_constante(tmp_path: Path):
    paquete = tmp_path / "app"
    paquete.mkdir()
    (paquete / "__init__.py").write_text("", encoding="utf-8")
    (paquete / "config.py").write_text('PREFIJO_DOCS = "/documentos"\n', encoding="utf-8")
    (paquete / "documentos.py").write_text(
        "from fastapi import APIRouter\n"
        "from app.config import PREFIJO_DOCS\n"
        "router = APIRouter(prefix=PREFIJO_DOCS)\n"
        "@router.get('/{id}')\n"
        "def obtener(id: int): ...\n",
        encoding="utf-8",
    )
    (paquete / "otros.py").write_text(
        "from fastapi import APIRouter\n"
        "router = APIRouter(prefix=calcular_prefijo())\n"
        "@router.get('/x')\n"
        "def x(): ...\n",
        encoding="utf-8",
    )
    (paquete / "main.py").write_text(
        "from fastapi import FastAPI\n"
        "from app import otros\n"
        "from app.documentos import router\n"
        "app = FastAPI()\n"
        "app.include_router(router, prefix='/api')\n"
        "app.include_router(otros.router, prefix='/api')\n",
        encoding="utf-8",
    )
    repo = AnalizadorRepositorio(tmp_path)
    resultado = repo.buscar_endpoint("GET", "/api/documentos/5")
    assert [(r.ruta, r.prefijos_resueltos) for r in resultado.exactas] == [("/api/documentos/{id}", True)]
    # Un prefijo que no se puede saber sin ejecutar el código nunca se da por coincidencia exacta.
    assert not repo.buscar_endpoint("GET", "/api/x").exactas


def test_indexacion_simultanea_es_segura(monkeypatch):
    original = AnalizadorRepositorio._indexar_modulo

    def lento(self, ruta):
        time.sleep(0.002)  # da tiempo a que otro hilo llegue a mitad de la indexación
        return original(self, ruta)

    monkeypatch.setattr(AnalizadorRepositorio, "_indexar_modulo", lento)
    compartido = analizador("servicio-documentos")
    with ThreadPoolExecutor(max_workers=8) as hilos:
        totales = list(hilos.map(lambda _: len(compartido.rutas()), range(8)))
    assert len(set(totales)) == 1 and totales[0] > 0
