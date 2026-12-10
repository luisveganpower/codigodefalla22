"""Acceso a la base propia del agente."""

from __future__ import annotations

import json
import uuid
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import create_engine, func, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from agente_diagnostico.almacenamiento.tablas import (
    AuditoriaBD,
    Base,
    ConsumoBD,
    DiagnosticoBD,
    EvidenciaBD,
    IncidenciaBD,
    RetroalimentacionBD,
)
from agente_diagnostico.modelos import (
    Consumo,
    EstadoIncidencia,
    Evidencia,
    EvidenciaCruda,
    ResultadoDiagnostico,
    TipoEvidencia,
    ahora,
)


def _ajustar(texto: str | None, columna: Any) -> str | None:
    """Recorta al largo de la columna. La depuración alarga el texto (un correo pasa a
    ``[CORREO_OMITIDO]``) y PostgreSQL u Oracle rechazan lo que no cabe; SQLite no lo nota."""
    largo = getattr(columna.type, "length", None)
    if texto is None or largo is None or len(texto) <= largo:
        return texto
    return texto[: largo - 1] + "…"


def _utc(momento: datetime | None) -> datetime | None:
    """SQLite devuelve las fechas sin zona horaria; todas se guardan en UTC, así que se les pone al leerlas.
    Sin esto la API entregaría fechas ambiguas y cada navegador las tomaría como hora local."""
    if momento is not None and momento.tzinfo is None:
        return momento.replace(tzinfo=UTC)
    return momento


class Almacen:
    def __init__(self, url: str = "sqlite://") -> None:
        opciones: dict[str, Any] = {}
        if url.startswith("sqlite"):
            opciones["connect_args"] = {"check_same_thread": False}
            if url in ("sqlite://", "sqlite:///:memory:"):
                opciones["poolclass"] = StaticPool  # una sola conexión: la base en memoria se comparte
        self._motor = create_engine(url, **opciones)
        Base.metadata.create_all(self._motor)
        self._sesiones = sessionmaker(self._motor, expire_on_commit=False)

    # ------------------------------------------------------------------ incidencias
    def crear_incidencia(
        self, *, app: str, titulo: str, descripcion: str, datos: dict[str, Any], reportada_por: str | None
    ) -> str:
        identificador = f"INC-{uuid.uuid4().hex[:12].upper()}"
        momento = ahora()
        with self._sesiones.begin() as sesion:
            sesion.add(
                IncidenciaBD(
                    id=identificador,
                    app=app,
                    titulo=_ajustar(titulo, IncidenciaBD.__table__.c.titulo),
                    descripcion=descripcion,
                    datos=json.dumps(datos, ensure_ascii=False),
                    estado=EstadoIncidencia.RECIBIDA.value,
                    reportada_por=_ajustar(reportada_por, IncidenciaBD.__table__.c.reportada_por),
                    creada=momento,
                    actualizada=momento,
                )
            )
        return identificador

    def obtener_incidencia(self, identificador: str) -> dict[str, Any] | None:
        with self._sesiones() as sesion:
            fila = sesion.get(IncidenciaBD, identificador)
            if fila is None:
                return None
            return {
                "id": fila.id,
                "app": fila.app,
                "titulo": fila.titulo,
                "descripcion": fila.descripcion,
                "datos": json.loads(fila.datos or "{}"),
                "estado": fila.estado,
                "mensaje_estado": fila.mensaje_estado,
                "reportada_por": fila.reportada_por,
                "creada": _utc(fila.creada),
                "actualizada": _utc(fila.actualizada),
            }

    def listar_incidencias(
        self, *, limite: int = 50, desplazamiento: int = 0, app: str | None = None, estado: str | None = None
    ) -> tuple[int, list[dict[str, Any]]]:
        """Devuelve cuántas incidencias cumplen el filtro y una página de ellas, de la más reciente a la más
        antigua. Solo el resumen: la descripción y los datos se consultan por incidencia."""
        filtros = []
        if app:
            filtros.append(IncidenciaBD.app == app)
        if estado:
            filtros.append(IncidenciaBD.estado == estado)
        with self._sesiones() as sesion:
            total = sesion.scalar(select(func.count()).select_from(IncidenciaBD).where(*filtros))
            filas = sesion.execute(
                select(
                    IncidenciaBD.id,
                    IncidenciaBD.app,
                    IncidenciaBD.titulo,
                    IncidenciaBD.estado,
                    IncidenciaBD.creada,
                    IncidenciaBD.actualizada,
                )
                .where(*filtros)
                .order_by(IncidenciaBD.creada.desc(), IncidenciaBD.id.desc())
                .limit(limite)
                .offset(desplazamiento)
            ).all()
            return int(total or 0), [
                {
                    "id": f.id,
                    "app": f.app,
                    "titulo": f.titulo,
                    "estado": f.estado,
                    "creada": _utc(f.creada),
                    "actualizada": _utc(f.actualizada),
                }
                for f in filas
            ]

    def actualizar_estado(
        self, identificador: str, estado: EstadoIncidencia, mensaje: str | None = None
    ) -> None:
        with self._sesiones.begin() as sesion:
            fila = sesion.get(IncidenciaBD, identificador)
            if fila is not None:
                fila.estado = estado.value
                fila.mensaje_estado = mensaje
                fila.actualizada = ahora()

    # ------------------------------------------------------------------ evidencias
    def agregar_evidencia(
        self,
        incidencia_id: str,
        cruda: EvidenciaCruda,
        *,
        contenido: str,
        bytes_originales: int,
        truncada: bool,
        depuraciones: dict[str, int],
    ) -> Evidencia:
        with self._sesiones.begin() as sesion:
            cuantas = sesion.scalar(
                select(func.count())
                .select_from(EvidenciaBD)
                .where(EvidenciaBD.incidencia_id == incidencia_id)
            )
            clave = f"EV-{(cuantas or 0) + 1:04d}"
            momento = ahora()
            sesion.add(
                EvidenciaBD(
                    incidencia_id=incidencia_id,
                    clave=clave,
                    tipo=cruda.tipo.value,
                    app=cruda.app,
                    origen=cruda.origen[:400],
                    contenido=contenido,
                    bytes_originales=bytes_originales,
                    truncada=truncada,
                    depuraciones=json.dumps(depuraciones),
                    creada=momento,
                )
            )
        return Evidencia(
            id=clave,
            incidencia_id=incidencia_id,
            tipo=cruda.tipo,
            app=cruda.app,
            origen=cruda.origen[:400],
            contenido=contenido,
            bytes_originales=bytes_originales,
            truncada=truncada,
            depuraciones=depuraciones,
            creada=momento,
        )

    def evidencias(self, incidencia_id: str) -> list[Evidencia]:
        with self._sesiones() as sesion:
            filas = sesion.scalars(
                select(EvidenciaBD).where(EvidenciaBD.incidencia_id == incidencia_id).order_by(EvidenciaBD.id)
            ).all()
            return [
                Evidencia(
                    id=f.clave,
                    incidencia_id=f.incidencia_id,
                    tipo=TipoEvidencia(f.tipo),
                    app=f.app,
                    origen=f.origen,
                    contenido=f.contenido,
                    bytes_originales=f.bytes_originales,
                    truncada=f.truncada,
                    depuraciones=json.loads(f.depuraciones or "{}"),
                    creada=_utc(f.creada),
                )
                for f in filas
            ]

    # ------------------------------------------------------------------ auditoría
    def registrar_auditoria(
        self,
        incidencia_id: str,
        *,
        origen: str,
        herramienta: str,
        argumentos: dict[str, Any],
        permitido: bool,
        motivo: str | None = None,
        evidencias: list[str] | None = None,
        bytes_devueltos: int = 0,
        duracion_ms: int = 0,
    ) -> None:
        with self._sesiones.begin() as sesion:
            sesion.add(
                AuditoriaBD(
                    incidencia_id=incidencia_id,
                    momento=ahora(),
                    origen=origen,
                    herramienta=herramienta[:60],
                    argumentos=json.dumps(argumentos, ensure_ascii=False, default=str),
                    permitido=permitido,
                    motivo=motivo,
                    evidencias=json.dumps(evidencias or []),
                    bytes_devueltos=bytes_devueltos,
                    duracion_ms=duracion_ms,
                )
            )

    def auditoria(self, incidencia_id: str) -> list[dict[str, Any]]:
        with self._sesiones() as sesion:
            filas = sesion.scalars(
                select(AuditoriaBD).where(AuditoriaBD.incidencia_id == incidencia_id).order_by(AuditoriaBD.id)
            ).all()
            return [
                {
                    "momento": _utc(f.momento),
                    "origen": f.origen,
                    "herramienta": f.herramienta,
                    "argumentos": json.loads(f.argumentos or "{}"),
                    "permitido": f.permitido,
                    "motivo": f.motivo,
                    "evidencias": json.loads(f.evidencias or "[]"),
                    "bytes_devueltos": f.bytes_devueltos,
                    "duracion_ms": f.duracion_ms,
                }
                for f in filas
            ]

    # ------------------------------------------------------------------ consumo
    def registrar_consumo(
        self,
        incidencia_id: str,
        *,
        proveedor: str,
        modelo: str,
        entrada: int,
        salida: int,
        cache_lectura: int,
        cache_escritura: int,
        costo_usd: float,
    ) -> None:
        with self._sesiones.begin() as sesion:
            sesion.add(
                ConsumoBD(
                    incidencia_id=incidencia_id,
                    momento=ahora(),
                    proveedor=proveedor,
                    modelo=modelo[:80],
                    tokens_entrada=entrada,
                    tokens_salida=salida,
                    tokens_cache_lectura=cache_lectura,
                    tokens_cache_escritura=cache_escritura,
                    costo_usd=costo_usd,
                )
            )

    def consumo_incidencia(self, incidencia_id: str) -> Consumo:
        with self._sesiones() as sesion:
            fila = sesion.execute(
                select(
                    func.coalesce(func.sum(ConsumoBD.tokens_entrada), 0),
                    func.coalesce(func.sum(ConsumoBD.tokens_salida), 0),
                    func.coalesce(func.sum(ConsumoBD.tokens_cache_lectura), 0),
                    func.coalesce(func.sum(ConsumoBD.tokens_cache_escritura), 0),
                    func.coalesce(func.sum(ConsumoBD.costo_usd), 0.0),
                    func.count(ConsumoBD.id),
                ).where(ConsumoBD.incidencia_id == incidencia_id)
            ).one()
            return Consumo(
                tokens_entrada=int(fila[0]),
                tokens_salida=int(fila[1]),
                tokens_cache_lectura=int(fila[2]),
                tokens_cache_escritura=int(fila[3]),
                costo_usd=float(fila[4]),
                llamadas_modelo=int(fila[5]),
            )

    def costo_mes(self, anio: int, mes: int) -> float:
        inicio = datetime(anio, mes, 1, tzinfo=UTC)
        fin = datetime(anio + (mes == 12), mes % 12 + 1, 1, tzinfo=UTC)
        with self._sesiones() as sesion:
            total = sesion.scalar(
                select(func.coalesce(func.sum(ConsumoBD.costo_usd), 0.0)).where(
                    ConsumoBD.momento >= inicio, ConsumoBD.momento < fin
                )
            )
            return float(total or 0.0)

    # ------------------------------------------------------------------ diagnósticos y retroalimentación
    def guardar_resultado(self, resultado: ResultadoDiagnostico) -> None:
        with self._sesiones.begin() as sesion:
            existente = sesion.get(DiagnosticoBD, resultado.incidencia_id)
            contenido = resultado.model_dump_json()
            if existente is None:
                sesion.add(
                    DiagnosticoBD(incidencia_id=resultado.incidencia_id, resultado=contenido, creado=ahora())
                )
            else:
                existente.resultado = contenido
                existente.creado = ahora()

    def obtener_resultado(self, incidencia_id: str) -> ResultadoDiagnostico | None:
        with self._sesiones() as sesion:
            fila = sesion.get(DiagnosticoBD, incidencia_id)
            return ResultadoDiagnostico.model_validate_json(fila.resultado) if fila else None

    def registrar_retroalimentacion(
        self, incidencia_id: str, *, correcto: bool, comentario: str | None, autor: str | None
    ) -> None:
        with self._sesiones.begin() as sesion:
            sesion.add(
                RetroalimentacionBD(
                    incidencia_id=incidencia_id,
                    momento=ahora(),
                    correcto=correcto,
                    comentario=comentario,
                    autor=_ajustar(autor, RetroalimentacionBD.__table__.c.autor),
                )
            )

    def retroalimentacion(self, incidencia_id: str) -> list[dict[str, Any]]:
        with self._sesiones() as sesion:
            filas = sesion.scalars(
                select(RetroalimentacionBD)
                .where(RetroalimentacionBD.incidencia_id == incidencia_id)
                .order_by(RetroalimentacionBD.id)
            ).all()
            return [
                {
                    "momento": _utc(f.momento),
                    "correcto": f.correcto,
                    "comentario": f.comentario,
                    "autor": f.autor,
                }
                for f in filas
            ]
