---
id: T05
titulo: Proveedor de IA Gemini
fase: 2b
agente: antigravity
revisor: codex
depende_de: [T00]
estado: pendiente
---

# T05. Proveedor de IA Gemini

> **Antes de empezar** lee las reglas del proyecto: `CLAUDE.md` si eres Claude, `AGENTS.md` si eres Codex o
> Antigravity. Sobre todo la sección «Trabajo coordinado con Orca»: trabajas solo en tu copia y tu rama, sin
> `git push`, sin fusionar, sin `svn`, sin datos reales, sin entrar a QA y sin leer `.env`,
> `config/*.local.yaml`, `repos/`, `evaluacion/casos-reales/` ni `conocimiento/`. Al terminar corres las
> pruebas y avisas con `worker_done`, como dice esa sección.

## Objetivo

Agregar un adaptador para Gemini, de Google, con su SDK oficial, para poder comparar modelos. Sin llamar a la
API real: todo se prueba con un cliente falso.

## Contexto

- Depende de T00: la rama `feat/antigravity-fases-6-7-8-gemini` trae un adaptador de Gemini. Si llegó, parte
  de él y termina lo que falte.
- No se despacha al mismo tiempo que T04: las dos cambian `fabrica.py`, `config.py` y `pyproject.toml`. Tu
  copia sale de la rama base cuando T04 ya se fusionó (o al revés).
- Interfaz a cumplir: `src/agente_diagnostico/proveedores/base.py` (`ProveedorIA` y `SesionModelo`).
- Ejemplo a seguir: `proveedores/adaptador_anthropic.py` y `tests/test_anthropic.py`.
- Registro: `fabrica.py`, `config.py`, `evaluacion/ejecutar.py` y los extras de `pyproject.toml`.
- Reglas 6 y 7 de `AGENTS.md`.

## Qué entregar

1. `src/agente_diagnostico/proveedores/adaptador_gemini.py` con su proveedor y su sesión, con historial en el
   formato nativo del SDK.
2. Traducción de herramientas, llamadas, resultados (también con error), uso de tokens, caché si existe y
   motivo de fin, incluido el rechazo o bloqueo por seguridad.
3. Registro en `fabrica.py`, `config.py`, `agente-evaluar` y un extra `gemini` en `pyproject.toml`.
4. `tests/test_gemini.py` con un cliente falso y el mismo alcance que `tests/test_anthropic.py`.
5. En el reporte, la versión del SDK y la documentación que consultaste.

## Criterios de aceptación

- Se usa el SDK oficial vigente de Google para Gemini, según su documentación actual; ningún nombre es
  adivinado.
- `motor/`, `herramientas/` y `conectores/` no cambian sin preguntar.
- Ninguna prueba usa la red ni una llave real.
- `.venv/bin/python -m pytest -q`, `.venv/bin/ruff check .` y `.venv/bin/ruff format --check .` pasan.

## Fuera de alcance

- Llamar a la API de Google o crear llaves: requiere la autorización institucional.
- El adaptador de OpenAI (T04) y cambios al de Claude.
