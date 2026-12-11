---
id: T08
titulo: Más casos ficticios de evaluación
fase: "8"
agente: antigravity
revisor: codex
depende_de: [T00]
estado: pendiente
---

# T08. Más casos ficticios de evaluación

> **Antes de empezar** lee las reglas del proyecto: `CLAUDE.md` si eres Claude, `AGENTS.md` si eres Codex o
> Antigravity. Sobre todo la sección «Trabajo coordinado con Orca»: trabajas solo en tu copia y tu rama, sin
> `git push`, sin fusionar, sin `svn`, sin datos reales, sin entrar a QA y sin leer `.env`,
> `config/*.local.yaml`, `repos/`, `evaluacion/casos-reales/` ni `conocimiento/`. Al terminar corres las
> pruebas y avisas con `worker_done`, como dice esa sección.

## Objetivo

Ampliar los casos de evaluación ficticios para medir el agente en más tipos de falla, mientras llegan los
casos reales (que escribe una persona y ningún agente lee).

## Contexto

- Depende de T00: la rama `feat/antigravity-fases-6-7-8-gemini` trae trabajo de la fase 8. Si llegó, parte de
  él.
- Formato de un caso y ejemplos: `evaluacion/casos/01-ruta-inexistente-404.yaml` y
  `evaluacion/casos/02-columna-inexistente-ora-00904.yaml` (incidencia, resultado esperado y guion del
  proveedor simulado).
- Datos ficticios que usan los casos: `ejemplos/apps.yaml`, `ejemplos/datos_simulados.yaml` y
  `ejemplos/repos/`.
- Evaluador: `src/agente_diagnostico/evaluacion/ejecutar.py` (`agente-evaluar`); los casos también aparecen
  como ejemplos en la interfaz web (`demostracion.py`).
- `evaluacion/casos-reales/` no se lee ni se toca (regla 5).

## Qué entregar

1. Al menos 6 casos nuevos en `evaluacion/casos/`, cada uno de un tipo de falla distinto; por ejemplo: tabla o
   vista inexistente (ORA-00942), error 500 con traza en los logs, pod reiniciándose, configuración faltante,
   llamada del frontend con método equivocado, y un caso donde la respuesta correcta es «no se puede
   determinar».
2. Lo que esos casos necesiten en `ejemplos/` (datos simulados y código de ejemplo), todo ficticio.
3. Las pruebas que hagan falta para que los casos nuevos se validen al cargar.

## Criterios de aceptación

- `.venv/bin/agente-evaluar evaluacion/casos` cumple las metas con el proveedor simulado en todos los casos.
- Ningún nombre, dirección, usuario, log ni fragmento de código real: todo inventado y con dominios
  `.ejemplo.test` o similares.
- `.venv/bin/python -m pytest -q`, `.venv/bin/ruff check .` y `.venv/bin/ruff format --check .` pasan.

## Fuera de alcance

- Casos reales y su carpeta.
- Correr la evaluación con modelos reales.
- Cambiar el evaluador más allá de lo indispensable para cargar los casos nuevos.
