---
id: T03
titulo: Poner al día la documentación del proyecto
fase: transversal
agente: claude
revisor: antigravity
depende_de: []
estado: pendiente
---

# T03. Poner al día la documentación del proyecto

> **Antes de empezar** lee las reglas del proyecto: `CLAUDE.md` si eres Claude, `AGENTS.md` si eres Codex o
> Antigravity. Sobre todo la sección «Trabajo coordinado con Orca»: trabajas solo en tu copia y tu rama, sin
> `git push`, sin fusionar, sin `svn`, sin datos reales, sin entrar a QA y sin leer `.env`,
> `config/*.local.yaml`, `repos/`, `evaluacion/casos-reales/` ni `conocimiento/`. Al terminar corres las
> pruebas y avisas con `worker_done`, como dice esa sección.

## Objetivo

Que los documentos digan lo que el proyecto es hoy: qué funciona, qué falta, cómo se instala y cómo se
trabaja. Cada afirmación debe poder comprobarse en el código o en las pruebas.

## Contexto

Documentos a revisar y lo que se sabe que está viejo:

- `docs/BITACORA.md`: se quedó en el 25 de noviembre (87 pruebas); faltan el sincronizador, las bitácoras por
  SFTP, los comandos de prueba de cuentas, la interfaz web, la vista 3D, la integración del 10 de diciembre
  y la orquestación con Orca.
- `README.md`: la tabla de estado dice que el reporte legible está pendiente y no menciona la interfaz web
  (`/ui`) ni `scripts/demo.sh`.
- `docs/PLAN.md`: dice 415 pruebas y la fase 9 «fuera del piloto», aunque la interfaz web ya existe.
- `docs/ARQUITECTURA.md`: revisar que incluya la interfaz web y la vista 3D.
- `docs/INSTALACION.md`: revisar los pasos en macOS (Intel anterior a la 14: `bcrypt<5`) y la preparación de
  copias con `scripts/preparar-worktree.sh`.
- `docs/PROMPTS.md`: quitar o marcar como hechos los prompts de fases ya terminadas.

Para los números, corre las pruebas y cuenta; no copies cifras de otros documentos.

## Qué entregar

1. Los seis documentos al día, en español, con lenguaje claro y sin datos reales.
2. En el reporte, por documento, qué se cambió y de dónde salió cada dato nuevo (archivo, prueba o comando).

## Criterios de aceptación

- Los números de pruebas coinciden con lo que da `.venv/bin/python -m pytest -q` en tu copia.
- Cada comando que aparece en los documentos existe. Para los de `pyproject.toml`, sus opciones coinciden
  con su `--help` (usan `argparse`: `--help` solo muestra la ayuda y no se conecta a nada, tampoco en
  `agente-probar-oracle` ni `agente-probar-bitacoras`). Para los de `scripts/`, compáralos con el comentario
  «Uso» de su encabezado y no los ejecutes: `scripts/instalar.sh` no entiende `--help` y correría la
  instalación completa y todas las pruebas.
- Los enlaces entre documentos funcionan.
- Ningún documento lleva nombres reales de sistemas, direcciones, cuentas, la dirección del SVN ni datos
  personales.
- `.venv/bin/python -m pytest -q`, `.venv/bin/ruff check .` y `.venv/bin/ruff format --check .` pasan.

## Fuera de alcance

- `CLAUDE.md`, `AGENTS.md`, `GEMINI.md`, `docs/ORQUESTACION.md`, `orquestacion/`, `orca.yaml`,
  `scripts/preparar-worktree.sh`, `tests/test_orquestacion.py` y `.claude/settings.json`: los cambia la
  persona. En `docs/INSTALACION.md`
  puedes mencionar el script, pero no cambiarlo.
- `docs/PROMPT-MAESTRO.md` y `docs/SVN-MAC.md`, salvo un enlace roto.
- Cambiar código.
