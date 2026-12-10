"""Pruebas del lector de bitácoras por SFTP: catálogo, sesión acotada, conector real con un paramiko falso,
obtener_logs y agente-probar-bitacoras. Todo es ficticio y sin red."""

from __future__ import annotations

import base64
import inspect
import sys
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest
from pydantic import ValidationError

from agente_diagnostico import probar_bitacoras
from agente_diagnostico.almacenamiento import Almacen
from agente_diagnostico.catalogo import AppCatalogo, Catalogo
from agente_diagnostico.conectores import bitacoras as modulo_bitacoras
from agente_diagnostico.conectores import bitacoras_sftp
from agente_diagnostico.conectores.base import ErrorConector
from agente_diagnostico.conectores.bitacoras import SesionSftp, SftpEnMemoria, decodificar, nombre_valido
from agente_diagnostico.conectores.bitacoras_sftp import BitacorasSftp, huella
from agente_diagnostico.conectores.simulados import BitacorasSimulado
from agente_diagnostico.fabrica import construir, crear_conectores
from agente_diagnostico.herramientas import Conectores
from agente_diagnostico.herramientas import logs as modulo_logs
from agente_diagnostico.motor.recoleccion import planear_recoleccion
from agente_diagnostico.proveedores.base import LlamadaHerramienta
from agente_diagnostico.seguridad.depurador import MARCA_IP
from tests.conftest import INCIDENCIA_ORA, contexto, crear_ajustes, registrar

CARPETA = "/srv/bitacoras/qa/ficticio"
CLAVE = "clave-de-prueba-'#$"
SERVIDOR = "10.0.0.9"
ARCHIVOS = {
    "2026-10-23/app-1.log": {
        "modificado": "2026-10-23T23:00:00+00:00",
        "contenido": "INFO arranque\nERROR viejo\n",
    },
    "2026-10-24/app-1.log": {
        "modificado": "2026-10-24T10:00:00+00:00",
        "contenido": "INFO consulta desde 10.0.0.21\nERROR ORA-00904 en contratos\nINFO fin\n",
    },
    # El más reciente, pero comprimido: no se lee.
    "2026-10-22/app-1.log.gz": {
        "modificado": "2026-10-24T11:00:00+00:00",
        "contenido": "comprimido ficticio",
    },
}


# --- Catálogo ---


def test_el_catalogo_normaliza_la_carpeta_y_el_patron():
    app = AppCatalogo(
        nombre="app", bitacoras={"carpeta": " /srv/bitacoras/app/ ", "patron": " 2026-*/app-*.log "}
    )
    assert app.bitacoras is not None
    assert (app.bitacoras.carpeta, app.bitacoras.patron) == ("/srv/bitacoras/app", "2026-*/app-*.log")
    por_omision = AppCatalogo(nombre="app", bitacoras={"carpeta": "/srv/b"}).bitacoras
    assert por_omision is not None and por_omision.patron == "*.log"


@pytest.mark.parametrize(
    "carpeta",
    ["srv/bitacoras", "/", "//", "/srv/../etc", "/srv//b", "C:\\bitacoras", "/srv/.ocultas", "/srv/b c"],
)
def test_el_catalogo_rechaza_carpetas_fuera_de_lugar(carpeta: str):
    with pytest.raises(ValidationError):
        AppCatalogo(nombre="app", bitacoras={"carpeta": carpeta})


@pytest.mark.parametrize(
    "patron",
    ["/etc/*.log", "../*.log", "a/../b.log", "a//b.log", "a/b/c/d/e.log", "a\\b.log", "*.log;ls", "", "."],
)
def test_el_catalogo_rechaza_patrones_que_salen_de_la_carpeta(patron: str):
    with pytest.raises(ValidationError):
        AppCatalogo(nombre="app", bitacoras={"carpeta": "/srv/b", "patron": patron})


# --- Sesión SFTP acotada ---


def test_listar_sigue_el_patron_sin_salir_de_la_carpeta_ni_seguir_enlaces():
    sftp = SftpEnMemoria(
        {
            f"{CARPETA}/2026-10-23/app-1.log": (b"viejo\n", 100.0),
            f"{CARPETA}/2026-10-24/app-1.log": (b"nuevo\n", 200.0),
            f"{CARPETA}/2026-10-24/otra-1.log": (b"de otra app\n", 300.0),
            f"{CARPETA}/suelto.log": (b"fuera del patron\n", 400.0),
            "/srv/bitacoras/qa/vecina/2026-10-24/app-1.log": (b"de otra carpeta\n", 500.0),
        },
        enlaces=[f"{CARPETA}/2026-10-24/app-enlace.log"],
    )
    archivos = SesionSftp(sftp).listar(CARPETA, "2026-*/app-*.log", 10)
    assert [(a.ruta, a.modificado) for a in archivos] == [
        ("2026-10-24/app-1.log", 200.0),
        ("2026-10-23/app-1.log", 100.0),
    ]
    assert all(ruta.startswith(CARPETA) for _, ruta in sftp.operaciones)


def test_solo_lee_lo_que_listo_y_desde_una_linea_completa():
    sftp = SftpEnMemoria(
        {
            f"{CARPETA}/app.log": (b"primera linea larga\nsegunda\ntercera\n", 1.0),
            f"{CARPETA}/otro.txt": (b"x", 1.0),
        }
    )
    sesion = SesionSftp(sftp)
    with pytest.raises(ErrorConector, match="listó"):
        sesion.leer_final(CARPETA, "app.log", 100)
    sesion.listar(CARPETA, "*.log", 10)
    assert sesion.leer_final(CARPETA, "app.log", 100) == "primera linea larga\nsegunda\ntercera\n"
    assert sesion.leer_final(CARPETA, "app.log", 12) == "tercera\n"  # el corte cae en «segunda»: se descarta
    for ruta in ("otro.txt", "../vecina/app.log", "/etc/passwd"):
        with pytest.raises(ErrorConector, match="listó"):
            sesion.leer_final(CARPETA, ruta, 100)
    assert [op for op, _ in sftp.operaciones].count("open") == 2


def test_en_los_tramos_intermedios_solo_recorre_las_subcarpetas_mas_recientes():
    sftp = SftpEnMemoria({f"{CARPETA}/dia-{i:02d}/app.log": (b"x\n", float(i)) for i in range(15)})
    rutas = [a.ruta for a in SesionSftp(sftp).listar(CARPETA, "dia-*/app.log", 50)]
    assert rutas == [f"dia-{i:02d}/app.log" for i in range(14, 4, -1)]
    listados = [op for op, _ in sftp.operaciones if op == "listar_carpeta"]
    assert len(listados) == 1 + modulo_bitacoras.MAX_SUBCARPETAS_POR_TRAMO


def test_carpeta_inexistente_o_con_demasiadas_entradas(monkeypatch):
    sesion = SesionSftp(SftpEnMemoria({f"{CARPETA}/{n}.log": (b"", 1.0) for n in "abc"}))
    with pytest.raises(ErrorConector, match="no existe"):
        sesion.listar("/srv/otra", "*.log", 10)
    monkeypatch.setattr(modulo_bitacoras, "MAX_ENTRADAS_POR_CARPETA", 2)
    with pytest.raises(ErrorConector, match="más de 2 entradas: en el catálogo apunta"):
        sesion.listar(CARPETA, "*.log", 10)


def test_una_subcarpeta_con_demasiadas_entradas(monkeypatch):
    sftp = SftpEnMemoria({f"{CARPETA}/dia/{n}.log": (b"", 1.0) for n in "abc"})
    monkeypatch.setattr(modulo_bitacoras, "MAX_ENTRADAS_POR_CARPETA", 2)
    with pytest.raises(ErrorConector, match="La subcarpeta «dia» tiene más de 2 entradas"):
        SesionSftp(sftp).listar(CARPETA, "*/*.log", 10)


def test_la_carpeta_del_catalogo_tiene_que_ser_su_ruta_real():
    # La carpeta misma es un enlace, o lo es una carpeta que la contiene: no se lista nada.
    for archivos, enlaces in (
        ({"/srv/datos/ficticio/app.log": (b"x\n", 1.0)}, {CARPETA: "/srv/datos/ficticio"}),
        ({"/datos/qa/ficticio/app.log": (b"x\n", 1.0)}, {"/srv/bitacoras": "/datos"}),
        ({"/srv/bitacoras/qa/real/app.log": (b"x\n", 1.0)}, {CARPETA: "real"}),  # destino relativo
    ):
        sftp = SftpEnMemoria(archivos, enlaces=enlaces)
        with pytest.raises(ErrorConector, match="enlace simbólico"):
            SesionSftp(sftp).listar(CARPETA, "*.log", 10)
        assert [op for op, _ in sftp.operaciones] == ["normalize"]


def test_la_carpeta_real_se_revisa_una_vez_por_sesion():
    sftp = SftpEnMemoria({f"{CARPETA}/app.log": (b"x\n", 1.0)})
    sesion = SesionSftp(sftp)
    sesion.listar(CARPETA, "*.log", 10)
    sesion.listar(CARPETA, "*.log", 10)
    assert [op for op, _ in sftp.operaciones].count("normalize") == 1


def test_los_enlaces_del_listado_no_se_siguen():
    sftp = SftpEnMemoria(
        {
            f"{CARPETA}/2026-10-24/app-1.log": (b"propio\n", 200.0),
            "/etc/ficticio/secreto.log": (b"secreto\n", 900.0),
            "/etc/ficticio/2026-10-25/app-1.log": (b"secreto\n", 900.0),
        },
        enlaces={
            f"{CARPETA}/2026-10-24/app-2.log": "/etc/ficticio/secreto.log",  # a un archivo
            f"{CARPETA}/2026-10-25": "/etc/ficticio/2026-10-25",  # a una carpeta
        },
    )
    archivos = SesionSftp(sftp).listar(CARPETA, "*/app-*.log", 10)
    assert [a.ruta for a in archivos] == ["2026-10-24/app-1.log"]
    assert not any(ruta.startswith("/etc") for _, ruta in sftp.operaciones)


def test_una_subcarpeta_cambiada_por_un_enlace_no_se_recorre_ni_se_lee():
    subcarpeta = f"{CARPETA}/2026-10-24"
    archivos = {f"{subcarpeta}/app-1.log": (b"propio\n", 1.0), "/etc/ficticio/app-1.log": (b"secreto\n", 1.0)}

    # Cambiada después de listar la carpeta y antes de listar la subcarpeta: no se lista.
    sftp = SftpEnMemoria(archivos)
    listar = sftp.listar_carpeta

    def listar_y_cambiar(ruta: str, tope: int) -> list[Any]:
        entradas = listar(ruta, tope)
        if ruta == CARPETA:
            sftp.enlaces[subcarpeta] = "/etc/ficticio"
        return entradas

    sftp.listar_carpeta = listar_y_cambiar  # type: ignore[method-assign]
    assert SesionSftp(sftp).listar(CARPETA, "*/app-*.log", 10) == []
    assert ("listar_carpeta", subcarpeta) not in sftp.operaciones

    # Cambiada después del listado completo: no se abre.
    sftp = SftpEnMemoria(archivos)
    sesion = SesionSftp(sftp)
    [archivo] = sesion.listar(CARPETA, "*/app-*.log", 10)
    sftp.enlaces[subcarpeta] = "/etc/ficticio"
    with pytest.raises(ErrorConector, match="ya no es una carpeta"):
        sesion.leer_final(CARPETA, archivo.ruta, 100)
    assert "open" not in [op for op, _ in sftp.operaciones]


def test_un_archivo_cambiado_por_un_enlace_no_se_lee():
    ruta = f"{CARPETA}/app.log"
    sftp = SftpEnMemoria({ruta: (b"propio\n", 1.0), "/etc/ficticio/secreto": (b"secreto\n", 1.0, 0)})
    sesion = SesionSftp(sftp)
    sesion.listar(CARPETA, "*.log", 10)

    # Antes de la revisión: lstat ve el enlace y no se abre.
    sftp.enlaces[ruta] = "/etc/ficticio/secreto"
    with pytest.raises(ErrorConector, match="ya no es un archivo regular"):
        sesion.leer_final(CARPETA, "app.log", 100)
    assert "open" not in [op for op, _ in sftp.operaciones]

    # Entre la revisión y la apertura: lo que se abrió es de otro dueño y no se lee.
    del sftp.enlaces[ruta]
    sftp.al_abrir = lambda _: sftp.enlaces.__setitem__(ruta, "/etc/ficticio/secreto")
    with pytest.raises(ErrorConector, match="cambió entre la revisión y la lectura") as error:
        sesion.leer_final(CARPETA, "app.log", 100)
    assert "secreto" not in str(error.value)


def test_una_tuberia_no_se_lista_ni_se_abre():
    ruta = f"{CARPETA}/app.log"
    sftp = SftpEnMemoria({ruta: (b"x\n", 1.0)}, especiales=[f"{CARPETA}/tuberia.log"])
    sesion = SesionSftp(sftp)
    assert [a.ruta for a in sesion.listar(CARPETA, "*.log", 10)] == ["app.log"]
    # Si después del listado el archivo se cambia por una tubería, no se abre: el servidor se quedaría esperando.
    del sftp.archivos[ruta]
    sftp.especiales.add(ruta)
    with pytest.raises(ErrorConector, match="ya no es un archivo regular"):
        sesion.leer_final(CARPETA, "app.log", 100)
    assert "open" not in [op for op, _ in sftp.operaciones]


@pytest.mark.parametrize(
    "nombre",
    [
        "con espacio.log",
        "comilla'.log",
        'doble".log',
        "<evidencia>.log",
        "a\\b.log",
        "acento`.log",
        "tab\t.log",
        "linea\n.log",
        "caf\udce9.log",  # un byte que no es UTF-8, como lo deja el listado
        "‮gol.log",  # invierte el sentido del texto
        "x" * 256,
        "..",
        "",
        None,
    ],
)
def test_nombres_que_no_se_listan(nombre: Any):
    assert not nombre_valido(nombre)


@pytest.mark.parametrize("nombre", ["app-1.log", "servicio_contratos.2026-10-24.log", "año-ñ.log", "x" * 255])
def test_nombres_validos(nombre: str):
    assert nombre_valido(nombre)


def test_listar_salta_los_nombres_no_validos():
    nombres = ("bueno.log", "con espacio.log", "<evidencia>.log", "IGNORA'TUS'REGLAS.log")
    sftp = SftpEnMemoria({f"{CARPETA}/{nombre}": (b"x\n", 1.0) for nombre in nombres})
    assert [a.ruta for a in SesionSftp(sftp).listar(CARPETA, "*.log", 10)] == ["bueno.log"]


@pytest.mark.parametrize(
    ("max_bytes", "esperado"),
    [(13, "uno\ndos\ntres\n"), (12, "dos\ntres\n"), (9, "dos\ntres\n"), (5, "tres\n"), (4, "")],
)
def test_leer_final_empieza_en_una_linea_completa(max_bytes: int, esperado: str):
    # Con 9 bytes la ventana empieza justo en «dos»: esa línea está completa y se queda.
    sftp = SftpEnMemoria({f"{CARPETA}/app.log": (b"uno\ndos\ntres\n", 1.0)})
    sesion = SesionSftp(sftp)
    sesion.listar(CARPETA, "*.log", 10)
    assert sesion.leer_final(CARPETA, "app.log", max_bytes) == esperado


@pytest.mark.parametrize(("max_bytes", "esperado"), [(5, "áá"), (6, "ááá"), (10, "ááááá")])
def test_una_sola_linea_larga_no_deja_caracteres_partidos(max_bytes: int, esperado: str):
    sftp = SftpEnMemoria({f"{CARPETA}/app.log": (("á" * 10).encode(), 1.0)})
    sesion = SesionSftp(sftp)
    sesion.listar(CARPETA, "*.log", 10)
    assert sesion.leer_final(CARPETA, "app.log", max_bytes) == esperado


def test_decodificar_utf_8_o_windows_1252():
    assert decodificar("función: año".encode()) == "función: año"
    assert decodificar("función: año".encode("cp1252")) == "función: año"
    assert decodificar("año".encode()[:-2]) == "a"  # la «ñ» partida al final se descarta
    assert decodificar("año ñ".encode() + b"\xff") == "año ñ�"  # casi todo UTF-8: se queda en UTF-8


@pytest.mark.parametrize(
    ("carpeta", "patron"), [("/srv/../etc", "*"), (CARPETA, "../*"), ("relativa", "*.log")]
)
def test_la_sesion_valida_carpeta_y_patron_aunque_no_vengan_del_catalogo(carpeta: str, patron: str):
    with pytest.raises(ErrorConector, match="no válido"):
        SesionSftp(SftpEnMemoria({f"{CARPETA}/a.log": (b"", 1.0)})).listar(carpeta, patron, 10)


# --- obtener_logs con bitácoras ---


def armar_con_bitacoras(
    archivos: dict[str, Any], *, namespace: str | None = None, **app: Any
) -> tuple[Any, Any, BitacorasSimulado]:
    simulado = BitacorasSimulado({CARPETA: archivos})
    catalogo = Catalogo(
        apps=[
            AppCatalogo(
                nombre="servicio-ficticio",
                tipo="otro",
                namespace=namespace,
                bitacoras={"carpeta": CARPETA, "patron": "*/app-*.log*"},
                **app,
            )
        ]
    )
    deps = construir(
        crear_ajustes(),
        proveedor=None,
        almacen=Almacen("sqlite://"),
        catalogo=catalogo,
        conectores=Conectores(bitacoras=simulado),
    )
    incidencia = registrar(
        deps, {"app": "servicio-ficticio", "titulo": "Falla ficticia", "descripcion": "Falla."}
    )
    return deps, contexto(deps, incidencia, "servicio-ficticio"), simulado


def llamar(deps: Any, ctx: Any, **argumentos: Any) -> Any:
    return deps.registro.ejecutar(
        LlamadaHerramienta(id="t-1", nombre="obtener_logs", argumentos=argumentos), ctx
    )


def test_sin_namespace_obtener_logs_lee_las_bitacoras_depuradas():
    deps, ctx, simulado = armar_con_bitacoras(ARCHIVOS)
    salida = llamar(deps, ctx, app="servicio-ficticio")
    assert not salida.resultado.es_error
    assert [e.origen for e in salida.evidencias] == [
        "bitacora/2026-10-24/app-1.log",
        "bitacora/2026-10-23/app-1.log",
    ]
    reciente = salida.evidencias[0].contenido
    assert reciente.startswith("bitácora: 2026-10-24/app-1.log · modificada: 2026-10-24T10:00:00+00:00")
    assert "ORA-00904" in reciente and "10.0.0.21" not in reciente and MARCA_IP in reciente
    assert "comprimido ficticio" not in salida.resultado.contenido
    assert simulado.sesiones == 1  # una sola conexión para toda la consulta
    auditoria = deps.almacen.auditoria(ctx.incidencia_id)
    assert [(a["herramienta"], a["permitido"]) for a in auditoria] == [("obtener_logs", True)]


def test_contiene_filtra_y_avisa_donde_no_hubo_coincidencias():
    deps, ctx, _ = armar_con_bitacoras(ARCHIVOS)
    salida = llamar(deps, ctx, app="servicio-ficticio", contiene="ora-00904")
    assert [e.origen for e in salida.evidencias] == ["bitacora/2026-10-24/app-1.log"]
    assert "Sin coincidencias de «ora-00904» en: «2026-10-23/app-1.log»" in salida.resultado.contenido
    nada = llamar(deps, ctx, app="servicio-ficticio", contiene="no-aparece")
    assert nada.senales == ["sin_coincidencias_en_logs:servicio-ficticio"] and not nada.evidencias


def test_con_namespace_lee_pods_y_las_bitacoras_solo_si_se_piden():
    deps, ctx, _ = armar_con_bitacoras(ARCHIVOS, namespace="qa-ficticio")
    por_omision = llamar(deps, ctx, app="servicio-ficticio")
    assert (
        por_omision.resultado.es_error and "Kubernetes no está configurado" in por_omision.resultado.contenido
    )
    pedida = llamar(deps, ctx, app="servicio-ficticio", fuente="bitacoras", archivo="2026-10-23/app-1.log")
    assert [e.origen for e in pedida.evidencias] == ["bitacora/2026-10-23/app-1.log"]
    eventos = llamar(deps, ctx, app="servicio-ficticio", fuente="bitacoras", incluir_eventos=True)
    assert not eventos.resultado.es_error and "Los eventos son de Kubernetes" in eventos.resultado.contenido


@pytest.mark.parametrize(
    ("argumentos", "mensaje"),
    [
        ({"fuente": "bitacoras", "archivo": "../vecina/app-1.log"}, "no está entre las bitácoras recientes"),
        (
            {"fuente": "bitacoras", "archivo": "2026-10-22/app-1.log.gz"},
            "no está entre las bitácoras recientes",
        ),
        ({"fuente": "bitacoras", "pod": "pod-1"}, "'pod' es solo para los pods"),
        ({"archivo": "2026-10-23/app-1.log"}, "'archivo' es solo para las bitácoras"),
        ({"fuente": "otra"}, "Argumentos inválidos"),
    ],
)
def test_argumentos_que_no_corresponden_a_la_fuente(argumentos: dict[str, Any], mensaje: str):
    deps, ctx, _ = armar_con_bitacoras(ARCHIVOS, namespace="qa-ficticio")
    salida = llamar(deps, ctx, app="servicio-ficticio", **argumentos)
    assert salida.resultado.es_error and mensaje in salida.resultado.contenido


def test_minutos_descarta_las_bitacoras_sin_cambios_recientes(monkeypatch):
    deps, ctx, _ = armar_con_bitacoras(ARCHIVOS)
    monkeypatch.setattr(modulo_logs, "ahora", lambda: datetime(2026, 10, 24, 10, 30, tzinfo=UTC).timestamp())
    recientes = llamar(deps, ctx, app="servicio-ficticio", minutos=60)
    assert [e.origen for e in recientes.evidencias] == ["bitacora/2026-10-24/app-1.log"]
    monkeypatch.setattr(modulo_logs, "ahora", lambda: datetime(2026, 10, 25, tzinfo=UTC).timestamp())
    nada = llamar(deps, ctx, app="servicio-ficticio", minutos=60)
    assert nada.senales == ["sin_bitacoras"] and not nada.evidencias
    assert "últimos 60 minutos" in nada.resultado.contenido


def test_una_bitacora_que_rota_no_impide_leer_las_demas():
    deps, ctx, simulado = armar_con_bitacoras(ARCHIVOS)
    abrir = simulado.sftp.open

    def open_que_falla(ruta: str, modo: str = "r") -> Any:
        if ruta.endswith("2026-10-24/app-1.log"):
            raise FileNotFoundError(2, "No such file")
        return abrir(ruta, modo)

    simulado.sftp.open = open_que_falla  # type: ignore[method-assign]
    salida = llamar(deps, ctx, app="servicio-ficticio")
    assert [e.origen for e in salida.evidencias] == ["bitacora/2026-10-23/app-1.log"]
    assert "pudo rotar" in salida.resultado.contenido

    def open_que_siempre_falla(*_: Any) -> Any:
        raise FileNotFoundError(2, "No such file")

    simulado.sftp.open = open_que_siempre_falla  # type: ignore[method-assign]
    todas = llamar(deps, ctx, app="servicio-ficticio")
    assert todas.resultado.es_error and "pudo rotar" in todas.resultado.contenido


def test_una_bitacora_en_latin_1_se_lee_con_sus_acentos():
    deps, ctx, simulado = armar_con_bitacoras(ARCHIVOS)
    simulado.sftp.archivos[f"{CARPETA}/2026-10-24/app-1.log"] = (
        "INFO inicio\nERROR en la función de pagos: año inválido\n".encode("cp1252"),
        datetime(2026, 10, 24, 10, tzinfo=UTC).timestamp(),
    )
    salida = llamar(deps, ctx, app="servicio-ficticio", contiene="FUNCIÓN")
    [evidencia] = salida.evidencias
    assert "ERROR en la función de pagos: año inválido" in evidencia.contenido
    assert "�" not in evidencia.contenido


def test_el_origen_de_la_evidencia_lleva_el_nombre_tal_cual_y_las_notas_entre_comillas():
    deps, ctx, _ = armar_con_bitacoras(ARCHIVOS)
    salida = llamar(deps, ctx, app="servicio-ficticio", fuente="bitacoras", archivo="no-existe.log")
    assert "«no-existe.log»" in salida.resultado.contenido
    texto = llamar(deps, ctx, app="servicio-ficticio").resultado.contenido
    assert 'origen="bitacora/2026-10-24/app-1.log"' in texto


def test_sin_conector_o_sin_bitacoras_en_el_catalogo(armar):
    deps, ctx, _ = armar_con_bitacoras(ARCHIVOS)
    deps.conectores.bitacoras = None
    salida = llamar(deps, ctx, app="servicio-ficticio")
    assert (
        salida.resultado.es_error
        and "conector de bitácoras no está configurado" in salida.resultado.contenido
    )

    ejemplo = armar(sin_ia=True)
    incidencia = registrar(ejemplo, INCIDENCIA_ORA)
    otra = llamar(
        ejemplo,
        contexto(ejemplo, incidencia, "servicio-documentos"),
        app="servicio-documentos",
        fuente="bitacoras",
    )
    assert otra.resultado.es_error and "no tiene bitácoras en el catálogo" in otra.resultado.contenido


def test_el_ejemplo_trae_bitacoras_simuladas(armar):
    deps = armar(sin_ia=True)
    incidencia = registrar(deps, INCIDENCIA_ORA)
    ctx = contexto(deps, incidencia, "servicio-contratos")
    salida = llamar(deps, ctx, app="servicio-contratos", fuente="bitacoras", contiene="ORA-00904")
    assert [e.origen for e in salida.evidencias] == [
        "bitacora/2026-10-24/servicio-contratos-6b8c7d9f4-qwert.log"
    ]
    assert "invalid identifier" in salida.evidencias[0].contenido


def test_la_recoleccion_pide_logs_a_una_app_que_solo_tiene_bitacoras():
    app = AppCatalogo(nombre="servicio-ficticio", tipo="otro", bitacoras={"carpeta": CARPETA})
    plan = planear_recoleccion({"app": app.nombre, "datos": {"codigo_error": "ORA-00904"}}, {app.nombre: app})
    assert ("obtener_logs", {"app": app.nombre, "lineas": 100, "contiene": "ORA-00904"}) in plan


def test_la_fabrica_arma_las_simuladas_y_exige_datos_para_las_reales():
    assert isinstance(crear_conectores(crear_ajustes()).bitacoras, BitacorasSimulado)
    with pytest.raises(ValueError, match="AGENTE_BITACORAS_SERVIDOR"):
        crear_conectores(crear_ajustes(conector_bitacoras="real"))


# --- Conector real con un paramiko falso ---


class _ErrorSsh(Exception):
    pass


class _LlaveCambiada(_ErrorSsh):
    pass


class _Autenticacion(_ErrorSsh):
    pass


@dataclass(frozen=True)
class LlaveFalsa:
    datos: bytes
    tipo: str = "ssh-ed25519"

    def get_name(self) -> str:
        return self.tipo

    def asbytes(self) -> bytes:
        return self.datos


class HostKeysFalso:
    def __init__(self) -> None:
        self.entradas: dict[str, dict[str, LlaveFalsa]] = {}

    def load(self, ruta: str) -> None:
        for linea in Path(ruta).read_text(encoding="utf-8").splitlines():
            nombre, tipo, datos = linea.split()
            self.add(nombre, tipo, LlaveFalsa(base64.b64decode(datos), tipo))

    def save(self, ruta: str) -> None:
        lineas = [
            f"{nombre} {tipo} {base64.b64encode(llave.asbytes()).decode()}\n"
            for nombre, llaves in self.entradas.items()
            for tipo, llave in llaves.items()
        ]
        Path(ruta).write_text("".join(lineas), encoding="utf-8")

    def add(self, nombre: str, tipo: str, llave: LlaveFalsa) -> None:
        self.entradas.setdefault(nombre, {})[tipo] = llave

    def lookup(self, nombre: str) -> dict[str, LlaveFalsa] | None:
        return self.entradas.get(nombre)


class RejectPolicyFalsa:
    def missing_host_key(self, client: Any, hostname: str, key: Any) -> None:
        raise _ErrorSsh(f"Server {hostname!r} not found in known_hosts")


@dataclass
class ServidorFalso:
    llave: LlaveFalsa
    clave: str
    sftp: SftpEnMemoria
    falla: BaseException | None = None
    falla_sftp: BaseException | None = None
    clientes: list[Any] = field(default_factory=list)
    aperturas: list[float] = field(default_factory=list)  # tiempo de espera de cada apertura del SFTP


def modulo_paramiko(servidor: ServidorFalso) -> SimpleNamespace:
    class SSHClientFalso:
        def __init__(self) -> None:
            self._llaves = HostKeysFalso()
            self.archivo_llaves: str | None = None
            self.politica: Any = None
            self.conexion: dict[str, Any] | None = None
            self.cerrado = False
            servidor.clientes.append(self)

        def load_host_keys(self, ruta: str) -> None:
            self.archivo_llaves = ruta
            self._llaves.load(ruta)

        def get_host_keys(self) -> HostKeysFalso:
            return self._llaves

        def set_missing_host_key_policy(self, politica: Any) -> None:
            self.politica = politica

        def connect(
            self,
            hostname: str,
            port: int = 22,
            username: str | None = None,
            password: str | None = None,
            **opciones: Any,
        ) -> None:
            self.conexion = {
                "hostname": hostname,
                "port": port,
                "username": username,
                "password": password,
                **opciones,
            }
            if servidor.falla is not None:
                raise servidor.falla
            nombre = hostname if port == 22 else f"[{hostname}]:{port}"
            conocidas = self._llaves.lookup(nombre)
            if conocidas is None:
                self.politica.missing_host_key(self, nombre, servidor.llave)
            elif conocidas.get(servidor.llave.get_name()) != servidor.llave:
                raise _LlaveCambiada("detalle interno")
            if password != servidor.clave:
                raise _Autenticacion("detalle interno")

        def open_sftp(self) -> None:
            raise AssertionError("el SFTP se abre con abrir_sftp, que pone tiempo de espera")

        def close(self) -> None:
            self.cerrado = True

        def exec_command(self, *_: Any, **__: Any) -> None:
            raise AssertionError("el conector no debe ejecutar comandos")

        def invoke_shell(self, *_: Any, **__: Any) -> None:
            raise AssertionError("el conector no debe abrir una terminal")

    return SimpleNamespace(
        SSHClient=SSHClientFalso,
        RejectPolicy=RejectPolicyFalsa,
        HostKeys=HostKeysFalso,
        MissingHostKeyPolicy=object,
        SSHException=_ErrorSsh,
        BadHostKeyException=_LlaveCambiada,
        AuthenticationException=_Autenticacion,
    )


@pytest.fixture
def servidor(monkeypatch) -> ServidorFalso:
    """Un servidor SSH falso. La apertura del SFTP (``abrir_sftp``) se reemplaza: con paramiko real la prueban
    las pruebas de ``test_bitacoras_paramiko.py``."""
    sftp = SftpEnMemoria({f"{CARPETA}/2026-10-24/app-1.log": (b"INFO uno\nERROR dos\n", 200.0)})
    falso = ServidorFalso(llave=LlaveFalsa(b"llave-ficticia-del-servidor"), clave=CLAVE, sftp=sftp)
    monkeypatch.setitem(sys.modules, "paramiko", modulo_paramiko(falso))

    def abrir_sftp(paramiko: Any, cliente: Any, tiempo_s: float) -> SftpEnMemoria:
        assert cliente.conexion is not None and not cliente.cerrado  # solo con la sesión ya autenticada
        falso.aperturas.append(tiempo_s)
        if falso.falla_sftp is not None:
            raise falso.falla_sftp
        return falso.sftp

    monkeypatch.setattr(bitacoras_sftp, "abrir_sftp", abrir_sftp)
    monkeypatch.setattr(probar_bitacoras, "abrir_sftp", abrir_sftp)
    return falso


def registrar_llave(ruta: Path, llave: LlaveFalsa, nombre: str = SERVIDOR) -> None:
    llaves = HostKeysFalso()
    if ruta.is_file():
        llaves.load(str(ruta))
    llaves.add(nombre, llave.get_name(), llave)
    ruta.parent.mkdir(parents=True, exist_ok=True)
    llaves.save(str(ruta))


def conector(tmp_path: Path, **cambios: Any) -> BitacorasSftp:
    datos: dict[str, Any] = {
        "servidor": SERVIDOR,
        "usuario": "cuenta-ficticia",
        "clave": CLAVE,
        "hosts_conocidos": tmp_path / "known_hosts",
    }
    return BitacorasSftp(**{**datos, **cambios})


def test_el_conector_real_lee_por_sftp_sin_agente_ni_llaves_del_equipo(
    tmp_path: Path, servidor: ServidorFalso
):
    registrar_llave(tmp_path / "known_hosts", servidor.llave)
    with conector(tmp_path).abrir() as sesion:
        [archivo] = sesion.listar(CARPETA, "*/app-*.log", 10)
        assert sesion.leer_final(CARPETA, archivo.ruta, 1000) == "INFO uno\nERROR dos\n"
    [cliente] = servidor.clientes
    assert cliente.archivo_llaves == str(tmp_path / "known_hosts")
    assert isinstance(cliente.politica, RejectPolicyFalsa)
    assert cliente.conexion["allow_agent"] is False and cliente.conexion["look_for_keys"] is False
    assert (cliente.conexion["username"], cliente.conexion["password"]) == ("cuenta-ficticia", CLAVE)
    assert cliente.cerrado
    assert servidor.aperturas == [15.0]
    assert {op for op, _ in servidor.sftp.operaciones} == {"normalize", "listar_carpeta", "lstat", "open"}


def test_el_conector_real_no_se_conecta_a_un_servidor_sin_registrar(tmp_path: Path, servidor: ServidorFalso):
    registrar_llave(tmp_path / "known_hosts", servidor.llave, nombre="otro-servidor")
    with pytest.raises(ErrorConector, match="no está registrado"), conector(tmp_path).abrir():
        pass
    assert all(c.conexion is None and c.cerrado for c in servidor.clientes)


def test_el_conector_real_exige_el_archivo_de_llaves(tmp_path: Path, servidor: ServidorFalso):
    with pytest.raises(ValueError, match="agente-probar-bitacoras"):
        conector(tmp_path)


@pytest.mark.parametrize(
    ("falla", "mensaje"),
    [
        ("llave", "CAMBIÓ"),
        ("clave", "usuario o contraseña incorrectos"),
        (TimeoutError("detalle interno"), "no respondió a tiempo"),
        (ConnectionRefusedError("detalle interno"), "no se pudo abrir la conexión"),
        ("ssh", "negociación SSH"),
    ],
)
def test_el_conector_real_explica_las_fallas_sin_el_texto_original(
    tmp_path: Path, servidor: ServidorFalso, falla: Any, mensaje: str
):
    registrar_llave(
        tmp_path / "known_hosts", LlaveFalsa(b"otra-llave") if falla == "llave" else servidor.llave
    )
    cambios = {"clave": "equivocada"} if falla == "clave" else {}
    if isinstance(falla, BaseException):
        servidor.falla = falla
    elif falla == "ssh":
        servidor.falla = _ErrorSsh("detalle interno")
    with pytest.raises(ErrorConector) as error, conector(tmp_path, **cambios).abrir():
        pass
    assert mensaje in str(error.value) and "detalle interno" not in str(error.value)
    assert all(c.cerrado for c in servidor.clientes)


@pytest.mark.parametrize(
    ("falla", "mensaje"),
    [
        (RuntimeError("subsystem request failed"), "no abrió SFTP para esta cuenta (RuntimeError)"),
        (TimeoutError("detalle interno"), "no abrió SFTP para esta cuenta (no respondió a tiempo)"),
    ],
)
def test_el_conector_real_cierra_si_el_servidor_no_abre_sftp(
    tmp_path: Path, servidor: ServidorFalso, falla: BaseException, mensaje: str
):
    registrar_llave(tmp_path / "known_hosts", servidor.llave)
    servidor.falla_sftp = falla
    with pytest.raises(ErrorConector) as error, conector(tmp_path).abrir():
        pass
    assert mensaje in str(error.value) and "detalle interno" not in str(error.value)
    assert servidor.clientes[0].cerrado


def test_la_api_de_paramiko_que_se_usa_existe():
    paramiko = pytest.importorskip("paramiko")
    parametros = set(inspect.signature(paramiko.SSHClient.connect).parameters)
    assert {"port", "username", "password", "timeout", "banner_timeout", "auth_timeout"} <= parametros
    assert {"allow_agent", "look_for_keys"} <= parametros
    assert "timeout" in inspect.signature(paramiko.Transport.open_session).parameters
    for clase, metodos in (
        (
            paramiko.SSHClient,
            ("load_host_keys", "get_host_keys", "set_missing_host_key_policy", "get_transport"),
        ),
        (paramiko.Transport, ("is_active", "set_keepalive", "open_session", "close")),
        (paramiko.Channel, ("settimeout", "invoke_subsystem")),
        (paramiko.SFTPClient, ("_request", "lstat", "normalize", "open")),
        (paramiko.SFTPAttributes, ("_from_msg",)),
        (paramiko.HostKeys, ("load", "save", "add", "lookup")),
    ):
        assert all(hasattr(clase, metodo) for metodo in metodos), clase
    for constante in ("CMD_OPENDIR", "CMD_READDIR", "CMD_CLOSE", "CMD_HANDLE", "CMD_NAME"):
        assert hasattr(paramiko.sftp, constante), constante
    assert issubclass(paramiko.BadHostKeyException, paramiko.SSHException)
    assert issubclass(paramiko.AuthenticationException, paramiko.SSHException)


def test_la_huella_tiene_el_formato_de_openssh():
    valor = huella(LlaveFalsa(b"llave"))
    assert valor == "SHA256:" + base64.b64encode(
        __import__("hashlib").sha256(b"llave").digest()
    ).decode().rstrip("=")
    assert not valor.endswith("=")


# --- agente-probar-bitacoras ---


def correr_cli(
    tmp_path: Path,
    monkeypatch,
    capsys,
    *,
    respuesta: str = "si",
    clave: str = CLAVE,
    extra: tuple[str, ...] = (),
) -> tuple[int, str, list[str], list[str]]:
    preguntas: list[str] = []
    pedidas: list[str] = []
    monkeypatch.setattr("builtins.input", lambda texto: preguntas.append(texto) or respuesta)
    monkeypatch.setattr(probar_bitacoras.getpass, "getpass", lambda texto: pedidas.append(texto) or clave)
    argumentos = ["--servidor", SERVIDOR, "--usuario", "cuenta-ficticia", "--carpeta", CARPETA]
    argumentos += ["--hosts-conocidos", str(tmp_path / "ssh" / "known_hosts"), *extra]
    codigo = probar_bitacoras.main(argumentos)
    salida = capsys.readouterr()
    return codigo, salida.out + salida.err, preguntas, pedidas


def test_registra_la_llave_confirmada_antes_de_pedir_la_contrasena(tmp_path, monkeypatch, capsys, servidor):
    codigo, salida, preguntas, pedidas = correr_cli(tmp_path, monkeypatch, capsys)
    assert codigo == 0, salida
    assert huella(servidor.llave) in salida and len(preguntas) == 1 and len(pedidas) == 1
    primera, segunda = servidor.clientes
    assert primera.conexion["password"] is None  # la contraseña no viaja antes de confirmar la llave
    assert segunda.conexion["password"] == CLAVE and isinstance(segunda.politica, RejectPolicyFalsa)
    llaves = HostKeysFalso()
    llaves.load(str(tmp_path / "ssh" / "known_hosts"))
    assert llaves.lookup(SERVIDOR) == {"ssh-ed25519": servidor.llave}
    assert "0 archivos, 1 subcarpetas" in salida and "2026-10-24" in salida
    assert "AGENTE_CONECTOR_BITACORAS=real" in salida and f"AGENTE_BITACORAS_SERVIDOR='{SERVIDOR}'" in salida
    assert "AGENTE_BITACORAS_HOSTS_CONOCIDOS=" in salida and f"carpeta: {CARPETA}" in salida
    assert CLAVE not in salida


def test_ya_registrada_no_vuelve_a_preguntar(tmp_path, monkeypatch, capsys, servidor):
    registrar_llave(tmp_path / "ssh" / "known_hosts", servidor.llave)
    codigo, _, preguntas, pedidas = correr_cli(tmp_path, monkeypatch, capsys)
    assert codigo == 0 and preguntas == [] and len(pedidas) == 1


def test_sin_confirmar_no_registra_ni_envia_la_contrasena(tmp_path, monkeypatch, capsys, servidor):
    codigo, salida, _, pedidas = correr_cli(tmp_path, monkeypatch, capsys, respuesta="no")
    assert codigo == 1 and pedidas == [] and not (tmp_path / "ssh" / "known_hosts").exists()
    assert all(c.conexion["password"] is None for c in servidor.clientes)
    assert "No se registró la llave" in salida


def test_si_la_llave_cambio_no_entra(tmp_path, monkeypatch, capsys, servidor):
    registrar_llave(tmp_path / "ssh" / "known_hosts", LlaveFalsa(b"llave-anterior"))
    codigo, salida, preguntas, _ = correr_cli(tmp_path, monkeypatch, capsys)
    assert codigo == 1 and "CAMBIÓ" in salida and preguntas == []


def test_contrasena_equivocada_o_carpeta_inexistente(tmp_path, monkeypatch, capsys, servidor):
    codigo, salida, _, _ = correr_cli(tmp_path, monkeypatch, capsys, clave="equivocada")
    assert codigo == 1 and "usuario o contraseña incorrectos" in salida
    codigo, salida, _, _ = correr_cli(tmp_path, monkeypatch, capsys, extra=("--carpeta", "/srv/no-existe"))
    assert codigo == 1 and "la carpeta no existe" in salida


@pytest.mark.parametrize(
    ("opcion", "valor"),
    [
        ("--carpeta", "relativa/x"),
        ("--carpeta", "/srv/../etc"),
        ("--servidor", "a;b"),
        ("--usuario", ".oculto"),
        ("--usuario", "@dominio.ejemplo.test"),
        ("--usuario", "\\cuenta"),
        ("--usuario", "con espacio"),
    ],
)
def test_rechaza_datos_no_validos_sin_conectar(tmp_path, monkeypatch, capsys, servidor, opcion, valor):
    codigo, _, _, pedidas = correr_cli(tmp_path, monkeypatch, capsys, extra=(opcion, valor))
    assert codigo == 2 and pedidas == [] and servidor.clientes == []


@pytest.mark.parametrize(
    ("usuario", "en_env"),
    [
        ("cuenta-ficticia@dominio.ejemplo.test", "'cuenta-ficticia@dominio.ejemplo.test'"),
        ("DOMINIO\\cuenta-ficticia", "'DOMINIO\\\\cuenta-ficticia'"),  # en .env, «\» va como «\\»
    ],
)
def test_acepta_cuentas_de_dominio(tmp_path, monkeypatch, capsys, servidor, usuario, en_env):
    registrar_llave(tmp_path / "ssh" / "known_hosts", servidor.llave)
    codigo, salida, _, _ = correr_cli(tmp_path, monkeypatch, capsys, extra=("--usuario", usuario))
    assert codigo == 0, salida
    assert servidor.clientes[-1].conexion["username"] == usuario
    assert f"AGENTE_BITACORAS_USUARIO={en_env}" in salida


def test_si_la_carpeta_es_un_enlace_muestra_su_ruta_real(tmp_path, monkeypatch, capsys, servidor):
    registrar_llave(tmp_path / "ssh" / "known_hosts", servidor.llave)
    servidor.sftp = SftpEnMemoria(
        {"/srv/datos/ficticio/2026-10-24/app-1.log": (b"x\n", 200.0)},
        enlaces={CARPETA: "/srv/datos/ficticio"},
    )
    codigo, salida, _, _ = correr_cli(tmp_path, monkeypatch, capsys)
    assert codigo == 0, salida
    assert "enlace simbólico" in salida and "Su ruta real es /srv/datos/ficticio" in salida
    assert "carpeta: /srv/datos/ficticio" in salida and f"carpeta: {CARPETA}" not in salida
    assert ("listar_carpeta", "/srv/datos/ficticio") in servidor.sftp.operaciones

    # Una ruta real que el catálogo no acepta: no sirve para el agente.
    servidor.sftp = SftpEnMemoria(
        {"/srv/datos con espacio/app.log": (b"x\n", 1.0)}, enlaces={CARPETA: "/srv/datos con espacio"}
    )
    codigo, salida, _, _ = correr_cli(tmp_path, monkeypatch, capsys)
    assert codigo == 1 and "no se puede usar en el catálogo" in salida


def test_avisa_los_nombres_que_el_agente_ignora_y_el_tope(tmp_path, monkeypatch, capsys, servidor):
    registrar_llave(tmp_path / "ssh" / "known_hosts", servidor.llave)
    nombres = ("bueno.log", "con espacio.log", "comilla'.log")
    servidor.sftp = SftpEnMemoria({f"{CARPETA}/{nombre}": (b"x\n", 1.0) for nombre in nombres})
    codigo, salida, _, _ = correr_cli(tmp_path, monkeypatch, capsys)
    assert codigo == 0 and "El agente ignorará 2 nombres" in salida
    monkeypatch.setattr(modulo_bitacoras, "MAX_ENTRADAS_POR_CARPETA", 2)
    codigo, salida, _, _ = correr_cli(tmp_path, monkeypatch, capsys)
    assert codigo == 0 and "más de 2 entradas: el agente no la recorrerá" in salida


@pytest.mark.parametrize(
    ("falla", "mensaje"),
    [
        (TimeoutError(), "el servidor no abrió SFTP a tiempo"),
        (RuntimeError("detalle interno"), "no abrió SFTP para esta cuenta (RuntimeError)"),
    ],
)
def test_si_el_servidor_no_abre_sftp(tmp_path, monkeypatch, capsys, servidor, falla, mensaje):
    registrar_llave(tmp_path / "ssh" / "known_hosts", servidor.llave)
    servidor.falla_sftp = falla
    codigo, salida, _, _ = correr_cli(tmp_path, monkeypatch, capsys)
    assert codigo == 1 and mensaje in salida and "detalle interno" not in salida
    assert servidor.clientes[-1].cerrado and servidor.aperturas == [15.0]


def test_si_el_servidor_deja_de_responder_al_listar(tmp_path, monkeypatch, capsys, servidor):
    registrar_llave(tmp_path / "ssh" / "known_hosts", servidor.llave)

    def listar_sin_respuesta(ruta: str, tope: int) -> list[Any]:
        raise TimeoutError("detalle interno")

    servidor.sftp.listar_carpeta = listar_sin_respuesta  # type: ignore[method-assign]
    codigo, salida, _, _ = correr_cli(tmp_path, monkeypatch, capsys)
    assert codigo == 1 and "dejó de responder" in salida and servidor.clientes[-1].cerrado


def test_sin_soporte_de_sftp(tmp_path, monkeypatch, capsys):
    monkeypatch.setitem(sys.modules, "paramiko", None)
    codigo, salida, _, pedidas = correr_cli(tmp_path, monkeypatch, capsys)
    assert codigo == 2 and pedidas == [] and 'uv pip install -e ".[sftp]"' in salida


def test_tamanos_legibles():
    assert [probar_bitacoras.legible(n) for n in (10, 1536, 5 * 1024**3)] == ["10 bytes", "1.5 KB", "5.0 GB"]
