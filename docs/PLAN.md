# Plan de construcción por fases

El plan sigue los 15 días hábiles de la sección 9 del documento y agrega una fase previa de accesos. Las
fases 1 a 5 ya tienen código funcionando con datos ficticios y el sincronizador de la fase 4 ya corrió con
el SVN real; lo que resta depende sobre todo de los accesos a QA y de la autorización para usar un proveedor
de IA.

Los prompts de cada fase están en [PROMPTS.md](PROMPTS.md). La arquitectura está en
[ARQUITECTURA.md](ARQUITECTURA.md).

## Estado por fase

| Fase | Días hábiles | Objetivo | Estado |
| --- | --- | --- | --- |
| 0. Preparación y accesos | Antes del día 1 | Laptop lista, accesos de solo lectura y autorizaciones | En curso: laptop, VPN y SVN listos; TI entregó parte de los accesos |
| 1. Base del agente | 1 a 2 | Inventario, catálogo de apps y esqueleto del servicio | Código hecho; el catálogo real está en curso |
| 2. API y conexión al modelo | 3 a 4 | API, motor y adaptador de proveedor | Código hecho con un proveedor; falta probar con modelo real y sumar el segundo |
| 3. Lector de logs de Kubernetes | 5 a 6 | Pods, logs y eventos de QA en solo lectura, y bitácoras del servidor de logs | Conectores de Kubernetes y de bitácoras escritos; falta probarlos en QA |
| 4. Buscador de código | 7 a 8 | Rutas, funciones y SQL del código desplegado | Analizador y sincronizador hechos; el sincronizador ya corrió con el SVN real; falta ligar la copia con la imagen desplegada |
| 5. Metadatos de Oracle | 9 a 10 | Verificar tablas y columnas | Conector y prueba de la cuenta escritos; falta probar en QA |
| 6. Correlación y reporte | 11 a 12 | Reporte legible y correlación entre apps | Reporte hecho; falta la correlación |
| 7. Controles y auditoría | 13 | Keycloak, revisión de seguridad y red | Parcial: auditoría, límites y una primera revisión con analizadores |
| 8. Evaluación | 14 a 15 | 10 a 20 incidencias reales y dos modelos | Mecanismo hecho; faltan los casos reales |
| 9. Después del piloto | — | Más apps, frontend y memoria por aplicación | Fuera del piloto |

Calendario de ejemplo: si el día 1 es el lunes 23 de noviembre de 2026, el día 15 es el viernes 11 de
diciembre de 2026. El día 1 solo puede empezar cuando la fase 0 esté completa.

## Qué ya funciona hoy

- 415 pruebas automáticas, sin red y con datos ficticios; en la laptop de desarrollo pasan 412 y se omiten
  3. Algunas se omiten según el equipo: la del SDK de anthropic si no está instalado, las de enlaces
  simbólicos a archivos si el sistema no los permite (las de carpetas usan uniones de Windows, que no piden
  privilegios), las del sincronizador si faltan svn o git (crean repositorios locales temporales), las del
  protocolo SFTP si falta paramiko y la de python-oracledb si no está instalado.
- `agente-sincronizar` copia el código de cada app desde svn o git, en solo lectura y sin los archivos de
  secretos que reconoce (`.env`, llaves, certificados, Secrets de Kubernetes…); una contraseña escrita dentro
  del código sí se copia. Además de las pruebas con repositorios locales temporales, una persona lo corrió el
  2 de diciembre con el SVN real para la app piloto, sin problemas.
- `agente-probar-oracle` y `agente-probar-bitacoras` están escritos y probados sin red (con un oracledb falso
  y un servidor SFTP en memoria); falta correrlos contra QA, y los corre una persona. No leen el contenido de
  la base ni de las bitácoras; el segundo sí lista la carpeta (nombres, tamaños y fechas, que son datos de
  QA).
- Se hizo una revisión completa del código el 25 de noviembre: 10 hallazgos corregidos, cada uno con su
  prueba (ver la bitácora). Esas correcciones vivían solo en la rama de GitHub y se integraron a esta línea
  el 10 de diciembre.
- La API arranca en una laptop y se prueba con Swagger.
- El modo sin IA recolecta evidencias, las depura, las audita y entrega señales como `ruta_no_existe`.
- Los dos casos de evaluación de ejemplo (ruta inexistente con 404 y columna inexistente con ORA-00904)
  cumplen las metas con el proveedor simulado.
- El analizador de código se probó en local contra once backends reales: indexó 627 rutas y resolvió los
  prefijos de 625. Ese código no está en este repositorio.

Lo que **no** se ha hecho: ninguna llamada a un modelo real, ninguna lectura del agente en Kubernetes, en
Oracle ni en el servidor de bitácoras de QA, y ningún despliegue en un clúster.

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

**Avance.** La laptop tiene 16 de las 17 herramientas, la VPN y el SVN funcionan, y el proyecto quedó
instalado y verificado. El 4 de diciembre TI entregó una cuenta de consulta para la base de Oracle de QA y
una cuenta para el servidor de bitácoras, e informó que la app piloto vive en un solo namespace. El 8 de
diciembre mandó la carpeta de las bitácoras y el nombre del namespace, que sugiere producción: hay que
confirmar que sea el de QA, porque el piloto no toca producción. También repitió cuentas de administración
de otras plataformas, que el agente no usa. Ese día, en una prueba de red sin iniciar sesión, la base de
Oracle de QA respondía por la VPN y el servidor de bitácoras no. Faltan probar la cuenta de Oracle (la
prueba la corre una persona con `agente-probar-oracle`) y confirmar que no pueda escribir, el kubeconfig de
solo lectura, la ruta de la VPN al servidor de bitácoras y la autorización por escrito del proveedor de IA.

## Fase 1. Base del agente (días 1 a 2)

**Objetivo.** Inventario y alcance: qué apps, namespaces, repositorios y esquemas entran al piloto.

**Software.** Python con uv, Git, VS Code, Claude Code.

**Hecho.** Estructura del proyecto, ajustes, catálogo de apps, modelos, base propia, API, depurador,
registro de herramientas, modo sin IA y pruebas. El comando `agente-catalogo` revisa el catálogo de
`AGENTE_CATALOGO_APPS` (o el de `--catalogo RUTA`): una fila por app y la lista de problemas (repositorio
que no existe en disco o no se puede consultar, backend sin `prefijo_api`, app sin namespace ni bitácoras). Termina en 0
sin problemas, en 1 con problemas y en 2 si el catálogo no carga. Con el catálogo real lo corre una
persona, no Claude Code, porque la salida lleva nombres internos.

**Falta.**
- Llenar `config/apps.local.yaml` con las apps piloto (en curso): namespace, selector de pods, bitácoras
  (carpeta y patrón), repositorio, prefijo de API, esquemas Oracle, configuraciones permitidas y apps
  relacionadas. TI ya dio el namespace (falta confirmar que sea el de QA) y la carpeta de las bitácoras.
- Anotar el responsable de cada servicio.

**Criterio de aceptación.** El catálogo real carga sin errores y `GET /salud` lista las apps piloto.

## Fase 2. API y conexión al modelo (días 3 a 4)

**Objetivo.** Que el motor converse con un modelo real y que se pueda cambiar de proveedor.

**Software.** Python con uv, Claude Code, Bruno o curl, la CLI de la nube si aplica.

**Hecho.** API, motor con límites, verificador de referencias, adaptador de Claude y proveedor simulado.

**Falta.**
- Primera corrida con un modelo real usando solo los casos ficticios: `agente-evaluar evaluacion/casos
  --proveedor anthropic`. No envía datos de la institución.
- Segundo adaptador, de OpenAI (el proveedor elegido), para comparar, como pide la sección 6.
- Registrar los tokens y el costo reales por diagnóstico y ajustar los precios configurados.

**Criterio de aceptación.** Los dos casos ficticios se diagnostican con dos proveedores distintos y el
consumo queda registrado.

**Dependencia.** Credenciales y autorización del proveedor.

## Fase 3. Lector de logs de Kubernetes (días 5 a 6)

**Objetivo.** Leer pods, logs y eventos reales de QA.

**Software.** kubectl, k9s y stern, VPN, Helm o Kustomize.

**Hecho.** Conector con el cliente oficial, herramienta `obtener_logs` con filtro y contexto, conector
simulado y manifiestos de RBAC de solo lectura. Para los logs que viven fuera de Kubernetes, en el servidor de
bitácoras: conector por SFTP de solo lectura (sección `bitacoras` del catálogo), su conector simulado y
`agente-probar-bitacoras`, que prueba la cuenta y registra la llave del servidor.

**Falta.**
- Recibir el kubeconfig de solo lectura (o la dirección de la consola de QA) y la confirmación de que el
  namespace que mandó TI es el de QA.
- Aplicar el RBAC y comprobarlo con `kubectl auth can-i`.
- Probar el conector desde la laptop con `AGENTE_CONECTOR_KUBERNETES=real` y el kubeconfig de solo lectura.
- Ajustar selectores y contenedores por app.
- Servidor de bitácoras: que la VPN llegue a él (el 8 de diciembre seguía sin responder); correr
  `agente-probar-bitacoras` con la carpeta que mandó TI; llenar `carpeta` (su ruta real, la que muestra ese
  comando) y `patron` de cada app en el catálogo real.
  Más adelante, sin que detenga lo demás: pedir a TI que la cuenta quede confinada a la carpeta de bitácoras
  y en solo lectura (`ChrootDirectory` con `internal-sftp -R`), porque el agente por sí solo no puede
  impedir del todo que un enlace puesto en el servidor lo lleve a otro archivo.

**Criterio de aceptación.** En modo sin IA, una incidencia real devuelve evidencias de logs depuradas, y
la auditoría muestra cada lectura.

## Fase 4. Buscador de código (días 7 a 8)

**Objetivo.** Analizar el código de la versión realmente desplegada.

**Software.** Git, Subversion, ripgrep, Node.js solo si hay que compilar un frontend.

**Hecho.** Tabla de rutas FastAPI con prefijos resueltos, `buscar_endpoint`, `localizar_funcion` para
Python y TypeScript, y además:

- **`agente-sincronizar`** (`sincronizador.py`, fuera de `conectores/` porque escribe y corre svn y git; ni su
  módulo, ni su versión compilada, ni su comando van en la imagen del servicio). Para cada app con
  `origen_codigo` en el catálogo (`tipo` svn o git, `url`, `revision`, `ruta` y `excluir`) deja en su carpeta
  `repositorio` una copia de solo lectura: `svn export` de la subcarpeta `ruta`, con fines de línea LF en
  cualquier sistema, o `git clone --depth 1` sin la carpeta `.git` (en git, `revision: HEAD` es la rama por
  omisión). Lo que se trae completo va a la carpeta temporal del sistema; junto al destino solo queda la copia
  filtrada, que reemplaza a la anterior al final, así que una falla deja la anterior intacta. Solo reemplaza una
  carpeta vacía o una que dejó él mismo (su `.revision` lleva su marca), nunca una ajena ni una copia de
  trabajo; rechaza carpetas compartidas o anidadas entre apps, un destino dentro de una copia de trabajo de git
  o svn que no esté en `repos/` de su raíz y uno que git no ignore; avisa de los restos de una corrida
  interrumpida. Siempre excluye `.env` y sus variantes (`.env.*`, `.env-*`, `.env_*`, `.envrc`, `*.env`),
  llaves, certificados y almacenes de llaves (`*.pem`, `*.key`, `*.p12`, `*.pfx`, `*.jks`, `*.keystore`,
  `*.ppk`, `id_rsa`…), wallets de Oracle (`*.sso`), bóvedas de KeePass, `.npmrc`, `.pypirc`, `.netrc` y los
  manifiestos y plantillas de Kubernetes con `kind: Secret` o con el `secretGenerator` de kustomize (también en
  UTF-16 o UTF-32 aunque svn o git hayan convertido sus fines de línea, con `!!str`, con el valor en otra línea
  o con etiquetas que PyYAML no sabe construir), además de los patrones de `excluir`; no copia ni sigue enlaces
  simbólicos ni uniones de Windows. Lo que no puede leer (una ruta demasiado larga en Windows, un permiso)
  detiene la copia de esa app en lugar de dejarla incompleta. Usa las credenciales que ya guardan svn (su
  caché) y git (el credential helper), siempre sin preguntar: nunca van en el catálogo ni en la línea de
  comandos, y los subprocesos se llaman sin shell y sin las variables que apuntarían git a otro repositorio.
  Junto a la copia deja `.revision` con tipo, url, ruta, la revisión real (`last-changed-revision` en svn, el
  commit en git), la exportada, la fecha y `verificado_contra_imagen: no`. Imprime por app la revisión y
  cuántos archivos copió y excluyó; un error inesperado en una app no detiene a las demás. Acepta
  `--app NOMBRE` y termina en 0, 1 o 2 como `agente-catalogo`; también en 1 si no pudo borrar una carpeta
  temporal. El servicio del agente nunca lo importa ni lo ejecuta y no es una herramienta del modelo.
- **`revision_por_imagen`** en el catálogo (etiqueta de imagen → número de svn o commit de git; el catálogo
  rechaza ramas, etiquetas y `HEAD`). `obtener_logs` compara la imagen del contenedor de la app en cada pod
  con el `.revision` de la copia y emite `codigo_corresponde_al_desplegado`, `codigo_distinto_al_desplegado`
  o `codigo_sin_verificar_contra_imagen`; la explicación va en la evidencia del pod, para que el modelo la
  pueda citar. En svn la copia vale para cualquier revisión entre la última que cambió la carpeta y la
  exportada; en git con `ruta`, un commit distinto queda sin verificar. Si la copia no viene del
  `origen_codigo` del catálogo (otro tipo, otra `url` u otra `ruta`, por ejemplo al cambiar de rama sin volver
  a sincronizar), tampoco se compara: la misma revisión de otra rama es otro código. Sin el mapa no compara
  nada.
- **Llamadas HTTP del frontend.** `localizar_funcion` con `llamadas_http=true` lista las llamadas
  (`this.http.get`, `fetch`, `axios`, `$.ajax`…) con la dirección que arman, resuelta con las constantes y
  los campos del mismo archivo, y la ruta para verificarla con `buscar_endpoint`. Con `contiene` se busca
  también por la dirección que falla, con sus valores concretos; van primero las que coinciden en más tramos
  y una llamada sin ningún tramo conocido (`${this.url}/${id}`) no cuenta. Revisa también `.tsx`, `.jsx` y
  el `<script>` de los componentes `.vue`. Si las opciones de `fetch`, `axios` o `$.ajax` vienen en una
  variable que no se puede leer en el archivo, el método queda como desconocido en lugar de suponer GET.
- Probado con repositorios svn y git locales y temporales (`file:///`). El 2 de diciembre una persona lo
  corrió con el catálogo real y el SVN institucional: copió el backend y el worker de la app piloto sin
  problemas.

**Falta.**
- Llenar `revision_por_imagen` de la app piloto con la etiqueta de la imagen de QA y la revisión con que se
  construyó (requiere el kubeconfig).
- Decidir cada cuándo se sincroniza y cómo llega la copia al clúster (decisión 4).
- Construir la imagen del servicio y correr las pruebas dentro de ella.

**Criterio de aceptación.** Para una incidencia real con URL, el agente dice si la ruta existe y en qué
archivo y línea, sobre el código de la versión desplegada.

## Fase 5. Metadatos de Oracle (días 9 a 10)

**Objetivo.** Contrastar el SQL del código con el diccionario de datos.

**Software.** SQL Developer o SQLcl, VPN.

**Hecho.** Conector con consultas fijas y variables de enlace, `verificar_columna` con sugerencia de
columnas parecidas, conector simulado y `agente-probar-oracle`, que prueba la cuenta sin leer datos.

**Falta.**
- Correr `agente-probar-oracle` con la cuenta que entregó TI (el 8 de diciembre la base de QA respondía por
  la VPN).
- Probar el conector real con `AGENTE_CONECTOR_ORACLE=real`. En modo sin IA la recolección inicial no llama a
  `verificar_columna`, así que esta prueba espera la autorización del proveedor (decisión 1) o un comando
  determinista que llame a `verificar_columna` a través de `RegistroHerramientas`.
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

**Hecho.** Auditoría de lecturas, límites, depuración, pruebas de ámbito y de inyección de instrucciones, y
una primera revisión del código con analizadores de seguridad (1 de diciembre). Las reglas de Claude Code
(`CLAUDE.md`) piden revisar con gitleaks lo que se va a subir antes de cada subida al SVN.

**Falta.**
- Autenticación con Keycloak y roles por aplicación.
- Revisión del depurador con logs reales, junto con seguridad.
- Volver a correr los analizadores sobre el código (desde el 1 de diciembre entraron el sincronizador, el
  lector de bitácoras y paramiko) y correrlos sobre la imagen, cuando se construya.
- Repetir la revisión independiente de las correcciones del 4 de diciembre (lector de bitácoras y
  `agente-probar-oracle`): la del 6 de diciembre quedó incompleta.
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
| 1. Autorización para usar un modelo externo | Fases 2 y 8 con modelo real, y la prueba del conector real de Oracle (fase 5) | Modo sin IA y casos ficticios |
| 2. API directa o nube institucional | El adaptador y la CLI de nube | El adaptador ya prevé las cuatro plataformas de Claude |
| 3. Salida HTTPS desde QA | El despliegue con IA | El despliegue arranca en modo sin IA |
| 4. Repositorios alineados con lo desplegado | Fase 4 | `agente-sincronizar` y `revision_por_imagen`; sin el mapa, el código queda sin verificar contra la imagen |
| 5. Responsable de seguridad y criterios | Fase 7 | Lista de controles en ARQUITECTURA.md |
| 6. Primer incidente de prueba | Fase 5 | Caso ficticio equivalente en `evaluacion/casos/` |
