"""Pruebas de ``agente-catalogo`` con el catálogo de ejemplo y catálogos temporales."""

from __future__ import annotations

import io
import sys
from pathlib import Path
from typing import Any

import pytest
import yaml

from agente_diagnostico.herramientas_cli import COLUMNAS, main
from tests.conftest import EJEMPLOS

CATALOGO_EJEMPLO = EJEMPLOS / "apps.yaml"
SIN_PROBLEMAS = {"tipo": "otro", "namespace": "qa"}  # lo mínimo para que una app no tenga problemas


@pytest.fixture(autouse=True)
def _entorno_aislado(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Sin AGENTE_CATALOGO_APPS heredada y fuera de la raíz del proyecto, para no leer ningún .env."""
    monkeypatch.delenv("AGENTE_CATALOGO_APPS", raising=False)
    monkeypatch.chdir(tmp_path)


def escribir_catalogo(carpeta: Path, apps: list[dict[str, Any]]) -> Path:
    ruta = carpeta / "apps.yaml"
    ruta.write_text(yaml.safe_dump({"apps": apps}, allow_unicode=True), encoding="utf-8")
    return ruta


def tabla_impresa(salida: str) -> tuple[str, dict[str, str]]:
    """El encabezado de la tabla y la línea de cada app, por nombre."""
    lineas = salida.splitlines()
    inicio = next(i for i, linea in enumerate(lineas) if linea.startswith("nombre"))
    fin = lineas.index("", inicio)
    return lineas[inicio], {linea.split()[0]: linea for linea in lineas[inicio + 1 : fin]}


def celdas(linea: str) -> list[str]:
    """Las celdas de una fila; la última columna (relacionadas) puede llevar espacios."""
    return linea.split(maxsplit=len(COLUMNAS) - 1)


def comprobar_alineacion(encabezado: str, filas: dict[str, str]) -> None:
    """Cada celda empieza en la columna de su encabezado."""
    inicios = [encabezado.index(columna) for columna in COLUMNAS]
    for linea in filas.values():
        for inicio, celda in zip(inicios, celdas(linea), strict=True):
            assert linea[inicio:].startswith(celda), (linea, celda)


def test_catalogo_de_ejemplo_sin_problemas(capsys):
    assert main(["--catalogo", str(CATALOGO_EJEMPLO)]) == 0
    salida = capsys.readouterr().out
    encabezado, filas = tabla_impresa(salida)
    assert {app: celdas(linea) for app, linea in filas.items()} == {
        "portal-firma": ["portal-firma", "frontend", "sí", "no", "sí", "0", "0", "servicio-documentos"],
        "servicio-documentos": ["servicio-documentos", "backend", "sí", "no", "sí", "1", "1", "—"],
        "servicio-contratos": ["servicio-contratos", "backend", "sí", "sí", "sí", "1", "0", "—"],
    }
    comprobar_alineacion(encabezado, filas)
    assert "Sin problemas: 3 apps revisadas." in salida
    assert "Problemas" not in salida


def test_las_relacionadas_van_separadas_por_coma(tmp_path: Path, capsys):
    ruta = escribir_catalogo(
        tmp_path,
        [
            {"nombre": "portal", "relacionadas": ["servicio-b", "servicio-c"], **SIN_PROBLEMAS},
            {"nombre": "servicio-b", **SIN_PROBLEMAS},
            {"nombre": "servicio-c", **SIN_PROBLEMAS},
        ],
    )
    assert main(["--catalogo", str(ruta)]) == 0
    encabezado, filas = tabla_impresa(capsys.readouterr().out)
    assert [celdas(linea)[-1] for linea in filas.values()] == ["servicio-b, servicio-c", "—", "—"]
    comprobar_alineacion(encabezado, filas)


def test_usa_la_variable_de_entorno(monkeypatch, capsys):
    monkeypatch.setenv("AGENTE_CATALOGO_APPS", str(CATALOGO_EJEMPLO))
    assert main([]) == 0
    salida = capsys.readouterr().out
    assert f"Catálogo: {CATALOGO_EJEMPLO}" in salida and "portal-firma" in salida


def test_la_opcion_tiene_prioridad_sobre_la_variable(tmp_path: Path, monkeypatch, capsys):
    monkeypatch.setenv("AGENTE_CATALOGO_APPS", str(tmp_path / "no-existe.yaml"))
    assert main(["--catalogo", str(CATALOGO_EJEMPLO)]) == 0
    assert "portal-firma" in capsys.readouterr().out


def test_por_omision_usa_ejemplos_apps_yaml(tmp_path: Path, capsys):
    (tmp_path / "ejemplos").mkdir()
    escribir_catalogo(tmp_path / "ejemplos", [{"nombre": "app-local", **SIN_PROBLEMAS}])
    assert main([]) == 0
    salida = capsys.readouterr().out
    assert "app-local" in salida and "Sin problemas: 1 app revisada." in salida


def test_marca_el_repositorio_que_no_esta_en_disco(tmp_path: Path, capsys):
    (tmp_path / "codigo" / "con-codigo").mkdir(parents=True)
    (tmp_path / "codigo" / "archivo-suelto").write_text("", encoding="utf-8")
    ruta = escribir_catalogo(
        tmp_path,
        [
            {"nombre": "con-codigo", "repositorio": "codigo/con-codigo", **SIN_PROBLEMAS},
            {"nombre": "sin-codigo", "repositorio": "codigo/sin-codigo", **SIN_PROBLEMAS},
            {"nombre": "archivo-suelto", "repositorio": "codigo/archivo-suelto", **SIN_PROBLEMAS},
            {"nombre": "sin-repositorio", **SIN_PROBLEMAS},
        ],
    )
    assert main(["--catalogo", str(ruta)]) == 1
    salida = capsys.readouterr().out
    _, filas = tabla_impresa(salida)
    assert [celdas(linea)[COLUMNAS.index("repositorio")] for linea in filas.values()] == [
        "sí",
        "no",
        "no",
        "—",
    ]
    codigo = (tmp_path / "codigo").resolve()
    assert f"sin-codigo: el repositorio no existe en disco: {codigo / 'sin-codigo'}" in salida
    assert f"archivo-suelto: el repositorio no es una carpeta: {codigo / 'archivo-suelto'}" in salida
    # Los problemas van después de la tabla.
    lineas = salida.splitlines()
    assert lineas.index("Problemas (2):") > max(map(lineas.index, filas.values()))


@pytest.mark.parametrize("valor", ["", "   "], ids=["vacio", "espacios"])
def test_un_repositorio_en_blanco_cuenta_como_no_declarado(tmp_path: Path, capsys, valor):
    # Como ruta, el blanco se resolvía a la carpeta del propio catálogo, que siempre existe, y salía «sí».
    ruta = escribir_catalogo(tmp_path, [{"nombre": "repo-en-blanco", "repositorio": valor, **SIN_PROBLEMAS}])
    assert main(["--catalogo", str(ruta)]) == 0
    salida = capsys.readouterr().out
    _, filas = tabla_impresa(salida)
    assert celdas(filas["repo-en-blanco"])[COLUMNAS.index("repositorio")] == "—"
    assert "Sin problemas: 1 app revisada." in salida


@pytest.mark.parametrize(
    ("error", "motivo"),
    [
        pytest.param(PermissionError(13, "Permission denied"), "permiso denegado", id="permiso"),
        pytest.param(
            OSError(5, "Error de E/S ficticio"), "error del sistema: Error de E/S ficticio", id="otro"
        ),
    ],
)
def test_marca_el_repositorio_que_no_se_puede_consultar(
    tmp_path: Path, monkeypatch, capsys, error: OSError, motivo: str
):
    (tmp_path / "codigo" / "protegido").mkdir(parents=True)
    ruta = escribir_catalogo(
        tmp_path, [{"nombre": "protegido", "repositorio": "codigo/protegido", **SIN_PROBLEMAS}]
    )
    es_carpeta = Path.is_dir

    def is_dir(self: Path, *args: Any, **kwargs: Any) -> bool:
        if self.name == "protegido":  # pathlib solo calla los errores de «no existe»
            raise error
        return es_carpeta(self, *args, **kwargs)

    monkeypatch.setattr(Path, "is_dir", is_dir)
    assert main(["--catalogo", str(ruta)]) == 1
    salida = capsys.readouterr().out
    encabezado, filas = tabla_impresa(salida)
    assert filas["protegido"][encabezado.index("repositorio") :].startswith("sin acceso")
    repositorio = (tmp_path / "codigo" / "protegido").resolve()
    assert f"protegido: no se puede consultar el repositorio ({motivo}): {repositorio}" in salida
    assert "Problemas (1):" in salida


def test_marca_el_backend_sin_prefijo_api(tmp_path: Path, capsys):
    ruta = escribir_catalogo(
        tmp_path,
        [
            {"nombre": "servicio-sin-prefijo", "tipo": "backend", "namespace": "qa"},
            {"nombre": "servicio-con-prefijo", "tipo": "backend", "namespace": "qa", "prefijo_api": "/svc"},
            {"nombre": "portal", "tipo": "frontend", "namespace": "qa"},
        ],
    )
    assert main(["--catalogo", str(ruta)]) == 1
    salida = capsys.readouterr().out
    assert "servicio-sin-prefijo: es backend y no declara prefijo_api" in salida
    assert "Problemas (1):" in salida  # el frontend no necesita prefijo


def test_marca_la_app_sin_namespace(tmp_path: Path, capsys):
    ruta = escribir_catalogo(
        tmp_path,
        [
            {"nombre": "sin-namespace", "tipo": "frontend"},
            {"nombre": "namespace-en-blanco", "tipo": "otro", "namespace": " "},
            {"nombre": "con-namespace", "tipo": "otro", "namespace": "qa"},
        ],
    )
    assert main(["--catalogo", str(ruta)]) == 1
    salida = capsys.readouterr().out
    _, filas = tabla_impresa(salida)
    assert [celdas(linea)[2] for linea in filas.values()] == ["no", "no", "sí"]
    assert "sin-namespace: no declara namespace" in salida
    assert "namespace-en-blanco: no declara namespace" in salida
    assert "Problemas (2):" in salida


def test_un_catalogo_sin_apps_es_un_problema(tmp_path: Path, capsys):
    ruta = escribir_catalogo(tmp_path, [])
    assert main(["--catalogo", str(ruta)]) == 1
    assert "el catálogo no declara ninguna aplicación" in capsys.readouterr().out


@pytest.mark.parametrize(
    ("flujo", "manejador", "codigo"),
    [
        # Así abre Python la salida redirigida en Windows sin PYTHONUTF8: surrogateescape no cubre la «ő».
        pytest.param("stdout", "surrogateescape", 0, id="salida-windows"),
        pytest.param("stdout", "strict", 0, id="salida-estricta"),
        pytest.param("stderr", "strict", 2, id="errores-estrictos"),
    ],
)
def test_un_caracter_fuera_de_cp1252_sale_escapado(
    tmp_path: Path, monkeypatch, flujo: str, manejador: str, codigo: int
):
    bytes_escritos = io.BytesIO()
    monkeypatch.setattr(sys, flujo, io.TextIOWrapper(bytes_escritos, encoding="cp1252", errors=manejador))
    carpeta = tmp_path / "catálogo-ő"
    carpeta.mkdir()
    if codigo == 0:
        ruta = escribir_catalogo(carpeta, [{"nombre": "app-local", **SIN_PROBLEMAS}])
    else:
        ruta = carpeta / "no-existe.yaml"
    assert main(["--catalogo", str(ruta)]) == codigo
    getattr(sys, flujo).flush()
    assert "catálogo-\\u0151" in bytes_escritos.getvalue().decode("cp1252")


@pytest.mark.parametrize(
    ("contenido", "mensaje"),
    [
        pytest.param(None, "No existe el archivo del catálogo", id="inexistente"),
        pytest.param(
            b"apps: [\n",
            "no es un YAML válido (línea 2, columna 1):\n  - detalle del lector YAML: ",
            id="yaml-invalido",
        ),
        pytest.param(
            b"apps:\n\t- nombre: a\n", "hay un tabulador donde YAML solo acepta espacios", id="tabulador"
        ),
        pytest.param(
            b"apps:\n  - nombre: a\n  - nombre: a\n",
            "Hay nombres de aplicación repetidos en el catálogo",
            id="nombres-repetidos",
        ),
        pytest.param(
            b"apps:\n  - nombre: a\n    permiso_de_escritura: true\n",
            "apps[0].permiso_de_escritura: campo no permitido",
            id="campo-extra",
        ),
        pytest.param(
            b"apps:\n  - nombre: a\n    tipo: base-de-datos\n",
            "apps[0].tipo: valor no permitido; se espera 'backend', 'frontend' o 'otro'",
            id="tipo-invalido",
        ),
        pytest.param(
            b"apps:\n  - nombre: App_1\n", "apps[0].nombre: no cumple el formato", id="nombre-invalido"
        ),
        pytest.param(
            b"apps:\n  - nombre: a\n    repositorio: 5\n",
            "apps[0].repositorio: debe ser una ruta",
            id="repositorio-numero",
        ),
        pytest.param(b"", "apps: falta este campo", id="vacio"),
        pytest.param(b"apps: \xe1\n", "no está guardado en UTF-8", id="no-utf8"),
    ],
)
def test_catalogo_que_no_se_puede_cargar_termina_en_2(tmp_path: Path, capsys, contenido, mensaje):
    ruta = tmp_path / "apps.yaml"
    if contenido is not None:
        ruta.write_bytes(contenido)
    assert main(["--catalogo", str(ruta)]) == 2
    captura = capsys.readouterr()
    assert mensaje in captura.err and str(ruta) in captura.err
    assert captura.out == ""


def test_una_carpeta_no_es_un_catalogo(tmp_path: Path, capsys):
    assert main(["--catalogo", str(tmp_path)]) == 2
    assert "es una carpeta, no un archivo" in capsys.readouterr().err


def test_un_catalogo_sin_permiso_de_lectura_termina_en_2(tmp_path: Path, monkeypatch, capsys):
    ruta = escribir_catalogo(tmp_path, [{"nombre": "app-local", **SIN_PROBLEMAS}])
    leer = Path.read_text

    def read_text(self: Path, *args: Any, **kwargs: Any) -> str:
        if self.name == "apps.yaml":
            raise PermissionError(13, "Permission denied")
        return leer(self, *args, **kwargs)

    monkeypatch.setattr(Path, "read_text", read_text)
    assert main(["--catalogo", str(ruta)]) == 2
    assert f"No se pudo leer el catálogo {ruta}: permiso denegado" in capsys.readouterr().err


@pytest.mark.parametrize(
    ("variable", "valor", "mensaje"),
    [
        pytest.param(
            "AGENTE_MAX_CICLOS", "SECRETO-FICTICIO", "max_ciclos: debe ser un número entero", id="entero"
        ),
        pytest.param("AGENTE_MAX_CICLOS", "0", "max_ciclos: debe ser mayor o igual que 1", id="minimo"),
        pytest.param(
            "AGENTE_ENMASCARAR_IPS",
            "SECRETO-FICTICIO",
            "enmascarar_ips: debe ser true o false",
            id="booleano",
        ),
        pytest.param(
            "AGENTE_DOMINIOS_INTERNOS",
            "SECRETO-FICTICIO",
            "no se pudo interpretar AGENTE_DOMINIOS_INTERNOS: las listas van en JSON",
            id="lista",
        ),
    ],
)
def test_ajustes_invalidos_terminan_en_2(monkeypatch, capsys, variable, valor, mensaje):
    monkeypatch.setenv(variable, valor)
    assert main([]) == 2
    captura = capsys.readouterr()
    assert "Los ajustes del agente no son válidos" in captura.err and mensaje in captura.err
    assert "SECRETO-FICTICIO" not in captura.err  # el mensaje no repite el valor
    assert captura.out == ""
    # Con --catalogo no se leen los ajustes: lo demás del entorno no estorba.
    assert main(["--catalogo", str(CATALOGO_EJEMPLO)]) == 0


def test_un_env_que_no_esta_en_utf8_termina_en_2(tmp_path: Path, capsys):
    # Un .env ficticio en la carpeta temporal, guardado en cp1252.
    (tmp_path / ".env").write_bytes("AGENTE_AMBIENTE=qa\n# Catálogo ficticio\n".encode("cp1252"))
    assert main([]) == 2
    err = capsys.readouterr().err
    assert (
        "Los ajustes del agente no son válidos" in err and "el archivo .env no está guardado en UTF-8" in err
    )
