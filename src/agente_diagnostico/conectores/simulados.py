"""Conectores simulados en memoria: para pruebas, demostraciones y evaluación sin tocar QA."""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import yaml

from agente_diagnostico.catalogo import validar_carpeta_bitacoras
from agente_diagnostico.conectores.base import ColumnaOracle, ErrorConector, EventoK8s, InfoPod
from agente_diagnostico.conectores.bitacoras import SesionSftp, SftpEnMemoria


def _coincide_selector(etiquetas: dict[str, str], selector: str | None) -> bool:
    if not selector:
        return True
    for parte in selector.split(","):
        clave, _, valor = parte.partition("=")
        if etiquetas.get(clave.strip()) != valor.strip():
            return False
    return True


class KubernetesSimulado:
    def __init__(self, datos: dict[str, Any] | None = None) -> None:
        datos = datos or {}
        self._pods: dict[str, list[InfoPod]] = {
            ns: [
                InfoPod(
                    nombre=p["nombre"],
                    fase=p.get("fase", "Running"),
                    reinicios=int(p.get("reinicios", 0)),
                    imagen=p.get("imagen"),
                    inicio=p.get("inicio"),
                    etiquetas=dict(p.get("etiquetas", {})),
                    imagenes=dict(p.get("imagenes", {})),
                )
                for p in pods
            ]
            for ns, pods in (datos.get("pods") or {}).items()
        }
        self._logs: dict[str, str] = dict(datos.get("logs") or {})
        self._eventos: dict[str, list[EventoK8s]] = {
            ns: [EventoK8s(**e) for e in eventos] for ns, eventos in (datos.get("eventos") or {}).items()
        }
        self._configmaps: dict[str, dict[str, str]] = dict(datos.get("configmaps") or {})
        self.lecturas: list[tuple[str, str]] = []  # (operación, recurso) para verificar en pruebas

    def listar_pods(self, namespace: str, selector: str | None) -> list[InfoPod]:
        self.lecturas.append(("listar_pods", namespace))
        return [p for p in self._pods.get(namespace, []) if _coincide_selector(p.etiquetas, selector)]

    def leer_logs(
        self, namespace: str, pod: str, contenedor: str | None, lineas: int, desde_segundos: int | None
    ) -> str:
        self.lecturas.append(("leer_logs", f"{namespace}/{pod}"))
        texto = self._logs.get(f"{namespace}/{pod}")
        if texto is None:
            raise ErrorConector(f"No hay logs para el pod {pod}")
        return "\n".join(texto.splitlines()[-lineas:])

    def listar_eventos(self, namespace: str, limite: int) -> list[EventoK8s]:
        self.lecturas.append(("listar_eventos", namespace))
        return self._eventos.get(namespace, [])[:limite]

    def leer_configmap(self, namespace: str, nombre: str) -> dict[str, str]:
        self.lecturas.append(("leer_configmap", f"{namespace}/{nombre}"))
        datos = self._configmaps.get(f"{namespace}/{nombre}")
        if datos is None:
            raise ErrorConector(f"No existe el ConfigMap {nombre} en {namespace}")
        return dict(datos)


class OracleSimulado:
    def __init__(self, datos: dict[str, Any] | None = None) -> None:
        self._esquemas: dict[str, dict[str, list[ColumnaOracle]]] = {
            esquema.upper(): {
                tabla.upper(): [
                    ColumnaOracle(
                        nombre=c["nombre"].upper(), tipo=c.get("tipo", "VARCHAR2"), nulo=c.get("nulo", True)
                    )
                    for c in columnas
                ]
                for tabla, columnas in tablas.items()
            }
            for esquema, tablas in (datos or {}).items()
        }
        self.consultas: list[tuple[str, str]] = []

    def columnas(self, esquema: str, tabla: str) -> list[ColumnaOracle] | None:
        self.consultas.append((esquema.upper(), tabla.upper()))
        return self._esquemas.get(esquema.upper(), {}).get(tabla.upper())


def _segundos(valor: object) -> float:
    """Una fecha del YAML (texto ISO o la fecha que ya leyó YAML) en segundos desde 1970; sin zona, UTC."""
    if valor is None:
        return 0.0
    fecha = valor if isinstance(valor, datetime) else datetime.fromisoformat(str(valor))
    if fecha.tzinfo is None:
        fecha = fecha.replace(tzinfo=UTC)
    return fecha.timestamp()


class BitacorasSimulado:
    """Servidor de bitácoras simulado: la misma sesión SFTP que el conector real, sobre archivos en memoria.

    ``datos``: carpeta -> {ruta relativa -> {contenido, modificado}}.
    """

    def __init__(self, datos: dict[str, Any] | None = None) -> None:
        archivos: dict[str, tuple[bytes, float]] = {}
        for carpeta, contenido_carpeta in (datos or {}).items():
            base = validar_carpeta_bitacoras(str(carpeta))
            for ruta, archivo in (contenido_carpeta or {}).items():
                archivos[f"{base}/{str(ruta).strip('/')}"] = (
                    str(archivo.get("contenido", "")).encode("utf-8"),
                    _segundos(archivo.get("modificado")),
                )
        self.sftp = SftpEnMemoria(archivos)
        self.sesiones = 0

    @contextmanager
    def abrir(self) -> Iterator[SesionSftp]:
        self.sesiones += 1
        yield SesionSftp(self.sftp)


def cargar_simulados(ruta: Path | None) -> tuple[KubernetesSimulado, OracleSimulado, BitacorasSimulado]:
    """Crea los conectores simulados desde un YAML con las claves ``kubernetes``, ``oracle`` y ``bitacoras``."""
    datos: dict[str, Any] = {}
    if ruta is not None and Path(ruta).exists():
        datos = yaml.safe_load(Path(ruta).read_text(encoding="utf-8")) or {}
    return (
        KubernetesSimulado(datos.get("kubernetes")),
        OracleSimulado(datos.get("oracle")),
        BitacorasSimulado(datos.get("bitacoras")),
    )
