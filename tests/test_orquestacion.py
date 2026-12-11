"""Archivos de la orquestación con Orca: reglas iguales para todas las IA, fichas de tareas coherentes y una
preparación de copias que no copia secretos. Ver docs/ORQUESTACION.md."""

from __future__ import annotations

import re
from pathlib import Path

import pytest
import yaml

RAIZ = Path(__file__).resolve().parent.parent
ARCHIVOS_DE_REGLAS = ("CLAUDE.md", "AGENTS.md", "GEMINI.md")
SECCIONES_COMPARTIDAS = (
    "Reglas que no se rompen",
    "Convenciones",
    "Antes de terminar",
    "Trabajo coordinado con Orca",
)
AGENTES = {"claude", "codex", "antigravity"}
# La persona solo revisa lo que va al cliente (T10); todo lo demás lo revisa otra IA.
REVISORES = AGENTES | {"persona"}
ESTADOS = {"pendiente", "bloqueada", "en_curso", "en_revision", "terminada"}
CAMPOS = ("id", "titulo", "fase", "agente", "revisor", "depende_de", "estado")
CARPETA_TAREAS = RAIZ / "orquestacion" / "tareas"
# Reparto decidido por la persona: tarea -> (agente, revisor, dependencias). Cambiarlo es decisión suya.
REPARTO = {
    "T00": ("claude", "codex", []),
    "T01": ("antigravity", "codex", []),
    "T02": ("codex", "claude", []),
    "T03": ("claude", "antigravity", []),
    "T04": ("codex", "claude", ["T00"]),
    "T05": ("antigravity", "codex", ["T00"]),
    "T06": ("antigravity", "claude", ["T00"]),
    "T07": ("codex", "claude", ["T00"]),
    "T08": ("antigravity", "codex", ["T00"]),
    "T09": ("claude", "codex", []),
    "T10": ("claude", "persona", []),
}
ARCHIVOS_DE_ORQUESTACION = (
    "AGENTS.md",
    "GEMINI.md",
    "docs/ORQUESTACION.md",
    "orquestacion/COORDINADOR.md",
    "orca.yaml",
    "scripts/preparar-worktree.sh",
)


def seccion(texto: str, titulo: str) -> str | None:
    """Devuelve la sección «## titulo» completa, hasta la siguiente de su mismo nivel."""
    m = re.search(rf"^## {re.escape(titulo)}\n.*?(?=^## |\Z)", texto, re.S | re.M)
    return m.group(0).rstrip() if m else None


def leer_tareas() -> dict[str, dict]:
    tareas: dict[str, dict] = {}
    for archivo in sorted(CARPETA_TAREAS.glob("T*.md")):
        texto = archivo.read_text(encoding="utf-8")
        m = re.match(r"---\n(.*?)\n---\n", texto, re.S)
        assert m, f"{archivo.name}: falta el encabezado YAML entre líneas ---"
        datos = yaml.safe_load(m.group(1))
        assert isinstance(datos, dict), archivo.name
        datos["_archivo"] = archivo.name
        datos["_cuerpo"] = texto[m.end() :]
        assert datos.get("id") not in tareas, f"id repetido: {datos.get('id')}"
        tareas[datos.get("id")] = datos
    return tareas


@pytest.mark.parametrize("titulo", SECCIONES_COMPARTIDAS)
def test_las_reglas_son_identicas_para_todas_las_ia(titulo):
    textos = {nombre: (RAIZ / nombre).read_text(encoding="utf-8") for nombre in ARCHIVOS_DE_REGLAS}
    secciones = {nombre: seccion(texto, titulo) for nombre, texto in textos.items()}
    for nombre, contenido in secciones.items():
        assert contenido, f"{nombre} no tiene la sección «{titulo}»"
    referencia = secciones["CLAUDE.md"]
    for nombre, contenido in secciones.items():
        assert contenido == referencia, f"«{titulo}» de {nombre} no es idéntica a la de CLAUDE.md"


def test_la_seccion_de_orca_prohibe_subir_y_protege_la_orquestacion():
    texto = seccion((RAIZ / "CLAUDE.md").read_text(encoding="utf-8"), "Trabajo coordinado con Orca")
    for frase in (
        "git push",
        "svn",
        "worker_done",
        "orchestration ask",
        "orquestacion/",
        "ruff format --check",
    ):
        assert frase in texto, frase


def test_hay_una_ficha_por_cada_tarea_del_reparto():
    assert set(leer_tareas()) == {f"T{n:02d}" for n in range(11)}


def test_cada_tarea_tiene_sus_campos_y_un_reparto_valido():
    for id_tarea, tarea in leer_tareas().items():
        nombre = tarea["_archivo"]
        for campo in CAMPOS:
            assert tarea.get(campo) not in (None, ""), f"{nombre}: falta {campo}"
        assert nombre.startswith(f"{id_tarea}-"), f"{nombre}: el nombre no empieza con {id_tarea}-"
        assert tarea["agente"] in AGENTES, f"{nombre}: agente desconocido {tarea['agente']}"
        assert tarea["revisor"] in REVISORES, f"{nombre}: revisor desconocido {tarea['revisor']}"
        assert tarea["revisor"] != tarea["agente"], f"{nombre}: la revisa la misma IA que la hace"
        assert tarea["estado"] in ESTADOS, f"{nombre}: estado desconocido {tarea['estado']}"
        assert isinstance(tarea["depende_de"], list), f"{nombre}: depende_de debe ser una lista"
        for apartado in ("## Objetivo", "## Contexto", "## Qué entregar", "## Criterios de aceptación"):
            assert apartado in tarea["_cuerpo"], f"{nombre}: falta «{apartado}»"
        assert "## Fuera de alcance" in tarea["_cuerpo"], f"{nombre}: falta «Fuera de alcance»"


def test_las_fichas_respetan_el_reparto_decidido():
    tareas = leer_tareas()
    for id_tarea, (agente, revisor, dependencias) in REPARTO.items():
        tarea = tareas[id_tarea]
        obtenido = (tarea["agente"], tarea["revisor"], tarea["depende_de"])
        assert obtenido == (agente, revisor, dependencias), f"{id_tarea}: {obtenido}"
    assert tareas["T00"]["estado"] == "bloqueada"


def test_cada_ficha_que_se_despacha_recuerda_las_reglas():
    # La ficha es la instrucción que recibe el trabajador; T10 la hace el coordinador y no se despacha.
    for id_tarea, tarea in leer_tareas().items():
        if id_tarea == "T10":
            continue
        cuerpo = tarea["_cuerpo"]
        for frase in ("Trabajo coordinado con Orca", "git push", "svn", "datos reales", "worker_done"):
            assert frase in cuerpo, f"{tarea['_archivo']}: falta «{frase}» en el recordatorio de reglas"


def test_la_tabla_del_documento_coincide_con_las_fichas():
    texto = (RAIZ / "docs" / "ORQUESTACION.md").read_text(encoding="utf-8")
    filas = {}
    for linea in texto.splitlines():
        celdas = [c.strip() for c in linea.strip().strip("|").split("|")]
        if len(celdas) == 5 and re.match(r"T\d\d:", celdas[1]):
            filas[celdas[1][:3]] = (celdas[2].split()[0].lower(), celdas[3].split()[0].lower())
    assert set(filas) == set(REPARTO), "la tabla de docs/ORQUESTACION.md no tiene una fila por tarea"
    for id_tarea, (agente, revisor, _) in REPARTO.items():
        assert filas[id_tarea] == (agente, revisor), f"{id_tarea} en la tabla: {filas[id_tarea]}"


def test_los_archivos_de_orquestacion_no_llevan_rutas_personales():
    # Van al repositorio oficial: nada de la carpeta personal de quien los escribió.
    for nombre in ARCHIVOS_DE_ORQUESTACION + ("CLAUDE.md",):
        texto = (RAIZ / nombre).read_text(encoding="utf-8")
        assert "/Users/" not in texto and "/home/" not in texto, nombre
    for archivo in CARPETA_TAREAS.glob("T*.md"):
        assert "/Users/" not in archivo.read_text(encoding="utf-8"), archivo.name


def test_solo_la_tarea_para_el_cliente_la_revisa_una_persona():
    revisadas_por_persona = {i for i, t in leer_tareas().items() if t["revisor"] == "persona"}
    assert revisadas_por_persona <= {"T10"}


def test_las_dependencias_existen_y_no_forman_ciclos():
    tareas = leer_tareas()
    for id_tarea, tarea in tareas.items():
        for dependencia in tarea["depende_de"]:
            assert dependencia in tareas, f"{id_tarea} depende de {dependencia}, que no existe"
            assert dependencia != id_tarea, f"{id_tarea} depende de sí misma"

    terminadas: set[str] = set()
    en_camino: set[str] = set()

    def visitar(id_tarea: str) -> None:
        if id_tarea in terminadas:
            return
        assert id_tarea not in en_camino, f"ciclo de dependencias que pasa por {id_tarea}"
        en_camino.add(id_tarea)
        for dependencia in tareas[id_tarea]["depende_de"]:
            visitar(dependencia)
        en_camino.discard(id_tarea)
        terminadas.add(id_tarea)

    for id_tarea in tareas:
        visitar(id_tarea)


def test_orca_prepara_cada_copia_con_el_script_del_proyecto():
    configuracion = yaml.safe_load((RAIZ / "orca.yaml").read_text(encoding="utf-8"))
    assert isinstance(configuracion, dict)
    preparacion = configuracion["scripts"]["setup"]
    assert "scripts/preparar-worktree.sh" in preparacion
    assert (RAIZ / "scripts" / "preparar-worktree.sh").is_file()


def test_ninguna_copia_recibe_el_env():
    # Orca copia a cada copia nueva lo que liste .worktreeinclude; a propósito no existe.
    assert not (RAIZ / ".worktreeinclude").exists()
    script = (RAIZ / "scripts" / "preparar-worktree.sh").read_text(encoding="utf-8")
    configuracion = (RAIZ / "orca.yaml").read_text(encoding="utf-8")
    patron_copia = re.compile(r"\b(cp|rsync|ln|install)\b[^\n]*\.env\b")
    assert not patron_copia.search(script)
    assert not patron_copia.search(configuracion)
