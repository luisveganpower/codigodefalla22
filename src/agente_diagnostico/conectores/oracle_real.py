"""Conector real de Oracle con ``python-oracledb`` en modo Thin (no requiere Oracle Client).

Solo consulta el diccionario de datos (``ALL_TAB_COLUMNS``, ``ALL_SYNONYMS`` y ``ALL_OBJECTS``) con
sentencias fijas y variables de enlace. No acepta SQL del modelo ni del usuario (secciones 4 y 5 del
documento).

Si el nombre es un sinónimo (lo común en las cuentas de aplicación), se sigue hasta su tabla, como lo
resuelve Oracle para la cuenta de la app: primero un sinónimo privado del esquema y luego uno público.
Si el objeto existe pero sus columnas no se ven, se devuelve una lista vacía: no se puede verificar,
y eso no significa que la columna falte.

Estado: escrito contra la API de python-oracledb; falta probarlo contra Oracle de QA (fase 5).
"""

from __future__ import annotations

from typing import Any

from agente_diagnostico.conectores.base import ColumnaOracle, ErrorConector

MAX_SALTOS_SINONIMO = 3

_SQL_COLUMNAS = (
    "SELECT column_name, data_type, nullable FROM all_tab_columns "
    "WHERE owner = :esquema AND table_name = :tabla ORDER BY column_id"
)
# Primer salto: sinónimo privado del esquema o, si no hay, uno público (así resuelve Oracle).
_SQL_SINONIMO = (
    "SELECT table_owner, table_name, db_link FROM all_synonyms "
    "WHERE synonym_name = :tabla AND owner IN (:esquema, 'PUBLIC') "
    "ORDER BY CASE WHEN owner = 'PUBLIC' THEN 1 ELSE 0 END"
)
# Saltos siguientes: el destino ya trae dueño, así que solo cuenta un sinónimo privado de ese dueño.
_SQL_SINONIMO_PRIVADO = (
    "SELECT table_owner, table_name, db_link FROM all_synonyms "
    "WHERE owner = :esquema AND synonym_name = :tabla"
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
        dueno, nombre = esquema.upper(), tabla.upper()
        vistos: set[tuple[str, str]] = set()
        hay_sinonimo = False
        for salto in range(MAX_SALTOS_SINONIMO + 1):
            vistos.add((dueno, nombre))
            filas = self._consultar(_SQL_COLUMNAS, esquema=dueno, tabla=nombre)
            if filas:
                return [ColumnaOracle(nombre=f[0], tipo=f[1], nulo=(f[2] == "Y")) for f in filas]
            sql = _SQL_SINONIMO if salto == 0 else _SQL_SINONIMO_PRIVADO
            sinonimo = self._consultar(sql, esquema=dueno, tabla=nombre)
            if not sinonimo:
                break
            hay_sinonimo = True
            destino_dueno, destino_nombre, enlace = sinonimo[0]
            if enlace or (destino_dueno, destino_nombre) in vistos:
                break  # apunta a otra base (db link) o es un ciclo: no se puede verificar
            dueno, nombre = destino_dueno, destino_nombre
        if hay_sinonimo:
            return []  # el nombre existe como sinónimo, pero no se ven las columnas de su destino
        existe = self._consultar(_SQL_OBJETO, esquema=esquema.upper(), tabla=tabla.upper())
        return [] if existe and existe[0][0] else None
