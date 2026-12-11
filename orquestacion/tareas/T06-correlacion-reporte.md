---
id: T06
titulo: Correlación entre frontend y backend en el reporte
fase: "6"
agente: antigravity
revisor: claude
depende_de: [T00]
estado: pendiente
---

# T06. Correlación entre frontend y backend en el reporte

> **Antes de empezar** lee las reglas del proyecto: `CLAUDE.md` si eres Claude, `AGENTS.md` si eres Codex o
> Antigravity. Sobre todo la sección «Trabajo coordinado con Orca»: trabajas solo en tu copia y tu rama, sin
> `git push`, sin fusionar, sin `svn`, sin datos reales, sin entrar a QA y sin leer `.env`,
> `config/*.local.yaml`, `repos/`, `evaluacion/casos-reales/` ni `conocimiento/`. Al terminar corres las
> pruebas y avisas con `worker_done`, como dice esa sección.

## Objetivo

Que el reporte de una incidencia relacione lo que pasa en el frontend con lo que pasa en el backend: qué
llamada del frontend falla, a qué ruta del backend corresponde (o por qué no corresponde a ninguna) y qué
evidencias de cada lado lo sostienen. Es lo que falta de la fase 6 en `docs/PLAN.md`.

## Contexto

- Depende de T00: la rama `feat/antigravity-fases-6-7-8-gemini` trae trabajo de esta fase. Si llegó, parte de
  él.
- Reporte: `src/agente_diagnostico/reporte.py` y `GET /incidencias/{id}/reporte` en `api/app.py`; pruebas en
  `tests/test_reporte.py`.
- Piezas que ya existen: `localizar_funcion` con `llamadas_http=true` (llamadas del frontend con la dirección
  que arman) y `buscar_endpoint` (rutas del backend), en `herramientas/codigo.py` y `conectores/repositorio.py`;
  el campo `relacionadas` de cada app en el catálogo (`ejemplos/apps.yaml`).
- Caso de ejemplo: `evaluacion/casos/01-ruta-inexistente-404.yaml` (el portal ficticio llama a una ruta a la
  que le falta un tramo).
- El reporte solo usa lo que ya está depurado en la base (regla 3).

## Qué entregar

1. Una sección «Correlación entre aplicaciones» en el reporte, armada con las evidencias guardadas: llamada
   del frontend (archivo y línea), ruta del backend que coincide o la más parecida, y la señal que lo indica.
2. Si la correlación necesita datos que hoy no se guardan, el cambio mínimo para guardarlos, depurados.
3. Pruebas con los datos ficticios de `ejemplos/`.

## Criterios de aceptación

- El reporte del caso 01 muestra la llamada del portal y la ruta del servicio de documentos con su diferencia,
  y cada afirmación enlaza a su evidencia.
- Una incidencia sin apps relacionadas o sin llamadas HTTP no muestra la sección (o dice que no aplica), sin
  errores.
- `agente-evaluar evaluacion/casos` sigue cumpliendo las metas.
- `.venv/bin/python -m pytest -q`, `.venv/bin/ruff check .` y `.venv/bin/ruff format --check .` pasan.

## Fuera de alcance

- Herramientas nuevas que lean fuera de `RegistroHerramientas`.
- Cambios a la interfaz web más allá de mostrar la sección nueva si el reporte ya se muestra ahí.
- Datos reales o QA.
