"""Tablas propias del agente (sección 4, inciso h): historial, evidencias, auditoría y consumo.

Viven en una base o esquema exclusivo del agente, nunca en las bases de las aplicaciones.
Los campos estructurados se guardan como texto JSON para que funcionen igual en SQLite,
PostgreSQL y Oracle.
"""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import Boolean, DateTime, Float, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    pass


class IncidenciaBD(Base):
    __tablename__ = "agente_incidencias"

    id: Mapped[str] = mapped_column(String(40), primary_key=True)
    app: Mapped[str] = mapped_column(String(63), index=True)
    titulo: Mapped[str] = mapped_column(String(200))
    descripcion: Mapped[str] = mapped_column(Text)  # ya depurada
    datos: Mapped[str] = mapped_column(Text, default="{}")  # método, URL, estatus, código, mensaje
    estado: Mapped[str] = mapped_column(String(30), index=True)
    mensaje_estado: Mapped[str | None] = mapped_column(Text, nullable=True)
    reportada_por: Mapped[str | None] = mapped_column(String(120), nullable=True)
    creada: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    actualizada: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class EvidenciaBD(Base):
    __tablename__ = "agente_evidencias"
    __table_args__ = (UniqueConstraint("incidencia_id", "clave", name="uq_evidencia_incidencia_clave"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    incidencia_id: Mapped[str] = mapped_column(String(40), index=True)
    clave: Mapped[str] = mapped_column(String(12))  # EV-0001
    tipo: Mapped[str] = mapped_column(String(20))
    app: Mapped[str] = mapped_column(String(63))
    origen: Mapped[str] = mapped_column(String(400))
    contenido: Mapped[str] = mapped_column(Text)  # depurado y reducido
    bytes_originales: Mapped[int] = mapped_column(Integer)
    truncada: Mapped[bool] = mapped_column(Boolean, default=False)
    depuraciones: Mapped[str] = mapped_column(Text, default="{}")
    creada: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class AuditoriaBD(Base):
    """Una fila por cada intento de lectura, permitido o denegado."""

    __tablename__ = "agente_auditoria"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    incidencia_id: Mapped[str] = mapped_column(String(40), index=True)
    momento: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    origen: Mapped[str] = mapped_column(String(30))  # recoleccion_inicial | modelo
    herramienta: Mapped[str] = mapped_column(String(60))
    argumentos: Mapped[str] = mapped_column(Text)  # JSON depurado
    permitido: Mapped[bool] = mapped_column(Boolean)
    motivo: Mapped[str | None] = mapped_column(Text, nullable=True)
    evidencias: Mapped[str] = mapped_column(Text, default="[]")
    bytes_devueltos: Mapped[int] = mapped_column(Integer, default=0)
    duracion_ms: Mapped[int] = mapped_column(Integer, default=0)


class ConsumoBD(Base):
    __tablename__ = "agente_consumo"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    incidencia_id: Mapped[str] = mapped_column(String(40), index=True)
    momento: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    proveedor: Mapped[str] = mapped_column(String(40))
    modelo: Mapped[str] = mapped_column(String(80))
    tokens_entrada: Mapped[int] = mapped_column(Integer, default=0)
    tokens_salida: Mapped[int] = mapped_column(Integer, default=0)
    tokens_cache_lectura: Mapped[int] = mapped_column(Integer, default=0)
    tokens_cache_escritura: Mapped[int] = mapped_column(Integer, default=0)
    costo_usd: Mapped[float] = mapped_column(Float, default=0.0)


class DiagnosticoBD(Base):
    __tablename__ = "agente_diagnosticos"

    incidencia_id: Mapped[str] = mapped_column(String(40), primary_key=True)
    resultado: Mapped[str] = mapped_column(Text)  # JSON de ResultadoDiagnostico
    creado: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class RetroalimentacionBD(Base):
    __tablename__ = "agente_retroalimentacion"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    incidencia_id: Mapped[str] = mapped_column(String(40), index=True)
    momento: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    correcto: Mapped[bool] = mapped_column(Boolean)
    comentario: Mapped[str | None] = mapped_column(Text, nullable=True)
    autor: Mapped[str | None] = mapped_column(String(120), nullable=True)
