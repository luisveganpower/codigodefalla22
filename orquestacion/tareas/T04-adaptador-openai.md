---
id: T04
titulo: Segundo proveedor de IA, OpenAI
fase: 2b
agente: codex
revisor: claude
depende_de: [T00]
estado: pendiente
---

# T04. Segundo proveedor de IA, OpenAI

> **Antes de empezar** lee las reglas del proyecto: `CLAUDE.md` si eres Claude, `AGENTS.md` si eres Codex o
> Antigravity. Sobre todo la sección «Trabajo coordinado con Orca»: trabajas solo en tu copia y tu rama, sin
> `git push`, sin fusionar, sin `svn`, sin datos reales, sin entrar a QA y sin leer `.env`,
> `config/*.local.yaml`, `repos/`, `evaluacion/casos-reales/` ni `conocimiento/`. Al terminar corres las
> pruebas y avisas con `worker_done`, como dice esa sección.

## Objetivo

Agregar un adaptador para OpenAI, el segundo proveedor elegido, con su SDK oficial, para poder comparar
modelos como pide la sección 6 del documento. Sin llamar a la API real: todo se prueba con un cliente falso.

## Contexto

- Depende de T00: si `feat/claude20-fases-2b-3-5` ya trae este adaptador, termina lo que falte en lugar de
  empezar de cero.
- Interfaz a cumplir: `src/agente_diagnostico/proveedores/base.py` (`ProveedorIA` y `SesionModelo`).
- Ejemplo a seguir: `proveedores/adaptador_anthropic.py` y sus pruebas, `tests/test_anthropic.py`.
- Registro del proveedor: `fabrica.py` (`crear_proveedor`), el campo `proveedor` de `config.py`, las opciones
  de `agente-evaluar` (`evaluacion/ejecutar.py`) y los extras de `pyproject.toml`.
- El prompt de esta fase está en `docs/PROMPTS.md`, «Fase 2b».
- Regla 6: el motor no conoce a ningún proveedor. Regla 7: las instrucciones del sistema no cambian entre
  corridas.

## Qué entregar

1. `src/agente_diagnostico/proveedores/adaptador_openai.py` con su proveedor y su sesión. La sesión guarda el
   historial en el formato nativo del SDK.
2. Traducción de: definición de herramientas, llamadas, resultados (también con error), uso de tokens, caché
   si existe, y motivo de fin, incluido el rechazo.
3. Registro en `fabrica.py`, `config.py`, `agente-evaluar` y un extra `openai` en `pyproject.toml`.
4. `tests/test_openai.py` con un cliente falso y el mismo alcance que `tests/test_anthropic.py`.
5. En el reporte, la versión del SDK y la página de su documentación que consultaste.

## Criterios de aceptación

- Antes de escribir se consultó la documentación vigente del SDK oficial; ningún nombre de clase o parámetro
  es adivinado.
- `motor/`, `herramientas/` y `conectores/` no cambian. Si hace falta cambiarlos, se pregunta antes.
- Ninguna prueba usa la red ni una llave real.
- `.venv/bin/python -m pytest -q`, `.venv/bin/ruff check .` y `.venv/bin/ruff format --check .` pasan.

## Fuera de alcance

- Llamar a la API de OpenAI o crear llaves: requiere la autorización institucional y lo hace una persona.
- El adaptador de Gemini (T05).
- Cambiar el adaptador de Claude.
