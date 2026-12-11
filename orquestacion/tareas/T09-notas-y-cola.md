---
id: T09
titulo: Notas por aplicación y cola de trabajos
fase: "9"
agente: claude
revisor: codex
depende_de: []
estado: pendiente
---

# T09. Notas por aplicación y cola de trabajos

> **Antes de empezar** lee las reglas del proyecto: `CLAUDE.md` si eres Claude, `AGENTS.md` si eres Codex o
> Antigravity. Sobre todo la sección «Trabajo coordinado con Orca»: trabajas solo en tu copia y tu rama, sin
> `git push`, sin fusionar, sin `svn`, sin datos reales, sin entrar a QA y sin leer `.env`,
> `config/*.local.yaml`, `repos/`, `evaluacion/casos-reales/` ni `conocimiento/`. Al terminar corres las
> pruebas y avisas con `worker_done`, como dice esa sección.

## Objetivo

Dos piezas de la fase 9 de `docs/PLAN.md`:

1. **Notas por aplicación** («segundo cerebro»): particularidades de cada app que el agente debe conocer al
   diagnosticar (por ejemplo, «este servicio siempre registra un aviso X al arrancar; no es un error»).
2. **Cola de trabajos**: que los diagnósticos en segundo plano no se amontonen si llegan muchos a la vez.

## Contexto

- Las notas reales son información de la institución: vivirán en una carpeta ignorada (como `conocimiento/`,
  que ningún agente lee). En el repositorio solo hay notas ficticias de ejemplo, en `ejemplos/`.
- Por las reglas 3 y 7: las notas se depuran antes de llegar al modelo y van en el primer mensaje, nunca en
  las instrucciones del sistema (`motor/instrucciones.py`), que no cambian entre corridas.
- Motor: `src/agente_diagnostico/motor/agente.py` y `motor/recoleccion.py`; ajustes en `config.py`; catálogo
  en `catalogo.py`.
- Hoy `POST /incidencias` sin `esperar` lanza el diagnóstico con `BackgroundTasks` de FastAPI
  (`api/app.py`), sin límite de cuántos corren a la vez.

## Qué entregar

1. Ajuste para la carpeta de notas (con un valor por omisión que apunte a una carpeta ignorada por git) y
   lectura de la nota de la app de la incidencia, con tamaño máximo, depurada y registrada en la auditoría.
2. La nota en el primer mensaje al modelo, marcada como contexto de la app y no como instrucción.
3. Notas ficticias para las apps de `ejemplos/apps.yaml`.
4. Una cola con un número configurable de diagnósticos simultáneos; los que esperan quedan en un estado
   visible en la API. Si agregas un estado nuevo (por ejemplo `en_cola`), agrégalo también a `ESTADOS` en
   `src/agente_diagnostico/interfaz/js/formato.js` con `final: false` y revisa cómo lo muestra
   `src/agente_diagnostico/interfaz/js/vistas/detalle.js`: la interfaz trata un estado desconocido como
   final y deja de actualizar la incidencia. Si no agregas un estado, deja las que esperan en `recibida`,
   que la interfaz ya explica como «en la fila». La prueba de la cola no depende de esperas por tiempo
   (usa eventos, como `threading.Event`), porque esta Mac es lenta.
5. Pruebas de las dos piezas con el proveedor simulado.
6. Cada ajuste nuevo también en `.env.example`: lo exige `tests/test_despliegue.py`. Tu herramienta de
   archivos no puede abrirlo (la regla `Read(./.env.*)` de `.claude/settings.json` también lo cubre). No
   rodees esa regla por tu cuenta ni cambies `.claude/settings.json`: pregunta con
   `orca orchestration ask` qué líneas agregar y cómo, y espera la respuesta. `.env.example` es el ejemplo
   sin secretos; `.env` no se lee ni se crea nunca.

## Criterios de aceptación

- Una nota con un secreto o un dato personal llega depurada al modelo y a la base (prueba).
- Una app sin nota funciona igual que hoy.
- Las instrucciones del sistema son idénticas con y sin notas (prueba).
- Con un límite de 1, dos incidencias seguidas se diagnostican una después de la otra y la segunda se ve en
  cola mientras espera (prueba).
- La carpeta real de notas está en `.gitignore` y ninguna prueba la lee.
- `.venv/bin/python -m pytest -q`, `.venv/bin/ruff check .` y `.venv/bin/ruff format --check .` pasan.

## Fuera de alcance

- Escribir notas reales o leer `conocimiento/`.
- Una cola externa (Redis, RabbitMQ u otro servicio): basta una cola dentro del proceso.
- Editar notas desde la interfaz web.
- `README.md` y los documentos de `docs/`: los pone al día T03, después de esta tarea. Lo que haya que
  documentar de tu trabajo (por ejemplo, los ajustes nuevos), anótalo en tu reporte.
- `CLAUDE.md`, `AGENTS.md`, `GEMINI.md`, `orquestacion/`, `orca.yaml`, `scripts/preparar-worktree.sh`,
  `tests/test_orquestacion.py` y `.claude/settings.json`: los cambia la persona.
