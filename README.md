# Agente de diagnóstico de incidencias

Servicio que recibe una incidencia técnica, reúne evidencias en un ambiente de pruebas (QA) con
herramientas de solo lectura y entrega un diagnóstico fundamentado: causa probable, evidencias, componente
involucrado y acción correctiva propuesta. No corrige nada: propone, y una persona decide.

Está construido conforme al documento «Propuesta inicial para el análisis de un agente de diagnóstico de
incidencias»: Python y FastAPI, herramientas acotadas, proveedor de IA intercambiable, límites de gasto y
auditoría de cada lectura.

> Este repositorio no contiene datos, código ni nombres de sistemas reales. Todo lo que hay en `ejemplos/`
> y `evaluacion/casos/` es ficticio.

## Estado

| Parte | Estado |
| --- | --- |
| API, motor, límites, verificación de referencias, auditoría | Funciona, con pruebas |
| Depuración de secretos y datos personales | Funciona, con pruebas |
| Análisis de código (rutas FastAPI, funciones, SQL, TypeScript) | Funciona, con pruebas |
| Modo sin IA (solo evidencias; nada sale de la institución) | Funciona |
| Adaptador de Claude | Escrito y probado sin red; falta la primera llamada real |
| Conectores reales de Kubernetes, Oracle y servidor de bitácoras (SFTP) | Escritos; falta probarlos en QA |
| Comandos que prueban las cuentas de QA (`agente-probar-oracle`, `agente-probar-bitacoras`) | Escritos, con pruebas; los corre una persona |
| Copia del código de las apps (`agente-sincronizar`) | Funciona: ya copió desde el SVN real el código de la app piloto |
| Segundo proveedor, Keycloak, reporte legible | Pendiente (ver el plan) |

## Documentos

- [Arquitectura](docs/ARQUITECTURA.md): diagramas, cobertura del documento, mejoras y controles.
- [Plan por fases](docs/PLAN.md): qué está hecho, qué falta y cómo se acepta cada fase.
- [Prompts](docs/PROMPTS.md): textos listos para Claude Code, por herramienta y por fase.
- [Despliegue](despliegue/LEEME.md): plantillas de Kubernetes con permisos de solo lectura.
- [Instalación](docs/INSTALACION.md): laptop con Windows, WSL y Visual Studio Code.
- [Bitácora](docs/BITACORA.md): qué se ha hecho, qué falta y dónde vive cada cosa.
- [Orquestación](docs/ORQUESTACION.md): cómo se reparte el trabajo pendiente entre varias IA con Orca.

## Empezar en una laptop

Guía paso a paso para Windows y Visual Studio Code: [docs/INSTALACION.md](docs/INSTALACION.md).

El repositorio oficial es la rama de mantenimiento del SVN institucional: pide su dirección al equipo. Requiere
la VPN, Subversion (svn) y [uv](https://docs.astral.sh/uv/); uv instala Python 3.11 o posterior si hace
falta. En Windows se recomienda WSL 2; sin WSL, usa `scripts\instalar.ps1`.

```bash
svn checkout DIRECCION-DE-LA-RAMA codigodefalla22
cd codigodefalla22
bash scripts/instalar.sh    # entorno, dependencias, pruebas y revisión
source .venv/bin/activate
code .                      # VS Code ya trae tareas, depuración y extensiones recomendadas

# API en modo sin IA, con las aplicaciones ficticias de ejemplos/
AGENTE_API_KEY=demo-local uvicorn agente_diagnostico.api.app:crear_app --factory
```

Abre `http://127.0.0.1:8000/docs`. En cada operación, escribe `demo-local` en el campo `x-api-key`.
Prueba `POST /incidencias` con `esperar=true` y este cuerpo:

```json
{
  "app": "portal-firma",
  "titulo": "Error al descargar un documento",
  "descripcion": "La descarga falla con 404 en el portal.",
  "metodo": "GET",
  "url": "https://servicios.ejemplo.test/svc-docs/documentos?id_documento=3f0c2a9e-1b7d-4c55-9e21-5a6b7c8d9e0f",
  "estatus_http": 404
}
```

La respuesta trae las evidencias recolectadas y la señal `ruta_no_existe`: el portal de ejemplo llama a
una dirección a la que le falta un tramo.

Evaluación con los casos de ejemplo:

```bash
agente-evaluar evaluacion/casos
```

## Modos de operación

| `AGENTE_PROVEEDOR` | Qué hace | Qué sale de la institución |
| --- | --- | --- |
| `ninguno` (por omisión) | Recolecta evidencias y señales | Nada |
| `simulado` | Sigue un guion; para pruebas | Nada |
| `anthropic` | Diagnóstico con un modelo Claude | Solo fragmentos depurados; requiere autorización |

Todos los ajustes están en [`.env.example`](.env.example).

## Estructura

```text
src/agente_diagnostico/
  api/             API FastAPI
  motor/           ciclo del agente, límites, instrucciones, recolección inicial
  proveedores/     interfaz neutral y adaptadores (Claude, simulado)
  herramientas/    las cinco herramientas acotadas y su registro
  conectores/      Kubernetes, Oracle, servidor de bitácoras (SFTP) y repositorios, en solo lectura
  seguridad/       depuración y reducción de contenido
  almacenamiento/  base propia: evidencias, auditoría y consumo
  evaluacion/      medición con incidencias de causa conocida
ejemplos/          aplicaciones y datos ficticios
evaluacion/casos/  casos de evaluación ficticios
despliegue/        plantillas de Kubernetes
docs/              arquitectura, plan y prompts
```

## Reglas del proyecto

- Solo lectura: ninguna herramienta ni conector escribe, ejecuta comandos o recibe SQL libre.
- Nada sale hacia un proveedor de IA sin autorización institucional por escrito.
- Ningún dato real en el repositorio: el catálogo real va en `config/apps.local.yaml` y los casos reales en
  `evaluacion/casos-reales/`; el SVN y git ignoran las dos rutas.
