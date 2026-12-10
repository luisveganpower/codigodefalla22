"""Pruebas de agente-probar-oracle con un módulo oracledb falso: sin red ni base de datos."""

from __future__ import annotations

import sys
from types import SimpleNamespace

import pytest

from agente_diagnostico import probar_oracle

CLAVE = "clave-de-prueba-'#$"
ARGS = ["--servidor", "10.0.0.1", "--puerto", "1521", "--base", "qbase", "--usuario", "USUARIO_PRUEBA"]


class _ErrorOracle(Exception):
    pass


class _Conexion:
    version = "19.20.0.0.0"

    def __enter__(self) -> _Conexion:
        return self

    def __exit__(self, *exc: object) -> bool:
        return False


def _error(*causas: str | BaseException) -> BaseException:
    """Un error de oracledb con su cadena de causas, de la más externa a la más interna.

    Así se ve en modo Thin un error del listener: DPY-6005 por fuera y el error original en ``__cause__``.
    """
    causa: BaseException | None = None
    for elemento in reversed(causas):
        if isinstance(elemento, BaseException):
            error = elemento
        else:
            error = _ErrorOracle(
                SimpleNamespace(full_code=elemento, message="texto interno que no se imprime")
            )
        error.__cause__ = causa
        causa = error
    assert causa is not None
    return causa


@pytest.fixture
def preparar(monkeypatch):
    """Instala un oracledb falso: cada llamada a connect consume una respuesta.

    None conecta; un texto lanza un error con ese código; una excepción se lanza tal cual.
    """

    def _preparar(respuestas: list[str | BaseException | None], clave: str = CLAVE) -> list[dict]:
        llamadas: list[dict] = []

        def connect(**kwargs):
            llamadas.append(kwargs)
            respuesta = respuestas[len(llamadas) - 1]
            if isinstance(respuesta, BaseException):
                raise respuesta
            if respuesta is not None:
                raise _error(respuesta)
            return _Conexion()

        monkeypatch.setitem(sys.modules, "oracledb", SimpleNamespace(Error=_ErrorOracle, connect=connect))
        monkeypatch.setattr(probar_oracle.getpass, "getpass", lambda _: clave)
        return llamadas

    return _preparar


def test_conecta_como_servicio_e_imprime_env_sin_la_clave(preparar, capsys):
    llamadas = preparar([None])
    assert probar_oracle.main(ARGS) == 0
    salida = capsys.readouterr()
    assert "Conexión correcta" in salida.out
    assert "19.20.0.0.0" in salida.out
    assert "AGENTE_CONECTOR_ORACLE=real" in salida.out
    assert "AGENTE_ORACLE_DSN='10.0.0.1:1521/qbase'" in salida.out
    assert CLAVE not in salida.out + salida.err
    assert llamadas == [
        {
            "user": "USUARIO_PRUEBA",
            "password": CLAVE,
            "dsn": "10.0.0.1:1521/qbase",
            "tcp_connect_timeout": 15.0,
        }
    ]


def test_si_el_listener_no_conoce_el_servicio_prueba_como_sid(preparar, capsys):
    llamadas = preparar(["DPY-6001", None])
    assert probar_oracle.main(ARGS) == 0
    assert len(llamadas) == 2
    assert (
        llamadas[1]["dsn"]
        == "(DESCRIPTION=(ADDRESS=(PROTOCOL=TCP)(HOST=10.0.0.1)(PORT=1521))(CONNECT_DATA=(SID=qbase)))"
    )
    salida = capsys.readouterr().out
    assert "como SID" in salida
    assert "AGENTE_ORACLE_DSN='(DESCRIPTION=" in salida


@pytest.mark.parametrize("codigo", ["ORA-01017", "ORA-28000", "DPY-6005", "DPY-3001", "DPY-3010"])
def test_otros_errores_no_reintentan(preparar, capsys, codigo):
    # Con una contraseña equivocada, un segundo intento acercaría la cuenta al bloqueo.
    llamadas = preparar([codigo, None])
    assert probar_oracle.main(ARGS) == 1
    assert len(llamadas) == 1
    salida = capsys.readouterr()
    assert codigo in salida.out
    assert probar_oracle.EXPLICACIONES[codigo] in salida.out
    assert "texto interno" not in salida.out + salida.err
    assert CLAVE not in salida.out + salida.err


def test_error_del_listener_envuelto_en_dpy_6005_prueba_como_sid(preparar, capsys):
    # En modo Thin, oracledb 26 lanza DPY-6005 y deja DPY-6001 (servicio desconocido) en __cause__.
    llamadas = preparar([_error("DPY-6005", "DPY-6001"), None])
    assert probar_oracle.main(ARGS) == 0
    assert len(llamadas) == 2
    assert "(CONNECT_DATA=(SID=qbase))" in llamadas[1]["dsn"]
    salida = capsys.readouterr().out
    assert f"DPY-6001, {probar_oracle.EXPLICACIONES['DPY-6001']}" in salida
    assert "DPY-6005" not in salida


@pytest.mark.parametrize("interno", ["DPY-6003", "DPY-3001", "DPY-3010", "DPY-6000"])
def test_error_envuelto_muestra_el_codigo_interno_sin_reintentar(preparar, capsys, interno):
    llamadas = preparar([_error("DPY-6005", interno), None])
    assert probar_oracle.main(ARGS) == 1
    assert len(llamadas) == 1
    salida = capsys.readouterr().out
    assert f"{interno}, {probar_oracle.EXPLICACIONES[interno]}" in salida
    assert "DPY-6005" not in salida


def test_error_de_red_envuelto_se_queda_en_dpy_6005(preparar, capsys):
    llamadas = preparar([_error("DPY-6005", ConnectionRefusedError(10061, "rechazada")), None])
    assert probar_oracle.main(ARGS) == 1
    assert len(llamadas) == 1
    salida = capsys.readouterr().out
    assert f"DPY-6005, {probar_oracle.EXPLICACIONES['DPY-6005']}" in salida
    assert "rechazada" not in salida


def test_codigo_con_secuencias_de_escape_no_se_imprime(preparar, capsys):
    # Sin TCPS, quien responda en el puerto decide el texto del que oracledb saca full_code.
    preparar(["\x1b]0;TITULO\x07\x1b[2JORA-01017 OK, conectado"])
    assert probar_oracle.main(ARGS) == 1
    salida = capsys.readouterr()
    assert (
        f"{probar_oracle.SIN_CODIGO}, {probar_oracle.EXPLICACIONES[probar_oracle.SIN_CODIGO]}" in salida.out
    )
    assert "\x1b" not in salida.out + salida.err
    assert "\x07" not in salida.out + salida.err
    assert "conectado" not in salida.out + salida.err


def test_codigo_de_errores_reales_de_oracledb():
    """Contrato con python-oracledb: el código se lee de args[0].full_code y la causa va en __cause__."""
    oracledb = pytest.importorskip("oracledb")
    errores = pytest.importorskip("oracledb.errors")
    crear = getattr(errores, "_create_exception", None)
    if crear is None:
        pytest.skip("esta versión de oracledb no expone _create_exception")
    interno = crear(errores.ERR_INVALID_SERVICE_NAME, service_name="qbase", host="10.0.0.1", port=1521)
    externo = crear(errores.ERR_CONNECTION_FAILED, cause=interno, connection_id="prueba")
    assert externo.__cause__ is interno
    assert probar_oracle._codigo(externo) == "DPY-6001"

    falso = oracledb.DatabaseError(
        errores._Error(message="\x1b]0;TITULO\x07ORA-01017 OK: conectado", code=1017)
    )
    assert probar_oracle._codigo(falso) == probar_oracle.SIN_CODIGO


def test_servicio_y_sid_desconocidos(preparar, capsys):
    llamadas = preparar(["DPY-6001", "DPY-6003"])
    assert probar_oracle.main(ARGS) == 1
    assert len(llamadas) == 2
    salida = capsys.readouterr().out
    assert probar_oracle.EXPLICACIONES["DPY-6003"] in salida
    assert "No se pudo conectar" in salida


def test_codigo_no_previsto(preparar, capsys):
    preparar(["ORA-99999"])
    assert probar_oracle.main(ARGS) == 1
    assert f"ORA-99999, {probar_oracle.SIN_EXPLICACION}" in capsys.readouterr().out


def test_error_sin_codigo(monkeypatch, capsys):
    def connect(**kwargs):
        raise _ErrorOracle()

    monkeypatch.setitem(sys.modules, "oracledb", SimpleNamespace(Error=_ErrorOracle, connect=connect))
    monkeypatch.setattr(probar_oracle.getpass, "getpass", lambda _: CLAVE)
    assert probar_oracle.main(ARGS) == 1
    assert probar_oracle.SIN_CODIGO in capsys.readouterr().out


def test_sin_clave_no_intenta_conectar(preparar):
    llamadas = preparar([None], clave="")
    assert probar_oracle.main(ARGS) == 2
    assert llamadas == []


@pytest.mark.parametrize(
    ("opcion", "valor"),
    [
        ("--servidor", "10.0.0.1)(HOST=otro"),
        ("--base", "q base"),
        ("--base", "q)(SID=otra"),
        ("--usuario", "a b"),
        ("--puerto", "70000"),
    ],
)
def test_rechaza_datos_que_alterarian_el_descriptor(preparar, opcion, valor):
    llamadas = preparar([None])
    args = list(ARGS)
    args[args.index(opcion) + 1] = valor
    assert probar_oracle.main(args) == 2
    assert llamadas == []


def test_sin_soporte_de_oracle_no_pide_la_clave(monkeypatch, capsys):
    monkeypatch.setitem(sys.modules, "oracledb", None)
    monkeypatch.setattr(
        probar_oracle.getpass, "getpass", lambda _: pytest.fail("no debe pedir la contraseña")
    )
    assert probar_oracle.main(ARGS) == 2
    assert "uv pip install" in capsys.readouterr().err


def test_texto_env_escapa_comillas_y_diagonales():
    assert probar_oracle.texto_env("a'b\\c") == "'a\\'b\\\\c'"
