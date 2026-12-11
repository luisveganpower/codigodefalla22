"""Pruebas de ``agente-sincronizar`` con repositorios temporales locales (``file:///``).

Ninguna usa red ni repositorios reales: los repositorios de svn y git se crean aquí, en carpetas temporales,
con archivos ficticios. Si svn o git no están instalados, las pruebas que los necesitan se omiten.
"""

from __future__ import annotations

import ast
import codecs
import os
import re
import shutil
import stat
import subprocess
import sys
import tempfile
from collections.abc import Iterator
from datetime import datetime
from pathlib import Path
from typing import Any

import pytest
import yaml

from agente_diagnostico import sincronizador
from agente_diagnostico.catalogo import AppCatalogo, OrigenCodigo
from agente_diagnostico.conectores.repositorio import leer_revision
from agente_diagnostico.sincronizador import (
    ErrorSincronizacion,
    Exclusiones,
    entorno_no_interactivo,
    es_secreto_de_kubernetes,
    main,
)
from tests.conftest import EJEMPLOS, RAIZ, crear_enlace_a_carpeta

HAY_GIT = shutil.which("git") is not None
HAY_SVN = shutil.which("svn") is not None and shutil.which("svnadmin") is not None
MOTIVO_SIN_GIT = "git no está instalado en este equipo"
MOTIVO_SIN_SVN = "svn y svnadmin no están instalados en este equipo: no se puede crear un repositorio local"

SECRETO_K8S = (
    "apiVersion: v1\nkind: Secret\nmetadata:\n  name: credenciales-ficticias\n"
    "stringData:\n  clave: valor-ficticio\n"
)
VARIOS_DOCUMENTOS = (
    "apiVersion: v1\nkind: ConfigMap\nmetadata:\n  name: ficticio\n---\n"
    'apiVersion: v1\nkind: "Secret"\nmetadata:\n  name: ficticio\n'
)
CONFIGMAP_K8S = "apiVersion: v1\nkind: ConfigMap\nmetadata:\n  name: ficticio\ndata:\n  modo: qa\n"
# kustomize genera el Secret desde aquí: los literals llevan los valores en claro y no dicen kind: Secret.
KUSTOMIZACION_CON_SECRETOS = (
    "resources:\n  - despliegue.yaml\nsecretGenerator:\n  - name: credenciales-ficticias\n"
    "    literals:\n      - clave=valor-ficticio\n"
)
# Un repositorio ficticio como el de la app piloto: el código en backend/ y, junto a él, manifiestos con
# Secrets y binarios de Oracle Instant Client que no deben llegar a la copia.
ARBOL: dict[str, str | bytes] = {
    "backend/app/main.py": "from fastapi import FastAPI\n\napp = FastAPI()\n",
    "backend/app/secretos_util.py": "def leer():\n    return 1\n",  # el nombre no basta para excluirlo
    "backend/k8s/despliegue.yaml": "apiVersion: apps/v1\nkind: Deployment\nmetadata:\n  name: ficticio\n",
    # Un manifiesto sin Secret en UTF-16, como lo deja «kubectl … > archivo» en Windows PowerShell 5.1: sí se copia.
    "backend/k8s/configmap-utf16.yaml": CONFIGMAP_K8S.encode("utf-16"),
    "backend/k8s/kustomization.yaml": KUSTOMIZACION_CON_SECRETOS,
    "backend/.env": "CLAVE=valor-ficticio\n",
    "backend/config/.env.qa": "CLAVE=valor-ficticio\n",
    "backend/config/.env-pruebas": "CLAVE=valor-ficticio\n",
    "backend/config/qa.env": "CLAVE=valor-ficticio\n",
    "backend/.envrc": "export CLAVE=valor-ficticio\n",
    "backend/certs/servidor.key": "-----BEGIN PRIVATE KEY-----\nficticia\n",
    "backend/certs/servidor.pem": "ficticio\n",
    "backend/certs/almacen.jks": "ficticio\n",
    "backend/certs/cliente.p12": "ficticio\n",
    "backend/certs/cliente.PFX": "ficticio\n",
    "backend/certs/almacen.keystore": "ficticio\n",
    "backend/certs/llave.ppk": "PuTTY-User-Key-File-3: ficticia\n",
    "backend/wallet/cwallet.sso": "ficticio\n",
    "backend/boveda.kdbx": "ficticio\n",
    "backend/.npmrc": "//registro.ejemplo.test/:_authToken=ficticio\n",
    "backend/.pypirc": "[pypi]\npassword = ficticia\n",
    "backend/.netrc": "machine ejemplo.test login ficticio password ficticia\n",
    "backend/k8s/secreto.yaml": SECRETO_K8S,
    "backend/k8s/varios.yml": VARIOS_DOCUMENTOS,
    "backend/k8s/secreto-utf16.yaml": SECRETO_K8S.encode("utf-16"),
    "backend/k8s/secreto-bom.yaml": codecs.BOM_UTF8 + SECRETO_K8S.encode("utf-8"),
    "backend/k8s/secreto.tpl": "apiVersion: v1\nkind: Secret\nmetadata:\n  name: {{ .Release.Name }}\n",
    "backend/.revision": "revision: 999999\n",  # el del repositorio no cuenta: lo escribe el sincronizador
    "backend/logs/app.log": "linea ficticia\n",
    "backend/docs/manual.md": "# Manual ficticio\n",
    "backend/docs/img/diagrama.txt": "ficticio\n",
    "manifiestos/secretos.yaml": SECRETO_K8S,  # fuera de la ruta
    "instantclient_19_8/libclntsh.so": "binario ficticio\n",  # fuera de la ruta
}
CODIGO = {"app/main.py", "app/secretos_util.py", "k8s/despliegue.yaml", "k8s/configmap-utf16.yaml"}
# .env, .env.qa, .env-pruebas, qa.env y .envrc; 7 llaves y almacenes (key, pem, jks, p12, PFX, keystore, ppk); el
# wallet y la bóveda; 3 archivos de credenciales; 6 Secrets (UTF-8, varios documentos, UTF-16, con BOM, plantilla
# y secretGenerator de kustomize); y el .revision del repositorio.
EXCLUIDOS_POR_LA_LISTA_BASE = 5 + 7 + 2 + 3 + 6 + 1
EXCLUIR = ["*.log", "docs"]
# La revisión 3 del repositorio svn de prueba cambia este archivo de la rama.
MAIN_EN_LA_REVISION_3 = "# tercera versión ficticia\n"
# svn con svn:eol-style y git con eol=crlf ponen un 0x0D antes de cada 0x0A al traer un archivo; en UTF-16 eso
# desalinea el texto. Una configuración de svn propia hace que las pruebas no dependan de la del equipo.
CONFIGURACION_SVN_FIN_DE_LINEA = (
    "[miscellany]\nenable-auto-props = yes\n[auto-props]\n"
    "*.py = svn:eol-style=native\n*.yaml = svn:eol-style=native\n*.yml = svn:eol-style=CRLF\n"
)


def con_fin_de_linea_convertido(datos: bytes) -> bytes:
    """Lo que hacen svn (svn:eol-style) y git (eol=crlf) al traer un archivo: un 0x0D antes de cada 0x0A."""
    return datos.replace(b"\n", b"\r\n")


def crear_arbol(raiz: Path, arbol: dict[str, str | bytes]) -> None:
    for relativa, contenido in arbol.items():
        archivo = raiz / relativa
        archivo.parent.mkdir(parents=True, exist_ok=True)
        if isinstance(contenido, bytes):
            archivo.write_bytes(contenido)
        else:
            archivo.write_text(contenido, encoding="utf-8", newline="\n")


def correr(argumentos: list[str], entorno: dict[str, str] | None = None) -> str:
    proceso = subprocess.run(
        argumentos, capture_output=True, text=True, env=entorno, stdin=subprocess.DEVNULL, check=False
    )
    assert proceso.returncode == 0, proceso.stderr
    return proceso.stdout.strip()


def entorno_git(configuracion: Path) -> dict[str, str]:
    """Sin la configuración de git del equipo (firma de commits, ganchos, fin de línea) ni las variables que
    apuntarían git a otro repositorio (las que git exporta cuando corre un gancho)."""
    return {
        **entorno_no_interactivo(),
        "GIT_CONFIG_GLOBAL": str(configuracion),
        "GIT_CONFIG_NOSYSTEM": "1",
        "GIT_AUTHOR_NAME": "Prueba",
        "GIT_AUTHOR_EMAIL": "prueba@ejemplo.test",
        "GIT_COMMITTER_NAME": "Prueba",
        "GIT_COMMITTER_EMAIL": "prueba@ejemplo.test",
    }


@pytest.fixture(scope="module")
def origen_git(tmp_path_factory: pytest.TempPathFactory) -> dict[str, str]:
    """Un repositorio git local con dos commits y una rama de mantenimiento en el primero."""
    if not HAY_GIT:
        pytest.skip(MOTIVO_SIN_GIT)
    base = tmp_path_factory.mktemp("origen-git")
    configuracion = base / "gitconfig-vacio"
    configuracion.write_text("", encoding="utf-8")
    entorno = entorno_git(configuracion)
    repo = base / "repo"
    correr(["git", "init", "--quiet", "-b", "principal", str(repo)], entorno)
    crear_arbol(repo, ARBOL)
    correr(["git", "-C", str(repo), "add", "-A"], entorno)
    correr(["git", "-C", str(repo), "commit", "--quiet", "-m", "primera versión ficticia"], entorno)
    primero = correr(["git", "-C", str(repo), "rev-parse", "HEAD"], entorno)
    (repo / "backend" / "app" / "main.py").write_text("# segunda versión ficticia\n", encoding="utf-8")
    correr(["git", "-C", str(repo), "commit", "--quiet", "-am", "segunda versión ficticia"], entorno)
    segundo = correr(["git", "-C", str(repo), "rev-parse", "HEAD"], entorno)
    correr(["git", "-C", str(repo), "branch", "mantenimiento-1", primero], entorno)
    return {"url": repo.as_uri(), "primero": primero, "segundo": segundo}


@pytest.fixture(scope="module")
def origen_svn(tmp_path_factory: pytest.TempPathFactory) -> dict[str, str]:
    """Un repositorio svn local: la rama en la revisión 1, un cambio fuera de ella en la 2 y uno en su
    backend/app/main.py en la 3."""
    if not HAY_SVN:
        pytest.skip(MOTIVO_SIN_SVN)
    base = tmp_path_factory.mktemp("origen-svn")
    repo = base / "repo"
    correr(["svnadmin", "create", str(repo)])
    arbol = base / "arbol"
    crear_arbol(arbol / "branches" / "mantenimiento-1", ARBOL)
    url = repo.as_uri()
    # svn import con --no-ignore: sin él, svn omitiría los *.so del árbol de prueba.
    importar = ["svn", "import", "--non-interactive", "--quiet", "--no-ignore", "-m"]
    correr([*importar, "primera versión ficticia", str(arbol), url])
    otro = base / "otro"
    crear_arbol(otro, {"leeme.txt": "ficticio\n"})
    correr([*importar, "cambio fuera de la rama", str(otro), f"{url}/otro"])
    copia_de_trabajo = base / "copia-de-trabajo"
    rama = f"{url}/branches/mantenimiento-1"
    correr(["svn", "checkout", "--non-interactive", "--quiet", f"{rama}/backend/app", str(copia_de_trabajo)])
    (copia_de_trabajo / "main.py").write_text(MAIN_EN_LA_REVISION_3, encoding="utf-8", newline="\n")
    correr(
        ["svn", "commit", "--non-interactive", "--quiet", "-m", "cambio en la rama", str(copia_de_trabajo)]
    )
    return {"url": rama}


@pytest.fixture(scope="module")
def origen_svn_fin_de_linea(tmp_path_factory: pytest.TempPathFactory) -> str:
    """Un repositorio svn local con svn:eol-style en los .py y en los manifiestos en UTF-16. Devuelve su url."""
    if not HAY_SVN:
        pytest.skip(MOTIVO_SIN_SVN)
    base = tmp_path_factory.mktemp("origen-svn-fin-de-linea")
    configuracion = base / "configuracion-svn"
    configuracion.mkdir()
    (configuracion / "config").write_text(CONFIGURACION_SVN_FIN_DE_LINEA, encoding="utf-8")
    repo = base / "repo"
    correr(["svnadmin", "create", str(repo)])
    arbol = base / "arbol"
    crear_arbol(
        arbol,
        {
            "backend/main.py": "x = 1\r\ny = 2\r\n",
            # native: svn en Windows pasaría los fines de línea a CRLF byte por byte.
            "backend/k8s/secreto-lf.yaml": SECRETO_K8S.encode("utf-16"),
            "backend/k8s/secreto-crlf.yaml": SECRETO_K8S.replace("\n", "\r\n").encode("utf-16"),
            "backend/k8s/configmap.yaml": CONFIGMAP_K8S.encode("utf-16"),
            # CRLF: svn los convierte en cualquier sistema.
            "backend/k8s/secreto.yml": SECRETO_K8S.encode("utf-16"),
        },
    )
    correr(
        [
            "svn", "import", "--config-dir", str(configuracion), "--non-interactive", "--quiet", "--no-ignore",
            "-m", "manifiestos en UTF-16 con svn:eol-style", str(arbol), repo.as_uri(),
        ]
    )  # fmt: skip
    return repo.as_uri()


@pytest.fixture(autouse=True)
def temporal(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Fuera de la raíz del proyecto (ningún .env), sin la configuración de git del equipo y con una carpeta
    temporal del sistema propia de la prueba: ahí van las descargas completas. Devuelve esa carpeta."""
    monkeypatch.delenv("AGENTE_CATALOGO_APPS", raising=False)
    monkeypatch.chdir(tmp_path)
    configuracion = tmp_path / "gitconfig-vacio"
    configuracion.write_text("", encoding="utf-8")
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", str(configuracion))
    monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")
    carpeta = tmp_path / "temporal-del-sistema"
    carpeta.mkdir()
    monkeypatch.setattr(tempfile, "tempdir", str(carpeta))
    return carpeta


def escribir_catalogo(carpeta: Path, apps: list[dict[str, Any]]) -> Path:
    ruta = carpeta / "apps.yaml"
    ruta.write_text(yaml.safe_dump({"apps": apps}, allow_unicode=True), encoding="utf-8")
    return ruta


def app_con_origen(nombre: str, tipo: str, url: str, **origen: Any) -> dict[str, Any]:
    return {
        "nombre": nombre,
        "tipo": "otro",
        "namespace": "qa",
        "repositorio": f"repos/{nombre}",
        "origen_codigo": {"tipo": tipo, "url": url, **origen},
    }


def archivos(carpeta: Path) -> set[str]:
    return {p.relative_to(carpeta).as_posix() for p in carpeta.rglob("*") if p.is_file()}


def contenido_de(carpeta: Path) -> dict[str, bytes]:
    return {p.relative_to(carpeta).as_posix(): p.read_bytes() for p in carpeta.rglob("*") if p.is_file()}


def restos(carpeta: Path) -> list[str]:
    """Carpetas temporales que el sincronizador haya dejado junto a las copias."""
    return sorted(p.name for p in carpeta.iterdir() if p.name.startswith("."))


def contenido_revision(carpeta: Path) -> dict[str, str]:
    datos = leer_revision(carpeta)
    assert datos is not None
    fecha = datos.pop("fecha")
    assert datetime.fromisoformat(fecha).tzinfo is not None
    return datos


@pytest.fixture
def carpeta_ajena(tmp_path: Path) -> Iterator[Path]:
    """Una carpeta fuera del repositorio con un archivo de solo lectura que no se debe copiar ni tocar."""
    ajena = tmp_path / "ajena"
    ajena.mkdir()
    archivo = ajena / "credenciales.txt"
    archivo.write_text("ficticio", encoding="utf-8")
    archivo.chmod(stat.S_IREAD)
    yield ajena
    archivo.chmod(stat.S_IREAD | stat.S_IWRITE)  # para que pytest pueda borrar la carpeta temporal


def intacta(ajena: Path) -> bool:
    """¿El archivo de la carpeta ajena sigue ahí, igual y de solo lectura?"""
    archivo = ajena / "credenciales.txt"
    return archivo.read_text(encoding="utf-8") == "ficticio" and not archivo.stat().st_mode & stat.S_IWUSR


# ---------------------------------------------------------------------- qué se copia
def test_git_copia_solo_la_ruta_sin_lo_excluido(
    tmp_path: Path, origen_git: dict[str, str], temporal: Path, capsys
):
    ruta = escribir_catalogo(
        tmp_path, [app_con_origen("svc-git", "git", origen_git["url"], ruta="backend", excluir=EXCLUIR)]
    )
    assert main(["--catalogo", str(ruta)]) == 0
    destino = tmp_path / "repos" / "svc-git"
    assert archivos(destino) == CODIGO | {".revision"}  # sin .git, sin manifiestos ni binarios de fuera
    assert contenido_revision(destino) == {
        "tipo": "git",
        "url": origen_git["url"],
        "ruta": "backend",
        "revision_solicitada": "HEAD",
        "revision": origen_git["segundo"],
        "revision_exportada": origen_git["segundo"],
        "verificado_contra_imagen": "no",
    }
    assert sincronizador.es_copia_del_sincronizador(destino)
    salida = capsys.readouterr().out
    excluidos = EXCLUIDOS_POR_LA_LISTA_BASE + 3  # app.log y los dos archivos de docs/
    assert (
        f"svc-git: revisión {origen_git['segundo']} · 4 archivos copiados · {excluidos} excluidos" in salida
    )
    assert "Sin problemas: 1 app copiada." in salida and "Avisos" not in salida
    assert restos(tmp_path / "repos") == [] and list(temporal.iterdir()) == []


def test_la_descarga_completa_no_queda_junto_a_las_copias(
    tmp_path: Path, origen_git: dict[str, str], temporal: Path, monkeypatch
):
    # El clon trae .git y los manifiestos con Secrets de fuera de «ruta»: va a la carpeta temporal del sistema,
    # no junto a la carpeta de las copias que lee el agente, y se borra al terminar.
    descargas: list[Path] = []
    clonar = sincronizador._clonar_git

    def espia(origen: OrigenCodigo, destino: Path) -> str:
        descargas.append(destino)
        commit = clonar(origen, destino)
        assert (destino / ".git").is_dir() and (destino / "manifiestos" / "secretos.yaml").is_file()
        return commit

    monkeypatch.setattr(sincronizador, "_clonar_git", espia)
    ruta = escribir_catalogo(tmp_path, [app_con_origen("svc", "git", origen_git["url"], ruta="backend")])
    assert main(["--catalogo", str(ruta)]) == 0
    assert len(descargas) == 1 and descargas[0].is_relative_to(temporal)
    assert not descargas[0].is_relative_to(tmp_path / "repos")
    assert list(temporal.iterdir()) == [] and restos(tmp_path / "repos") == []


def test_git_por_rama_por_commit_y_por_head(tmp_path: Path, origen_git: dict[str, str]):
    url = origen_git["url"]
    ruta = escribir_catalogo(
        tmp_path,
        [
            app_con_origen("por-rama", "git", url, revision="mantenimiento-1", ruta="backend"),
            app_con_origen("por-commit", "git", url, revision=origen_git["primero"], ruta="backend"),
            app_con_origen("por-head", "git", url, revision="HEAD", ruta="backend"),  # la rama por omisión
        ],
    )
    assert main(["--catalogo", str(ruta)]) == 0
    for nombre, solicitada in (("por-rama", "mantenimiento-1"), ("por-commit", origen_git["primero"])):
        destino = tmp_path / "repos" / nombre
        assert (destino / "app" / "main.py").read_text(encoding="utf-8") == ARBOL["backend/app/main.py"]
        datos = contenido_revision(destino)
        assert datos["revision"] == origen_git["primero"] and datos["revision_solicitada"] == solicitada
    datos = contenido_revision(tmp_path / "repos" / "por-head")
    assert datos["revision"] == origen_git["segundo"] and datos["revision_solicitada"] == "HEAD"


def test_svn_exporta_solo_la_ruta(tmp_path: Path, origen_svn: dict[str, str], temporal: Path, capsys):
    url = origen_svn["url"]
    ruta = escribir_catalogo(
        tmp_path,
        [
            app_con_origen("svc-svn", "svn", url, ruta="backend", excluir=EXCLUIR, revision=2),
            app_con_origen("svc-svn-fija", "svn", url, ruta="backend", revision=1),
            app_con_origen("svc-svn-head", "svn", url, ruta="backend"),
        ],
    )
    assert main(["--catalogo", str(ruta)]) == 0
    destino = tmp_path / "repos" / "svc-svn"
    assert archivos(destino) == CODIGO | {".revision"}
    # La rama no cambió en la revisión 2: el código es el de la 1 (last-changed-revision).
    assert contenido_revision(destino) == {
        "tipo": "svn",
        "url": url,
        "ruta": "backend",
        "revision_solicitada": "2",
        "revision": "1",
        "revision_exportada": "2",
        "verificado_contra_imagen": "no",
    }
    fija = contenido_revision(tmp_path / "repos" / "svc-svn-fija")
    assert (fija["revision_solicitada"], fija["revision"], fija["revision_exportada"]) == ("1", "1", "1")
    head = contenido_revision(tmp_path / "repos" / "svc-svn-head")
    assert (head["revision_solicitada"], head["revision"], head["revision_exportada"]) == ("HEAD", "3", "3")
    # Se exporta la revisión fijada, no la última: la 3 cambió main.py de la rama.
    for nombre, contenido in (
        ("svc-svn", ARBOL["backend/app/main.py"]),
        ("svc-svn-fija", ARBOL["backend/app/main.py"]),
        ("svc-svn-head", MAIN_EN_LA_REVISION_3),
    ):
        assert (tmp_path / "repos" / nombre / "app" / "main.py").read_text(encoding="utf-8") == contenido
    salida = capsys.readouterr().out
    assert (
        f"svc-svn: revisión 1 · 4 archivos copiados · {EXCLUIDOS_POR_LA_LISTA_BASE + 3} excluidos" in salida
    )
    assert restos(tmp_path / "repos") == [] and list(temporal.iterdir()) == []


def test_svn_no_desalinea_ni_deja_pasar_los_manifiestos_en_utf16(
    tmp_path: Path, origen_svn_fin_de_linea: str
):
    # Con svn:eol-style, svn convierte los fines de línea byte por byte: un Secret en UTF-16 quedaría ilegible y
    # se copiaría. Con native, --native-eol LF lo evita; con CRLF, se revisa también sin los 0x0D agregados.
    ruta = escribir_catalogo(
        tmp_path, [app_con_origen("svc", "svn", origen_svn_fin_de_linea, ruta="backend")]
    )
    assert main(["--catalogo", str(ruta)]) == 0
    destino = tmp_path / "repos" / "svc"
    assert archivos(destino) == {"main.py", "k8s/configmap.yaml", ".revision"}
    # La copia es la misma en Windows y en Linux: LF, y el UTF-16 sin desalinear.
    assert (destino / "main.py").read_bytes() == b"x = 1\ny = 2\n"
    assert (destino / "k8s" / "configmap.yaml").read_bytes() == CONFIGMAP_K8S.encode("utf-16")


def test_git_con_eol_crlf_no_deja_pasar_un_secret_en_utf16(tmp_path: Path):
    if not HAY_GIT:
        pytest.skip(MOTIVO_SIN_GIT)
    entorno = entorno_git(tmp_path / "gitconfig-vacio")
    repo = tmp_path / "origen-eol"
    correr(["git", "init", "--quiet", "-b", "principal", str(repo)], entorno)
    crear_arbol(
        repo,
        {
            ".gitattributes": "*.yaml text eol=crlf\n",  # git convierte en cualquier sistema
            "backend/main.py": "x = 1\n",
            "backend/k8s/secreto.yaml": SECRETO_K8S.encode("utf-16"),
            "backend/k8s/configmap.yaml": CONFIGMAP_K8S.encode("utf-16"),
        },
    )
    correr(["git", "-C", str(repo), "add", "-A"], entorno)
    correr(["git", "-C", str(repo), "commit", "--quiet", "-m", "manifiestos en UTF-16"], entorno)
    ruta = escribir_catalogo(tmp_path, [app_con_origen("svc", "git", repo.as_uri(), ruta="backend")])
    assert main(["--catalogo", str(ruta)]) == 0
    assert archivos(tmp_path / "repos" / "svc") == {"main.py", "k8s/configmap.yaml", ".revision"}


def test_la_lista_base_aplica_sin_excluir(tmp_path: Path, origen_git: dict[str, str]):
    ruta = escribir_catalogo(tmp_path, [app_con_origen("svc", "git", origen_git["url"], ruta="backend")])
    assert main(["--catalogo", str(ruta)]) == 0
    copiados = archivos(tmp_path / "repos" / "svc")
    assert copiados == CODIGO | {"logs/app.log", "docs/manual.md", "docs/img/diagrama.txt", ".revision"}
    assert (tmp_path / "repos" / "svc" / "k8s" / "despliegue.yaml").is_file()  # un manifiesto sin Secret sí


def test_sin_ruta_copia_todo_el_repositorio_menos_los_secretos(tmp_path: Path, origen_git: dict[str, str]):
    ruta = escribir_catalogo(
        tmp_path, [app_con_origen("todo", "git", origen_git["url"], excluir=["instantclient_*", "*.log"])]
    )
    assert main(["--catalogo", str(ruta)]) == 0
    copiados = archivos(tmp_path / "repos" / "todo")
    assert (
        not {
            "manifiestos/secretos.yaml",
            "backend/k8s/secreto.yaml",
            "backend/k8s/secreto-utf16.yaml",
            "backend/k8s/kustomization.yaml",
            "backend/.envrc",
            "backend/config/qa.env",
            "backend/wallet/cwallet.sso",
        }
        & copiados
    )
    assert not any(c.startswith(("instantclient", ".git/")) for c in copiados)
    # El .revision de la raíz es del sincronizador; uno más adentro es un archivo más del repositorio.
    assert {
        "backend/app/main.py",
        "backend/k8s/despliegue.yaml",
        "backend/.revision",
        ".revision",
    } <= copiados


@pytest.mark.parametrize(
    ("nombre", "contenido", "es_secreto"),
    [
        pytest.param("m.yaml", SECRETO_K8S, True, id="secret"),
        pytest.param("m.yaml", VARIOS_DOCUMENTOS, True, id="varios-documentos"),
        pytest.param("m.yaml", "apiVersion: v1\nkind: 'Secret'\n", True, id="entre-comillas"),
        pytest.param("m.yaml", "items:\n  - apiVersion: v1\n    kind: Secret\n", True, id="lista"),
        pytest.param("m.json", '{"apiVersion":"v1","kind":"Secret","data":{}}', True, id="json"),
        pytest.param("m.yml", SECRETO_K8S.replace("\n", "\r\n"), True, id="crlf"),
        pytest.param("m.yaml", "apiVersion: v1\nkind: !!str Secret\n", True, id="etiqueta-str"),
        pytest.param("m.yaml", "apiVersion: v1\nkind:\n  Secret\n", True, id="valor-en-otra-linea"),
        pytest.param("m.yaml", "base: &tipo Secret\nkind: *tipo\n", True, id="alias-de-yaml"),
        pytest.param("m.yaml", SECRETO_K8S.encode("utf-16"), True, id="utf-16-con-bom"),
        pytest.param("m.yaml", SECRETO_K8S.encode("utf-32"), True, id="utf-32-con-bom"),
        pytest.param("m.yaml", codecs.BOM_UTF8 + SECRETO_K8S.encode(), True, id="utf-8-con-bom"),
        # Sin BOM no se sabe si es UTF-16 o un binario: no se adivina y no se copia.
        pytest.param("m.yaml", CONFIGMAP_K8S.encode("utf-16-le"), True, id="utf-16-sin-bom"),
        pytest.param("secreto.tpl", ARBOL["backend/k8s/secreto.tpl"], True, id="plantilla-helm"),
        pytest.param("secreto.j2", "kind: Secret\ndata: {{ datos }}\n", True, id="plantilla-jinja"),
        pytest.param("m.yaml", CONFIGMAP_K8S.encode("utf-16"), False, id="configmap-utf-16"),
        pytest.param("m.yaml", "kind: SecretProviderClass\n", False, id="otro-kind"),
        pytest.param("m.yaml", "kind: ConfigMap\ndata:\n  secreto: no\n", False, id="configmap"),
        pytest.param(
            "m.yaml", "kind: ConfigMap\ndata:\n  nota: 'Secret'\n", False, id="la-palabra-como-valor"
        ),
        # svn (svn:eol-style) y git (eol=crlf) ponen un 0x0D antes de cada 0x0A: el UTF-16 queda desalineado y,
        # con seis líneas, de largo par, así que se decodifica sin error pero ilegible.
        pytest.param(
            "m.yaml",
            con_fin_de_linea_convertido(SECRETO_K8S.encode("utf-16")),
            True,
            id="utf-16-eol-convertido",
        ),
        pytest.param(
            "m.yaml",
            con_fin_de_linea_convertido(codecs.BOM_UTF16_BE + SECRETO_K8S.encode("utf-16-be")),
            True,
            id="utf-16-be-eol-convertido",
        ),
        pytest.param(
            "m.yml",
            con_fin_de_linea_convertido(SECRETO_K8S.replace("\n", "\r\n").encode("utf-16")),
            True,
            id="utf-16-crlf-eol-convertido",
        ),
        pytest.param(
            "m.yaml",
            con_fin_de_linea_convertido(SECRETO_K8S.encode("utf-32")),
            True,
            id="utf-32-eol-convertido",
        ),
        pytest.param(
            "m.yaml",
            con_fin_de_linea_convertido(CONFIGMAP_K8S.encode("utf-16")),
            False,
            id="configmap-utf-16-eol-convertido",
        ),
        # Una etiqueta que PyYAML no sabe construir no detiene la revisión (ni el comando) ni esconde el Secret.
        pytest.param("m.yaml", "activo: !!bool quizas\nnota: Secret de ejemplo\n", False, id="bool-invalido"),
        pytest.param(
            "m.yaml", "a: !!int ''\nb: !!timestamp hola\nnota: Secret\n", False, id="tipos-invalidos"
        ),
        pytest.param(
            "m.yaml",
            "a: !!bool quizas\nbase: &tipo Secret\nkind: *tipo\n",
            True,
            id="secret-con-bool-invalido",
        ),
        pytest.param(
            "m.yaml",
            "clave: !vault |\n  ficticia\nbase: &tipo Secret\nkind: *tipo\n",
            True,
            id="secret-con-etiqueta-propia",
        ),
        # kustomize: el secretGenerator lleva los valores en claro y no dice kind: Secret.
        pytest.param("kustomization.yaml", KUSTOMIZACION_CON_SECRETOS, True, id="secret-generator"),
        pytest.param(
            "kustomization.yml",
            "secretGenerator: [{name: ficticio, literals: [clave=valor-ficticio]}]\n",
            True,
            id="secret-generator-en-linea",
        ),
        pytest.param(  # una plantilla no es YAML: basta el patrón
            "kustomization.yaml.tpl",
            "{{- if .Values.secretos }}\nsecretGenerator:\n  - name: ficticio\n    literals:\n"
            "      - clave={{ .Values.clave }}\n{{- end }}\n",
            True,
            id="secret-generator-en-plantilla",
        ),
        pytest.param(  # el patrón no lo ve; la lectura del YAML sí
            "kustomization.yaml",
            "claves: [&k secretGenerator]\n*k : [{name: ficticio, literals: [clave=valor-ficticio]}]\n",
            True,
            id="secret-generator-por-alias",
        ),
        pytest.param(
            "generador.yaml",
            "apiVersion: builtin\nkind: SecretGenerator\nmetadata:\n  name: ficticio\n"
            "literals:\n  - clave=valor-ficticio\n",
            True,
            id="kind-secret-generator",
        ),
        pytest.param(
            "kustomization.yaml",
            "configMapGenerator:\n  - name: ficticio\n    literals:\n      - modo=qa\n",
            False,
            id="configmap-generator",
        ),
    ],
)
def test_detecta_los_secrets_de_kubernetes(
    tmp_path: Path, nombre: str, contenido: str | bytes, es_secreto: bool
):
    archivo = tmp_path / nombre
    if isinstance(contenido, bytes):
        archivo.write_bytes(contenido)
    else:
        archivo.write_text(contenido, encoding="utf-8", newline="")
    assert es_secreto_de_kubernetes(archivo) is es_secreto
    otro = tmp_path / "notas.txt"
    otro.write_text(SECRETO_K8S, encoding="utf-8")
    assert not es_secreto_de_kubernetes(otro)  # solo se revisan YAML, JSON y plantillas


def test_un_yaml_con_demasiados_niveles_no_se_copia_ni_tumba_el_proceso(tmp_path: Path):
    """Con miles de niveles, armar los nodos agota la pila del lector de YAML en C y mata el proceso entero.

    La profundidad se cuenta antes, con los eventos, y se corta: lo que no se pudo revisar no se copia.
    """
    tope = sincronizador.MAX_NIVELES_YAML

    def anidado(niveles: int, nombre: str) -> Path:
        archivo = tmp_path / nombre
        archivo.write_text(
            "nota: Secret de ejemplo\ndatos: " + "[" * niveles + "]" * niveles + "\n", encoding="utf-8"
        )
        return archivo

    # El objeto raíz ya es un nivel: con «tope - 1» listas se llega justo al tope y el archivo se revisa normal.
    assert not es_secreto_de_kubernetes(anidado(tope - 1, "en-el-tope.yaml"))
    assert es_secreto_de_kubernetes(anidado(tope, "pasado-el-tope.yaml"))
    # En bloque también: cada «- » abre una lista dentro de la anterior.
    en_bloque = tmp_path / "en-bloque.yaml"
    en_bloque.write_text(
        "nota: Secret de ejemplo\ndatos:\n  " + "- " * (tope + 1) + "fin\n", encoding="utf-8"
    )
    assert es_secreto_de_kubernetes(en_bloque)
    # El caso que tumbaba el proceso. Solo se llega aquí si el tope de arriba funciona.
    assert es_secreto_de_kubernetes(anidado(60_000, "hostil.yaml"))


def test_contar_los_niveles_no_esconde_un_secret_antes_de_un_documento_roto():
    # El primer documento declara el Secret (con una forma que el patrón no ve) y el segundo no es YAML válido.
    assert sincronizador._yaml_con_secret("? kind\n: Secret\n---\n{ roto\n")
    assert not sincronizador._yaml_con_secret("clave: valor\n---\n{ roto\n")


def test_los_niveles_cuentan_aunque_el_lector_se_detenga_antes_de_entregarlos():
    """El lector de YAML lee por adelantado (hasta 1024 caracteres de la línea) y puede detenerse ahí.

    Las listas ya leídas no llegan como eventos: se acotan con los «[» y «{» del tramo que alcanzó a leer.
    """
    cargador = getattr(yaml, "CSafeLoader", yaml.SafeLoader)

    def con_error_en_la_misma_linea(niveles: int) -> str:
        return "nota: Secret de ejemplo\ndatos: " + "[" * niveles + ' "sin cerrar\n'

    # Las comillas sin cerrar detienen al lector cuando solo ha entregado la primera de las 300 listas.
    assert sincronizador._yaml_demasiado_anidado(con_error_en_la_misma_linea(300), cargador)
    assert sincronizador._yaml_con_secret(con_error_en_la_misma_linea(300))
    # Con pocos niveles el mismo error no cuenta: lo que no es YAML válido se deja al patrón.
    assert not sincronizador._yaml_demasiado_anidado(con_error_en_la_misma_linea(20), cargador)
    assert not sincronizador._yaml_con_secret(con_error_en_la_misma_linea(20))


def test_el_tope_de_niveles_del_propio_lector_cuenta_como_demasiado_anidado(monkeypatch: pytest.MonkeyPatch):
    """PyYAML 6.0.4 rechaza mil niveles con un error, antes de entregar los eventos que aquí se cuentan.

    Con 6.0.3 no hay tal error: se reproduce aquí para que la prueba valga con cualquier versión instalada.
    """
    cargador = getattr(yaml, "CSafeLoader", yaml.SafeLoader)
    leer = yaml.parse

    def como_pyyaml_6_0_4(texto: str, Loader: type) -> Iterator[yaml.Event]:
        listas = 0
        for evento in leer(texto, Loader=Loader):
            listas += isinstance(evento, yaml.SequenceStartEvent)
            if listas == 2:  # el lector ya leyó mil «[» de corrido y se detiene en el número mil
                marca = yaml.Mark("<unicode string>", texto.index("[") + 999, 1, 0, None, None)
                raise yaml.scanner.ScannerError(
                    "while increasing flow level", marca, "exceeded maximum nesting depth", marca
                )
            yield evento

    monkeypatch.setattr(yaml, "parse", como_pyyaml_6_0_4)
    hostil = "nota: Secret de ejemplo\ndatos: " + "[" * 60_000 + "]" * 60_000 + "\n"
    assert sincronizador._yaml_demasiado_anidado(hostil, cargador)
    # El mismo corte sin niveles de más: dos listas y mil caracteres de relleno que no abren nada.
    inofensivo = "nota: Secret de ejemplo\ndatos: [[" + "a" * 1_000 + "]]\n"
    assert not sincronizador._yaml_demasiado_anidado(inofensivo, cargador)


def test_una_plantilla_con_cientos_de_llaves_no_cuenta_como_demasiado_anidada(tmp_path: Path):
    # No es YAML válido: el lector se detiene en la primera línea y las llaves de las demás no son niveles.
    plantilla = tmp_path / "despliegue.yaml"
    plantilla.write_text(
        "{{- if .Values.activo }}\nimagePullSecrets:\n"
        + "  - name: {{ .Values.nombre }}\n" * 300
        + "{{- end }}\n",
        encoding="utf-8",
    )
    assert not es_secreto_de_kubernetes(plantilla)


def _manifiesto(carpeta: Path, nombre: str, texto: str) -> Path:
    archivo = carpeta / nombre
    archivo.write_text(texto, encoding="utf-8", newline="")
    return archivo


# 150 objetos con dos niveles cada uno: más de 300 llaves en un JSON corriente.
_OBJETOS_JSON = ", ".join(f'{{"n{i}": {{"v": {i}}}}}' for i in range(150))


def test_un_caracter_no_permitido_no_vuelve_secreto_un_archivo_con_muchas_llaves(tmp_path: Path):
    """El lector rechaza el carácter (DEL, salto de página) antes de abrir niveles: las llaves no cuentan."""
    json_corriente = '{"nota": "Secret de ejemplo", "items": [' + _OBJETOS_JSON + "]}\n\x7f"
    assert not es_secreto_de_kubernetes(_manifiesto(tmp_path, "valores.json", json_corriente))
    configmap = (
        "kind: ConfigMap\nnota: Secret de ejemplo\ndata:\n"
        + "".join(f"  m{i}: {{a: 1}}\n" for i in range(210))
        + "\x0c\n"
    )
    assert not es_secreto_de_kubernetes(_manifiesto(tmp_path, "configmap.yaml", configmap))
    # Con un Secret declarado (la clave escrita con un escape) el carácter no lo esconde.
    con_secret = '{"items": [' + _OBJETOS_JSON + ', {"\\u006bind": "Secret"}]}\n\x7f'
    assert es_secreto_de_kubernetes(_manifiesto(tmp_path, "con-secret.json", con_secret))
    # Sin el patrón, que ya reconoce el escape: lo encuentran los lectores.
    assert sincronizador._yaml_con_secret(con_secret)
    binario = "kind: ConfigMap\ndata:\n" + "".join(f"  m{i}: {{a: 1}}\n" for i in range(210))
    binario += "items:\n- kind: !!binary U2VjcmV0\n...\n\x0c\n"
    assert sincronizador._yaml_con_secret(binario)


@pytest.mark.parametrize(
    "texto",
    [
        pytest.param('apiVersion: v1\nkind: "\\u0053ecret"\n', id="u-de-yaml"),
        pytest.param('apiVersion: v1\nkind: "\\x53ecret"\n', id="x-de-yaml"),
        pytest.param('{"apiVersion": "v1", "kind": "\\u0053ecret"}', id="u-de-json"),
        pytest.param('apiVersion: v1\nkind: "\\U00000053ecret"\n', id="U-de-yaml"),
        pytest.param('apiVersion: v1\nkind: "Sec\\\n    ret"\n', id="corte-de-linea"),
        pytest.param('apiVersion: v1\r\nkind: "Sec\\\r\n    ret"\r\n', id="corte-de-linea-crlf"),
        pytest.param('apiVersion: v1\nkind: "Sec\\\u2028    ret"\n', id="corte-de-linea-u2028"),
        pytest.param('"\\x73ecretGenerator": [{name: ficticio, literals: [a=b]}]\n', id="secret-generator"),
    ],
)
def test_la_palabra_escrita_con_escapes_no_esconde_el_secret(tmp_path: Path, texto: str):
    assert es_secreto_de_kubernetes(_manifiesto(tmp_path, "m.yaml", texto))


def test_los_escapes_de_un_json_corriente_no_lo_vuelven_secreto(tmp_path: Path):
    textos = '{"titulo": "Caf\\u00e9 ficticio", "aviso": "\\u00e9xito"}\n'
    assert not es_secreto_de_kubernetes(_manifiesto(tmp_path, "textos.json", textos))


@pytest.mark.parametrize(
    "texto",
    [
        pytest.param("apiVersion: v1\nkind: !!binary U2VjcmV0\n", id="kind-binario"),
        pytest.param("apiVersion: v1\nkind: !<tag:yaml.org,2002:binary> U2VjcmV0\n", id="etiqueta-completa"),
        pytest.param("apiVersion: v1\n!!binary a2luZA==: ConfigMap\n", id="clave-binaria"),
        pytest.param("%TAG !e! tag:yaml.org,2002:\n---\nkind: !e!binary U2VjcmV0\n", id="directiva-tag"),
        pytest.param("kind: !<tag:yaml.org,2002:%62inary> U2VjcmV0\n", id="etiqueta-con-por-ciento"),
        pytest.param('{"kind":!!binary U2VjcmV0}\n', id="tras-dos-puntos"),
        # libyaml se salta un BOM al inicio de cualquier línea: la etiqueta va justo después.
        pytest.param("apiVersion: v1\nkind:\n\ufeff!!binary U2VjcmV0\n", id="tras-un-bom"),
        pytest.param(
            "apiVersion: v1\nkind:\n\ufeff!<tag:yaml.org,2002:binary> U2VjcmV0\n", id="bom-y-completa"
        ),
        pytest.param("apiVersion: v1\r\nkind:\r\n\ufeff!!binary U2VjcmV0\r\n", id="bom-y-crlf"),
    ],
)
def test_un_valor_en_binario_de_yaml_cuenta_como_secret(tmp_path: Path, texto: str):
    """go-yaml v2, el de kubectl, convierte ``!!binary U2VjcmV0`` en «Secret»; aquí no se decodifica."""
    assert es_secreto_de_kubernetes(_manifiesto(tmp_path, "m.yaml", texto))


def test_un_script_con_signos_de_admiracion_y_barras_no_es_secreto(tmp_path: Path):
    configmap = (
        "apiVersion: v1\nkind: ConfigMap\nmetadata:\n  name: ficticio\ndata:\n  revisar.sh: |\n"
        '    if [ "$MODO" != "qa" ]; then\n      echo "otro modo\\n" \\\n        >&2\n    fi\n'
    )
    assert not es_secreto_de_kubernetes(_manifiesto(tmp_path, "configmap.yaml", configmap))


def test_una_secuencia_de_objetos_json_se_lee_como_kubectl(tmp_path: Path):
    """kubectl lee objeto por objeto todo archivo que empieza con «{» y se detiene en el primero ilegible."""
    secuencia = '{"kind": "ConfigMap"}\n{"apiVersion": "v1", "\\u006bind": "Secret"}\n'
    assert es_secreto_de_kubernetes(_manifiesto(tmp_path, "secuencia.json", secuencia))
    assert sincronizador._yaml_con_secret(secuencia)
    # Después de un objeto ilegible kubectl ya no aplica nada. (El patrón, que va antes, sí lo marcaría.)
    tras_ilegible = '{"kind": "ConfigMap"}\n{roto}\n{"kind": "Secret"}\n'
    assert not sincronizador._yaml_con_secret(tras_ilegible)
    # Un número de más de 4300 cifras no detiene la lectura (Python no lo convierte en int; kubectl lo lee).
    numero = '{"kind": "Event", "count": ' + "9" * 5000 + "}\n"
    assert not sincronizador._yaml_con_secret('{"kind": "ConfigMap", "nota": "Secret"}\n' + numero)
    assert sincronizador._yaml_con_secret('{"kind": "ConfigMap"}\n' + numero + '{"\\u006bind": "Secret"}\n')
    # Una plantilla que empieza con «{{» falla en el primer objeto: queda solo el patrón.
    plantilla = '{{- toJson .Values | nindent 2 }}\n{"kind": "ConfigMap", "nota": "Secret"}\n'
    assert not es_secreto_de_kubernetes(_manifiesto(tmp_path, "plantilla.json", plantilla))


def test_un_json_con_demasiados_niveles_y_un_caracter_no_permitido_no_tumba_el_proceso(tmp_path: Path):
    """El lector de JSON de Python es recursivo: la profundidad se acota antes. En un proceso aparte."""
    codigo = (
        "import sys\nfrom pathlib import Path\n"
        "from agente_diagnostico.sincronizador import es_secreto_de_kubernetes\n"
        "for niveles in (300, 60_000):\n"
        "    archivo = Path(sys.argv[1]) / f'hondo-{niveles}.json'\n"
        "    archivo.write_text('{\"nota\": \"Secret de ejemplo\", \"datos\": ' + '[' * niveles + ']' * niveles"
        " + '}\\x7f', encoding='utf-8')\n"
        "    print(es_secreto_de_kubernetes(archivo))\n"
    )
    entorno = {**os.environ, "PYTHONPATH": os.pathsep.join(ruta for ruta in sys.path if ruta)}
    proceso = subprocess.run(
        [sys.executable, "-c", codigo, str(tmp_path)],
        capture_output=True,
        text=True,
        env=entorno,
        cwd=tmp_path,
        check=False,
    )
    assert proceso.returncode == 0, proceso.stderr
    assert proceso.stdout.split() == ["True", "True"]


def test_un_documento_ilegible_no_esconde_un_secret_en_un_documento_anterior(tmp_path: Path):
    # kubectl parte por las líneas «---» antes de leer: aplica el primero aunque el segundo sea ilegible.
    texto = "base: &tipo Secret\nkind: *tipo\n---\nkind: ConfigMap\nnota: \x7f\n"
    assert es_secreto_de_kubernetes(_manifiesto(tmp_path, "m.yaml", texto))


_RELLENO_DE_10_KB = "# relleno ficticio\n" * 530  # más que lo que go-yaml lee de una vez, menos que 16 KB


@pytest.mark.parametrize(
    "texto",
    [
        pytest.param("base: &t Secret\nkind: *t\n...\nx: \x7f\n", id="justo-despues"),
        pytest.param("base: &t Secret\nkind: *t\n...\n" + _RELLENO_DE_10_KB + "x: \x7f\n", id="tras-relleno"),
        pytest.param("base: &t Secret\nkind: *t\n...\n" + _RELLENO_DE_10_KB + "\x0c\n", id="salto-de-pagina"),
        pytest.param(
            "kind: ConfigMap\n---\nbase: &t Secret\nkind: *t\n...\n" + _RELLENO_DE_10_KB + "\x7f\n",
            id="en-el-segundo-trozo",
        ),
    ],
)
def test_un_caracter_no_permitido_no_esconde_un_documento_cerrado_con_tres_puntos(tmp_path: Path, texto: str):
    """El lector en C falla antes de entregar el documento; go-yaml lo arma sin llegar al carácter."""
    assert es_secreto_de_kubernetes(_manifiesto(tmp_path, "m.yaml", texto))


def test_por_trozos_solo_se_leen_los_candidatos_y_cada_uno_con_su_tope(monkeypatch: pytest.MonkeyPatch):
    cargador = getattr(yaml, "CSafeLoader", yaml.SafeLoader)
    hondo = "nota: Secret de ejemplo\nx: " + "[" * 300 + "]" * 300 + "\n"
    assert sincronizador._trozos_con_secret("kind: ConfigMap\n---\n" + hondo, cargador)
    leidos: list[str] = []
    original = sincronizador._documentos_con_secret

    def contar(trozo: str, cargador_: type) -> bool:
        leidos.append(trozo)
        return original(trozo, cargador_)

    monkeypatch.setattr(sincronizador, "_documentos_con_secret", contar)
    texto = "# Secret de ejemplo\n" + "---\na: b\n" * 50
    assert not sincronizador._trozos_con_secret(texto, cargador)
    assert leidos == ["# Secret de ejemplo\n"]


def test_una_plantilla_de_helm_con_varios_recursos_no_es_secreto(tmp_path: Path):
    plantilla = (
        "apiVersion: v1\nkind: Service\nmetadata:\n  name: {{ .Release.Name }}\n---\n"
        "{{- if .Values.activo }}\napiVersion: apps/v1\nkind: Deployment\nspec:\n  template:\n    spec:\n"
        "      imagePullSecrets:\n        - name: {{ .Values.registro }}\n{{- end }}\n---\n"
        "apiVersion: v1\nkind: ConfigMap\ndata:\n  modo: {{ .Values.modo | quote }}\n"
    )
    assert not es_secreto_de_kubernetes(_manifiesto(tmp_path, "recursos.yaml", plantilla))


def test_un_archivo_demasiado_grande_para_revisar_cuenta_como_secret(tmp_path: Path):
    relleno = "# relleno\n" * (sincronizador.MAX_BYTES_YAML // 10 + 1)
    grande = _manifiesto(tmp_path, "grande.yaml", relleno + "base: &tipo Secret\nkind: *tipo\n")
    assert es_secreto_de_kubernetes(grande)
    con_bom = _manifiesto(tmp_path, "con-bom.yaml", relleno + "kind:\n\ufeff!!binary U2VjcmV0\n")
    assert es_secreto_de_kubernetes(con_bom)
    # Un «!» que no puede ser una etiqueta binaria («!=», «Bonjour !») no vuelve candidato al archivo.
    script = _manifiesto(tmp_path, "script.yaml", 'x: "[ $A != b ] && echo Bonjour !"\n' * 60_000)
    assert not es_secreto_de_kubernetes(script)
    # Sin mencionar «Secret» ni llevar etiquetas de YAML no hay nada que revisar.
    corriente = _manifiesto(
        tmp_path, "corriente.yaml", "clave: 1\n" * (sincronizador.MAX_BYTES_YAML // 9 + 1)
    )
    assert not es_secreto_de_kubernetes(corriente)


def test_patrones_de_exclusion():
    exclusiones = Exclusiones(
        ["*.log", "node_modules", "docs/*.pdf", "config/**/local.*", "/tmp", "./build/"]
    )
    assert exclusiones.excluye("a/b/registro.LOG")  # sin distinguir mayúsculas
    assert exclusiones.excluye("node_modules") and exclusiones.excluye("web/node_modules")
    assert exclusiones.excluye("docs/manual.pdf")
    assert not exclusiones.excluye("otros/docs/manual.pdf") and not exclusiones.excluye("docs/a/manual.pdf")
    assert exclusiones.excluye("config/local.yaml") and exclusiones.excluye("config/qa/x/local.json")
    assert exclusiones.excluye("tmp") and not exclusiones.excluye(
        "src/tmp"
    )  # con «/» al inicio, desde la raíz
    assert exclusiones.excluye("build") and not exclusiones.excluye("src/build")
    assert not exclusiones.excluye("src/main.py")
    base = Exclusiones(sincronizador.EXCLUSION_BASE)
    assert all(
        base.excluye(nombre)
        for nombre in (".env-qa", ".env_qa", ".envrc", "cwallet.sso", "llave.ppk", "a.keystore", "b.kdbx")
    )
    # Los archivos de variables con el nombre al frente también.
    assert all(base.excluye(nombre) for nombre in ("config/qa.env", "deploy/secrets.env", "produccion.env"))
    assert not base.excluye("environment.ts") and not base.excluye("envio.py")
    assert not base.excluye("src/env/config.py") and not base.excluye("app.environment.ts")


# ---------------------------------------------------------------------- enlaces
def test_no_copia_enlaces_simbolicos(tmp_path: Path):
    fuera = tmp_path / "fuera.txt"
    fuera.write_text("no debe copiarse", encoding="utf-8")
    origen = tmp_path / "origen"
    origen.mkdir()
    (origen / "bien.py").write_text("x = 1\n", encoding="utf-8")
    try:
        (origen / "enlace.py").symlink_to(fuera)
    except OSError:  # Windows sin modo de desarrollador no permite enlaces simbólicos a archivos
        pytest.skip("este sistema no permite crear enlaces simbólicos a archivos")
    copiados, excluidos = sincronizador._copiar_filtrado(origen, tmp_path / "copia", Exclusiones([]))
    assert (copiados, excluidos) == (1, 1) and archivos(tmp_path / "copia") == {"bien.py"}


def test_no_copia_ni_sigue_uniones_ni_enlaces_a_carpetas(tmp_path: Path, carpeta_ajena: Path):
    origen = tmp_path / "origen"
    origen.mkdir()
    (origen / "bien.py").write_text("x = 1\n", encoding="utf-8")
    crear_enlace_a_carpeta(origen / "enlace", carpeta_ajena)
    copiados, excluidos = sincronizador._copiar_filtrado(origen, tmp_path / "copia", Exclusiones([]))
    assert (copiados, excluidos) == (1, 1) and archivos(tmp_path / "copia") == {"bien.py"}
    # Si la carpeta del código misma es un enlace, no se copia nada.
    crear_enlace_a_carpeta(tmp_path / "raiz-enlazada", carpeta_ajena)
    with pytest.raises(ErrorSincronizacion, match="es un enlace"):
        sincronizador._copiar_filtrado(tmp_path / "raiz-enlazada", tmp_path / "otra-copia", Exclusiones([]))
    # Al borrar lo temporal no se entra al enlace: el archivo de fuera conserva su permiso.
    sincronizador._borrar(origen)
    assert not origen.exists() and intacta(carpeta_ajena)


def test_git_no_sigue_una_ruta_que_es_un_enlace(tmp_path: Path, carpeta_ajena: Path):
    traido = tmp_path / "traido"
    traido.mkdir()
    crear_enlace_a_carpeta(traido / "backend", carpeta_ajena)
    with pytest.raises(ErrorSincronizacion, match="la ruta backend es un enlace"):
        sincronizador._subcarpeta(traido, "backend")
    assert intacta(carpeta_ajena)
    # Un enlace en un tramo intermedio: «a/b» no es un enlace, pero por «a» queda fuera de lo traído.
    (carpeta_ajena / "b").mkdir()
    crear_enlace_a_carpeta(traido / "a", carpeta_ajena)
    with pytest.raises(ErrorSincronizacion, match="la ruta a/b es un enlace"):
        sincronizador._subcarpeta(traido, "a/b")
    assert intacta(carpeta_ajena)


def test_svn_no_sigue_lo_exportado_si_es_un_enlace(
    tmp_path: Path, carpeta_ajena: Path, temporal: Path, monkeypatch
):
    # En Unix, svn export deja un enlace si la ruta apunta a un nodo svn:special; aquí se simula con una unión.
    def exportar(origen: OrigenCodigo, destino: Path) -> tuple[str, str]:
        crear_enlace_a_carpeta(destino, carpeta_ajena)
        return "1", "1"

    monkeypatch.setattr(sincronizador, "_exportar_svn", exportar)
    app = AppCatalogo(
        nombre="svc",
        tipo="otro",
        repositorio=tmp_path / "repos" / "svc",
        origen_codigo=OrigenCodigo(
            tipo="svn", url="https://svn.ejemplo.test/repositorio/svc", ruta="backend"
        ),
    )
    with pytest.raises(ErrorSincronizacion, match="es un enlace"):
        sincronizador.sincronizar_app(app)
    assert not (tmp_path / "repos" / "svc").exists() and restos(tmp_path / "repos") == []
    assert list(temporal.iterdir()) == [] and intacta(carpeta_ajena)  # se quitó el enlace, no lo de fuera


# ---------------------------------------------------------------------- solo lectura y reemplazo
def test_los_archivos_copiados_son_de_solo_lectura(tmp_path: Path, origen_git: dict[str, str]):
    ruta = escribir_catalogo(tmp_path, [app_con_origen("svc", "git", origen_git["url"], ruta="backend")])
    assert main(["--catalogo", str(ruta)]) == 0
    escritura = stat.S_IWUSR | stat.S_IWGRP | stat.S_IWOTH
    copiados = [p for p in (tmp_path / "repos" / "svc").rglob("*") if p.is_file()]
    assert copiados and all(not p.stat().st_mode & escritura for p in copiados)


def test_el_reemplazo_es_atomico(tmp_path: Path, origen_git: dict[str, str], monkeypatch, capsys):
    url = origen_git["url"]
    destino = tmp_path / "repos" / "svc"

    def sincronizar(**origen: Any) -> int:
        ruta = escribir_catalogo(tmp_path, [app_con_origen("svc", "git", url, ruta="backend", **origen)])
        return main(["--catalogo", str(ruta)])

    assert sincronizar() == 0
    antes = contenido_de(destino)
    assert "logs/app.log" in antes

    # Una falla después de copiar y antes de reemplazar no toca la copia anterior.
    def falla(_raiz: Path) -> None:
        raise OSError(28, "No queda espacio en el disco (ficticio)")

    with monkeypatch.context() as parche:
        parche.setattr(sincronizador, "_marcar_solo_lectura", falla)
        assert sincronizar(excluir=["*.log"]) == 1
    salida = capsys.readouterr().out
    assert "svc: no se copió; la copia anterior queda como estaba." in salida
    assert "No queda espacio en el disco (ficticio)" in salida
    assert contenido_de(destino) == antes
    assert restos(tmp_path / "repos") == []

    # Una revisión que no existe, tampoco.
    assert sincronizar(revision="rama-que-no-existe") == 1
    assert contenido_de(destino) == antes
    assert restos(tmp_path / "repos") == []

    # Una copia sin ningún archivo (todo quedó excluido) tampoco reemplaza a una buena.
    assert sincronizar(excluir=["*"]) == 1
    assert "no quedó ningún archivo para copiar" in capsys.readouterr().out
    assert contenido_de(destino) == antes
    assert restos(tmp_path / "repos") == []

    # Una copia que sí termina reemplaza a la anterior completa: lo que ya no se copia desaparece.
    assert sincronizar(revision="mantenimiento-1", excluir=["*.log"]) == 0
    assert "logs/app.log" not in archivos(destino)
    assert contenido_revision(destino)["revision"] == origen_git["primero"]
    assert restos(tmp_path / "repos") == []


def _sincronizar_y_fallar_al_mover(
    tmp_path: Path, url: str, monkeypatch: pytest.MonkeyPatch, fallan: set[str]
) -> tuple[dict[str, bytes], int]:
    """Copia una vez y luego otra con os.replace fallando al mover las carpetas con esos nombres."""
    ruta = escribir_catalogo(tmp_path, [app_con_origen("svc", "git", url, ruta="backend")])
    assert main(["--catalogo", str(ruta)]) == 0
    antes = contenido_de(tmp_path / "repos" / "svc")
    reemplazar = os.replace

    def falla(origen: Any, destino: Any) -> None:
        if Path(origen).name in fallan:
            raise OSError(13, "Acceso denegado (ficticio)")
        reemplazar(origen, destino)

    with monkeypatch.context() as parche:
        parche.setattr(sincronizador.os, "replace", falla)
        salida = main(["--catalogo", str(ruta)])
    return antes, salida


def test_si_no_se_puede_poner_la_copia_nueva_vuelve_la_anterior(
    tmp_path: Path, origen_git: dict[str, str], temporal: Path, monkeypatch, capsys
):
    antes, salida = _sincronizar_y_fallar_al_mover(tmp_path, origen_git["url"], monkeypatch, {"copia"})
    assert salida == 1
    texto = capsys.readouterr().out
    assert "svc: no se copió; la copia anterior queda como estaba." in texto
    assert "Acceso denegado (ficticio)" in texto
    assert contenido_de(tmp_path / "repos" / "svc") == antes  # la anterior volvió completa
    assert restos(tmp_path / "repos") == [] and list(temporal.iterdir()) == []


def test_si_tampoco_vuelve_la_anterior_se_conserva_y_se_avisa(
    tmp_path: Path, origen_git: dict[str, str], monkeypatch, capsys
):
    antes, salida = _sincronizar_y_fallar_al_mover(
        tmp_path, origen_git["url"], monkeypatch, {"copia", "anterior"}
    )
    assert salida == 1
    texto = capsys.readouterr().out
    assert "svc: no se copió y la copia anterior quedó fuera de su lugar" in texto
    assert "la copia anterior queda como estaba" not in texto
    assert not (tmp_path / "repos" / "svc").exists()
    # La única copia anterior no se borra: queda completa en la carpeta temporal y Problemas dice dónde.
    [resto] = restos(tmp_path / "repos")
    anterior = tmp_path / "repos" / resto / "anterior"
    assert contenido_de(anterior) == antes and resto in texto

    # La corrida siguiente copia de nuevo y avisa del resto, sin borrarlo.
    ruta = tmp_path / "apps.yaml"
    assert main(["--catalogo", str(ruta)]) == 0
    texto = capsys.readouterr().out
    assert "Avisos (1):" in texto and f"{resto} de una corrida interrumpida" in texto
    assert anterior.is_dir() and (tmp_path / "repos" / "svc" / ".revision").is_file()
    sincronizador._borrar(tmp_path / "repos" / resto)


def test_avisa_de_los_restos_de_una_corrida_interrumpida(tmp_path: Path, temporal: Path, capsys):
    junto_a_las_copias = tmp_path / "repos" / ".svc.sincronizando-ab12cd"
    junto_a_las_copias.mkdir(parents=True)
    descarga = temporal / "agente-sincronizar-ef34gh"
    descarga.mkdir()
    url = (tmp_path / "no-existe").as_uri()  # local: la copia falla sin salir del equipo
    main(["--catalogo", str(escribir_catalogo(tmp_path, [app_con_origen("svc", "git", url)]))])
    salida = capsys.readouterr().out
    assert "Avisos (2):" in salida
    assert ".svc.sincronizando-ab12cd de una corrida interrumpida" in salida
    assert "agente-sincronizar-ef34gh de una corrida interrumpida" in salida
    assert junto_a_las_copias.is_dir() and descarga.is_dir()  # se avisan, no se borran


def _en_la_descarga(ruta: Any, nombre: str) -> bool:
    """¿Es ``nombre`` dentro de lo que trajo el sincronizador a la carpeta temporal del sistema?"""
    if not isinstance(ruta, str | os.PathLike):  # shutil.rmtree también lista con descriptores
        return False
    texto = os.fspath(ruta)
    return sincronizador.PREFIJO_DESCARGA in texto and Path(texto).name == nombre


@pytest.mark.parametrize("que_falla", ["archivo", "carpeta"])
def test_lo_que_no_se_puede_leer_detiene_la_copia(
    tmp_path: Path, origen_git: dict[str, str], temporal: Path, monkeypatch, capsys, que_falla: str
):
    # Como una ruta de más de 260 caracteres en Windows sin rutas largas: is_file() daba False y os.walk se
    # saltaba la carpeta, así que la copia salía incompleta, con «Sin problemas».
    ruta = escribir_catalogo(tmp_path, [app_con_origen("svc", "git", origen_git["url"], ruta="backend")])
    assert main(["--catalogo", str(ruta)]) == 0
    destino = tmp_path / "repos" / "svc"
    antes = contenido_de(destino)
    capsys.readouterr()

    if que_falla == "archivo":
        nombre = "secretos_util.py"

        def sin_el_archivo(funcion: Any) -> Any:
            def envuelta(ruta: Any, *args: Any, **opciones: Any) -> Any:
                if _en_la_descarga(ruta, nombre):
                    raise FileNotFoundError(2, "No se encuentra la ruta (ficticio)", os.fspath(ruta))
                return funcion(ruta, *args, **opciones)

            return envuelta

        monkeypatch.setattr(os, "lstat", sin_el_archivo(os.lstat))
        monkeypatch.setattr(os, "stat", sin_el_archivo(os.stat))
    else:
        nombre = "docs"
        listar, fallas = os.scandir, []

        def sin_permiso(ruta: Any = ".") -> Any:
            if _en_la_descarga(ruta, nombre) and not fallas:  # solo la primera vez: después se puede borrar
                fallas.append(ruta)
                raise PermissionError(13, "Acceso denegado (ficticio)", os.fspath(ruta))
            return listar(ruta)

        monkeypatch.setattr(os, "scandir", sin_permiso)

    assert main(["--catalogo", str(ruta)]) == 1
    salida = capsys.readouterr().out
    assert "svc: no se copió; la copia anterior queda como estaba." in salida
    assert "no se pudo leer" in salida and nombre in salida and "(ficticio)" in salida
    assert contenido_de(destino) == antes
    assert restos(tmp_path / "repos") == [] and list(temporal.iterdir()) == []


def test_si_no_puede_borrar_lo_temporal_lo_dice_en_problemas(
    tmp_path: Path, origen_git: dict[str, str], temporal: Path, monkeypatch, capsys
):
    borrar = shutil.rmtree

    def no_borra_la_descarga(carpeta: Any, *args: Any, **opciones: Any) -> None:
        if Path(carpeta).name.startswith(sincronizador.PREFIJO_DESCARGA):
            return  # como si otro programa tuviera abierto un archivo de la descarga
        borrar(carpeta, *args, **opciones)

    ruta = escribir_catalogo(tmp_path, [app_con_origen("svc", "git", origen_git["url"], ruta="backend")])
    with monkeypatch.context() as parche:
        parche.setattr(sincronizador.shutil, "rmtree", no_borra_la_descarga)
        assert main(["--catalogo", str(ruta)]) == 1
    salida = capsys.readouterr().out
    [descarga] = list(temporal.iterdir())
    assert "svc: revisión" in salida and (tmp_path / "repos" / "svc" / ".revision").is_file()  # sí se copió
    assert f"svc: no se pudo borrar la carpeta temporal {descarga}; bórrala a mano" in salida
    assert "Sin problemas" not in salida
    assert sincronizador._borrar(descarga)


def test_un_error_inesperado_en_una_app_no_detiene_a_las_demas(
    tmp_path: Path, origen_git: dict[str, str], monkeypatch, capsys
):
    sincronizar = sincronizador.sincronizar_app

    def falla_con_uno(app: AppCatalogo, *args: Any) -> Any:
        if app.nombre == "uno":
            raise KeyError("quizas")  # como el de un constructor de PyYAML ante «!!bool quizas»
        return sincronizar(app, *args)

    monkeypatch.setattr(sincronizador, "sincronizar_app", falla_con_uno)
    url = origen_git["url"]
    ruta = escribir_catalogo(
        tmp_path,
        [
            app_con_origen("uno", "git", url, ruta="backend"),
            app_con_origen("dos", "git", url, ruta="backend"),
        ],
    )
    assert main(["--catalogo", str(ruta)]) == 1
    captura = capsys.readouterr()
    assert "uno: no se copió por un error inesperado" in captura.out and "dos: revisión" in captura.out
    assert "Problemas (1):" in captura.out and "uno: error inesperado (KeyError: 'quizas')" in captura.out
    assert "Traceback" in captura.err  # el detalle, para quien tenga que corregirlo


# ---------------------------------------------------------------------- dónde queda la copia
def test_no_reemplaza_una_carpeta_que_no_dejo_el_sincronizador(tmp_path: Path, capsys):
    ajena = tmp_path / "repos" / "svc"
    ajena.mkdir(parents=True)
    (ajena / "notas.txt").write_text("trabajo de alguien", encoding="utf-8")
    url = (tmp_path / "no-existe").as_uri()  # nunca se consulta: el destino se revisa antes
    ruta = escribir_catalogo(tmp_path, [app_con_origen("svc", "git", url)])
    assert main(["--catalogo", str(ruta)]) == 1
    assert "no la dejó agente-sincronizar (no tiene su .revision)" in capsys.readouterr().out
    assert (ajena / "notas.txt").read_text(encoding="utf-8") == "trabajo de alguien"


@pytest.mark.parametrize(
    "revision",
    [
        pytest.param("revision: 999999\n", id="de-otra-herramienta"),
        pytest.param("# Escrito por agente-sincronizar: incompleto\nrevision: 1\n", id="sin-las-claves"),
        pytest.param(
            "tipo: git\nurl: x\nrevision: 1\nfecha: 2026-12-01T00:00:00+00:00\n# Escrito por agente-sincronizar: x\n",
            id="marca-fuera-de-lugar",
        ),
    ],
)
def test_un_revision_cualquiera_no_basta_para_reemplazar(tmp_path: Path, capsys, revision: str):
    # Un .revision versionado por el repositorio o escrito a mano no hace que la carpeta sea del sincronizador.
    ajena = tmp_path / "repos" / "svc"
    ajena.mkdir(parents=True)
    (ajena / ".revision").write_text(revision, encoding="utf-8")
    (ajena / "trabajo-sin-subir.py").write_text("x = 1\n", encoding="utf-8")
    url = (tmp_path / "no-existe").as_uri()
    assert main(["--catalogo", str(escribir_catalogo(tmp_path, [app_con_origen("svc", "git", url)]))]) == 1
    assert "no la dejó agente-sincronizar" in capsys.readouterr().out
    assert (ajena / "trabajo-sin-subir.py").is_file()


@pytest.mark.parametrize("metadatos", [".git", ".svn"])
def test_no_reemplaza_una_copia_de_trabajo(tmp_path: Path, capsys, metadatos: str):
    copia_de_trabajo = tmp_path / "repos" / "svc"
    (copia_de_trabajo / metadatos).mkdir(parents=True)
    (copia_de_trabajo / "cambio-local.py").write_text("x = 1\n", encoding="utf-8")
    url = (tmp_path / "no-existe").as_uri()
    assert main(["--catalogo", str(escribir_catalogo(tmp_path, [app_con_origen("svc", "git", url)]))]) == 1
    assert f"es una copia de trabajo ({metadatos})" in capsys.readouterr().out
    assert (copia_de_trabajo / "cambio-local.py").is_file()


def proyecto_de_git(tmp_path: Path, gitignore: bytes | None = None) -> Path:
    """Una copia de trabajo de git vacía, como la del proyecto del agente, con ese .gitignore."""
    proyecto = tmp_path / "proyecto"
    correr(["git", "init", "--quiet", str(proyecto)], entorno_git(tmp_path / "gitconfig-vacio"))
    if gitignore is not None:
        (proyecto / ".gitignore").write_bytes(gitignore)
    return proyecto


def catalogo_con_repositorio(carpeta: Path, url: str, repositorio: str, nombre: str = "svc") -> Path:
    app = app_con_origen(nombre, "git", url, ruta="backend")
    app["repositorio"] = repositorio
    return escribir_catalogo(carpeta, [app])


def test_dentro_de_un_proyecto_de_git_la_copia_va_en_repos_y_git_la_ignora(
    tmp_path: Path, origen_git: dict[str, str], capsys
):
    proyecto = proyecto_de_git(tmp_path)
    (proyecto / "config").mkdir()
    url = origen_git["url"]

    # En repos/ de la raíz, pero sin un .gitignore que la ignore: no se copia ni se crea ninguna carpeta.
    ruta = catalogo_con_repositorio(proyecto / "config", url, "../repos/svc")
    assert main(["--catalogo", str(ruta)]) == 1
    salida = capsys.readouterr().out
    assert "queda dentro de la copia de trabajo de git" in salida and "git no la ignora" in salida
    assert not (proyecto / "repos").exists()  # la carpeta de la consulta a git también se borró

    # Con el .gitignore de este proyecto (repos/ a cualquier nivel), git la ignora y la copia procede.
    (proyecto / ".gitignore").write_text((RAIZ / ".gitignore").read_text(encoding="utf-8"), encoding="utf-8")
    assert main(["--catalogo", str(ruta)]) == 0
    assert (proyecto / "repos" / "svc" / ".revision").is_file()

    # Con «repositorio: repos/svc» desde config/, la copia quedaría en config/repos/svc: git y svn la ignoran,
    # pero Claude Code solo tiene negada ./repos/**, así que no se copia.
    ruta = catalogo_con_repositorio(proyecto / "config", url, "repos/svc")
    assert main(["--catalogo", str(ruta)]) == 1
    salida = capsys.readouterr().out
    assert "fuera de su carpeta repos/" in salida and "(.git)" in salida
    assert not (proyecto / "config" / "repos").exists()


def test_dentro_de_una_copia_de_trabajo_de_svn_la_copia_va_en_repos(
    tmp_path: Path, origen_git: dict[str, str], capsys
):
    # Quien tiene el proyecto solo como copia de trabajo de svn (sin .git) tampoco deja la copia en config/repos.
    proyecto = tmp_path / "proyecto-svn"
    (proyecto / ".svn").mkdir(parents=True)  # la raíz de una copia de trabajo de svn 1.7 o posterior
    (proyecto / "config").mkdir()
    url = origen_git["url"]
    assert main(["--catalogo", str(catalogo_con_repositorio(proyecto / "config", url, "repos/svc"))]) == 1
    salida = capsys.readouterr().out
    assert "queda dentro de la copia de trabajo" in salida and "(.svn) y fuera de su carpeta repos/" in salida
    assert not (proyecto / "config" / "repos").exists()
    # En repos/ de la raíz sí.
    assert main(["--catalogo", str(catalogo_con_repositorio(proyecto / "config", url, "../repos/svc"))]) == 0
    assert (proyecto / "repos" / "svc" / ".revision").is_file()


def test_git_reconoce_un_patron_de_carpeta_aunque_la_copia_aun_no_exista(
    tmp_path: Path, origen_git: dict[str, str], capsys
):
    # «/repos/svc/» solo coincide con lo que git sabe que es una carpeta: se consulta con la carpeta ya creada.
    proyecto = proyecto_de_git(tmp_path, b"/repos/svc/\n")
    ruta = catalogo_con_repositorio(proyecto, origen_git["url"], "repos/svc")
    assert main(["--catalogo", str(ruta)]) == 0
    assert (proyecto / "repos" / "svc" / ".revision").is_file()

    # Con un .gitignore en CRLF con una línea en blanco, una carpeta que git no ignora sigue rechazada: git lee
    # esa línea como un patrón vacío que coincide con cualquier ruta terminada en «/».
    (proyecto / ".gitignore").write_bytes(b"*.log\r\n\r\n/repos/svc/\r\n")
    ruta = catalogo_con_repositorio(proyecto, origen_git["url"], "repos/otra", nombre="otra")
    assert main(["--catalogo", str(ruta)]) == 1
    assert "git no la ignora" in capsys.readouterr().out
    assert not (proyecto / "repos" / "otra").exists()


@pytest.mark.parametrize("falla", ["codigo-de-salida", "sin-git"])
def test_si_git_no_puede_comprobar_que_la_ignore_no_copia(
    tmp_path: Path, origen_git: dict[str, str], monkeypatch, capsys, falla: str
):
    proyecto = proyecto_de_git(tmp_path, b"repos/\n")
    correr_original = sincronizador._correr

    def check_ignore_falla(argumentos: list[str], *args: Any, **opciones: Any) -> Any:
        if "check-ignore" not in argumentos:
            return correr_original(argumentos, *args, **opciones)
        if falla == "sin-git":
            raise ErrorSincronizacion("no se encontró el programa git (ficticio)")
        return subprocess.CompletedProcess(argumentos, 128, b"", b"fatal: ficticio")

    monkeypatch.setattr(sincronizador, "_correr", check_ignore_falla)
    assert main(["--catalogo", str(catalogo_con_repositorio(proyecto, origen_git["url"], "repos/svc"))]) == 1
    assert "no se pudo comprobar con git check-ignore que la ignore" in capsys.readouterr().out
    assert not (proyecto / "repos").exists()


def test_dos_apps_no_comparten_carpeta(tmp_path: Path, capsys):
    url = (tmp_path / "no-existe").as_uri()  # local: ninguna copia sale del equipo
    uno, dos = app_con_origen("uno", "git", url), app_con_origen("dos", "git", url)
    dos["repositorio"] = uno["repositorio"]
    assert main(["--catalogo", str(escribir_catalogo(tmp_path, [uno, dos]))]) == 1
    salida = capsys.readouterr().out
    assert "dos: su repositorio es la misma carpeta que el de uno" in salida
    assert "uno: su repositorio es la misma carpeta que el de dos" in salida
    assert "copiando" not in salida


def test_una_app_no_queda_dentro_de_la_carpeta_de_otra(tmp_path: Path, capsys):
    url = (tmp_path / "no-existe").as_uri()
    uno, dos = app_con_origen("uno", "git", url), app_con_origen("dos", "git", url)
    dos["repositorio"] = "repos/uno/dos"
    tres = app_con_origen("tres", "git", url)
    cuatro = {"nombre": "cuatro", "tipo": "otro", "namespace": "qa", "repositorio": "repos/tres/cuatro"}
    # Una app sin origen_codigo que lee la misma carpeta sí se permite: nadie más escribe ahí.
    cinco = app_con_origen("cinco", "git", url)
    seis = {"nombre": "seis", "tipo": "otro", "namespace": "qa", "repositorio": "repos/cinco"}
    ruta = escribir_catalogo(tmp_path, [uno, dos, tres, cuatro, cinco, seis])
    assert main(["--catalogo", str(ruta)]) == 1
    salida = capsys.readouterr().out
    assert "uno: el repositorio de dos está dentro del suyo y reemplazar la copia lo borraría" in salida
    assert "dos: su repositorio está dentro del de uno" in salida
    assert "tres: el repositorio de cuatro está dentro del suyo" in salida
    assert "cinco: copiando" in salida
    assert not any(f"{nombre}: copiando" in salida for nombre in ("uno", "dos", "tres"))

    # Con --app también: se compara con todo el catálogo.
    assert main(["--catalogo", str(ruta), "--app", "uno"]) == 1
    assert "uno: el repositorio de dos está dentro del suyo" in capsys.readouterr().out


# ---------------------------------------------------------------------- opciones y errores
def test_opcion_app(tmp_path: Path, origen_git: dict[str, str], capsys):
    url = origen_git["url"]
    ruta = escribir_catalogo(
        tmp_path,
        [
            app_con_origen("uno", "git", url, ruta="backend"),
            app_con_origen("dos", "git", url, ruta="backend"),
            {"nombre": "sin-origen", "tipo": "otro", "namespace": "qa"},
        ],
    )
    assert main(["--catalogo", str(ruta), "--app", "uno"]) == 0
    assert (tmp_path / "repos" / "uno" / ".revision").is_file() and not (tmp_path / "repos" / "dos").exists()
    salida = capsys.readouterr().out
    assert "uno: revisión" in salida and "dos:" not in salida and "Sin origen_codigo" not in salida

    assert main(["--catalogo", str(ruta), "--app", "sin-origen", "--app", "no-existe"]) == 1
    salida = capsys.readouterr().out
    assert "sin-origen: no declara origen_codigo" in salida and "no-existe: no está en el catálogo" in salida
    assert "Problemas (2):" in salida

    # Sin --app se copian las que tienen origen_codigo y se avisa de las demás.
    assert main(["--catalogo", str(ruta)]) == 0
    salida = capsys.readouterr().out
    assert (
        "Sin origen_codigo, no se copian: sin-origen" in salida
        and "Sin problemas: 2 apps copiadas." in salida
    )


def test_url_que_no_responde(tmp_path: Path, temporal: Path, capsys):
    if not HAY_GIT:
        pytest.skip(MOTIVO_SIN_GIT)
    url = (tmp_path / "no-existe").as_uri()
    ruta = escribir_catalogo(tmp_path, [app_con_origen("svc", "git", url)])
    assert main(["--catalogo", str(ruta)]) == 1
    salida = capsys.readouterr().out
    assert "svc: git terminó con error" in salida and "Problemas (1):" in salida
    assert not (tmp_path / "repos" / "svc").exists() and restos(tmp_path / "repos") == []
    assert list(temporal.iterdir()) == []


@pytest.mark.parametrize(
    ("origen", "mensaje"),
    [
        pytest.param(
            {"tipo": "svn", "url": "https://usuario:clave-ficticia@svn.ejemplo.test/repositorio/app"},
            "la dirección no puede llevar usuario ni contraseña",
            id="usuario-y-clave",
        ),
        pytest.param(
            {"tipo": "git", "url": "https://token-ficticio@git.ejemplo.test/grupo/app.git"},
            "la dirección no puede llevar usuario ni contraseña",
            id="token-como-usuario",
        ),
        pytest.param(
            {"tipo": "git", "url": "https://git.ejemplo.test/grupo/app.git?private_token=ficticio"},
            "no puede llevar parámetros",
            id="token-en-parametros",
        ),
        pytest.param(
            {"tipo": "svn", "url": "ftp://svn.ejemplo.test/repositorio"},
            "el esquema ftp:// no se acepta para svn",
            id="esquema",
        ),
        pytest.param(
            {"tipo": "svn", "url": "repositorio/app"}, "no es una dirección de svn válida", id="sin-esquema"
        ),
        pytest.param(
            {"tipo": "git", "url": "--upload-pack=ficticio"}, "no es una dirección de git válida", id="opcion"
        ),
        pytest.param(
            {"tipo": "git", "url": "ssh://-oProxyCommand=calc/grupo/app.git"},
            "el servidor de la dirección no es válido",
            id="servidor-como-opcion-de-ssh",
        ),
        pytest.param(
            {"tipo": "svn", "url": "svn+ssh://-oProxyCommand=calc@svn.ejemplo.test/repositorio"},
            "el usuario de la dirección no es válido",
            id="usuario-como-opcion-de-ssh",
        ),
        pytest.param(
            {"tipo": "git", "url": "-oProxyCommand@git.ejemplo.test:grupo/app.git"},
            "no es una dirección de git válida",
            id="forma-corta-con-opcion-de-ssh",
        ),
        pytest.param(
            {"tipo": "git", "url": "https://git.ejemplo.test/a.git", "revision": "--upload-pack=x"},
            "en git la revisión es una rama",
            id="revision-opcion",
        ),
        pytest.param(
            {"tipo": "svn", "url": "https://svn.ejemplo.test/a", "ruta": "../fuera"},
            "debe ser una subcarpeta",
            id="ruta-fuera",
        ),
    ],
)
def test_un_origen_invalido_no_carga_el_catalogo(tmp_path: Path, capsys, origen, mensaje):
    ruta = escribir_catalogo(
        tmp_path,
        [
            {
                "nombre": "svc",
                "tipo": "otro",
                "namespace": "qa",
                "repositorio": "repos/svc",
                "origen_codigo": origen,
            }
        ],
    )
    assert main(["--catalogo", str(ruta)]) == 2
    captura = capsys.readouterr()
    assert mensaje in captura.err and "apps[0].origen_codigo" in captura.err
    assert "ficticio" not in captura.err  # el mensaje no repite la credencial
    assert captura.out == "" and not (tmp_path / "repos").exists()


def test_sin_origen_codigo(tmp_path: Path, capsys):
    ruta = escribir_catalogo(tmp_path, [{"nombre": "svc", "tipo": "otro", "namespace": "qa"}])
    assert main(["--catalogo", str(ruta)]) == 1
    assert "ninguna aplicación del catálogo declara origen_codigo" in capsys.readouterr().out
    # El catálogo de ejemplo carga con los campos nuevos y tampoco declara origen_codigo.
    assert main(["--catalogo", str(EJEMPLOS / "apps.yaml")]) == 1


# ---------------------------------------------------------------------- credenciales y entorno
def test_ninguna_credencial_en_los_argumentos(
    tmp_path: Path, origen_git: dict[str, str], origen_svn: dict[str, str], monkeypatch
):
    # El entorno de quien corre el comando puede permitir preguntas: el sincronizador las apaga de todos modos.
    monkeypatch.setenv("GIT_TERMINAL_PROMPT", "1")
    monkeypatch.setenv("GCM_INTERACTIVE", "always")
    monkeypatch.setenv("GIT_ASKPASS", "programa-que-pregunta")
    monkeypatch.setenv("SSH_ASKPASS", "programa-que-pregunta")
    llamadas: list[tuple[list[str], dict[str, Any]]] = []
    original = subprocess.run

    def espia(argumentos: Any, **opciones: Any) -> subprocess.CompletedProcess[bytes]:
        llamadas.append((argumentos, opciones))
        return original(argumentos, **opciones)

    monkeypatch.setattr(sincronizador.subprocess, "run", espia)
    ruta = escribir_catalogo(
        tmp_path,
        [
            app_con_origen("por-git", "git", origen_git["url"], ruta="backend"),
            app_con_origen("por-commit", "git", origen_git["url"], revision=origen_git["primero"]),
            app_con_origen("por-svn", "svn", origen_svn["url"], ruta="backend"),
        ],
    )
    assert main(["--catalogo", str(ruta)]) == 0
    assert {argumentos[0] for argumentos, _ in llamadas} == {"git", "svn"}
    for argumentos, opciones in llamadas:
        assert isinstance(argumentos, list) and not opciones.get("shell")  # lista de argumentos, sin shell
        assert opciones["stdin"] is subprocess.DEVNULL
        assert not [a for a in argumentos if a.startswith(("--username", "--password", "--config-option"))]
        assert not [a for a in argumentos if "://" in a and "@" in a.split("://", 1)[1].split("/", 1)[0]]
        entorno = opciones["env"]
        assert entorno["GIT_TERMINAL_PROMPT"] == "0" and entorno["GCM_INTERACTIVE"] == "never"
        assert entorno["GIT_ASKPASS"] == "" and entorno["SSH_ASKPASS_REQUIRE"] == "never"
        assert "SSH_ASKPASS" not in entorno
        if argumentos[0] == "svn":
            assert "--non-interactive" in argumentos
        if argumentos[:2] == ["svn", "export"]:  # LF en cualquier sistema: no desalinea un UTF-16
            assert argumentos[argumentos.index("--native-eol") + 1] == "LF"
    assert any(argumentos[:2] == ["svn", "export"] for argumentos, _ in llamadas)


def test_las_variables_de_otro_repositorio_no_llegan_a_git(
    tmp_path: Path, origen_git: dict[str, str], monkeypatch
):
    # git exporta estas variables al correr un gancho; heredadas, el clon escribiría fuera de su carpeta.
    ajenos = {
        "GIT_INDEX_FILE": tmp_path / "indice-ajeno",
        "GIT_WORK_TREE": tmp_path / "arbol-ajeno",
        "GIT_DIR": tmp_path / "git-ajeno",
        "GIT_OBJECT_DIRECTORY": tmp_path / "objetos-ajenos",
    }
    for variable, ruta in ajenos.items():
        monkeypatch.setenv(variable, str(ruta))
    monkeypatch.setenv("GIT_CONFIG_COUNT", "1")
    monkeypatch.setenv("GIT_CONFIG_KEY_0", "core.bare")
    monkeypatch.setenv("GIT_CONFIG_VALUE_0", "true")
    monkeypatch.setenv("AGENTE_ORACLE_CLAVE", "clave-ficticia")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "clave-ficticia")
    entorno = entorno_no_interactivo()
    assert not {
        *ajenos,
        "GIT_CONFIG_COUNT",
        "GIT_CONFIG_KEY_0",
        "AGENTE_ORACLE_CLAVE",
        "ANTHROPIC_API_KEY",
    } & set(entorno)
    assert entorno["GIT_CONFIG_GLOBAL"] == os.environ["GIT_CONFIG_GLOBAL"]  # lo demás del equipo sí pasa

    ruta = escribir_catalogo(tmp_path, [app_con_origen("svc", "git", origen_git["url"], ruta="backend")])
    assert main(["--catalogo", str(ruta)]) == 0
    assert archivos(tmp_path / "repos" / "svc") == CODIGO | {
        "logs/app.log",
        "docs/manual.md",
        "docs/img/diagrama.txt",
        ".revision",
    }
    assert not any(ruta.exists() for ruta in ajenos.values())


# ---------------------------------------------------------------------- el servicio no lo usa
def test_el_servicio_no_importa_el_sincronizador(tmp_path: Path):
    # En un proceso aparte: aquí las pruebas ya lo importaron.
    codigo = (
        "import sys\n"
        "import agente_diagnostico.api.app, agente_diagnostico.fabrica, agente_diagnostico.herramientas\n"
        "import agente_diagnostico.conectores, agente_diagnostico.motor.agente\n"
        "print('agente_diagnostico.sincronizador' in sys.modules)\n"
    )
    entorno = {**os.environ, "PYTHONPATH": str(RAIZ / "src")}
    proceso = subprocess.run(
        [sys.executable, "-c", codigo], capture_output=True, text=True, env=entorno, cwd=tmp_path, check=False
    )
    assert proceso.returncode == 0, proceso.stderr
    assert proceso.stdout.strip() == "False"


PAQUETE = RAIZ / "src" / "agente_diagnostico"
PARTES_DEL_SERVICIO = (
    "api", "motor", "herramientas", "proveedores", "conectores", "almacenamiento", "seguridad",
    "fabrica.py", "config.py", "catalogo.py", "modelos.py",
    "herramientas_cli.py", "probar_oracle.py", "probar_bitacoras.py",
)  # fmt: skip
_LANZA_PROCESOS = re.compile(r"system|popen|startfile|exec\w*|spawn\w*|posix_spawn\w*|fork\w*")
# asyncio.create_subprocess_exec y _shell, y los métodos subprocess_exec y _shell del bucle de eventos.
_SUBPROCESOS_ASYNCIO = re.compile(r"(?:create_)?subprocess_(?:exec|shell)")
# Por SSH, el conector de bitácoras solo usa SFTP: ejecutar un comando o abrir una terminal remota está prohibido.
_COMANDOS_SSH = frozenset({"exec_command", "invoke_shell", "get_pty"})


def _usos_prohibidos(codigo: str) -> set[str]:
    """Lo que el código importa o llama para ejecutar comandos o usar el sincronizador, aunque sea un import
    diferido dentro de una función, con importlib, con un alias de os, con «from os import» o con getattr."""
    arbol = ast.parse(codigo)
    alias_de_os = {"os"} | {
        alias.asname
        for nodo in ast.walk(arbol)
        if isinstance(nodo, ast.Import)
        for alias in nodo.names
        if alias.name == "os" and alias.asname
    }
    usos: set[str] = set()
    for nodo in ast.walk(arbol):
        nombres: list[str] = []
        if isinstance(nodo, ast.Import):
            nombres = [alias.name for alias in nodo.names]
        elif isinstance(nodo, ast.ImportFrom):
            base = nodo.module or ""
            nombres = [base, *(f"{base}.{alias.name}" for alias in nodo.names)]
            for alias in nodo.names:
                if base == "os" and (alias.name == "*" or _LANZA_PROCESOS.fullmatch(alias.name)):
                    usos.add(f"os.{alias.name}")
                if base.split(".")[0] == "asyncio" and _SUBPROCESOS_ASYNCIO.fullmatch(alias.name):
                    usos.add(f"asyncio.{alias.name}")
        elif isinstance(nodo, ast.Constant) and isinstance(nodo.value, str):
            if re.fullmatch(r"[\w.]*(?:subprocess|sincronizador)[\w.]*", nodo.value):
                nombres = [nodo.value]
            if nodo.value in _COMANDOS_SSH:  # getattr(cliente, "exec_command")
                usos.add(f"ssh.{nodo.value}")
        elif isinstance(nodo, ast.Attribute):
            if nodo.attr in _COMANDOS_SSH:
                usos.add(f"ssh.{nodo.attr}")
            if (
                isinstance(nodo.value, ast.Name)
                and nodo.value.id in alias_de_os
                and _LANZA_PROCESOS.fullmatch(nodo.attr)
            ):
                usos.add(f"os.{nodo.attr}")
            if _SUBPROCESOS_ASYNCIO.fullmatch(nodo.attr):
                usos.add(f"asyncio.{nodo.attr}")
        elif (
            isinstance(nodo, ast.Call)
            and isinstance(nodo.func, ast.Name)
            and nodo.func.id == "getattr"
            and nodo.args
            and isinstance(nodo.args[0], ast.Name)
            and nodo.args[0].id in alias_de_os
        ):
            atributo = nodo.args[1] if len(nodo.args) > 1 else None
            if not (isinstance(atributo, ast.Constant) and isinstance(atributo.value, str)):
                usos.add("getattr(os, …)")  # un nombre que se arma al correr no se puede revisar
            elif _LANZA_PROCESOS.fullmatch(atributo.value):
                usos.add(f"os.{atributo.value}")
        usos.update(n for n in nombres if {"subprocess", "sincronizador", "pty"} & set(n.split(".")))
    return usos


def test_el_codigo_del_servicio_no_ejecuta_comandos_ni_usa_el_sincronizador():
    # Regla 1: ningún conector ni herramienta ejecuta comandos. El sincronizador vive fuera de conectores/.
    assert not (PAQUETE / "conectores" / "sincronizador.py").exists()
    archivos_del_servicio = [
        archivo
        for parte in PARTES_DEL_SERVICIO
        for archivo in ((PAQUETE / parte).rglob("*.py") if (PAQUETE / parte).is_dir() else [PAQUETE / parte])
    ]
    assert len(archivos_del_servicio) > 20
    hallazgos = {
        archivo.relative_to(PAQUETE).as_posix(): sorted(usos)
        for archivo in archivos_del_servicio
        if (usos := _usos_prohibidos(archivo.read_text(encoding="utf-8")))
    }
    assert hallazgos == {}
    # La revisión sí detecta un import diferido, como los de los conectores reales en fabrica.py.
    diferido = (
        "def preparar():\n"
        "    import subprocess\n"
        "    from agente_diagnostico import sincronizador\n"
        "    importlib.import_module('agente_diagnostico.sincronizador')\n"
        "    os.system('comando')\n"
    )
    assert _usos_prohibidos(diferido) == {"subprocess", "agente_diagnostico.sincronizador", "os.system"}
    # Y las otras formas comunes de lanzar un proceso.
    otras_formas = {
        "from os import system": {"os.system"},
        "from os import popen as abrir": {"os.popen"},
        "from os import *": {"os.*"},
        "import os as so\nso.system('comando')": {"os.system"},
        "import asyncio\nasyncio.create_subprocess_shell('comando')": {"asyncio.create_subprocess_shell"},
        "from asyncio import create_subprocess_exec": {"asyncio.create_subprocess_exec"},
        "bucle.subprocess_exec(protocolo, 'comando')": {"asyncio.subprocess_exec"},
        "getattr(os, 'system')('comando')": {"os.system"},
        "getattr(os, nombre)('comando')": {"getattr(os, …)"},
        # Por SSH: ejecutar un comando remoto o abrir una terminal.
        "cliente.exec_command('ls')": {"ssh.exec_command"},
        "canal = transporte.open_session()\ncanal.get_pty()\ncanal.invoke_shell()": {
            "ssh.get_pty",
            "ssh.invoke_shell",
        },
        "getattr(cliente, 'exec_command')('ls')": {"ssh.exec_command"},
    }
    for codigo, esperado in otras_formas.items():
        assert _usos_prohibidos(codigo) == esperado, codigo
    # Lo que no lanza procesos no se marca.
    assert (
        _usos_prohibidos("import os\nos.path.join('a', 'b')\ngetattr(os, 'sep')\nfrom os import environ")
        == set()
    )


def test_la_imagen_no_lleva_el_sincronizador():
    # Sin «**/», .dockerignore solo excluye el __pycache__ de la raíz del contexto: el .pyc del sincronizador
    # entraría a la imagen y se podría ejecutar con python aunque su .py se borre.
    ignorados = {linea.strip() for linea in (RAIZ / ".dockerignore").read_text(encoding="utf-8").splitlines()}
    assert {"**/__pycache__", "**/*.py[co]"} <= ignorados
    instrucciones = re.split(r"\n(?=\S)", (RAIZ / "Dockerfile").read_text(encoding="utf-8"))
    [instalacion] = [i for i in instrucciones if i.startswith("RUN") and "pip install" in i]
    antes, despues = instalacion.split("pip install", 1)
    assert (
        "src/agente_diagnostico/sincronizador.py" in antes and "src/agente_diagnostico/__pycache__" in antes
    )
    assert "rm -rf /app/src" in despues and "/usr/local/bin/agente-sincronizar" in despues
    assert "-name 'sincronizador*'" in despues  # la construcción falla si queda algún rastro
