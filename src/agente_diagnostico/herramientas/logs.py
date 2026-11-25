"""obtener_logs: logs recientes y eventos de los pods de una aplicación (sección 4, inciso c)."""

from __future__ import annotations

from pydantic import Field

from agente_diagnostico.conectores.base import ErrorConector
from agente_diagnostico.herramientas.base import (
    ArgumentosBase,
    ContextoEjecucion,
    ErrorHerramienta,
    Herramienta,
    ResultadoEjecucion,
)
from agente_diagnostico.modelos import EvidenciaCruda, TipoEvidencia

MAX_PODS = 3
MAX_LINEAS_LEIDAS = 5000
CONTEXTO_LINEAS = 2


class ArgumentosLogs(ArgumentosBase):
    contiene: str | None = Field(
        default=None,
        max_length=200,
        description="Texto a buscar sin distinguir mayúsculas, por ejemplo el código de error o parte de la ruta",
    )
    lineas: int = Field(default=200, ge=10, le=1000, description="Líneas recientes a devolver por pod")
    minutos: int | None = Field(default=None, ge=1, le=1440, description="Limitar a los últimos N minutos")
    pod: str | None = Field(
        default=None, max_length=120, description="Nombre exacto de un pod de la aplicación"
    )
    incluir_eventos: bool = Field(default=False, description="Agregar los eventos recientes del namespace")


def filtrar_con_contexto(lineas: list[str], texto: str, contexto: int = CONTEXTO_LINEAS) -> list[str]:
    """Conserva las líneas que contienen el texto y unas cuantas alrededor."""
    aguja = texto.lower()
    indices: set[int] = set()
    for i, linea in enumerate(lineas):
        if aguja in linea.lower():
            indices.update(range(max(0, i - contexto), min(len(lineas), i + contexto + 1)))
    salida: list[str] = []
    anterior: int | None = None
    for i in sorted(indices):
        if anterior is not None and i != anterior + 1:
            salida.append("⋯")
        salida.append(lineas[i])
        anterior = i
    return salida


class ObtenerLogs(Herramienta):
    nombre = "obtener_logs"
    descripcion = (
        "Lee los logs recientes de los pods de una aplicación en QA (solo lectura). "
        "Usa 'contiene' para traer solo las líneas relevantes con su contexto: gasta menos y es más preciso. "
        "Cada pod devuelve una evidencia con su fase, reinicios e imagen desplegada."
    )
    Argumentos = ArgumentosLogs

    def ejecutar(self, args: ArgumentosLogs, ctx: ContextoEjecucion) -> ResultadoEjecucion:
        app = ctx.apps_permitidas[args.app]
        k8s = ctx.conectores.kubernetes
        if k8s is None:
            raise ErrorHerramienta("El conector de Kubernetes no está configurado")
        if not app.namespace:
            raise ErrorHerramienta(f"La aplicación {app.nombre} no tiene namespace en el catálogo")

        pods = k8s.listar_pods(app.namespace, app.selector_pods)
        if args.pod:
            pods = [p for p in pods if p.nombre == args.pod]
            if not pods:
                raise ErrorHerramienta(f"El pod '{args.pod}' no pertenece a la aplicación {app.nombre}")
        if not pods:
            return ResultadoEjecucion(
                senales=["sin_pods"], nota=f"No hay pods de {app.nombre} en su namespace."
            )
        pods = sorted(pods, key=lambda p: p.inicio or "", reverse=True)[:MAX_PODS]

        a_leer = min(args.lineas * 5, MAX_LINEAS_LEIDAS) if args.contiene else args.lineas
        desde = args.minutos * 60 if args.minutos else None
        evidencias: list[EvidenciaCruda] = []
        sin_coincidencias: list[str] = []
        fallidas: list[str] = []
        for pod in pods:
            try:
                texto = k8s.leer_logs(app.namespace, pod.nombre, app.contenedor, a_leer, desde)
            except ErrorConector as exc:
                # Un pod que arranca o se está reemplazando no debe impedir leer los demás.
                fallidas.append(f"{pod.nombre} (fase {pod.fase}): {exc}")
                continue
            lineas = texto.splitlines()
            if args.contiene:
                lineas = filtrar_con_contexto(lineas, args.contiene)[-args.lineas :]
                if not lineas:
                    sin_coincidencias.append(pod.nombre)
                    continue
            encabezado = (
                f"pod: {pod.nombre} · fase: {pod.fase} · reinicios: {pod.reinicios} · "
                f"imagen: {pod.imagen or 'desconocida'}"
            )
            evidencias.append(
                EvidenciaCruda(
                    tipo=TipoEvidencia.LOG,
                    app=app.nombre,
                    origen=f"pod/{pod.nombre}",
                    contenido=encabezado + "\n" + "\n".join(lineas),
                )
            )

        pods_fallidos = len(fallidas)
        if args.incluir_eventos:
            try:
                eventos = k8s.listar_eventos(app.namespace, 50)
            except ErrorConector as exc:
                eventos = []
                fallidas.append(f"eventos de {app.namespace}: {exc}")
            if eventos:
                texto = "\n".join(
                    f"{e.ultima_vez or '-'} {e.tipo} {e.razon} {e.objeto} x{e.conteo}: {e.mensaje}"
                    for e in eventos
                )
                evidencias.append(
                    EvidenciaCruda(
                        tipo=TipoEvidencia.EVENTO,
                        app=app.nombre,
                        origen=f"eventos/{app.namespace}",
                        contenido=texto,
                    )
                )

        if pods_fallidos == len(pods) and not evidencias:
            raise ErrorHerramienta("No se pudieron leer los logs de ningún pod: " + "; ".join(fallidas))

        senales: list[str] = []
        notas: list[str] = []
        if sin_coincidencias:
            notas.append(
                f"Sin coincidencias de «{args.contiene}» en: {', '.join(sin_coincidencias)} "
                f"(se revisaron hasta {a_leer} líneas por pod)."
            )
            if not any(e.tipo is TipoEvidencia.LOG for e in evidencias):
                senales.append(f"sin_coincidencias_en_logs:{app.nombre}")
        if fallidas:
            notas.append("No se pudo leer: " + "; ".join(fallidas) + ".")
            senales.append(f"logs_incompletos:{app.nombre}")
        return ResultadoEjecucion(evidencias=evidencias, senales=senales, nota=" ".join(notas) or None)
