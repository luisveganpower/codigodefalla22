"""Conector real de Oracle con ``python-oracledb`` en modo Thin (no requiere Oracle Client).

Solo consulta el diccionario de datos (``ALL_TAB_COLUMNS`` y ``ALL_OBJECTS``) con sentencias fijas y
variables de enlace. No acepta SQL del modelo ni del usuario (secciones 4 y 5 del documento).

Estado: escrito contra la API de python-oracledb; falta probarlo contra Oracle de QA (fase 5).
"""

from __future__ import annotations

from typing import Any

from agente_diagnostico.conectores.base import ColumnaOracle, ErrorConector

_SQL_COLUMNAS = (
    "SELECT column_name, data_type, nullable FROM all_tab_columns "
    "WHERE owner = :esquema AND table_name = :tabla ORDER BY column_id"
)
_SQL_OBJETO = (
    "SELECT COUNT(*) FROM all_objects WHERE owner = :esquema AND object_name = :tabla "
    "AND object_type IN ('TABLE', 'VIEW', 'MATERIALIZED VIEW', 'SYNONYM')"
)


class OracleReal:
    def __init__(self, *, usuario: str, clave: str, dsn: str, tiempo_espera_s: int = 15) -> None:
        import oracledb  # importación perezosa (extra "oracle")

        self._oracledb = oracledb
        self._credenciales = {"user": usuario, "password": clave, "dsn": dsn}
        self._tiempo_ms = tiempo_espera_s * 1000

    def _consultar(self, sql: str, **binds: Any) -> list[tuple[Any, ...]]:
        try:
            with self._oracledb.connect(**self._credenciales) as conexion:
                conexion.call_timeout = self._tiempo_ms
                with conexion.cursor() as cursor:
                    cursor.execute(sql, binds)
                    return list(cursor.fetchall())
        except self._oracledb.Error as exc:
            # Solo se conserva el código (ORA-xxxxx): el mensaje puede traer nombres internos.
            codigo = getattr(exc.args[0], "full_code", None) if exc.args else None
            raise ErrorConector(
                f"Oracle rechazó la consulta de metadatos ({codigo or 'sin código'})"
            ) from exc

    def columnas(self, esquema: str, tabla: str) -> list[ColumnaOracle] | None:
        binds = {"esquema": esquema.upper(), "tabla": tabla.upper()}
        filas = self._consultar(_SQL_COLUMNAS, **binds)
        if filas:
            return [ColumnaOracle(nombre=f[0], tipo=f[1], nulo=(f[2] == "Y")) for f in filas]
        existe = self._consultar(_SQL_OBJETO, **binds)
        return [] if existe and existe[0][0] else None
