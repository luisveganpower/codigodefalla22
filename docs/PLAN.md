# Plan de construcción por fases

El plan sigue los 15 días hábiles de la sección 9 del documento y agrega una fase previa de accesos. Las
fases 1 y 2 ya tienen código funcionando con datos ficticios; lo que resta depende sobre todo de los
accesos a QA y de la autorización para usar un proveedor de IA.

Los prompts de cada fase están en [PROMPTS.md](PROMPTS.md). La arquitectura está en
[ARQUITECTURA.md](ARQUITECTURA.md).

## Estado por fase

| Fase | Días hábiles | Objetivo | Estado |
| --- | --- | --- | --- |
| 0. Preparación y accesos | Antes del día 1 | Laptop lista, accesos de solo lectura y autorizaciones | Pendiente: depende de TI y seguridad |
| 1. Base del agente | 1 a 2 | Inventario, catálogo de apps y esqueleto del servicio | Código hecho; falta el catálogo real |
| 2. API y conexión al modelo | 3 a 4 | API, motor y adaptador de proveedor | Código hecho con un proveedor; falta probar con modelo real y sumar el segundo |
| 3. Lector de logs de Kubernetes | 5 a 6 | Pods, logs y eventos de QA en solo lectura | Conector escrito; falta probar en QA |
| 4. Buscador de código | 7 a 8 | Rutas, funciones y SQL del código desplegado | Analizador hecho; falta sincronizar el código |
| 5. Metadatos de Oracle | 9 a 10 | Verificar tablas y columnas | Conector escrito; falta probar en QA |
| 6. Correlación y reporte | 11 a 12 | Reporte legible y correlación entre apps | Reporte hecho; falta la correlación |
| 7. Controles y auditoría | 13 | Keycloak, revisión de seguridad y red | Parcial: auditoría y límites hechos |
| 8. Evaluación | 14 a 15 | 10 a 20 incidencias reales y dos modelos | Mecanismo hecho; faltan los casos reales |
| 9. Después del piloto | — | Más apps, frontend y memoria por aplicación | Fuera del piloto |

Calendario de ejemplo: si el día 1 es el lunes 23 de noviembre de 2026, el día 15 es el viernes 11 de
diciembre de 2026. El día 1 solo puede empezar cuando la fase 0 esté completa.

## Qué ya funciona hoy

- 87 pruebas automáticas pasan, sin red y con datos ficticios.
- Se hizo una revisión completa del código: 10 hallazgos corregidos, cada uno con su prueba (ver la
  bitácora).
- La API arranca en una laptop y se prueba con Swagger.
- El modo sin IA recolecta evidencias, las depura, las audita y entrega señales como `ruta_no_existe`.
- Los dos casos de evaluación de ejemplo (ruta inexistente con 404 y columna inexistente con ORA-00904)
  cumplen las metas con el proveedor simulado.
- El analizador de código se probó en local contra once backends reales: indexó 627 rutas y resolvió los
  prefijos de 625. Ese código no está en este repositorio.

Lo que **no** se ha hecho: ninguna llamada a un modelo real, ninguna conexión a Kubernetes ni a Oracle de
QA y ningún despliegue en un clúster.

---

## Fase 0. Preparación y accesos

**Objetivo.** Que la laptop tenga las herramientas y que existan los accesos de solo lectura.

**Software.** Las 17 herramientas del documento de justificación: VPN, WSL 2, Git, Subversion, Python con
uv, kubectl, Podman, OpenSSH con curl, jq y ripgrep, VS Code, Claude Code, Helm o Kustomize, SQL Developer,
Bruno, los analizadores de seguridad, la CLI de la nube, Node.js y k9s con stern.

**Entregables.**
- Laptop con las herramientas instaladas y verificadas.
- kubeconfig de una cuenta de solo lectura, cuenta Oracle de metadatos y lectura de repositorios.
- Autorización por escrito para el proveedor de IA, o la decisión de empezar en modo sin IA.
- Decisiones 1 a 5 de la sección 10 del documento.

**Criterio de aceptación.**
- `pytest` pasa en la laptop.
- `kubectl auth can-i` responde `yes` para listar pods y leer logs, y `no` para `pods/exec`, `secrets` y
  borrar.
- La cuenta Oracle consulta `ALL_TAB_COLUMNS`, `ALL_SYNONYMS` y `ALL_OBJECTS` y no puede escribir.

**Riesgo.** Es la fase que más puede tardar y no depende del equipo de desarrollo. Mientras llega, se
avanza con datos ficticios.

## Fase 1. Base del agente (días 1 a 2)

**Objetivo.** Inventario y alcance: qué apps, namespaces, repositorios y esquemas entran al piloto.

**Software.** Python con uv, Git, VS Code, Claude Code.

**Hecho.** Estructura del proyecto, ajustes, catálogo de apps, modelos, base propia, API, depurador,
registro de herramientas, modo sin IA y pruebas.

**Falta.**
- Llenar `config/apps.local.yaml` con las apps piloto: namespace, selector de pods, repositorio, prefijo de
  API, esquemas Oracle, configuraciones permitidas y apps relacionadas.
- Anotar el responsable de cada servicio.

**Criterio de aceptación.** El catálogo real carga sin errores y `GET /salud` lista las apps piloto.

## Fase 2. API y conexión al modelo (días 3 a 4)

**Objetivo.** Que el motor converse con un modelo real y que se pueda cambiar de proveedor.

**Software.** Python con uv, Claude Code, Bruno o curl, la CLI de la nube si aplica.

**Hecho.** API, motor con límites, verificador de referencias, adaptador de Claude y proveedor simulado.

**Falta.**
- Primera corrida con un modelo real usando solo los casos ficticios: `agente-evaluar evaluacion/casos
  --proveedor anthropic`. No envía datos de la institución.
- Segundo adaptador (OpenAI o Gemini) para comparar, como pide la sección 6.
- Registrar los tokens y el costo reales por diagnóstico y ajustar los precios configurados.

**Criterio de aceptación.** Los dos casos ficticios se diagnostican con dos proveedores distintos y el
consumo queda registrado.

**Dependencia.** Credenciales y autorización del proveedor.

## Fase 3. Lector de logs de Kubernetes (días 5 a 6)

**Objetivo.** Leer pods, logs y eventos reales de QA.

**Software.** kubectl, k9s y stern, VPN, Helm o Kustomize.

**Hecho.** Conector con el cliente oficial, herramienta `obtener_logs` con filtro y contexto, conector
simulado y manifiestos de RBAC de solo lectura.

**Falta.**
- Aplicar el RBAC y comprobarlo con `kubectl auth can-i`.
- Probar el conector desde la laptop con `AGENTE_CONECTOR_KUBERNETES=real` y el kubeconfig de solo lectura.
- Ajustar selectores y contenedores por app.
- Decidir qué hacer con los logs que viven fuera de Kubernetes (por SSH).

**Criterio de aceptación.** En modo sin IA, una incidencia real devuelve evidencias de logs depuradas, y
la auditoría muestra cada lectura.

## Fase 4. Buscador de código (días 7 a 8)

**Objetivo.** Analizar el código de la versión realmente desplegada.

**Software.** Git, Subversion, ripgrep, Node.js solo si hay que compilar un frontend.

**Hecho.** Tabla de rutas FastAPI con prefijos resueltos, `buscar_endpoint`, `localizar_funcion` para
Python y TypeScript.

**Falta.**
- Sincronizar a `/repos` una copia de solo lectura de cada repositorio (Git o SVN).
- Relacionar la imagen del pod con la revisión del código y avisar cuando no coincidan.
- Índice de las llamadas HTTP del frontend para compararlas con las rutas del backend.

**Criterio de aceptación.** Para una incidencia real con URL, el agente dice si la ruta existe y en qué
archivo y línea, sobre el código de la versión desplegada.

## Fase 5. Metadatos de Oracle (días 9 a 10)

**Objetivo.** Contrastar el SQL del código con el diccionario de datos.

**Software.** SQL Developer o SQLcl, VPN.

**Hecho.** Conector con consultas fijas y variables de enlace, `verificar_columna` con sugerencia de
columnas parecidas y conector simulado.

**Falta.**
- Probar con la cuenta de solo metadatos.
- Resolver el primer incidente del documento: el ORA-00904 de la app piloto.
- Evaluar si hacen falta vistas controladas.

**Criterio de aceptación.** El agente recibe el error y la app, localiza el SQL y su función, contrasta los
metadatos y produce el reporte con causa, evidencia y corrección propuesta (sección 10).

## Fase 6. Correlación y reporte (días 11 a 12)

**Objetivo.** Un reporte que una persona pueda leer y validar.

**Software.** Python con uv, Claude Code.

**Hecho.** `GET /incidencias/{id}/reporte` en Markdown: estado, causa, confianza, componente, hallazgos
con su evidencia, acción correctiva, pendientes, señales, evidencias, lecturas auditadas y consumo. Se
arma solo con lo que ya está depurado en la base; sirve también en modo sin IA (`reporte.py`).

**Falta.**
- Correlación entre frontend y backend en la misma incidencia.

**Criterio de aceptación.** El reporte de los casos de ejemplo se entiende sin abrir el JSON y cada
afirmación enlaza a su evidencia. (Cumplido para los casos de ejemplo.)

## Fase 7. Controles y auditoría (día 13)

**Objetivo.** Cerrar los controles antes de evaluar con datos reales.

**Software.** gitleaks, Trivy, Bandit, pip-audit, Podman, kubectl.

**Hecho.** Auditoría de lecturas, límites, depuración, pruebas de ámbito y de inyección de instrucciones.

**Falta.**
- Autenticación con Keycloak y roles por aplicación.
- Revisión del depurador con logs reales, junto con seguridad.
- Analizadores de seguridad sobre el código y la imagen.
- Política de red y salida por el proxy.
- Lectura de la configuración permitida de Keycloak.

**Criterio de aceptación.** Seguridad firma la lista de controles; los analizadores no reportan hallazgos
altos sin atender.

## Fase 8. Evaluación (días 14 a 15)

**Objetivo.** Medir el agente con incidencias de causa conocida.

**Software.** Python con uv, la CLI del proveedor.

**Hecho.** `agente-evaluar`, formato de casos, métricas y metas.

**Falta.**
- De 10 a 20 casos reales en `evaluacion/casos-reales/` (carpeta que no se sube al repositorio).
- Correr con al menos dos modelos y comparar acierto, trazabilidad, tiempo y costo.
- Informe final con la recomendación de continuar o no.

**Criterio de aceptación.** Metas del documento: al menos 80 % de acierto y 100 % de referencias
trazables, sin operaciones no autorizadas.

## Fase 9. Después del piloto

- Más aplicaciones en el catálogo.
- Notas por aplicación («segundo cerebro»): particularidades que el agente debe conocer.
- Interfaz web.
- Cola de trabajos si crece la carga.

---

## Decisiones pendientes del documento (sección 10)

| Decisión | Bloquea | Mientras tanto |
| --- | --- | --- |
| 1. Autorización para usar un modelo externo | Fases 2 y 8 con modelo real | Modo sin IA y casos ficticios |
| 2. API directa o nube institucional | El adaptador y la CLI de nube | El adaptador ya prevé las cuatro plataformas de Claude |
| 3. Salida HTTPS desde QA | El despliegue con IA | El despliegue arranca en modo sin IA |
| 4. Repositorios alineados con lo desplegado | Fase 4 | Análisis sobre una copia manual, marcada como no verificada |
| 5. Responsable de seguridad y criterios | Fase 7 | Lista de controles en ARQUITECTURA.md |
| 6. Primer incidente de prueba | Fase 5 | Caso ficticio equivalente en `evaluacion/casos/` |
