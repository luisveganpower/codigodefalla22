"""Conector real de Kubernetes con el cliente oficial. Solo lee pods, logs, eventos y ConfigMaps.

La cuenta de servicio debe tener únicamente ``get``, ``list`` y ``watch`` sobre ``pods``,
``pods/log`` y ``events`` (y ``get`` sobre los ConfigMaps permitidos). Este conector no usa ni
necesita ``pods/exec`` ni verbos de escritura (sección 5 del documento).

Estado: escrito contra la API del cliente oficial; falta probarlo contra el clúster de QA (fase 3).
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from agente_diagnostico.conectores.base import ErrorConector, EventoK8s, InfoPod

LIMITE_BYTES_LOG = 2_000_000
CONTENEDOR_POR_OMISION = "kubectl.kubernetes.io/default-container"  # anotación que también usa kubectl


def imagenes_del_pod(item: Any) -> tuple[dict[str, str], str | None]:
    """Las imágenes de un pod por contenedor y la del contenedor principal.

    Se usa la imagen del estado (la que corre) y, si el contenedor aún no tiene estado, la de la
    especificación. El principal es el de la anotación ``kubectl.kubernetes.io/default-container`` o el primero
    de la especificación, como en ``kubectl logs``. Los estados vienen ordenados por nombre: el primero puede
    ser un sidecar.
    """
    contenedores = (item.spec.containers if item.spec else None) or []
    estados = item.status.container_statuses or []
    imagenes = {c.name: c.image for c in contenedores if c.name and c.image}
    imagenes.update({e.name: e.image for e in estados if e.name and e.image})
    anotaciones = item.metadata.annotations or {}
    principal = anotaciones.get(CONTENEDOR_POR_OMISION) or (contenedores[0].name if contenedores else None)
    imagen = imagenes.get(principal) if principal else None
    if imagen is None and estados:
        imagen = estados[0].image
    return imagenes, imagen


class KubernetesReal:
    def __init__(
        self,
        *,
        en_cluster: bool = True,
        kubeconfig: Path | None = None,
        tiempo_espera_s: int = 20,
    ) -> None:
        from kubernetes import client, config  # importación perezosa (extra "k8s")

        if en_cluster:
            config.load_incluster_config()
        else:
            config.load_kube_config(config_file=str(kubeconfig) if kubeconfig else None)
        self._v1 = client.CoreV1Api()
        self._excepcion_api = client.exceptions.ApiException
        self._tiempo = tiempo_espera_s

    def _llamar(self, funcion: Any, *args: Any, **kwargs: Any) -> Any:
        try:
            return funcion(*args, _request_timeout=self._tiempo, **kwargs)
        except self._excepcion_api as exc:
            # No se propaga el cuerpo de la respuesta: puede traer detalles internos.
            raise ErrorConector(f"Kubernetes respondió {exc.status} ({exc.reason})") from exc
        except Exception as exc:  # red, tiempo agotado, configuración
            raise ErrorConector(f"No se pudo consultar Kubernetes: {type(exc).__name__}") from exc

    def listar_pods(self, namespace: str, selector: str | None) -> list[InfoPod]:
        respuesta = self._llamar(
            self._v1.list_namespaced_pod, namespace, label_selector=selector or "", limit=50
        )
        pods: list[InfoPod] = []
        for item in respuesta.items:
            estados = item.status.container_statuses or []
            imagenes, imagen = imagenes_del_pod(item)
            pods.append(
                InfoPod(
                    nombre=item.metadata.name,
                    fase=item.status.phase or "Desconocida",
                    reinicios=sum(e.restart_count or 0 for e in estados),
                    imagen=imagen,
                    inicio=item.status.start_time.isoformat() if item.status.start_time else None,
                    etiquetas=dict(item.metadata.labels or {}),
                    imagenes=imagenes,
                )
            )
        return pods

    def leer_logs(
        self, namespace: str, pod: str, contenedor: str | None, lineas: int, desde_segundos: int | None
    ) -> str:
        parametros: dict[str, Any] = {
            "tail_lines": lineas,
            "timestamps": True,
            "limit_bytes": LIMITE_BYTES_LOG,
        }
        if contenedor:
            parametros["container"] = contenedor
        if desde_segundos:
            parametros["since_seconds"] = desde_segundos
        return self._llamar(self._v1.read_namespaced_pod_log, pod, namespace, **parametros) or ""

    def listar_eventos(self, namespace: str, limite: int) -> list[EventoK8s]:
        respuesta = self._llamar(self._v1.list_namespaced_event, namespace, limit=limite)
        eventos: list[EventoK8s] = []
        for item in respuesta.items:
            objeto = item.involved_object
            eventos.append(
                EventoK8s(
                    tipo=item.type or "",
                    razon=item.reason or "",
                    objeto=f"{(objeto.kind or '').lower()}/{objeto.name}" if objeto else "",
                    mensaje=item.message or "",
                    ultima_vez=item.last_timestamp.isoformat() if item.last_timestamp else None,
                    conteo=item.count or 1,
                )
            )
        return eventos

    def leer_configmap(self, namespace: str, nombre: str) -> dict[str, str]:
        respuesta = self._llamar(self._v1.read_namespaced_config_map, nombre, namespace)
        return dict(respuesta.data or {})
