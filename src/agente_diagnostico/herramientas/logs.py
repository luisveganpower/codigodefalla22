"""obtener_logs: logs recientes y eventos de los pods de una aplicación (sección 4, inciso c).

Si la app declara ``revision_por_imagen`` en el catálogo, compara además la imagen de cada pod (la del
contenedor del que se leen los logs) con la revisión de la copia del código (su archivo ``.revision``) y
emite una de tres señales: ``codigo_corresponde_al_desplegado``, ``codigo_distinto_al_desplegado`` o
``codigo_sin_verificar_contra_imagen``. Sin ese mapa no compara nada. Si la copia no viene del
``origen_codigo`` del catálogo (otro tipo, otra dirección u otra ruta), no compara las revisiones: queda sin
verificar.

Si la app declara ``bitacoras``, también lee los archivos de logs del servidor de bitácoras (por SFTP), que
guardan más historia que los pods: los más recientes que coinciden con el patrón del catálogo, desde el final.
Es la fuente por omisión cuando la app no tiene namespace. Las bitácoras no dicen qué imagen corría, así que
con ellas no se compara la versión del código; y el filtro de minutos descarta archivos por su fecha de
modificación, no líneas. Los archivos comprimidos no se leen.
"""

from __future__ import annotations

import time
from datetime import UTC, datetime
from typing import Literal

from pydantic import Field

from agente_diagnostico.catalogo import AppCatalogo
from agente_diagnostico.conectores.base import ConectorKubernetes, ErrorConector, InfoPod
from agente_diagnostico.conectores.repositorio import revision_corresponde, revisiones_comparables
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
MAX_ARCHIVOS = 3  # bitácoras que se leen por consulta, las más recientes
MAX_ARCHIVOS_LISTADOS = 200  # entre las que se puede pedir una por nombre
BYTES_POR_LINEA = 400  # para convertir las líneas pedidas en bytes leídos del final del archivo
MAX_BYTES_BITACORA = 2_000_000  # el mismo tope que los logs de un pod
COMPRIMIDOS = (".gz", ".tgz", ".zip", ".bz2", ".xz", ".zst", ".7z")
CODIGO_CORRESPONDE = "codigo_corresponde_al_desplegado"
CODIGO_DISTINTO = "codigo_distinto_al_desplegado"
CODIGO_SIN_VERIFICAR = "codigo_sin_verificar_contra_imagen"


class ArgumentosLogs(ArgumentosBase):
    contiene: str | None = Field(
        default=None,
        max_length=200,
        description="Texto a buscar sin distinguir mayúsculas, por ejemplo el código de error o parte de la ruta",
    )
    lineas: int = Field(
        default=200, ge=10, le=1000, description="Líneas recientes a devolver por pod o por bitácora"
    )
    minutos: int | None = Field(
        default=None,
        ge=1,
        le=1440,
        description="Limitar a los últimos N minutos; en las bitácoras, solo archivos modificados en ese lapso",
    )
    pod: str | None = Field(
        default=None, max_length=120, description="Nombre exacto de un pod de la aplicación"
    )
    incluir_eventos: bool = Field(default=False, description="Agregar los eventos recientes del namespace")
    fuente: Literal["pods", "bitacoras"] | None = Field(
        default=None,
        description=(
            "De dónde leer: 'pods' (Kubernetes) o 'bitacoras' (archivos del servidor de logs, con más historia). "
            "Sin indicarla: los pods si la aplicación tiene namespace; si no, sus bitácoras"
        ),
    )
    archivo: str | None = Field(
        default=None,
        max_length=300,
        description="Solo con bitácoras: ruta exacta de un archivo, tal como aparece en una evidencia anterior",
    )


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


def entre_comillas(nombres: list[str]) -> str:
    """``["a.log", "b.log"]`` -> ``«a.log», «b.log»``: en una nota, cada nombre de pod o de bitácora se lee como
    un nombre y no como parte de la frase."""
    return ", ".join(f"«{nombre}»" for nombre in nombres)


def ahora() -> float:
    """Segundos desde 1970; las pruebas lo reemplazan para fijar la hora."""
    return time.time()


def fecha_utc(segundos: float) -> str:
    return datetime.fromtimestamp(segundos, tz=UTC).isoformat(timespec="seconds")


def evidencia_de_eventos(k8s: ConectorKubernetes, app: AppCatalogo) -> EvidenciaCruda | None:
    """Los eventos recientes del namespace de la app, o ``None`` si no hay."""
    eventos = k8s.listar_eventos(app.namespace or "", 50)
    if not eventos:
        return None
    texto = "\n".join(
        f"{e.ultima_vez or '-'} {e.tipo} {e.razon} {e.objeto} x{e.conteo}: {e.mensaje}" for e in eventos
    )
    return EvidenciaCruda(
        tipo=TipoEvidencia.EVENTO, app=app.nombre, origen=f"eventos/{app.namespace}", contenido=texto
    )


def etiqueta_de_imagen(imagen: str | None) -> str | None:
    """La etiqueta de una imagen: ``registro:5000/grupo/app:1.4.2@sha256:…`` -> ``1.4.2``.

    Sin etiqueta, el digest (``sha256:…``); sin ninguno de los dos, ``None``.
    """
    if not imagen:
        return None
    nombre, _, digest = imagen.strip().partition("@")
    ultimo_tramo = nombre.rsplit("/", 1)[-1]  # el «:» de un puerto del registro va antes de la última «/»
    if ":" in ultimo_tramo:
        return ultimo_tramo.rsplit(":", 1)[1] or None
    return digest or None


def imagen_del_contenedor(pod: InfoPod, app: AppCatalogo) -> str | None:
    """La imagen del contenedor del que se leen los logs: el de ``contenedor`` en el catálogo o, sin él, el
    principal del pod. Un sidecar no cuenta."""
    if app.contenedor and pod.imagenes:
        return pod.imagenes.get(app.contenedor)
    return pod.imagen


def diferencias_de_origen(app: AppCatalogo, datos: dict[str, str]) -> list[str]:
    """En qué difiere el origen de la copia (su ``.revision``) del ``origen_codigo`` del catálogo.

    Vacío si coinciden o si la app no declara ``origen_codigo``. Un número de svn es de todo el repositorio y un
    commit de git, de todas sus carpetas: la misma revisión de otra rama o de otra ruta es otro código.
    """
    origen = app.origen_codigo
    if origen is None:
        return []
    diferencias: list[str] = []
    tipo = datos.get("tipo")
    if tipo != origen.tipo:
        diferencias.append(f"la copia es de {tipo or 'un tipo desconocido'} y el catálogo pide {origen.tipo}")
    if (datos.get("url") or "").rstrip("/") != origen.url.rstrip("/"):
        diferencias.append("la copia es de otra dirección (url) que la del catálogo")
    ruta, pedida = datos.get("ruta") or ".", origen.ruta or "."
    if ruta != pedida:
        diferencias.append(f"la copia es de la ruta {ruta} y el catálogo pide {pedida}")
    return diferencias


def comparar_con_imagen(
    app: AppCatalogo, imagen: str | None, copia: dict[str, str] | None
) -> tuple[str, str]:
    """La señal y su explicación: ¿el código analizado de la app es el de esta imagen?

    ``copia`` son los datos del ``.revision`` de la copia del código (``None`` si no hay).
    """
    datos = copia or {}
    revision = datos.get("revision")
    etiqueta = etiqueta_de_imagen(imagen)
    if not revision:
        return CODIGO_SIN_VERIFICAR, (
            f"versión del código: no hay archivo .revision en la copia del código de {app.nombre} (falta la "
            "copia o no la dejó agente-sincronizar); no se puede comparar con la imagen desplegada."
        )
    diferencias = diferencias_de_origen(app, datos)
    if diferencias:
        return CODIGO_SIN_VERIFICAR, (
            f"versión del código: la copia del código de {app.nombre} no viene del origen_codigo del catálogo "
            f"({'; '.join(diferencias)}). La misma revisión de otra rama o de otra carpeta es otro código: no se "
            "puede comparar con la imagen desplegada hasta volver a correr agente-sincronizar."
        )
    if etiqueta is None:
        return CODIGO_SIN_VERIFICAR, (
            f"versión del código: la imagen {imagen or 'desconocida'} no tiene etiqueta; no se puede comparar "
            f"con el código analizado (revisión {revision})."
        )
    esperada = app.revision_por_imagen.get(etiqueta)
    if esperada is None:
        return CODIGO_SIN_VERIFICAR, (
            f"versión del código: la etiqueta {etiqueta} no está en revision_por_imagen del catálogo; no se "
            f"sabe si el código analizado (revisión {revision}) es el desplegado."
        )
    tipo = datos.get("tipo")
    if not revisiones_comparables(esperada, revision, tipo):
        return CODIGO_SIN_VERIFICAR, (
            f"versión del código: revision_por_imagen da a la imagen {etiqueta} la revisión {esperada}, que no se "
            f"puede comparar con la del código analizado (revisión {revision}): en svn va el número de revisión "
            "y en git el commit (7 caracteres o más), no una etiqueta ni una rama."
        )
    corresponde = revision_corresponde(esperada, revision, datos.get("revision_exportada"), tipo)
    if corresponde:
        return CODIGO_CORRESPONDE, (
            f"versión del código: el código analizado (revisión {revision}) corresponde a la imagen {etiqueta} "
            f"(revisión {esperada})."
        )
    if corresponde is None:
        return CODIGO_SIN_VERIFICAR, (
            f"versión del código: la imagen {etiqueta} es de la revisión {esperada}, posterior a la copia del "
            f"código (revisión {revision}); hay que volver a sincronizar el código."
        )
    ruta = datos.get("ruta")
    if tipo == "git" and ruta not in (None, "", "."):
        # En git, el commit es el de todo el repositorio: uno que solo cambió otras carpetas no cambia la copia.
        return CODIGO_SIN_VERIFICAR, (
            f"versión del código: la imagen {etiqueta} es del commit {esperada} y el código analizado del commit "
            f"{revision}, pero de ese repositorio de git solo se copió la carpeta {ruta}: si los commits entre los "
            f"dos no la cambiaron, el código es el mismo. Para verificarlo, sincroniza con revision: {esperada}."
        )
    return CODIGO_DISTINTO, (
        f"versión del código: la imagen {etiqueta} es de la revisión {esperada}, pero el código analizado es "
        f"de la revisión {revision}: el código analizado no es el desplegado."
    )


class ObtenerLogs(Herramienta):
    nombre = "obtener_logs"
    descripcion = (
        "Lee los logs recientes de los pods de una aplicación en QA o, si la app los tiene, de sus archivos en "
        "el servidor de bitácoras (solo lectura). "
        "Usa 'contiene' para traer solo las líneas relevantes con su contexto: gasta menos y es más preciso. "
        "Cada pod devuelve una evidencia con su fase, reinicios e imagen desplegada; cada bitácora, con su fecha "
        "de modificación."
    )
    Argumentos = ArgumentosLogs

    def ejecutar(self, args: ArgumentosLogs, ctx: ContextoEjecucion) -> ResultadoEjecucion:
        app = ctx.apps_permitidas[args.app]
        tiene_namespace = bool(app.namespace and app.namespace.strip())
        fuente = args.fuente or ("bitacoras" if app.bitacoras is not None and not tiene_namespace else "pods")
        if fuente == "bitacoras":
            return self._de_bitacoras(app, args, ctx)
        if args.archivo:
            raise ErrorHerramienta("'archivo' es solo para las bitácoras: pide la fuente 'bitacoras'")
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
        imagenes = {pod.nombre: imagen_del_contenedor(pod, app) for pod in pods}
        version = self._comparar_version(app, list(imagenes.values()), ctx)
        version_mostrada: set[str | None] = set()
        evidencias: list[EvidenciaCruda] = []
        sin_coincidencias: list[str] = []
        fallidas: list[str] = []
        for pod in pods:
            try:
                texto = k8s.leer_logs(app.namespace, pod.nombre, app.contenedor, a_leer, desde)
            except ErrorConector as exc:
                # Un pod que arranca o se está reemplazando no debe impedir leer los demás.
                fallidas.append(f"«{pod.nombre}» (fase {pod.fase}): {exc}")
                continue
            lineas = texto.splitlines()
            if args.contiene:
                lineas = filtrar_con_contexto(lineas, args.contiene)[-args.lineas :]
                if not lineas:
                    sin_coincidencias.append(pod.nombre)
                    continue
            imagen = imagenes[pod.nombre]
            encabezado = (
                f"pod: {pod.nombre} · fase: {pod.fase} · reinicios: {pod.reinicios} · "
                f"imagen: {imagen or 'desconocida'}"
            )
            if imagen in version:  # la comparación va en la evidencia: el modelo la puede citar
                encabezado += "\n" + version[imagen][1]
                version_mostrada.add(imagen)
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
                eventos = evidencia_de_eventos(k8s, app)
            except ErrorConector as exc:  # sin los eventos, los logs que sí se leyeron siguen sirviendo
                eventos = None
                fallidas.append(f"eventos de {app.namespace}: {exc}")
            if eventos is not None:
                evidencias.append(eventos)

        if pods_fallidos == len(pods) and not evidencias:
            raise ErrorHerramienta("No se pudieron leer los logs de ningún pod: " + "; ".join(fallidas))

        senales: list[str] = []
        notas: list[str] = []
        if sin_coincidencias:
            notas.append(
                f"Sin coincidencias de «{args.contiene}» en: {entre_comillas(sin_coincidencias)} "
                f"(se revisaron hasta {a_leer} líneas por pod)."
            )
            if not any(e.tipo is TipoEvidencia.LOG for e in evidencias):
                senales.append(f"sin_coincidencias_en_logs:{app.nombre}")
        senales.extend(dict.fromkeys(senal for senal, _ in version.values()))
        # La comparación de las imágenes cuyos pods no dejaron evidencia (sin coincidencias) va en la nota.
        notas.extend(texto for imagen, (_, texto) in version.items() if imagen not in version_mostrada)
        if fallidas:
            notas.append("No se pudo leer: " + "; ".join(fallidas) + ".")
            senales.append(f"logs_incompletos:{app.nombre}")
        return ResultadoEjecucion(evidencias=evidencias, senales=senales, nota="\n".join(notas) or None)

    def _de_bitacoras(
        self, app: AppCatalogo, args: ArgumentosLogs, ctx: ContextoEjecucion
    ) -> ResultadoEjecucion:
        """Los archivos más recientes de la carpeta de bitácoras de la app, leídos desde el final."""
        if args.pod:
            raise ErrorHerramienta(
                "'pod' es solo para los pods de Kubernetes; en las bitácoras usa 'archivo'"
            )
        if app.bitacoras is None:
            raise ErrorHerramienta(f"La aplicación {app.nombre} no tiene bitácoras en el catálogo")
        conector = ctx.conectores.bitacoras
        if conector is None:
            raise ErrorHerramienta("El conector de bitácoras no está configurado")
        carpeta, patron = app.bitacoras.carpeta, app.bitacoras.patron
        a_leer = min(args.lineas * 5, MAX_LINEAS_LEIDAS) if args.contiene else args.lineas
        max_bytes = min(a_leer * BYTES_POR_LINEA, MAX_BYTES_BITACORA)
        evidencias: list[EvidenciaCruda] = []
        sin_coincidencias: list[str] = []
        fallidas: list[str] = []
        with conector.abrir() as sesion:
            archivos = [
                archivo
                for archivo in sesion.listar(carpeta, patron, MAX_ARCHIVOS_LISTADOS)
                if not archivo.ruta.lower().endswith(COMPRIMIDOS)
            ]
            if args.archivo:
                archivos = [archivo for archivo in archivos if archivo.ruta == args.archivo]
                if not archivos:
                    raise ErrorHerramienta(
                        f"El archivo «{args.archivo}» no está entre las bitácoras recientes de {app.nombre}"
                    )
            if args.minutos:
                desde = ahora() - args.minutos * 60
                archivos = [archivo for archivo in archivos if archivo.modificado >= desde]
            if not archivos:
                lapso = f" modificadas en los últimos {args.minutos} minutos" if args.minutos else ""
                return ResultadoEjecucion(
                    senales=["sin_bitacoras"], nota=f"No hay bitácoras de {app.nombre}{lapso}."
                )
            for archivo in archivos[:MAX_ARCHIVOS]:
                try:
                    texto = sesion.leer_final(carpeta, archivo.ruta, max_bytes)
                except ErrorConector as exc:  # una bitácora que rotó no impide leer las demás
                    fallidas.append(str(exc))
                    continue
                lineas = texto.splitlines()[-a_leer:]
                if args.contiene:
                    lineas = filtrar_con_contexto(lineas, args.contiene)[-args.lineas :]
                    if not lineas:
                        sin_coincidencias.append(archivo.ruta)
                        continue
                encabezado = (
                    f"bitácora: {archivo.ruta} · modificada: {fecha_utc(archivo.modificado)} · "
                    f"tamaño: {archivo.tamano} bytes"
                )
                evidencias.append(
                    EvidenciaCruda(
                        tipo=TipoEvidencia.LOG,
                        app=app.nombre,
                        origen=f"bitacora/{archivo.ruta}",
                        contenido=encabezado + "\n" + "\n".join(lineas),
                    )
                )
        if fallidas and not evidencias and not sin_coincidencias:
            raise ErrorConector(fallidas[0])

        senales: list[str] = []
        notas: list[str] = [f"No se pudo leer: {falla}." for falla in fallidas]
        if args.incluir_eventos:
            k8s = ctx.conectores.kubernetes
            if k8s is not None and app.namespace and app.namespace.strip():
                if (eventos := evidencia_de_eventos(k8s, app)) is not None:
                    evidencias.append(eventos)
            else:
                notas.append(
                    "Los eventos son de Kubernetes: esta aplicación no tiene namespace o el conector de Kubernetes "
                    "no está configurado."
                )
        if sin_coincidencias:
            notas.append(
                f"Sin coincidencias de «{args.contiene}» en: {entre_comillas(sin_coincidencias)} "
                f"(se revisaron hasta {a_leer} líneas por bitácora)."
            )
            if not any(e.tipo is TipoEvidencia.LOG for e in evidencias):
                senales.append(f"sin_coincidencias_en_logs:{app.nombre}")
        if app.revision_por_imagen:
            notas.append(
                "Las bitácoras no dicen qué imagen corría, así que no se comparó la versión del código con la "
                "desplegada."
            )
        return ResultadoEjecucion(evidencias=evidencias, senales=senales, nota="\n".join(notas) or None)

    @staticmethod
    def _comparar_version(
        app: AppCatalogo, imagenes: list[str | None], ctx: ContextoEjecucion
    ) -> dict[str | None, tuple[str, str]]:
        """Por imagen, la señal y su explicación. Vacío si la app no declara revision_por_imagen o código."""
        if not app.revision_por_imagen or app.repositorio is None:
            return {}
        try:
            copia = ctx.conectores.repositorio(app).revision()
        except ErrorHerramienta:  # el repositorio no está disponible: no hay con qué comparar
            copia = None
        return {imagen: comparar_con_imagen(app, imagen, copia) for imagen in dict.fromkeys(imagenes)}
