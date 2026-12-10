# Prompts por herramienta y por fase

Este archivo trae los textos listos para copiar y pegar en Claude Code. Hay dos grupos: los que preparan
cada herramienta de la laptop y los que construyen cada fase del [plan](PLAN.md).

## Cómo usarlos

1. Abre la terminal de Ubuntu (WSL), entra a la carpeta del proyecto y escribe `claude`.
2. Pega **un** prompt a la vez. Sustituye lo que esté entre corchetes, por ejemplo `[namespace]`.
3. Revisa los cambios que proponga antes de aceptarlos.
4. Al terminar cada fase, pide: «Corre `pytest` y `ruff check .` y muéstrame el resultado».
5. Al terminar cada cambio, Claude Code lo revisa con los puntos del prompt C y lo sube al SVN (los pasos
   están en `CLAUDE.md`). Si quieres revisarlo tú antes de que suba, dile que no suba todavía.

## Reglas que no cambian

- **Sin autorización por escrito, Claude Code solo trabaja con el código del agente y los datos
  ficticios.** No le pegues logs, código de las aplicaciones, direcciones internas ni credenciales.
- El archivo `.claude/settings.json` ya le impide leer `.env`, `config/*.local.yaml`, `repos/` y
  `evaluacion/casos-reales/`. No quites esas reglas.
- Los secretos se escriben a mano en `.env` o en el gestor de secretos. Nunca en un prompt.
- Las pruebas contra QA las corre una persona, no Claude Code, mientras no exista la autorización.

---

## A. Prompts por herramienta

Usa este prompt base con cada herramienta de la tabla. Sirve para instalar, comprobar y dejar evidencia
para TI.

```text
Actúa como guía de instalación. Trabajo en una laptop institucional con Windows 11 y WSL 2 (Ubuntu).
No tengo permisos de administrador en Windows, salvo que yo te diga lo contrario.

Herramienta: [HERRAMIENTA]
Para qué la necesito: [USO]
Comando de comprobación: [COMANDO]

Haz esto, paso a paso y esperando mi respuesta en cada paso:
1. Corre el comando de comprobación y dime si ya está instalada y en qué versión.
2. Si falta, dime el comando exacto para instalarla dentro de Ubuntu (WSL). Si requiere permisos de
   administrador en Windows, detente y redacta el texto de la solicitud para TI.
3. Después de instalar, vuelve a correr la comprobación.
4. Termina con una línea de resumen: herramienta, versión, dónde quedó instalada y si falta algo.

No instales nada distinto a lo que pedí. No leas ni muestres archivos con credenciales.
```

| # | Herramienta | Uso para el agente | Comando de comprobación | Debe mostrar |
| --- | --- | --- | --- | --- |
| 1 | VPN institucional | Llegar a QA | `kubectl cluster-info` (con la VPN activa) | La dirección del clúster de QA |
| 2 | WSL 2 con Ubuntu | Ambiente Linux igual al del contenedor | `wsl -l -v` (en PowerShell) | Ubuntu con VERSION 2 |
| 3 | Git | Leer el código de las apps que estén en git | `git --version` | La versión de Git |
| 4 | Subversion | Versionar el agente (su repositorio oficial) y leer el código que esté en SVN | `svn --version --quiet` | La versión de svn |
| 5 | Python y uv | Lenguaje y dependencias del agente | `uv --version` y `uv python list --only-installed` | uv y Python 3.12 o 3.13 |
| 6 | kubectl | Leer QA y comprobar permisos | `kubectl version --client` | Una versión a lo más un número menor distinta a la del clúster |
| 7 | Podman | Construir la imagen del agente | `podman --version` y `podman info` | La versión y la información sin errores |
| 8 | OpenSSH, curl, jq, ripgrep | SSH, pruebas HTTP, JSON y búsqueda | `ssh -V; curl --version; jq --version; rg --version` | Las cuatro versiones |
| 9 | Visual Studio Code | Editor con la extensión WSL | `code --version` (desde Ubuntu) | La versión; abre la carpeta con `code .` |
| 10 | Claude Code | Asistente para programar el agente | `claude --version` y `claude doctor` | La versión y el diagnóstico sin errores |
| 11 | Helm o Kustomize | Describir el despliegue | `helm version` o `kubectl kustomize --help` | La versión o la ayuda |
| 12 | SQL Developer o SQLcl | Revisar metadatos de Oracle | `sql -V` (SQLcl) | La versión de SQLcl |
| 13 | Bruno o Postman | Guardar pruebas de la API | Abrir la aplicación | Una colección nueva guardada en la carpeta del proyecto |
| 14 | gitleaks, Trivy, Bandit, pip-audit | Revisión de seguridad | `gitleaks version; trivy --version; bandit --version; pip-audit --version` | Las cuatro versiones |
| 15 | CLI de la nube | Credenciales del proveedor (solo si aplica) | `aws --version`, `gcloud --version` o `az version` | La versión de la CLI elegida |
| 16 | Node.js con nvm | Compilar un frontend Angular 17 (opcional) | `nvm --version` y `node --version` | Node 20 para Angular 17 |
| 17 | k9s y stern | Ver pods y logs con comodidad (opcional) | `k9s version` y `stern --version` | Las dos versiones |

Prompt para comprobar todo de una vez, al final de la fase 0:

```text
Revisa el entorno de desarrollo sin instalar nada. Corre estos comandos uno por uno y arma una tabla con
herramienta, versión encontrada y estado (correcto, falta o por revisar):

git --version; svn --version --quiet; uv --version; python3 --version; kubectl version --client;
podman --version; ssh -V; curl --version | head -1; jq --version; rg --version; helm version --short;
gitleaks version; trivy --version | head -1; bandit --version | head -1; pip-audit --version

No corras comandos contra el clúster ni leas archivos de configuración. Al final dime qué falta.
```

---

## B. Prompts por fase

Cada prompt asume que Claude Code está en la raíz del proyecto, donde ya existe `CLAUDE.md` con las reglas.

### Fase 0. Preparar el proyecto en la laptop

```text
Lee CLAUDE.md y README.md. Luego prepara el proyecto en esta máquina:
1. Crea el entorno con `uv venv` e instala con `uv pip install -e ".[dev]"`.
2. Corre `pytest` y `ruff check .`. Deben pasar todas las pruebas.
3. Arranca la API con `AGENTE_API_KEY=demo-local uvicorn agente_diagnostico.api.app:crear_app --factory`
   y comprueba con curl que GET /salud responde.
4. Corre `agente-evaluar evaluacion/casos`.
No cambies código. Si algo falla, explícame la causa y propón la corrección antes de aplicarla.
```

### Fase 1. Catálogo real e inventario

Este paso lo hace una persona, porque el catálogo real lleva nombres internos. El prompt solo prepara la
validación.

```text
Lee src/agente_diagnostico/catalogo.py y config/apps.plantilla.yaml.
Sin leer config/apps.local.yaml, crea el comando `agente-catalogo` en
src/agente_diagnostico/herramientas_cli.py que:
1. Cargue el catálogo indicado por AGENTE_CATALOGO_APPS.
2. Por cada app imprima una fila: nombre, tipo, si tiene namespace, si su repositorio existe en disco,
   cuántos esquemas Oracle, cuántas configuraciones y sus apps relacionadas.
3. Marque los problemas: repositorio que no existe, backend sin prefijo de API, app sin namespace.
4. Termine con código de salida 1 si hay problemas.
Regístralo en [project.scripts] de pyproject.toml y agrega pruebas con el catálogo de ejemplos/.
Criterio: pytest y ruff pasan; `agente-catalogo` con el catálogo de ejemplo termina en 0.
```

### Fase 2a. Primera corrida con un modelo real, solo con datos ficticios

```text
Lee src/agente_diagnostico/proveedores/adaptador_anthropic.py y src/agente_diagnostico/evaluacion/ejecutar.py.
Quiero correr los casos ficticios de evaluacion/casos con un modelo real. La credencial ya está en mi
entorno; no la pidas ni la muestres.
1. Corre `agente-evaluar evaluacion/casos --proveedor anthropic --json` y guarda la salida en
   evaluacion/resultados/[fecha]-anthropic.json.
2. Muéstrame por caso: acierto, trazabilidad, ciclos, tokens y costo.
3. Si un caso falla, enséñame el diagnóstico que entregó el modelo y explica la diferencia con lo esperado.
   No cambies los casos para que pasen.
4. Propón, sin aplicar, ajustes a las instrucciones de src/agente_diagnostico/motor/instrucciones.py si
   detectas un patrón.
Estos casos no contienen datos de la institución.
```

### Fase 2b. Segundo proveedor para comparar modelos

```text
Lee CLAUDE.md, docs/ARQUITECTURA.md, src/agente_diagnostico/proveedores/base.py y adaptador_anthropic.py.
Objetivo: un segundo adaptador para OpenAI (el proveedor elegido), como pide la sección 6 del documento.
1. Antes de escribir, consulta la documentación vigente del SDK oficial de ese proveedor. No adivines
   nombres de parámetros ni de clases.
2. Crea src/agente_diagnostico/proveedores/adaptador_[proveedor].py con una clase Proveedor y una Sesion
   que cumplan ProveedorIA y SesionModelo. La sesión guarda el historial en el formato nativo.
3. Traduce: definición de herramientas, llamadas, resultados (con error), uso de tokens, caché si existe
   y motivo de fin, incluido el rechazo.
4. Regístralo en fabrica.crear_proveedor, en el campo `proveedor` de Ajustes, en las opciones de
   `agente-evaluar` y como extra en pyproject.toml.
5. Escribe tests/test_[proveedor].py con un cliente falso, con el mismo alcance que tests/test_anthropic.py.
No cambies motor/, herramientas/ ni conectores/: si necesitas hacerlo, detente y explícame por qué.
Criterio: pytest y ruff pasan.
```

### Fase 3. Conector de Kubernetes contra QA

```text
Lee src/agente_diagnostico/conectores/kubernetes_real.py, herramientas/logs.py y
despliegue/k8s/01-rbac-lectura.yaml.
1. Escribe scripts/comprobar_permisos.sh, que reciba un namespace y corra `kubectl auth can-i` para:
   list pods, get pods/log, list events (deben ser yes) y create pods/exec, get secrets, delete pods,
   patch deployments (deben ser no). Que termine en 1 si algo no coincide. No lo ejecutes: lo corro yo.
2. Agrega a tests/ pruebas del conector real con un cliente de Kubernetes falso: listar pods, leer logs
   con contenedor y con `since_seconds`, eventos, ConfigMap, y la traducción de errores a ErrorConector.
3. Agrega la opción de leer los logs del contenedor anterior (`previous`) cuando el pod se reinició, y
   exponla en obtener_logs como `anterior: bool`.
Criterio: pytest y ruff pasan. La prueba contra QA la hago yo con AGENTE_CONECTOR_KUBERNETES=real y
AGENTE_PROVEEDOR=ninguno.
```

### Fase 4. Código de la versión desplegada

```text
Lee src/agente_diagnostico/conectores/repositorio.py y herramientas/codigo.py.
1. Crea src/agente_diagnostico/sincronizador.py (fuera de conectores/: escribe y corre svn y git, así que no
   es un conector): dado el catálogo, deja en la carpeta de repositorios una copia de solo lectura de cada
   app, con `git clone --depth 1` o `svn export`, según un campo nuevo `origen_codigo` del catálogo (tipo,
   dirección y revisión). Se usan las credenciales que ya guardan svn y git, sin preguntar; nunca van en el
   catálogo ni en la línea de comandos. Es un comando aparte (`agente-sincronizar`); el servicio del agente
   nunca lo ejecuta y no va en su imagen.
2. Guarda junto a cada copia un archivo `.revision` con la revisión y la fecha.
3. En obtener_logs ya aparece la imagen del pod. Agrega al catálogo el campo opcional `revision_por_imagen`
   y una señal `codigo_distinto_al_desplegado` cuando la revisión analizada no corresponda a la imagen.
4. Agrega a localizar_funcion la búsqueda de llamadas HTTP del frontend (`http.get`, `http.post`…) con la
   dirección que arman, para compararla con buscar_endpoint.
Escribe pruebas con repositorios temporales. No uses repositorios reales en las pruebas.
Criterio: pytest y ruff pasan.
```

### Fase 5. Oracle y el primer incidente

```text
Lee src/agente_diagnostico/conectores/oracle_real.py y herramientas/datos.py.
1. Agrega pruebas del conector real con una conexión falsa de oracledb: columnas encontradas, tabla
   inexistente, error de Oracle traducido a ErrorConector y uso de variables de enlace.
2. Agrega la herramienta `describir_tabla` (app, tabla, esquema): columnas, tipos y si es tabla o vista.
   Solo metadatos; ninguna consulta sobre los datos.
3. Agrega a recoleccion.py el caso ORA-00942 (tabla o vista no existe), con el mismo estilo que ORA-00904.
4. Agrega un caso de evaluación ficticio para ORA-00942 en evaluacion/casos/.
No agregues ninguna herramienta que reciba SQL.
Criterio: pytest y ruff pasan; `agente-evaluar evaluacion/casos` cumple las metas.
```

### Fase 6. Reporte legible

```text
Lee src/agente_diagnostico/api/app.py, modelos.py y almacenamiento/almacen.py.
1. Crea src/agente_diagnostico/reporte.py con una función que arme el reporte en Markdown: título, estado,
   causa probable, confianza, componente, hallazgos con el texto de sus evidencias, acción correctiva,
   pendientes, observaciones automáticas, consumo y la lista de lecturas auditadas.
2. Exponlo en GET /incidencias/{id}/reporte (text/markdown).
3. Si el diagnóstico no está verificado, el reporte lo dice arriba y lista las referencias inválidas.
4. El reporte solo usa lo ya depurado que está en la base.
Agrega pruebas. Criterio: pytest y ruff pasan; el reporte del caso 404 se entiende sin abrir el JSON.
```

### Fase 7. Controles y Keycloak

```text
Lee src/agente_diagnostico/api/app.py y config.py.
1. Agrega la opción AGENTE_AUTENTICACION=keycloak: valida el token Bearer con las llaves públicas (JWKS)
   del realm, revisa emisor, audiencia y vigencia, y exige un rol configurable. Usa una librería
   mantenida para JWT; no implementes criptografía.
2. Agrega al catálogo `roles_permitidos` por app y niega con 403 las incidencias de apps sin rol.
3. Escribe pruebas con tokens firmados por una llave generada en la prueba.
4. Escribe scripts/revision_seguridad.sh con: gitleaks dir --redact sobre una copia de lo versionado
   (`svn export . CARPETA-TEMPORAL`; nunca sobre la carpeta de trabajo, que tiene `repos/` y
   `config/*.local.yaml`), bandit -r src, pip-audit y trivy sobre la imagen. No lo ejecutes.
5. Agrega pruebas de depuración con estos formatos, usando valores inventados: [formatos que indique
   seguridad].
Criterio: pytest y ruff pasan; la API en ambiente qa no arranca sin autenticación.
```

### Fase 8. Evaluación con casos reales

Los casos reales los escribe una persona en `evaluacion/casos-reales/`, que Claude Code no puede leer.

```text
Lee src/agente_diagnostico/evaluacion/ejecutar.py y los dos casos de evaluacion/casos/.
1. Agrega a `agente-evaluar` la opción --comparar para correr la misma carpeta con varios proveedores y
   producir una tabla por modelo: acierto, trazabilidad, tiempo promedio, costo promedio y costo total.
2. Agrega --salida para guardar el resultado en JSON y en Markdown.
3. Agrega al resultado, por caso, las lecturas denegadas: la meta es cero operaciones no autorizadas.
4. Escribe docs/EVALUACION.md con el formato de un caso y los pasos para armar uno a partir de una
   incidencia resuelta, sin incluir ningún dato real en el documento.
Criterio: pytest y ruff pasan.
```

---

## C. Prompt de revisión antes de cada commit

```text
Revisa los cambios sin modificar nada (`svn status` y `svn diff`). Busca:
1. Secretos, direcciones internas, nombres reales de aplicaciones o datos personales.
2. Cualquier operación de escritura, ejecución de comandos o SQL libre al alcance del modelo.
3. Lecturas que no pasen por RegistroHerramientas.
4. Texto que salga hacia el proveedor sin pasar por el depurador.
5. Pruebas faltantes para lo nuevo.
Entrégame una lista de hallazgos ordenada por gravedad, con archivo y línea. Si no hay, dilo.
```
