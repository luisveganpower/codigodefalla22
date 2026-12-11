---
id: T10
titulo: Reporte de estatus para el cliente
fase: transversal
agente: claude
revisor: persona
depende_de: []
estado: pendiente
---

# T10. Reporte de estatus para el cliente

## Objetivo

Al cierre de la jornada, o cuando la persona lo pida, preparar un reporte de estatus del proyecto que la
persona pueda revisar y entregar al cliente. Lo hace el coordinador. Es la única tarea que no revisa otra IA:
el reporte va al cliente, así que lo revisa y aprueba la persona.

## Contexto

- Estado por fase: `docs/PLAN.md`; historia: `docs/BITACORA.md`; reparto y tareas: `docs/ORQUESTACION.md` y
  `orquestacion/tareas/`.
- Estado real de cada tarea: `orca orchestration task-list --environment local --run <run_id> --json` y los
  reportes de los trabajadores.
- Lo que solo hacen personas (accesos, QA, SVN, autorización del proveedor) se reporta como pendiente de
  personas, no de las IA.

## Qué entregar

1. Un documento en español, para lectores no técnicos, fuera del repositorio (lo guarda la persona donde
   corresponda): avance por fase, qué se terminó en la jornada, qué está en revisión, qué está bloqueado y
   por qué, decisiones que se necesitan del cliente y siguientes pasos.
2. Números comprobables: pruebas que pasan (de `.venv/bin/python -m pytest -q` en la carpeta principal) y
   tareas por estado.

## Criterios de aceptación

- Cada afirmación de avance corresponde a algo fusionado en la rama base o a un reporte de un trabajador.
- Lo que no se probó o depende de QA o de un proveedor real queda dicho como pendiente.
- Sin datos reales de la institución, nombres de sistemas, direcciones ni cuentas.
- La persona lo revisó antes de enviarlo.

## Fuera de alcance

- Enviar el reporte: lo envía la persona.
- Cambiar código o documentos del repositorio.
- Estimaciones de costo o fechas que no estén respaldadas por el plan.
