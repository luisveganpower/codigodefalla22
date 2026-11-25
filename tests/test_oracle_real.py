"""Conector real de Oracle contra un módulo ``oracledb`` falso: sin red y sin base de datos."""

import re
import sys

import pytest

from agente_diagnostico.conectores.base import ErrorConector


class _OracledbFalso:
    """Imita lo que usa el conector: connect(), cursor(), execute() y fetchall()."""

    class Error(Exception):
        pass

    def __init__(self, *, columnas=None, sinonimos=None, objetos=(), falla=False):
        self.columnas = columnas or {}  # (dueño, tabla) -> filas
        self.sinonimos = sinonimos or {}  # (dueño, sinónimo) -> (dueño destino, tabla destino, db_link)
        self.objetos = set(objetos)  # (dueño, nombre) visibles en ALL_OBJECTS
        self.falla = falla
        self.sentencias: list[str] = []

    def connect(self, **_credenciales):
        return _Conexion(self)

    def responder(self, sql, binds):
        if self.falla:
            raise self.Error("ORA-01017: invalid username/password")
        # Como python-oracledb: cada variable enviada debe existir en la sentencia.
        assert set(binds) == set(re.findall(r":(\w+)", sql)), (sql, binds)
        self.sentencias.append(sql)
        clave = (binds["esquema"], binds["tabla"])
        if "all_tab_columns" in sql:
            return self.columnas.get(clave, [])
        if "all_synonyms" in sql:
            duenos = [binds["esquema"], "PUBLIC"] if "'PUBLIC'" in sql else [binds["esquema"]]
            for dueno in duenos:
                if (dueno, binds["tabla"]) in self.sinonimos:
                    return [self.sinonimos[(dueno, binds["tabla"])]]
            return []
        if "all_objects" in sql:
            return [(1 if clave in self.objetos else 0,)]
        raise AssertionError(f"Sentencia inesperada: {sql}")


class _Cursor:
    def __init__(self, bd):
        self.bd, self.filas = bd, []

    def __enter__(self):
        return self

    def __exit__(self, *_):
        return False

    def execute(self, sql, binds):
        self.filas = self.bd.responder(sql, binds)

    def fetchall(self):
        return self.filas


class _Conexion:
    call_timeout = 0

    def __init__(self, bd):
        self.bd = bd

    def __enter__(self):
        return self

    def __exit__(self, *_):
        return False

    def cursor(self):
        return _Cursor(self.bd)


COLUMNAS_CONTRATO = [("ID_CONTRATO", "NUMBER", "N"), ("MONTO", "NUMBER", "Y")]


def conector(monkeypatch, **datos):
    falso = _OracledbFalso(**datos)
    monkeypatch.setitem(sys.modules, "oracledb", falso)
    from agente_diagnostico.conectores.oracle_real import OracleReal

    return OracleReal(usuario="u", clave="c", dsn="qa"), falso


def test_tabla_propia(monkeypatch):
    oracle, _ = conector(monkeypatch, columnas={("ESQ_APP", "CONTRATO"): COLUMNAS_CONTRATO})
    columnas = oracle.columnas("esq_app", "contrato")
    assert [c.nombre for c in columnas] == ["ID_CONTRATO", "MONTO"]
    assert columnas[0].nulo is False and columnas[1].nulo is True


def test_sinonimo_privado_y_publico_llevan_a_la_tabla(monkeypatch):
    oracle, _ = conector(
        monkeypatch,
        columnas={("ESQ_DUENO", "CONTRATO_T"): COLUMNAS_CONTRATO},
        sinonimos={
            ("ESQ_APP", "CONTRATO"): ("ESQ_DUENO", "CONTRATO_T", None),
            ("PUBLIC", "CONTRATO_PUB"): ("ESQ_DUENO", "CONTRATO_T", None),
        },
    )
    assert [c.nombre for c in oracle.columnas("ESQ_APP", "CONTRATO")] == ["ID_CONTRATO", "MONTO"]
    assert [c.nombre for c in oracle.columnas("ESQ_APP", "CONTRATO_PUB")] == ["ID_CONTRATO", "MONTO"]


def test_sinonimo_en_cadena_se_sigue(monkeypatch):
    oracle, _ = conector(
        monkeypatch,
        columnas={("ESQ_C", "T"): COLUMNAS_CONTRATO},
        sinonimos={("ESQ_APP", "S1"): ("ESQ_B", "S2", None), ("ESQ_B", "S2"): ("ESQ_C", "T", None)},
    )
    assert len(oracle.columnas("ESQ_APP", "S1")) == 2


def test_existe_pero_no_se_ven_columnas_no_es_que_falten(monkeypatch):
    oracle, falso = conector(
        monkeypatch,
        sinonimos={
            ("ESQ_APP", "REMOTA"): ("ESQ_X", "T", "OTRA_BASE"),  # sinónimo hacia otra base
            ("ESQ_APP", "SIN_PERMISO"): ("ESQ_X", "T", None),  # destino sin privilegios
            ("ESQ_APP", "CICLO_A"): ("ESQ_APP", "CICLO_B", None),
            ("ESQ_APP", "CICLO_B"): ("ESQ_APP", "CICLO_A", None),
        },
        objetos={("ESQ_APP", "VISTA_SIN_PERMISO")},
    )
    for nombre in ("REMOTA", "SIN_PERMISO", "CICLO_A", "VISTA_SIN_PERMISO"):
        assert oracle.columnas("ESQ_APP", nombre) == [], nombre
    assert oracle.columnas("ESQ_APP", "NO_EXISTE") is None
    # Solo consultas de diccionario: nunca filas de las tablas.
    assert all(
        re.search(r"(?i)\bfrom (all_tab_columns|all_synonyms|all_objects)\b", s) for s in falso.sentencias
    )


def test_error_de_oracle_solo_conserva_el_codigo(monkeypatch):
    oracle, _ = conector(monkeypatch, falla=True)
    with pytest.raises(ErrorConector, match="Oracle rechazó la consulta de metadatos") as error:
        oracle.columnas("ESQ_APP", "CONTRATO")
    assert "invalid username" not in str(error.value)  # el mensaje puede traer nombres internos
