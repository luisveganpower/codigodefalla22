---
id: T07
titulo: Autenticación institucional con Keycloak (OIDC)
fase: "7"
agente: codex
revisor: claude
depende_de: [T00]
estado: pendiente
---

# T07. Autenticación institucional con Keycloak (OIDC)

> **Antes de empezar** lee las reglas del proyecto: `CLAUDE.md` si eres Claude, `AGENTS.md` si eres Codex o
> Antigravity. Sobre todo la sección «Trabajo coordinado con Orca»: trabajas solo en tu copia y tu rama, sin
> `git push`, sin fusionar, sin `svn`, sin datos reales, sin entrar a QA y sin leer `.env`,
> `config/*.local.yaml`, `repos/`, `evaluacion/casos-reales/` ni `conocimiento/`. Al terminar corres las
> pruebas y avisas con `worker_done`, como dice esa sección.

## Objetivo

Que la API pueda exigir un token de Keycloak (OpenID Connect) y roles por aplicación, como pide la fase 7 de
`docs/PLAN.md`, sin depender de un Keycloak real para probarlo.

## Contexto

- Depende de T00: la rama `feat/antigravity-fases-6-7-8-gemini` trae trabajo de la fase 7. Si llegó, parte de
  él.
- Autenticación actual: clave `x-api-key` (`AGENTE_API_KEY`) en `src/agente_diagnostico/api/app.py`; ajustes
  en `config.py`; catálogo en `catalogo.py` y `ejemplos/apps.yaml`.
- La interfaz web (`src/agente_diagnostico/interfaz/`, vista de acceso en `js/vistas/credencial.js`) hoy pide
  la clave.
- El prompt de esta fase está en `docs/PROMPTS.md`, «Fase 7».

## Qué entregar

1. Opción `AGENTE_AUTENTICACION=keycloak`: valida el token Bearer con las llaves públicas (JWKS) del realm,
   revisa emisor, audiencia y vigencia, y exige un rol configurable. Con una librería mantenida para JWT; sin
   criptografía propia.
2. Campo `roles_permitidos` por app en el catálogo; una incidencia de una app sin el rol responde 403.
3. Pruebas con tokens firmados por una llave generada dentro de la prueba y un JWKS falso, sin red.
4. Que en el ambiente `qa` la API no arranque sin autenticación.
5. En el reporte, qué cambia para la interfaz web y qué queda pendiente ahí.

## Criterios de aceptación

- Token vencido, de otro emisor, de otra audiencia, mal firmado o sin rol: rechazado, cada caso con su prueba.
- La clave `x-api-key` sigue funcionando en local cuando no se elige Keycloak.
- Ninguna dirección, realm ni cliente real en el repositorio: solo valores de ejemplo en `.env.example`.
- `.venv/bin/python -m pytest -q`, `.venv/bin/ruff check .` y `.venv/bin/ruff format --check .` pasan.

## Fuera de alcance

- Conectarse a un Keycloak real o pedir datos del realm institucional: lo hace una persona.
- La política de red, el proxy y la lectura de la configuración de Keycloak (otras partes de la fase 7).
- Rediseñar la pantalla de acceso de la interfaz.
