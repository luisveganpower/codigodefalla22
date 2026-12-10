"""Pruebas del conector de bitácoras con paramiko real y sin red.

El cliente y el servidor SFTP de paramiko hablan por un par de sockets locales, y el servidor sirve los archivos
de un ``SftpEnMemoria``. Prueban lo que el paramiko falso de ``test_bitacoras.py`` no alcanza: la apertura del
SFTP con tiempo de espera, el listado propio (nombres que no son UTF-8 y un tope que deja de pedir entradas), la
sesión completa sobre el protocolo real y que el registro de paramiko no escriba en la terminal lo que manda el
servidor. Todo es ficticio.
"""

from __future__ import annotations

import contextlib
import logging
import os
import socket
import threading
import time
from collections.abc import Iterator
from typing import Any

import pytest

from agente_diagnostico.conectores.base import ErrorConector
from agente_diagnostico.conectores.bitacoras import SesionSftp, SftpEnMemoria
from agente_diagnostico.conectores.bitacoras_sftp import ClienteParamiko, abrir_sftp

paramiko = pytest.importorskip("paramiko")

CARPETA = "/srv/bitacoras/qa/ficticio"
ESCRITURA = os.O_WRONLY | os.O_RDWR | os.O_APPEND | os.O_CREAT | os.O_TRUNC


def atributos_sftp(atributos: Any, nombre: str | bytes | None = None) -> Any:
    """Los atributos de ``SftpEnMemoria`` como los manda un servidor SFTP."""
    resultado = paramiko.SFTPAttributes()
    resultado.filename = atributos.filename if nombre is None else nombre
    resultado.st_size = atributos.st_size
    resultado.st_uid = atributos.st_uid
    resultado.st_gid = atributos.st_gid
    resultado.st_mode = atributos.st_mode
    resultado.st_atime = resultado.st_mtime = int(atributos.st_mtime)
    return resultado


class ManejadorEnMemoria(paramiko.SFTPHandle):
    def __init__(self, archivo: Any) -> None:
        super().__init__()
        self._archivo = archivo

    def read(self, offset: int, length: int) -> bytes:
        self._archivo.seek(offset)
        return self._archivo.read(length)

    def stat(self) -> Any:
        return atributos_sftp(self._archivo.stat())


class InterfazEnMemoria(paramiko.SFTPServerInterface):
    """Sirve los archivos de un ``SftpEnMemoria``, que trata los enlaces como sftp-server de OpenSSH."""

    def __init__(self, server: Any, memoria: SftpEnMemoria, nombres_crudos: dict[str, bytes]) -> None:
        super().__init__(server)
        self.memoria = memoria
        self.nombres_crudos = (
            nombres_crudos  # nombre -> bytes que se mandan tal cual, como un nombre en Latin-1
        )

    def list_folder(self, path: str) -> Any:
        try:
            entradas = self.memoria.listar_carpeta(path, 1_000_000)
        except OSError as exc:
            return paramiko.SFTPServer.convert_errno(exc.errno)
        return [atributos_sftp(entrada, self.nombres_crudos.get(entrada.filename)) for entrada in entradas]

    def lstat(self, path: str) -> Any:
        try:
            return atributos_sftp(self.memoria.lstat(path))
        except OSError as exc:
            return paramiko.SFTPServer.convert_errno(exc.errno)

    def canonicalize(self, path: str) -> str:
        return self.memoria.normalize(path)

    def open(self, path: str, flags: int, attr: Any) -> Any:
        if flags & ESCRITURA:
            return paramiko.SFTP_PERMISSION_DENIED
        try:
            return ManejadorEnMemoria(self.memoria.open(path, "rb"))
        except OSError as exc:
            return paramiko.SFTPServer.convert_errno(exc.errno)


class ServidorSftp(paramiko.SFTPServer):
    """El servidor SFTP de paramiko; cuenta las lecturas de carpeta (READDIR) que atiende."""

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        self.lecturas_de_carpeta = 0

    def _read_folder(self, request_number: int, folder: Any) -> None:
        self.lecturas_de_carpeta += 1
        super()._read_folder(request_number, folder)


class Canal:
    """Lo que el cliente y el servidor SFTP de paramiko usan de un canal de SSH, sobre un socket local.

    No hereda de ``socket.socket``: así paramiko lee con ``recv``, como de un canal real, y respeta el tiempo de
    espera de ``settimeout``.
    """

    def __init__(self, conexion: socket.socket, transporte: Transporte, nombre: str) -> None:
        self._conexion = conexion
        self._transporte = transporte
        self._nombre = nombre
        self.tiempo: float | None = None

    def get_name(self) -> str:
        return self._nombre

    def get_transport(self) -> Transporte:
        return self._transporte

    def settimeout(self, segundos: float | None) -> None:
        self.tiempo = segundos
        self._conexion.settimeout(segundos)

    def send(self, datos: bytes) -> int:
        return self._conexion.send(datos)

    def recv(self, cantidad: int) -> bytes:
        return self._conexion.recv(cantidad)

    def invoke_subsystem(self, nombre: str) -> None:
        self._transporte.pedir_subsistema(nombre)

    def close(self) -> None:
        cerrar(self._conexion)


def cerrar(conexion: socket.socket) -> None:
    with contextlib.suppress(OSError):
        conexion.shutdown(socket.SHUT_RDWR)  # despierta a quien espera en recv
    conexion.close()


class Transporte:
    """Lo que ``abrir_sftp`` usa del transporte de SSH, y lo que el servidor SFTP de paramiko pide de él.

    ``modo``: «normal»; «sin saludo», donde nadie atiende el SFTP y el saludo (INIT) no tiene respuesta; o «sin
    subsistema», donde el servidor nunca responde a la petición del subsistema.
    """

    def __init__(
        self,
        memoria: SftpEnMemoria | None,
        *,
        modo: str = "normal",
        nombres_crudos: dict[str, bytes] | None = None,
    ) -> None:
        self.memoria = memoria
        self.modo = modo
        self.nombres_crudos = nombres_crudos or {}
        self.activo = True
        self.cerrado = threading.Event()
        self.keepalive: int | None = None
        self.tiempo_sesion: float | None = None
        self.canal: Canal | None = None
        self.servidor: ServidorSftp | None = None
        self._canal_servidor: Canal | None = None
        self._sockets: list[socket.socket] = []

    def is_active(self) -> bool:
        return self.activo

    def set_keepalive(self, segundos: int) -> None:
        self.keepalive = segundos

    def open_session(self, timeout: float | None = None) -> Canal:
        self.tiempo_sesion = timeout
        local, remoto = socket.socketpair()
        self._sockets += [local, remoto]
        self.canal = Canal(local, self, "cliente")
        self._canal_servidor = Canal(remoto, self, "servidor")
        return self.canal

    def pedir_subsistema(self, nombre: str) -> None:
        assert nombre == "sftp"
        if self.modo == "sin subsistema":
            # Como Channel.invoke_subsystem de paramiko: espera la respuesta sin límite, hasta que se cierra la
            # conexión.
            if not self.cerrado.wait(10):
                raise AssertionError("nadie cerró la conexión")
            raise paramiko.SSHException("Channel closed.")
        if self.modo == "sin saludo":
            return
        self.servidor = ServidorSftp(
            self._canal_servidor, "sftp", None, InterfazEnMemoria, self.memoria, self.nombres_crudos
        )
        self.servidor.daemon = True
        self.servidor.start()

    def close(self) -> None:
        self.activo = False
        self.cerrado.set()
        for conexion in self._sockets:
            cerrar(conexion)

    def get_log_channel(self) -> str:
        return "paramiko.transport"

    def get_hexdump(self) -> bool:
        return False

    def _log(self, nivel: int, mensaje: str) -> None:
        pass


class ClienteSsh:
    """Un ``SSHClient`` ya autenticado: ``abrir_sftp`` solo le pide el transporte."""

    def __init__(self, transporte: Transporte) -> None:
        self._transporte = transporte

    def get_transport(self) -> Transporte:
        return self._transporte


@pytest.fixture
def transportes() -> Iterator[list[Transporte]]:
    creados: list[Transporte] = []
    yield creados
    for transporte in creados:
        transporte.close()
        if transporte.servidor is not None:
            transporte.servidor.join(5)


def abrir(
    transportes: list[Transporte],
    memoria: SftpEnMemoria | None = None,
    *,
    modo: str = "normal",
    nombres_crudos: dict[str, bytes] | None = None,
    tiempo_s: float = 5.0,
) -> tuple[ClienteParamiko, Transporte]:
    transporte = Transporte(memoria, modo=modo, nombres_crudos=nombres_crudos)
    transportes.append(transporte)
    return abrir_sftp(paramiko, ClienteSsh(transporte), tiempo_s), transporte


# --- Sesión completa sobre el protocolo real ---


def test_la_sesion_lista_y_lee_por_el_protocolo_real(transportes):
    memoria = SftpEnMemoria(
        {
            f"{CARPETA}/2026-10-24/app-1.log": (b"INFO uno\nERROR dos\n", 200.0),
            f"{CARPETA}/2026-10-23/app-1.log": (b"viejo\n", 100.0),
            "/etc/ficticio/secreto.log": (b"secreto\n", 900.0),
        },
        enlaces={f"{CARPETA}/2026-10-24/app-2.log": "/etc/ficticio/secreto.log"},
    )
    cliente, transporte = abrir(transportes, memoria)
    sesion = SesionSftp(cliente)
    archivos = sesion.listar(CARPETA, "*/app-*.log", 10)
    assert [(a.ruta, a.tamano, a.modificado) for a in archivos] == [
        ("2026-10-24/app-1.log", 19, 200.0),
        ("2026-10-23/app-1.log", 6, 100.0),
    ]
    assert sesion.leer_final(CARPETA, "2026-10-24/app-1.log", 1000) == "INFO uno\nERROR dos\n"
    assert sesion.leer_final(CARPETA, "2026-10-24/app-1.log", 10) == "ERROR dos\n"
    assert not any(ruta.startswith("/etc") for _, ruta in memoria.operaciones)
    assert transporte.canal is not None and transporte.canal.tiempo == 5.0
    assert (transporte.tiempo_sesion, transporte.keepalive) == (5.0, 5)
    assert transporte.servidor is not None and transporte.servidor.file_table == {}  # se cerró lo abierto


def test_la_carpeta_que_es_un_enlace_se_rechaza_por_el_protocolo_real(transportes):
    memoria = SftpEnMemoria(
        {"/srv/datos/ficticio/app.log": (b"x\n", 1.0)}, enlaces={CARPETA: "/srv/datos/ficticio"}
    )
    cliente, _ = abrir(transportes, memoria)
    assert cliente.normalize(CARPETA) == "/srv/datos/ficticio"
    with pytest.raises(ErrorConector, match="enlace simbólico"):
        SesionSftp(cliente).listar(CARPETA, "*.log", 10)


def test_un_archivo_cambiado_por_un_enlace_se_detecta_por_el_protocolo_real(transportes):
    # El dueño viaja en los atributos del protocolo: lo abierto no coincide con lo revisado.
    ruta = f"{CARPETA}/app.log"
    memoria = SftpEnMemoria({ruta: (b"propio\n", 1.0), "/etc/ficticio/secreto": (b"secreto\n", 1.0, 0)})
    cliente, _ = abrir(transportes, memoria)
    sesion = SesionSftp(cliente)
    sesion.listar(CARPETA, "*.log", 10)
    memoria.al_abrir = lambda _: memoria.enlaces.__setitem__(ruta, "/etc/ficticio/secreto")
    with pytest.raises(ErrorConector, match="cambió entre la revisión y la lectura"):
        sesion.leer_final(CARPETA, "app.log", 100)


def test_solo_abre_para_leer(transportes):
    memoria = SftpEnMemoria({f"{CARPETA}/app.log": (b"x\n", 1.0)})
    cliente, _ = abrir(transportes, memoria)
    for modo in ("w", "a", "r+", "wb", "x"):
        with pytest.raises(PermissionError):
            cliente.open(f"{CARPETA}/app.log", modo)
    assert "open" not in [op for op, _ in memoria.operaciones]


# --- Listado propio ---


def test_un_nombre_que_no_es_utf_8_no_tumba_el_listado(transportes):
    memoria = SftpEnMemoria({f"{CARPETA}/{nombre}": (b"x\n", 1.0) for nombre in ("cafe.log", "bueno.log")})
    cliente, _ = abrir(transportes, memoria, nombres_crudos={"cafe.log": "café.log".encode("latin-1")})
    assert sorted(entrada.filename for entrada in cliente.listar_carpeta(CARPETA, 100)) == [
        "bueno.log",
        "caf\udce9.log",
    ]
    assert [a.ruta for a in SesionSftp(cliente).listar(CARPETA, "*.log", 10)] == ["bueno.log"]


def test_el_listado_deja_de_pedir_entradas_al_pasar_el_tope(transportes):
    memoria = SftpEnMemoria({f"{CARPETA}/{i:03d}.log": (b"x\n", 1.0) for i in range(50)})
    cliente, transporte = abrir(transportes, memoria)
    assert len(cliente.listar_carpeta(CARPETA, 20)) == 21
    # El servidor manda 16 entradas por respuesta: para 21 bastan 2 lecturas, no las 5 de la carpeta completa.
    assert transporte.servidor is not None and transporte.servidor.lecturas_de_carpeta == 2
    assert transporte.servidor.folder_table == {}  # el listado se cerró
    assert len(cliente.listar_carpeta(CARPETA, 100)) == 50


def test_listar_una_carpeta_que_no_existe(transportes):
    cliente, _ = abrir(transportes, SftpEnMemoria({f"{CARPETA}/app.log": (b"x\n", 1.0)}))
    with pytest.raises(FileNotFoundError):
        cliente.listar_carpeta("/srv/no-existe", 10)


# --- Tiempos de espera ---


def test_si_el_sftp_no_responde_al_saludo_se_agota_el_tiempo(transportes):
    inicio = time.monotonic()
    with pytest.raises(TimeoutError):
        abrir(transportes, modo="sin saludo", tiempo_s=0.3)
    assert time.monotonic() - inicio < 5


def test_si_el_servidor_no_responde_al_pedir_el_sftp_el_vigia_cierra_la_conexion(transportes):
    # invoke_subsystem de paramiko espera sin límite: solo el vigía lo destraba.
    inicio = time.monotonic()
    with pytest.raises(TimeoutError):
        abrir(transportes, modo="sin subsistema", tiempo_s=0.3)
    assert time.monotonic() - inicio < 5
    assert not transportes[-1].activo


def test_cada_lectura_tiene_tiempo_de_espera(transportes):
    memoria = SftpEnMemoria({f"{CARPETA}/app.log": (b"x\n", 1.0)})
    liberar = threading.Event()
    listar = memoria.listar_carpeta

    def listar_sin_responder(ruta: str, tope: int) -> list[Any]:
        liberar.wait(10)
        return listar(ruta, tope)

    memoria.listar_carpeta = listar_sin_responder  # type: ignore[method-assign]
    cliente, _ = abrir(transportes, memoria, tiempo_s=1.0)
    try:
        inicio = time.monotonic()
        with pytest.raises(TimeoutError):
            cliente.listar_carpeta(CARPETA, 10)
        assert time.monotonic() - inicio < 5
    finally:
        liberar.set()


def test_no_abre_sftp_sobre_una_conexion_cerrada():
    transporte = Transporte(None)
    transporte.activo = False
    with pytest.raises(paramiko.SSHException):
        abrir_sftp(paramiko, ClienteSsh(transporte), 1.0)
    assert transporte.canal is None


# --- Registro de paramiko ---


class Recolector(logging.Handler):
    def __init__(self) -> None:
        super().__init__()
        self.registros: list[logging.LogRecord] = []

    def emit(self, record: logging.LogRecord) -> None:
        self.registros.append(record)


def test_el_registro_de_paramiko_no_llega_a_la_terminal():
    """paramiko registra en ERROR, sin escapar, el saludo del servidor que no entiende: antes de verificar la
    llave, cualquiera en la red decide ese texto. No debe pasar del registro de paramiko."""
    registro = logging.getLogger("paramiko")
    assert registro.propagate is False
    assert any(isinstance(manejador, logging.NullHandler) for manejador in registro.handlers)

    en_paramiko, en_raiz = Recolector(), Recolector()
    registro.addHandler(en_paramiko)
    logging.getLogger().addHandler(en_raiz)
    local, remoto = socket.socketpair()
    transporte = paramiko.Transport(local)
    try:
        remoto.sendall(b"SSH-\x1b]0;TITULO\x07\x1b[2J-x\r\n")
        with pytest.raises(paramiko.SSHException):
            transporte.start_client(timeout=5)
    finally:
        transporte.close()
        registro.removeHandler(en_paramiko)
        logging.getLogger().removeHandler(en_raiz)
        cerrar(remoto)
    # El saludo con secuencias de escape sí llegó al registro de paramiko, pero no pasó de ahí.
    assert any("\x1b" in r.getMessage() for r in en_paramiko.registros)
    assert not any(r.name.startswith("paramiko") for r in en_raiz.registros)
