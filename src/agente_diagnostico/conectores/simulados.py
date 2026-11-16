"""Conectores simulados en memoria: para pruebas, demostraciones y evaluación sin tocar QA."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml

from agente_diagnostico.conectores.base import ColumnaOracle, ErrorConector, EventoK8s, InfoPod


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


def cargar_simulados(ruta: Path | None) -> tuple[KubernetesSimulado, OracleSimulado]:
    """Crea los conectores simulados desde un YAML con las claves ``kubernetes`` y ``oracle``."""
    datos: dict[str, Any] = {}
    if ruta is not None and Path(ruta).exists():
        datos = yaml.safe_load(Path(ruta).read_text(encoding="utf-8")) or {}
    return KubernetesSimulado(datos.get("kubernetes")), OracleSimulado(datos.get("oracle"))
