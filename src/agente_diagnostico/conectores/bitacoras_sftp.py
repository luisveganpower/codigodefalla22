"""Conector real de bitácoras: lee archivos de logs de un servidor por SFTP, con paramiko.

Solo usa el subsistema SFTP para listar y leer, a través de ``SesionSftp``: no abre una terminal ni ejecuta
comandos, aunque la cuenta pueda hacerlo. Entra con el usuario y la contraseña de los ajustes; no usa el agente
de SSH ni las llaves del equipo.

La llave del servidor se compara con un archivo propio de llaves conocidas (``AGENTE_BITACORAS_HOSTS_CONOCIDOS``).
Si el servidor no está ahí o su llave cambió, no se conecta ni envía la contraseña. La llave se registra una sola
vez con ``agente-probar-bitacoras``, después de que una persona confirma su huella.

Cada espera tiene límite: la conexión, la apertura del canal SFTP (un vigía cierra la conexión si tarda) y cada
lectura. El registro de paramiko se silencia: escribe sin escapar texto que manda el servidor (su saludo, antes
de verificar la llave), que en una terminal podría traer secuencias de escape.

Estado: probado con paramiko real contra un servidor SFTP en memoria; falta probarlo contra el servidor de
bitácoras de QA (fase 3).
"""

from __future__ import annotations

import base64
import contextlib
import hashlib
import logging
import threading
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

from agente_diagnostico.conectores.base import ErrorConector
from agente_diagnostico.conectores.bitacoras import SesionSftp

# paramiko registra en ERROR, sin escapar, el saludo del servidor cuando no lo entiende; sin un manejador propio,
# logging lo escribiría en stderr. Sus mensajes no se usan: los errores se explican en español.
_registro_paramiko = logging.getLogger("paramiko")
_registro_paramiko.addHandler(logging.NullHandler())
_registro_paramiko.propagate = False


class ServidorNoRegistrado(Exception):
    """El servidor no está en el archivo de llaves conocidas, o ese archivo no existe."""


class LlaveNueva(Exception):
    """El servidor presentó una llave que aún no está registrada; ``llave`` es esa llave."""

    def __init__(self, llave: Any) -> None:
        super().__init__("llave del servidor sin registrar")
        self.llave = llave


class CapturarLlave:
    """Política de paramiko que no acepta una llave desconocida: la entrega en ``LlaveNueva`` y corta la conexión
    antes de autenticar, para que una persona compare su huella."""

    def missing_host_key(self, client: Any, hostname: str, key: Any) -> None:
        raise LlaveNueva(key)


def nombre_en_hosts(servidor: str, puerto: int) -> str:
    """Cómo aparece el servidor en un known_hosts: ``servidor`` en el puerto 22 y ``[servidor]:puerto`` en otro."""
    return servidor if puerto == 22 else f"[{servidor}]:{puerto}"


def huella(llave: Any) -> str:
    """La huella SHA256 de una llave, en el formato de OpenSSH y MobaXterm: ``SHA256:…``."""
    resumen = hashlib.sha256(llave.asbytes()).digest()
    return "SHA256:" + base64.b64encode(resumen).decode("ascii").rstrip("=")


def explicar_error(paramiko: Any, exc: BaseException) -> str:
    """Qué falló al conectar, en español y sin el texto original del error (puede traer datos internos)."""
    if isinstance(exc, ServidorNoRegistrado):
        return (
            "el servidor no está registrado en el archivo de llaves conocidas (o falta ese archivo): regístralo "
            "con agente-probar-bitacoras"
        )
    if isinstance(exc, paramiko.BadHostKeyException):
        return (
            "la llave del servidor CAMBIÓ y no coincide con la registrada, así que no se envió la contraseña. Puede "
            "ser un cambio legítimo del servidor o alguien que lo suplanta: confírmalo con TI antes de registrar "
            "la nueva"
        )
    if isinstance(exc, paramiko.AuthenticationException):
        return "usuario o contraseña incorrectos, o la cuenta no puede entrar por SSH"
    if isinstance(exc, TimeoutError):
        return "el servidor no respondió a tiempo: revisa la VPN y que haya ruta hasta el servidor"
    if isinstance(exc, OSError):
        return "no se pudo abrir la conexión: revisa la VPN, el servidor y el puerto"
    if isinstance(exc, paramiko.SSHException):
        return f"falló la negociación SSH ({type(exc).__name__})"
    return f"falla inesperada ({type(exc).__name__})"


def conectar(
    paramiko: Any,
    *,
    servidor: str,
    puerto: int,
    usuario: str,
    clave: str | None,
    hosts_conocidos: Path,
    politica: Any,
    tiempo_s: float,
    exigir_registrado: bool,
) -> Any:
    """Un ``SSHClient`` conectado que solo confía en las llaves de ``hosts_conocidos``.

    Con ``exigir_registrado``, ni siquiera abre la conexión si el servidor no está en ese archivo. Sin agente de
    SSH ni llaves del equipo: solo la contraseña. La política decide qué pasa con una llave desconocida.
    """
    cliente = paramiko.SSHClient()
    try:
        if hosts_conocidos.is_file():
            cliente.load_host_keys(str(hosts_conocidos))
        if exigir_registrado and cliente.get_host_keys().lookup(nombre_en_hosts(servidor, puerto)) is None:
            raise ServidorNoRegistrado()
        cliente.set_missing_host_key_policy(politica)
        cliente.connect(
            servidor,
            port=puerto,
            username=usuario,
            password=clave,
            timeout=tiempo_s,
            banner_timeout=tiempo_s,
            auth_timeout=tiempo_s,
            allow_agent=False,
            look_for_keys=False,
        )
    except BaseException:
        cliente.close()
        raise
    return cliente


def _texto(datos: bytes) -> str:
    """Un nombre del servidor como texto. Los bytes que no son UTF-8 quedan como caracteres ilegibles, que
    ``nombre_valido`` descarta, en vez de tumbar el listado completo."""
    return datos.decode("utf-8", errors="surrogateescape")


class ClienteParamiko:
    """El cliente SFTP de paramiko, reducido a lo que usa ``SesionSftp``: listar, lstat, normalize y abrir para
    leer."""

    def __init__(self, paramiko: Any, sftp: Any) -> None:
        self._paramiko = paramiko
        self._sftp = sftp

    def listar_carpeta(self, ruta: str, tope: int) -> list[Any]:
        """Hasta ``tope + 1`` entradas de la carpeta, sin «.» ni «..».

        Hace OPENDIR, READDIR y CLOSE como ``listdir_attr`` de paramiko, con dos diferencias. Lee los nombres
        como bytes, porque paramiko los decodifica como UTF-8 estricto y un solo nombre en Latin-1 tumbaría el
        listado. Y deja de pedir entradas al pasar el tope, en vez de traer la carpeta entera a memoria.
        """
        protocolo = self._paramiko.sftp
        tipo, mensaje = self._sftp._request(protocolo.CMD_OPENDIR, ruta)
        if tipo != protocolo.CMD_HANDLE:
            raise self._paramiko.SFTPError("se esperaba un handle")
        handle = mensaje.get_binary()
        entradas: list[Any] = []
        try:
            while len(entradas) <= tope:
                try:
                    tipo, mensaje = self._sftp._request(protocolo.CMD_READDIR, handle)
                except EOFError:  # fin del listado
                    break
                if tipo != protocolo.CMD_NAME:
                    raise self._paramiko.SFTPError("se esperaba una lista de nombres")
                for _ in range(mensaje.get_int()):
                    nombre = _texto(mensaje.get_binary())
                    largo = _texto(mensaje.get_binary())
                    atributos = self._paramiko.SFTPAttributes._from_msg(mensaje, nombre, largo)
                    if nombre not in (".", ".."):
                        entradas.append(atributos)
                    if len(entradas) > tope:  # aunque el servidor anuncie más en esta respuesta
                        break
        finally:
            with contextlib.suppress(Exception):
                self._sftp._request(protocolo.CMD_CLOSE, handle)
        return entradas

    def lstat(self, ruta: str) -> Any:
        return self._sftp.lstat(ruta)

    def normalize(self, ruta: str) -> str:
        return str(self._sftp.normalize(ruta))

    def open(self, ruta: str, mode: str = "r") -> Any:
        if mode not in ("r", "rb"):
            raise PermissionError("el conector de bitácoras solo abre para leer")
        return self._sftp.open(ruta, mode)


class _Vigia:
    """Cierra la conexión si la apertura del SFTP pasa de su tiempo: ``invoke_subsystem`` de paramiko espera la
    respuesta del servidor sin límite."""

    def __init__(self, transporte: Any, segundos: float) -> None:
        self._transporte = transporte
        self._candado = threading.Lock()
        self._terminado = False
        self.vencido = False
        self._temporizador = threading.Timer(segundos, self._vencer)
        self._temporizador.daemon = True

    def __enter__(self) -> _Vigia:
        self._temporizador.start()
        return self

    def __exit__(self, *exc: object) -> None:
        with self._candado:
            self._terminado = True
        self._temporizador.cancel()

    def _vencer(self) -> None:
        with self._candado:
            if self._terminado:
                return
            self.vencido = True
        self._transporte.close()


def abrir_sftp(paramiko: Any, cliente: Any, tiempo_s: float) -> ClienteParamiko:
    """El canal SFTP de un ``SSHClient`` ya autenticado, con tiempo de espera desde el primer mensaje.

    ``open_sftp()`` de paramiko deja el canal sin tiempo de espera hasta después del intercambio de versión, y
    ``invoke_subsystem`` espera sin límite. Aquí el canal lleva su tiempo antes de pedir el subsistema, un vigía
    cierra la conexión si la apertura completa tarda más de ``tiempo_s`` y el keepalive detecta una conexión
    muerta. Lanza ``TimeoutError`` si el servidor no abrió SFTP a tiempo.
    """
    transporte = cliente.get_transport()
    if transporte is None or not transporte.is_active():
        raise paramiko.SSHException("la conexión SSH no está activa")
    transporte.set_keepalive(max(1, int(tiempo_s)))
    with _Vigia(transporte, tiempo_s) as vigia:
        try:
            canal = transporte.open_session(timeout=tiempo_s)
            canal.settimeout(tiempo_s)
            canal.invoke_subsystem("sftp")
            sftp = paramiko.SFTPClient(canal)
        except Exception as exc:
            if vigia.vencido:
                raise TimeoutError("el servidor no abrió SFTP a tiempo") from exc
            raise
    if vigia.vencido:  # venció justo al terminar: la conexión ya se cerró
        raise TimeoutError("el servidor no abrió SFTP a tiempo")
    return ClienteParamiko(paramiko, sftp)


class BitacorasSftp:
    def __init__(
        self,
        *,
        servidor: str,
        puerto: int = 22,
        usuario: str,
        clave: str,
        hosts_conocidos: Path,
        tiempo_espera_s: float = 15.0,
    ) -> None:
        import paramiko  # importación perezosa (extra "sftp")

        self._paramiko = paramiko
        self._servidor = servidor
        self._puerto = puerto
        self._usuario = usuario
        self._clave = clave
        self._hosts_conocidos = Path(hosts_conocidos).expanduser()
        self._tiempo = tiempo_espera_s
        if not self._hosts_conocidos.is_file():
            raise ValueError(
                f"No existe el archivo de llaves conocidas {self._hosts_conocidos}: registra la llave del servidor "
                "de bitácoras con agente-probar-bitacoras"
            )

    @contextmanager
    def abrir(self) -> Iterator[SesionSftp]:
        paramiko = self._paramiko
        try:
            cliente = conectar(
                paramiko,
                servidor=self._servidor,
                puerto=self._puerto,
                usuario=self._usuario,
                clave=self._clave,
                hosts_conocidos=self._hosts_conocidos,
                politica=paramiko.RejectPolicy(),
                tiempo_s=self._tiempo,
                exigir_registrado=True,
            )
        except Exception as exc:
            raise ErrorConector(
                f"No se pudo conectar al servidor de bitácoras: {explicar_error(paramiko, exc)}"
            ) from exc
        try:
            try:
                sftp = abrir_sftp(paramiko, cliente, self._tiempo)
            except Exception as exc:
                motivo = "no respondió a tiempo" if isinstance(exc, TimeoutError) else type(exc).__name__
                raise ErrorConector(
                    f"El servidor de bitácoras no abrió SFTP para esta cuenta ({motivo})"
                ) from exc
            yield SesionSftp(sftp)
        finally:
            cliente.close()
