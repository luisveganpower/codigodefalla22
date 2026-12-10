"""Los archivos de despliegue y el ejemplo de configuración no se quedan atrás del código."""

from __future__ import annotations

import logging
import os
import re
from pathlib import Path
from typing import Any

import pytest
import yaml

from agente_diagnostico.config import Ajustes
from agente_diagnostico.fabrica import crear_conectores
from tests.conftest import RAIZ, crear_ajustes

K8S = RAIZ / "despliegue" / "k8s"
AJUSTES = {"AGENTE_" + nombre.upper() for nombre in Ajustes.model_fields}


def _documentos(nombre: str) -> list[dict[str, Any]]:
    return [d for d in yaml.safe_load_all((K8S / nombre).read_text(encoding="utf-8")) if d]


def _documento(nombre: str, objeto: str) -> dict[str, Any]:
    return next(d for d in _documentos(nombre) if d["metadata"]["name"] == objeto)


def test_env_example_trae_todos_los_ajustes_y_ninguno_de_mas():
    mencionados = set(re.findall(r"AGENTE_[A-Z0-9_]+", (RAIZ / ".env.example").read_text(encoding="utf-8")))
    assert AJUSTES - mencionados == set(), "ajustes que .env.example no menciona"
    assert mencionados - AJUSTES == set(), "variables de .env.example que el código no conoce"


def test_env_example_se_puede_cargar_tal_cual(monkeypatch: pytest.MonkeyPatch):
    for nombre in list(os.environ):
        if nombre.startswith("AGENTE_"):
            monkeypatch.delenv(nombre)
    ajustes = Ajustes(_env_file=RAIZ / ".env.example")
    assert ajustes.proveedor == "ninguno"  # el ejemplo arranca sin IA y con todo simulado
    assert (ajustes.conector_kubernetes, ajustes.conector_oracle, ajustes.conector_bitacoras) == (
        "simulado",
    ) * 3


def test_los_manifiestos_solo_usan_ajustes_que_existen():
    config = _documento("02-configuracion.yaml", "agente-diagnostico-config")["data"]
    secretos = _documentos("03-secretos.ejemplo.yaml")[0]["stringData"]
    usados = {clave for clave in [*config, *secretos] if clave.startswith("AGENTE_")}
    assert usados - AJUSTES == set()
    assert not set(config) & set(secretos)  # nada definido dos veces
    # Lo sensible va en el Secret, nunca en el ConfigMap.
    assert not {clave for clave in config if clave.endswith(("_CLAVE", "_API_KEY", "_USUARIO", "_BD_URL"))}


def test_el_despliegue_cubre_el_lector_de_bitacoras():
    """El conector real de bitácoras pide servidor, cuenta, llave conocida del servidor y salida de red por SSH."""
    config = _documento("02-configuracion.yaml", "agente-diagnostico-config")["data"]
    secretos = _documentos("03-secretos.ejemplo.yaml")[0]["stringData"]
    assert {
        "AGENTE_CONECTOR_BITACORAS",
        "AGENTE_BITACORAS_SERVIDOR",
        "AGENTE_BITACORAS_HOSTS_CONOCIDOS",
    } <= set(config)
    assert {"AGENTE_BITACORAS_USUARIO", "AGENTE_BITACORAS_CLAVE"} <= set(secretos)

    # El disco del contenedor es de solo lectura y su usuario no tiene carpeta personal: el archivo de llaves
    # conocidas llega por un ConfigMap montado justo donde lo busca el ajuste.
    ruta = Path(config["AGENTE_BITACORAS_HOSTS_CONOCIDOS"])
    assert ruta.is_absolute()
    hosts = _documento("02-configuracion.yaml", "agente-diagnostico-hosts-conocidos")
    assert ruta.name in hosts["data"]
    pod = _documento("04-despliegue.yaml", "agente-diagnostico")["spec"]["template"]["spec"]
    volumen = next(
        v for v in pod["volumes"] if v.get("configMap", {}).get("name") == hosts["metadata"]["name"]
    )
    montaje = next(m for m in pod["containers"][0]["volumeMounts"] if m["name"] == volumen["name"])
    assert montaje["mountPath"] == str(ruta.parent) and montaje["readOnly"] is True

    red = _documentos("05-red.yaml")[0]
    assert 22 in {puerto["port"] for regla in red["spec"]["egress"] for puerto in regla["ports"]}


def test_el_contenedor_sigue_sin_privilegios_y_con_disco_de_solo_lectura():
    pod = _documento("04-despliegue.yaml", "agente-diagnostico")["spec"]["template"]["spec"]
    contenedor = pod["containers"][0]["securityContext"]
    assert pod["securityContext"]["runAsNonRoot"] is True
    assert contenedor["readOnlyRootFilesystem"] is True and contenedor["allowPrivilegeEscalation"] is False
    assert contenedor["capabilities"] == {"drop": ["ALL"]}
    escribibles = [m["name"] for m in pod["containers"][0]["volumeMounts"] if not m.get("readOnly")]
    assert escribibles == ["tmp"]


def test_en_qa_un_conector_simulado_se_avisa_al_arrancar(caplog: pytest.LogCaptureFixture):
    with caplog.at_level(logging.WARNING, logger="agente_diagnostico.fabrica"):
        crear_conectores(crear_ajustes(ambiente="qa"))
    assert "kubernetes, oracle, bitacoras" in caplog.text and "no vienen de QA" in caplog.text
    caplog.clear()
    with caplog.at_level(logging.WARNING, logger="agente_diagnostico.fabrica"):
        crear_conectores(crear_ajustes(ambiente="local"))
    assert caplog.text == ""  # en una laptop, simular es lo normal
