"""La interfaz web: archivos estáticos que sirve el mismo servicio, con una política de contenido estricta."""

import re

import pytest
from fastapi.testclient import TestClient

from agente_diagnostico.api import crear_app
from agente_diagnostico.api.app import CARPETA_INTERFAZ

TEXTO = {".html", ".css", ".js", ".mjs", ".svg", ".json", ".txt"}


@pytest.fixture
def cliente(armar):
    return TestClient(crear_app(armar(sin_ia=True)))


def _archivos(*extensiones: str):
    return [r for r in sorted(CARPETA_INTERFAZ.rglob("*")) if r.is_file() and r.suffix in extensiones]


def test_la_raiz_lleva_a_la_interfaz(cliente):
    respuesta = cliente.get("/", follow_redirects=False)
    assert respuesta.status_code == 307 and respuesta.headers["location"] == "ui/"
    assert cliente.get("/").status_code == 200  # siguiendo la redirección


def test_la_interfaz_no_pide_credencial_pero_la_api_si(cliente):
    # Los archivos estáticos no llevan datos: todo lo que muestran lo piden a la API con la credencial.
    assert cliente.get("/ui/").status_code == 200
    assert cliente.get("/incidencias").status_code == 401


def test_la_interfaz_lleva_politica_de_contenido_estricta(cliente):
    respuesta = cliente.get("/ui/")
    assert "text/html" in respuesta.headers["content-type"]
    politica = respuesta.headers["content-security-policy"]
    directivas = {d.split()[0]: d.split()[1:] for d in politica.split(";") if d.strip()}
    assert directivas["default-src"] == ["'none'"]
    assert directivas["script-src"] == ["'self'"] and directivas["style-src"] == ["'self'"]
    assert directivas["connect-src"] == ["'self'"] and directivas["frame-ancestors"] == ["'none'"]
    assert directivas["base-uri"] == ["'none'"] and directivas["form-action"] == ["'none'"]
    assert "unsafe" not in politica and "*" not in politica and "http" not in politica
    assert respuesta.headers["x-content-type-options"] == "nosniff"
    assert respuesta.headers["x-frame-options"] == "DENY"
    assert respuesta.headers["referrer-policy"] == "no-referrer"
    assert respuesta.headers["cache-control"] == "no-cache"


def test_las_respuestas_de_la_api_no_se_guardan_ni_se_incrustan(cliente):
    for ruta in ("/salud", "/incidencias", "/incidencias/INC-NOEXISTE"):
        respuesta = cliente.get(ruta, headers={"X-API-Key": "clave-de-prueba"})
        assert respuesta.headers["cache-control"] == "no-store", ruta
        assert respuesta.headers["x-content-type-options"] == "nosniff", ruta
        assert respuesta.headers["x-frame-options"] == "DENY", ruta
    # La política de contenido es de la interfaz: la documentación de la API (/docs) carga recursos propios.
    assert "content-security-policy" not in cliente.get("/salud").headers


def test_un_archivo_que_no_existe_da_404_con_los_mismos_encabezados(cliente):
    respuesta = cliente.get("/ui/no-existe.js")
    assert respuesta.status_code == 404 and "content-security-policy" in respuesta.headers
    # Nada fuera de la carpeta de la interfaz se sirve como archivo.
    for intento in (
        "/ui/../config.py",
        "/ui/%2e%2e/config.py",
        "/ui/..%2fconfig.py",
        "/ui/js/../../config.py",
    ):
        assert "RUTA_HOSTS_CONOCIDOS" not in cliente.get(intento).text, intento


def test_la_interfaz_se_puede_apagar(armar):
    cliente = TestClient(crear_app(armar(sin_ia=True, interfaz_web=False)))
    assert cliente.get("/ui/").status_code == 404
    assert cliente.get("/", follow_redirects=False).status_code == 404
    assert cliente.get("/salud").status_code == 200


def test_la_pagina_no_lleva_codigo_ni_estilos_en_linea():
    paginas = _archivos(".html")
    assert CARPETA_INTERFAZ / "index.html" in paginas
    for pagina in paginas:
        texto = pagina.read_text(encoding="utf-8")
        nombre = pagina.name
        # La política los bloquearía; aquí se detectan antes de llegar al navegador.
        assert not re.search(r"<script(?![^>]*\ssrc=)[^>]*>", texto, re.I), f"{nombre}: script en línea"
        assert not re.search(r"<style\b", texto, re.I), f"{nombre}: estilos en línea"
        assert not re.search(r"\sstyle\s*=", texto, re.I), f"{nombre}: atributo style"
        assert not re.search(r"\son[a-z]+\s*=", texto, re.I), f"{nombre}: manejador de eventos en línea"
        assert "javascript:" not in texto.lower(), f"{nombre}: dirección javascript:"


def test_el_codigo_de_la_interfaz_no_interpreta_texto_como_html():
    # Las evidencias vienen de logs y de código de QA: se muestran como texto (textContent), nunca como HTML.
    prohibido = {
        "innerHTML": r"\binnerHTML\b",
        "outerHTML": r"\bouterHTML\b",
        "insertAdjacentHTML": r"\binsertAdjacentHTML\b",
        "document.write": r"\bdocument\.write",
        "eval": r"\beval\s*\(",
        "new Function": r"\bnew\s+Function\b",
        "DOMParser": r"\bDOMParser\b",
        "createContextualFragment": r"\bcreateContextualFragment\b",
        "srcdoc": r"\bsrcdoc\b",
        "setAttribute('style')": r"setAttribute\(\s*[\'\"]style",
        "localStorage": r"\blocalStorage\b",  # la credencial solo vive en la pestaña (sessionStorage)
    }
    guiones = _archivos(".js", ".mjs")
    for guion in guiones:
        texto = guion.read_text(encoding="utf-8")
        for nombre, patron in prohibido.items():
            assert not re.search(patron, texto), f"{guion.relative_to(CARPETA_INTERFAZ)} usa {nombre}"


def test_la_interfaz_no_depende_de_recursos_externos():
    # QA es una red cerrada y nada se carga de terceros: ni bibliotecas, ni fuentes, ni imágenes.
    for archivo in _archivos(*TEXTO):
        texto = archivo.read_text(encoding="utf-8")
        externos = [
            u
            for u in re.findall(r"(?:https?:)?//[A-Za-z0-9.-]+\.[A-Za-z]{2,}[^\s\"\')]*", texto)
            if not u.startswith("http://www.w3.org/")  # espacios de nombres de SVG, no son descargas
        ]
        assert not externos, f"{archivo.relative_to(CARPETA_INTERFAZ)}: {externos[:3]}"


def test_todo_lo_que_hay_en_la_carpeta_es_texto_revisable():
    # Sin binarios ni archivos ocultos: lo que se sube al repositorio se puede leer y revisar.
    for archivo in sorted(CARPETA_INTERFAZ.rglob("*")):
        if archivo.is_file():
            assert archivo.suffix in TEXTO and not archivo.name.startswith("."), archivo.name
            assert archivo.stat().st_size < 400_000, archivo.name
