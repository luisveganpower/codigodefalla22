import os
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest

from agente_diagnostico.conectores.base import ErrorConector
from agente_diagnostico.conectores.repositorio import (
    AnalizadorRepositorio,
    leer_revision,
    normalizar_ruta,
    revision_corresponde,
    revisiones_comparables,
)
from tests.conftest import EJEMPLOS, crear_enlace_a_carpeta

LLAMADAS_FICTICIAS = """\
const API_LEGADO = '/legado/api';

export class ClienteFicticio {
  private base = environment.apiUrl + '/svc';

  constructor(private http: HttpClient, private form: FormGroup) {}

  actualizar(doc: Documento) {
    return this.http
      .request('PUT', `${this.base}/documentos/${doc.id}`, { body: doc });
  }

  // this.http.delete('/comentado/no/cuenta')
  /* fetch('/tampoco/cuenta') */
  fetch(url: string): Promise<Response> {
    return window.fetch(url);
  }

  campo() {
    const params = new HttpParams();
    return this.form.get('nombre') ?? params.get('id');
  }
}

export async function salud() {
  const r = await fetch('/api/salud', { method: 'HEAD' });
  await axios.delete(`${API_LEGADO}/items/${r.status}`);
  axios({ url: API_LEGADO + '/configuracion', method: 'post' });
  $.ajax({ url: API_LEGADO + '/viejo', type: 'POST' });
  return mapa.get('x');
}
"""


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


def test_no_entra_a_uniones_ni_enlaces_a_carpetas(tmp_path: Path):
    # Una unión de Windows la crea cualquier usuario y os.walk sí entra en ella: el analizador no.
    fuera = tmp_path / "fuera"
    fuera.mkdir()
    (fuera / "secreto.py").write_text("def secreto(): return 'no debe verse'\n", encoding="utf-8")
    raiz = tmp_path / "repo"
    raiz.mkdir()
    crear_enlace_a_carpeta(raiz / "enlazada", fuera)
    (raiz / "bien.py").write_text("def visible(): return 1\n", encoding="utf-8")
    a = AnalizadorRepositorio(raiz)
    assert a.localizar_funcion(nombre="secreto") == []
    assert [u.nombre for u in a.localizar_funcion(nombre="visible")] == ["visible"]


def test_repositorio_inexistente():
    with pytest.raises(FileNotFoundError):
        AnalizadorRepositorio(Path("/no/existe"))


def crear_copia(carpeta: Path, ruta: str, revision: str) -> Path:
    """Una copia del código como la deja agente-sincronizar: un backend con una ruta y su .revision."""
    carpeta.mkdir()
    (carpeta / "main.py").write_text(
        f"from fastapi import FastAPI\napp = FastAPI()\n@app.get('{ruta}')\ndef ruta(): ...\n",
        encoding="utf-8",
    )
    (carpeta / ".revision").write_text(f"tipo: svn\nrevision: {revision}\n", encoding="utf-8")
    return carpeta


def test_el_analizador_sabe_si_la_copia_cambio(tmp_path: Path):
    copia = crear_copia(tmp_path / "copia", "/vieja", "100")
    analizador = AnalizadorRepositorio(copia)
    assert analizador.vigente(copia) and analizador.revision() == {"tipo": "svn", "revision": "100"}
    assert not analizador.vigente(tmp_path)  # el catálogo ya apunta a otra carpeta

    # Se vuelve a sincronizar: agente-sincronizar reemplaza la carpeta completa.
    nueva = crear_copia(tmp_path / "nueva", "/nueva", "200")
    os.replace(copia, tmp_path / "anterior")
    os.replace(nueva, copia)
    assert not analizador.vigente(copia)
    # La revisión es la de la copia que se leyó al crearlo; el índice no mezcla las dos copias.
    assert analizador.revision() == {"tipo": "svn", "revision": "100"}
    with pytest.raises(ErrorConector, match="cambió mientras se leía"):
        analizador.rutas()
    otro = AnalizadorRepositorio(copia)
    assert otro.revision() == {"tipo": "svn", "revision": "200"}
    assert [r.ruta for r in otro.rutas()] == ["/nueva"]

    # Basta con que cambie el .revision.
    (copia / ".revision").write_text("tipo: svn\nrevision: 201\n", encoding="utf-8")
    assert not otro.vigente(copia)


def test_falta_un_tramo_intermedio():
    # La petición omite "/documentos": la ruta real termina igual.
    r = analizador("servicio-documentos").buscar_endpoint("GET", "/svc-docs/recursos/publico/detalles")
    assert not r.exactas and not r.hijas
    assert [x.funcion for x in r.mismo_final][0] == "detalles_publico"


def test_llamadas_http_de_cada_cliente(tmp_path: Path):
    (tmp_path / "cliente.ts").write_text(LLAMADAS_FICTICIAS, encoding="utf-8")
    llamadas, total = AnalizadorRepositorio(tmp_path).llamadas_http(max_resultados=10)
    assert [(x.cliente, x.metodo, x.ruta) for x in llamadas] == [
        ("this.http.request", "PUT", "/svc/documentos/{id}"),
        ("window.fetch", "GET", None),  # la dirección llega como parámetro: no se puede deducir
        ("fetch", "HEAD", "/api/salud"),
        ("axios.delete", "DELETE", "/legado/api/items/{status}"),
        ("axios", "POST", "/legado/api/configuracion"),
        ("$.ajax", "POST", "/legado/api/viejo"),
    ]
    assert total == 6  # ni lo comentado, ni la declaración de fetch, ni form.get, params.get o mapa.get
    put = llamadas[0]
    assert (put.funcion, put.linea) == ("actualizar", 9)
    assert put.direccion == "${environment.apiUrl}/svc/documentos/${doc.id}"
    assert put.definiciones == ((4, "private base = environment.apiUrl + '/svc';"),)
    assert put.fragmento.splitlines()[0].endswith("return this.http")  # la llamada ocupa dos líneas
    assert [x.funcion for x in llamadas[2:]] == ["salud"] * 4


def test_llamadas_http_por_direccion_y_por_funcion(tmp_path: Path):
    (tmp_path / "cliente.ts").write_text(LLAMADAS_FICTICIAS, encoding="utf-8")
    analizador = AnalizadorRepositorio(tmp_path)
    # Una dirección real, con valores concretos, encuentra la llamada que la arma aunque falte la base.
    encontradas, total = analizador.llamadas_http(contiene="https://servidor.ejemplo.test/svc/documentos/77")
    assert total == 1 and encontradas[0].metodo == "PUT"
    assert analizador.llamadas_http(contiene="/legado/api/items/5")[1] == 1
    assert analizador.llamadas_http(nombre="salud")[1] == 4
    assert analizador.llamadas_http(nombre="salud", contiene="viejo")[0][0].cliente == "$.ajax"
    assert analizador.llamadas_http(contiene="/otra/cosa")[1] == 0


OPCIONES_FICTICIAS = """\
const OPCIONES_POST = { method: 'POST', headers: { 'Content-Type': 'application/json' } };

export function guardar(doc) {
  return fetch('/svc-docs/documentos', OPCIONES_POST);
}

export function borrar(id, opciones) {
  return fetch(`/svc-docs/documentos/${id}`, opciones);
}

export function copiar(base) {
  return fetch('/svc-docs/copias', { ...base });
}

export function enviar(config) {
  return axios('/svc-docs/envios', config);
}
"""


def test_el_metodo_de_unas_opciones_que_no_se_pueden_leer_no_se_adivina(tmp_path: Path):
    # Unas opciones en una constante del archivo se leen; en un parámetro o copiadas de otro objeto, no se sabe
    # si llevan method: no se dice GET, porque llevaría a concluir algo falso ante un 405.
    (tmp_path / "api.js").write_text(OPCIONES_FICTICIAS, encoding="utf-8")
    llamadas, total = AnalizadorRepositorio(tmp_path).llamadas_http(max_resultados=10)
    assert total == 4
    assert [(x.funcion, x.metodo, x.ruta) for x in llamadas] == [
        ("guardar", "POST", "/svc-docs/documentos"),
        ("borrar", "?", "/svc-docs/documentos/{id}"),
        ("copiar", "?", "/svc-docs/copias"),
        ("enviar", "?", "/svc-docs/envios"),
    ]
    assert llamadas[0].definiciones[0][0] == 1  # de dónde salió el método


def test_llamadas_http_en_componentes_tsx_jsx_y_vue(tmp_path: Path):
    (tmp_path / "src").mkdir()
    (tmp_path / "src" / "Documentos.tsx").write_text(
        "export function Documentos() {\n"
        "  useEffect(() => { axios.get('/svc-docs/documentos'); }, []);\n"
        "  return <div>Documentos</div>;\n"
        "}\n",
        encoding="utf-8",
    )
    (tmp_path / "src" / "Lista.jsx").write_text(
        "export function Lista() {\n  return fetch('/svc-docs/lista');\n}\n", encoding="utf-8"
    )
    (tmp_path / "src" / "Panel.vue").write_text(
        "<template>\n"
        "  <button @click=\"cargar\">fetch('/no/es/codigo')</button>\n"
        "</template>\n"
        "<script>\n"
        "export default {\n"
        "  methods: {\n"
        "    cargar() {\n"
        "      return axios.post('/svc-docs/panel', {});\n"
        "    }\n"
        "  }\n"
        "}\n"
        "</script>\n",
        encoding="utf-8",
    )
    (tmp_path / "src" / "Documentos.test.tsx").write_text("fetch('/de/la/prueba');\n", encoding="utf-8")
    llamadas, total = AnalizadorRepositorio(tmp_path).llamadas_http(max_resultados=10)
    assert total == 3  # ni la plantilla de Vue ni las pruebas cuentan
    assert {(x.archivo, x.linea, x.metodo, x.ruta) for x in llamadas} == {
        ("src/Documentos.tsx", 2, "GET", "/svc-docs/documentos"),
        ("src/Lista.jsx", 2, "GET", "/svc-docs/lista"),
        ("src/Panel.vue", 8, "POST", "/svc-docs/panel"),
    }


CRUD_GENERICO = """\
export class CrudService<T> {
  constructor(private http: HttpClient, private url: string) {}

  porId(id: string): Observable<T> {
    return this.http.get<T>(`${this.url}/${id}`);
  }

  borrar(id: string): Observable<void> {
    return this.http.delete<void>(`${this.url}/${id}`);
  }
}
"""
FIRMAS = """\
export class FirmasService {
  private base = environment.apiUrl + '/svc-docs';

  constructor(private http: HttpClient) {}

  accion(id: string, accion: string): Observable<void> {
    return this.http.post<void>(`${this.base}/documentos/${id}/${accion}`, {});
  }

  firmar(id: string): Observable<void> {
    return this.http.post<void>(`${this.base}/documentos/${id}/firmar`, {});
  }
}
"""


def test_una_llamada_sin_tramos_conocidos_no_coincide_con_cualquier_direccion(tmp_path: Path):
    # `${this.url}/${id}` arma «/{id}»: coincidiría con cualquier dirección. Solo cuentan las llamadas con algún
    # tramo conocido, y van primero las que coinciden en más tramos.
    (tmp_path / "a-crud.service.ts").write_text(CRUD_GENERICO, encoding="utf-8")
    (tmp_path / "b-firmas.service.ts").write_text(FIRMAS, encoding="utf-8")
    analizador = AnalizadorRepositorio(tmp_path)
    assert analizador.llamadas_http(
        contiene="https://servicios.ejemplo.test/svc-contratos/contratos/vigentes"
    ) == (
        [],
        0,
    )
    llamadas, total = analizador.llamadas_http(
        contiene="https://servicios.ejemplo.test/svc-docs/documentos/42/firmar", max_resultados=1
    )
    assert total == 2 and [(x.funcion, x.ruta) for x in llamadas] == [
        ("firmar", "/svc-docs/documentos/{id}/firmar")
    ]
    # Sin la dirección, las genéricas sí se listan.
    assert analizador.llamadas_http(max_resultados=10)[1] == 4


def test_lee_el_archivo_revision(tmp_path: Path):
    assert leer_revision(tmp_path) is None
    (tmp_path / ".revision").write_text(
        "# comentario\ntipo: svn\nurl: https://svn.ejemplo.test/repositorio\nRevision: 1234\nsin dos puntos\n",
        encoding="utf-8",
    )
    assert leer_revision(tmp_path) == {
        "tipo": "svn",
        "url": "https://svn.ejemplo.test/repositorio",
        "revision": "1234",
    }
    assert AnalizadorRepositorio(tmp_path).revision() == leer_revision(tmp_path)
    (tmp_path / ".revision").write_text("x" * 5000, encoding="utf-8")
    assert leer_revision(tmp_path) is None  # un archivo grande no es un .revision


COMMIT = "a1b2c3d4e5f60718293a4b5c6d7e8f9012345678"


@pytest.mark.parametrize(
    ("esperada", "revision", "exportada", "tipo", "corresponde"),
    [
        pytest.param("1234", "1234", None, None, True, id="svn-igual"),
        pytest.param("r1300", "1234", "1350", "svn", True, id="svn-en-el-rango"),
        pytest.param("1200", "1234", "1350", "svn", False, id="svn-anterior-al-cambio"),
        pytest.param("1400", "1234", "1350", "svn", None, id="svn-posterior-a-la-copia"),
        pytest.param("a1b2c3d", COMMIT, None, "git", True, id="git-abreviado"),
        pytest.param("a1b2c3e", COMMIT, None, "git", False, id="git-otro"),
        pytest.param("1234567", "1234567", None, "git", True, id="git-abreviado-solo-con-digitos"),
        # Lo que no se puede comparar no es «distinto»: queda sin verificar (None).
        pytest.param("a1b2c3", COMMIT, None, "git", None, id="git-muy-corto"),
        pytest.param("v1.0", COMMIT, None, "git", None, id="etiqueta-de-git"),
        pytest.param("main", COMMIT, None, "git", None, id="rama-de-git"),
        pytest.param("HEAD", "1234", "1350", "svn", None, id="head-de-svn"),
        pytest.param("1.4.2", "1234", None, "svn", None, id="version-en-svn"),
        pytest.param("1234", COMMIT, None, "git", None, id="numero-contra-commit"),
        pytest.param(COMMIT, "1234", None, "svn", None, id="commit-contra-numero"),
    ],
)
def test_revision_corresponde(
    esperada: str, revision: str, exportada: str | None, tipo: str | None, corresponde: bool | None
):
    assert revision_corresponde(esperada, revision, exportada, tipo) is corresponde
    assert revisiones_comparables(esperada, revision, tipo) is (corresponde is not None or esperada == "1400")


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
