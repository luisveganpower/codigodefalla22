---
id: T01
titulo: Prueba completa de la interfaz web y la vista 3D
fase: "9"
agente: antigravity
revisor: codex
depende_de: []
estado: pendiente
---

# T01. Prueba completa de la interfaz web y la vista 3D

> **Antes de empezar** lee las reglas del proyecto: `CLAUDE.md` si eres Claude, `AGENTS.md` si eres Codex o
> Antigravity. Sobre todo la sección «Trabajo coordinado con Orca»: trabajas solo en tu copia y tu rama, sin
> `git push`, sin fusionar, sin `svn`, sin datos reales, sin entrar a QA y sin leer `.env`,
> `config/*.local.yaml`, `repos/`, `evaluacion/casos-reales/` ni `conocimiento/`. Al terminar corres las
> pruebas y avisas con `worker_done`, como dice esa sección.

## Objetivo

Probar en el navegador toda la interfaz web y la vista 3D de la arquitectura, con datos ficticios, y
corregir los defectos que se encuentren, cada uno con su prueba cuando se pueda automatizar.

## Contexto

- La interfaz vive en `src/agente_diagnostico/interfaz/` (HTML, CSS y JavaScript propios, sin dependencias
  externas) y la sirve la API en `/ui` (`src/agente_diagnostico/api/app.py`).
- Vistas: `interfaz/js/vistas/` (nueva incidencia, lista, detalle con pestañas Diagnóstico, Evidencias,
  Auditoría, Reporte y Tu opinión; consumo, estado, acceso con clave, página no encontrada).
- Vista 3D: `interfaz/arquitectura.html`, `interfaz/js/vistas/arquitectura.js` y `interfaz/js/arquitectura/`.
- Pruebas existentes: `tests/test_interfaz.py`.
- Para arrancarla: `bash scripts/demo.sh 8090` y abrir `http://127.0.0.1:8090/ui/`. Usa conectores y
  proveedor simulados, sin `.env` ni catálogo real, y nada sale del equipo. Para probar el acceso con clave:
  `AGENTE_API_KEY=demo-local` al arrancar la API (ver `README.md`).
- Una primera verificación del 10 de diciembre encontró:
  - **D1 (corregido ese mismo día):** `js/vistas/arquitectura.js` contaba las visitas y, desde la segunda,
    importaba `vista.js?intento=N`: recargaba el módulo 3D en cada visita. Ahora cuenta solo las cargas
    fallidas (variable `fallos`) y se comprobó en el navegador: cuatro visitas, una sola carga de `vista.js`.
    Falta probar el reintento después de una carga fallida de verdad.
  - Rótulos encimados en lienzos medianos de la vista 3D.
  - Durante el diagnóstico, el paso «Recolectando evidencias (completado)» aparece antes de que se actualice
    el contador de evidencias.
  - Sin probar: teclas + y −, pantalla completa, copiar y descargar, lector de pantalla y `scripts/demo.ps1`.

## Qué entregar

1. Una lista de comprobación con cada pantalla y cada acción probada, y su resultado (funciona, falla,
   no se pudo probar y por qué), en el reporte.
2. Las correcciones de los defectos, un commit por defecto, con su prueba en `tests/test_interfaz.py`
   cuando sea posible.
3. Pruebas en pantalla de celular (375 px de ancho), en tema claro y oscuro.

## Criterios de aceptación

- Cada defecto corregido tiene un paso a paso para reproducirlo antes y comprobarlo después.
- La consola del navegador no muestra errores inesperados en ninguna pantalla.
- D1 queda corregido o se explica por qué no aplica.
- `.venv/bin/python -m pytest -q`, `.venv/bin/ruff check .` y `.venv/bin/ruff format --check .` pasan.

## Fuera de alcance

- Cambiar el diseño o agregar pantallas nuevas.
- Agregar bibliotecas o recursos externos (CDN, fuentes, analítica).
- Probar contra QA o con datos reales.
- Tocar el motor, las herramientas o los conectores.
