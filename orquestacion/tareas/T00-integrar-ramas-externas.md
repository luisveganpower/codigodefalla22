---
id: T00
titulo: Integrar las ramas de trabajo que quedaron fuera
fase: transversal
agente: claude
revisor: codex
depende_de: []
estado: bloqueada
---

# T00. Integrar las ramas de trabajo que quedaron fuera

> **Antes de empezar** lee las reglas del proyecto: `CLAUDE.md` si eres Claude, `AGENTS.md` si eres Codex o
> Antigravity. Sobre todo la sección «Trabajo coordinado con Orca»: trabajas solo en tu copia y tu rama, sin
> `git push`, sin fusionar, sin `svn`, sin datos reales, sin entrar a QA y sin leer `.env`,
> `config/*.local.yaml`, `repos/`, `evaluacion/casos-reales/` ni `conocimiento/`. Al terminar corres las
> pruebas y avisas con `worker_done`, como dice esa sección.

## Objetivo

Traer a una rama de trabajo lo que se hizo en dos ramas que hoy no están ni en GitHub ni en esta Mac, para no
repetir ese trabajo en las tareas T04 a T08:

- `feat/antigravity-fases-6-7-8-gemini` (hecha con Antigravity en una máquina remota): correlación (fase 6),
  controles (fase 7), evaluación (fase 8) y un adaptador de Gemini.
- `feat/claude20-fases-2b-3-5` (hecha con otra cuenta de Claude): segundo proveedor (fase 2b) y trabajo de las
  fases 3 y 5.

**Bloqueada** hasta que la persona consiga las ramas (que se suban a GitHub o que lleguen como archivo
`git bundle`) y las deje disponibles en el repositorio. El agente no las busca por su cuenta.

## Contexto

- La rama base es `claude/interfaz-web-e-integracion`: tiene la interfaz web, la vista 3D y las
  correcciones del 10 de diciembre, que esas ramas no conocen.
- Lo que hay hoy en el proyecto y lo que falta: `docs/PLAN.md` y `docs/BITACORA.md`.
- Las partes que más probablemente choquen: `src/agente_diagnostico/proveedores/`, `fabrica.py`,
  `config.py`, `reporte.py`, `api/app.py`, `evaluacion/ejecutar.py`, `pyproject.toml` y `tests/`.
- Las reglas de `CLAUDE.md` valen también para el código que llega: en especial la 4 (sin datos reales) y la
  6 (lo de cada proveedor vive en su adaptador).

## Qué entregar

1. En tu rama (nunca en la base), cada rama externa integrada, una por una, con un commit de integración
   por rama que diga qué entró y qué se descartó.
2. Conflictos resueltos conservando lo de la rama base cuando ya resuelve lo mismo, y lo de la rama externa
   cuando agrega algo que la base no tiene.
3. En el reporte, una tabla por rama: qué trae, qué se integró, qué se descartó y por qué, y qué tareas
   (T04 a T08) quedan ya hechas en parte o del todo.

## Criterios de aceptación

- `.venv/bin/python -m pytest -q`, `.venv/bin/ruff check .` y `.venv/bin/ruff format --check .` pasan, y el
  reporte da los números exactos antes y después de integrar.
- `git diff claude/interfaz-web-e-integracion --stat` solo muestra archivos del proyecto: ningún `.env`,
  `config/*.local.yaml`, `repos/`, `evaluacion/casos-reales/`, `conocimiento/`, llaves ni bases de datos.
- Una búsqueda en el diff no encuentra nombres reales de sistemas, direcciones internas, cuentas ni datos
  personales (prompt C de `docs/PROMPTS.md`).
- Ningún archivo fuera de `proveedores/` importa el SDK de un proveedor.

## Fuera de alcance

- Buscar, descargar o pedir las ramas: lo hace la persona.
- Fusionar en la rama base, `git push` o `svn`.
- Terminar lo que esas ramas dejaron a medias: eso queda para T04 a T08.
