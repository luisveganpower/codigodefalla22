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


@pytest.mark.parametrize("valor", ['""', '"   "'], ids=["vacio", "espacios"])
def test_catalogo_repositorio_en_blanco_es_no_declarado(tmp_path: Path, valor: str):
    # Como ruta, el blanco se resolvería a la carpeta del propio catálogo y el agente la leería como código.
    archivo = tmp_path / "apps.yaml"
    archivo.write_text(f"apps:\n  - nombre: a\n    repositorio: {valor}\n", encoding="utf-8")
    assert Catalogo.cargar(archivo).obtener("a").repositorio is None


CATALOGO_CON_ORIGEN = """\
apps:
  - nombre: svc
    repositorio: repos/svc
    origen_codigo:
      tipo: svn
      url: https://svn.ejemplo.test/repositorio/svc/branches/mantenimiento-1
      revision: 1234
      ruta: /backend/
      excluir: ["instantclient_*", " "]
    revision_por_imagen:
      "1.4.2": 1234
      "1.4.3": r1300
  - nombre: portal
    tipo: frontend
    repositorio: repos/portal
    origen_codigo:
      tipo: git
      url: git@git.ejemplo.test:grupo/portal.git
      revision: mantenimiento/1.4
"""


def test_catalogo_con_origen_del_codigo(tmp_path: Path):
    archivo = tmp_path / "apps.yaml"
    archivo.write_text(CATALOGO_CON_ORIGEN, encoding="utf-8")
    catalogo = Catalogo.cargar(archivo)
    svc = catalogo.obtener("svc")
    assert svc.origen_codigo is not None
    assert (svc.origen_codigo.revision, svc.origen_codigo.ruta) == ("1234", "backend")
    assert svc.origen_codigo.excluir == ["instantclient_*"]
    assert svc.revision_por_imagen == {"1.4.2": "1234", "1.4.3": "r1300"}
    portal = catalogo.obtener("portal")
    assert portal.origen_codigo is not None and portal.origen_codigo.revision == "mantenimiento/1.4"
    assert portal.revision_por_imagen == {}
    # El catálogo de ejemplo no declara ninguno de los dos campos y sigue cargando.
    assert all(
        a.origen_codigo is None and not a.revision_por_imagen
        for a in Catalogo.cargar(EJEMPLOS / "apps.yaml").apps
    )


def test_la_plantilla_del_catalogo_es_valida():
    # La plantilla documenta los campos con valores ficticios: debe cumplir las mismas reglas.
    app = Catalogo.cargar(RAIZ / "config" / "apps.plantilla.yaml").apps[0]
    assert app.origen_codigo is not None and app.origen_codigo.ruta == "backend"
    assert app.revision_por_imagen == {"1.4.2": "1234"}


@pytest.mark.parametrize(
    ("campos", "mensaje"),
    [
        pytest.param(
            "origen_codigo: {tipo: svn, url: 'https://usuario:clave@svn.ejemplo.test/repositorio'}",
            "no puede llevar usuario ni contraseña",
            id="credenciales",
        ),
        pytest.param(
            "origen_codigo: {tipo: svn, url: 'https://svn.ejemplo.test/repositorio', revision: rama}",
            "en svn la revisión es HEAD o un número",
            id="revision-svn",
        ),
        pytest.param(
            "origen_codigo: {tipo: git, url: 'https://git.ejemplo.test/a.git', revision: 'a..b'}",
            "en git la revisión es una rama",
            id="revision-git",
        ),
        pytest.param(
            "origen_codigo: {tipo: svn, url: 'https://svn.ejemplo.test/repositorio', ruta: 'C:/codigo'}",
            "debe ser una subcarpeta",
            id="ruta-absoluta",
        ),
        pytest.param(
            "origen_codigo: {tipo: svn, url: 'https://svn.ejemplo.test/repositorio@1234'}",
            "la revisión va en el campo revision",
            id="revision-en-la-url",
        ),
        pytest.param("revision_por_imagen: {1.10: '1234'}", "debe ir entre comillas", id="etiqueta-numero"),
        pytest.param("revision_por_imagen: {'1.4.2': ''}", "no tiene revisión", id="revision-vacia"),
        # Un servidor o un usuario que empieza con «-» llegaría a ssh como una opción.
        pytest.param(
            "origen_codigo: {tipo: git, url: 'ssh://-oProxyCommand=calc/grupo/app.git'}",
            "el servidor de la dirección no es válido",
            id="servidor-ssh-como-opcion",
        ),
        pytest.param(
            "origen_codigo: {tipo: svn, url: 'svn+ssh://-oProxyCommand=calc%20x/repositorio'}",
            "el servidor de la dirección no es válido",
            id="servidor-svn-ssh-como-opcion",
        ),
        pytest.param(
            "origen_codigo: {tipo: svn, url: 'svn+ssh://%2DoProxyCommand=calc/repositorio'}",
            "el servidor de la dirección no es válido",
            id="servidor-con-guion-codificado",
        ),
        pytest.param(
            "origen_codigo: {tipo: git, url: 'ssh://-oProxyCommand=calc@git.ejemplo.test/grupo/app.git'}",
            "el usuario de la dirección no es válido",
            id="usuario-ssh-como-opcion",
        ),
        pytest.param(
            "origen_codigo: {tipo: svn, url: 'svn+ssh://-oProxyCommand=calc@svn.ejemplo.test/repositorio'}",
            "el usuario de la dirección no es válido",
            id="usuario-svn-ssh-como-opcion",
        ),
        pytest.param(
            "origen_codigo: {tipo: git, url: '-oProxyCommand@git.ejemplo.test:grupo/app.git'}",
            "no es una dirección de git válida",
            id="forma-corta-con-usuario-como-opcion",
        ),
        pytest.param(
            "origen_codigo: {tipo: git, url: 'git.ejemplo.test:-grupo/app.git'}",
            "no es una dirección de git válida",
            id="forma-corta-con-ruta-como-opcion",
        ),
        # Una ruta de Windows no es la forma corta de git por ssh: el servidor tendría una sola letra.
        pytest.param(
            "origen_codigo: {tipo: git, url: 'C:/repositorios/app.git'}",
            "no es una dirección de git válida",
            id="ruta-de-windows",
        ),
        # revision_por_imagen: solo revisiones que se pueden comparar con el .revision de la copia.
        pytest.param(
            "origen_codigo: {tipo: git, url: 'https://git.ejemplo.test/a.git'}\n"
            "    revision_por_imagen: {'1.0': v1.0}",
            "en git es el commit",
            id="etiqueta-de-git-por-imagen",
        ),
        pytest.param(
            "origen_codigo: {tipo: git, url: 'https://git.ejemplo.test/a.git'}\n"
            "    revision_por_imagen: {'1.0': 1234}",
            "en git es el commit",
            id="numero-con-origen-git",
        ),
        pytest.param(
            "origen_codigo: {tipo: svn, url: 'https://svn.ejemplo.test/repositorio'}\n"
            "    revision_por_imagen: {'1.0': HEAD}",
            "en svn es el número de revisión",
            id="head-de-svn-por-imagen",
        ),
        pytest.param(
            "origen_codigo: {tipo: svn, url: 'https://svn.ejemplo.test/repositorio'}\n"
            "    revision_por_imagen: {'1.0': a1b2c3d4e5f6}",
            "en svn es el número de revisión",
            id="commit-con-origen-svn",
        ),
        pytest.param(
            "revision_por_imagen: {'1.0': main}", "un commit de git de 7 caracteres", id="rama-sin-origen"
        ),
    ],
)
def test_catalogo_rechaza_origenes_invalidos(tmp_path: Path, campos: str, mensaje: str):
    archivo = tmp_path / "apps.yaml"
    archivo.write_text(f"apps:\n  - nombre: a\n    repositorio: repos/a\n    {campos}\n", encoding="utf-8")
    with pytest.raises(ValueError, match=mensaje):
        Catalogo.cargar(archivo)


@pytest.mark.parametrize(
    "url",
    [
        "ssh://git@git.ejemplo.test:2222/grupo/app.git",
        "git@git.ejemplo.test:grupo/app.git",
        "git@git.ejemplo.test:/srv/git/app.git",  # forma corta con ruta absoluta, que git también acepta
        "git.ejemplo.test:/srv/git/app.git",
        "ssh://usuario.svn@[::1]/grupo/app.git",
        "https://10.1.2.3/grupo/app.git",
        "file:///C:/repositorios/app.git",
    ],
)
def test_catalogo_acepta_direcciones_de_git_validas(tmp_path: Path, url: str):
    archivo = tmp_path / "apps.yaml"
    archivo.write_text(
        f"apps:\n  - nombre: a\n    repositorio: repos/a\n    origen_codigo: {{tipo: git, url: '{url}'}}\n"
        f"    revision_por_imagen: {{'1.0': a1b2c3d, '1.1': {'a1b2c3d4' * 5}}}\n",
        encoding="utf-8",
    )
    app = Catalogo.cargar(archivo).obtener("a")
    assert app.origen_codigo is not None and app.origen_codigo.url == url
    assert app.revision_por_imagen == {"1.0": "a1b2c3d", "1.1": "a1b2c3d4" * 5}


@pytest.mark.parametrize("head", ["HEAD", "head", " Head "])
def test_head_en_git_es_la_rama_por_omision(tmp_path: Path, head: str):
    # git clone --branch HEAD falla; sin revisión, git trae la rama por omisión, que es lo que pide HEAD.
    archivo = tmp_path / "apps.yaml"
    archivo.write_text(
        "apps:\n  - nombre: a\n    repositorio: repos/a\n"
        f"    origen_codigo: {{tipo: git, url: 'https://git.ejemplo.test/a.git', revision: '{head}'}}\n"
        "  - nombre: b\n    repositorio: repos/b\n"
        f"    origen_codigo: {{tipo: svn, url: 'https://svn.ejemplo.test/b', revision: '{head}'}}\n",
        encoding="utf-8",
    )
    catalogo = Catalogo.cargar(archivo)
    assert catalogo.obtener("a").origen_codigo.revision is None
    assert catalogo.obtener("b").origen_codigo.revision == "HEAD"  # en svn, HEAD sí se pasa tal cual


def test_origen_codigo_necesita_repositorio(tmp_path: Path):
    archivo = tmp_path / "apps.yaml"
    archivo.write_text(
        "apps:\n  - nombre: a\n    origen_codigo: {tipo: git, url: 'https://git.ejemplo.test/a.git'}\n",
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="origen_codigo necesita repositorio"):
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
