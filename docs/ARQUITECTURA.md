# Arquitectura del agente de diagnóstico

El agente recibe una incidencia, reúne evidencias en QA con herramientas de solo lectura y entrega un
diagnóstico fundamentado: causa probable, evidencias, componente y acción correctiva propuesta. No corrige
nada. Este documento explica cómo está construido, qué mejora sobre la propuesta inicial y qué falta.

Las secciones citadas (por ejemplo «sección 4») son las del documento «Propuesta inicial para el análisis
de un agente de diagnóstico de incidencias».

## 1. Diagrama de componentes

```mermaid
flowchart TB
    U["Equipo de soporte"] -->|"registra la incidencia"| API

    subgraph AG["Agente (servicio en Kubernetes de QA)"]
        API["API de diagnóstico (a)"] --> M["Motor del agente (b)"]
        M --> RI["Recolección inicial"]
        M --> VER["Verificador de referencias"]
        M <--> AD["Adaptador de proveedor"]
        RI --> REG["Registro de herramientas"]
        M --> REG
        REG --> POL{"Ámbito y límites"}
        POL --> CK["Conector Kubernetes (c)"]
        POL --> CB["Conector de bitácoras (c)"]
        POL --> CR["Analizador de repositorios (d)"]
        POL --> CO["Conector Oracle (e)"]
        POL --> CC["Configuraciones (f)"]
        REG --> DEP["Depurador y reductor (g)"]
        DEP --> BD[("Base propia (h): evidencias, auditoría y consumo")]
    end

    AD -->|"HTTPS de salida: solo fragmentos depurados"| PROV["Proveedor de IA externo"]
    CK -.->|"solo lectura"| K8S[("Pods, logs y eventos")]
    CB -.->|"solo lectura por SFTP"| BIT[("Servidor de bitácoras")]
    CR -.->|"solo lectura"| REPO[("Código desplegado")]
    CO -.->|"solo metadatos"| ORA[("Oracle")]
    CC -.->|"solo lo permitido"| CFG[("Nginx y Keycloak")]
```

El proveedor de IA nunca entra a QA. Solo el agente consulta, siempre a través del registro de herramientas.

## 2. Flujo de un diagnóstico

```mermaid
sequenceDiagram
    participant U as Usuario
    participant A as API
    participant M as Motor
    participant H as Herramientas
    participant Q as QA
    participant P as Proveedor de IA

    U->>A: POST /incidencias
    A->>M: registra y depura la incidencia
    M->>H: recolección inicial (consultas fijas)
    H->>Q: lecturas acotadas
    Q-->>H: datos
    H-->>M: evidencias depuradas con id (EV-0001)
    alt modo sin IA
        M-->>U: evidencias y señales, sin llamar a ningún modelo
    else con proveedor autorizado
        loop hasta entregar o agotar los límites
            M->>P: instrucciones y evidencias
            P-->>M: pide una herramienta o entrega el diagnóstico
            M->>H: valida ámbito y argumentos, ejecuta y audita
        end
        M->>M: verifica que cada hallazgo cite evidencias reales
        M-->>U: diagnóstico con referencias
    end
```

## 3. Cómo se cubre cada requisito del documento

| Requisito | Cómo se cubre | Código | Estado |
| --- | --- | --- | --- |
| Sección 2: solo QA y solo lectura | Los conectores no tienen operaciones de escritura ni de ejecución; una prueba lo comprueba | `conectores/` | Hecho |
| Sección 3: servicio en Python y FastAPI, probado con Swagger | API con `/docs`; sin frontend | `api/app.py` | Hecho |
| Sección 3: identificar la aplicación y el ámbito permitido | Catálogo de apps; cada consulta se valida contra el ámbito | `catalogo.py`, `herramientas/registro.py` | Hecho |
| Sección 3: filtro que elimina secretos y reduce contenido | Depurador por reglas y reductor con límite de bytes | `seguridad/depurador.py` | Hecho |
| Sección 3: el servicio valida cada solicitud del modelo | Validación de herramienta, argumentos, ámbito y límites | `herramientas/registro.py` | Hecho |
| Sección 3: diagnóstico con referencias verificables | Evidencias con id y verificador de referencias | `motor/agente.py` | Hecho |
| 4 (a) API de diagnóstico | Registrar, consultar, evidencias, auditoría, consumo y retroalimentación | `api/app.py` | Hecho |
| 4 (b) Motor: instrucciones, herramientas, límites y consumo | Ciclo con límites de ciclos, consultas, tokens, tiempo, volumen y gasto | `motor/` | Hecho |
| 4 (c) Conector Kubernetes | Pods, logs, eventos y ConfigMaps con el cliente oficial; los logs que viven fuera de Kubernetes, en archivos del servidor de bitácoras, por SFTP de solo lectura | `conectores/kubernetes_real.py`, `conectores/bitacoras_sftp.py` | Escritos; falta probar en QA |
| 4 (d) Analizador de repositorios | Tabla de rutas FastAPI con prefijos, funciones, SQL y llamadas HTTP del frontend; copia del código con `agente-sincronizar`, un comando aparte que no es un conector | `conectores/repositorio.py`, `sincronizador.py` | Hecho; ya corrió con el SVN real; falta ligarlo con la imagen desplegada (`revision_por_imagen`) |
| 4 (e) Conector Oracle | Solo `ALL_TAB_COLUMNS`, `ALL_SYNONYMS` y `ALL_OBJECTS`, con variables de enlace; sigue sinónimos | `conectores/oracle_real.py` | Escrito y probado con un controlador falso; falta probar en QA |
| 4 (f) Configuraciones de Nginx y Keycloak | ConfigMaps permitidos por catálogo | `herramientas/datos.py` | Nginx hecho; Keycloak pendiente (fase 7) |
| 4 (g) Seguridad y control de privilegios | Ámbito, depuración, límites y auditoría en un solo punto | `herramientas/registro.py` | Hecho |
| 4 (h) Historial, evidencias, auditoría y consumo | Base propia con seis tablas | `almacenamiento/` | Hecho |
| Sección 4: herramientas acotadas, sin terminal ni SQL libre | Cinco herramientas: `obtener_logs`, `buscar_endpoint`, `localizar_funcion`, `verificar_columna`, `consultar_configuracion` | `herramientas/` | Hecho |
| Sección 5: límites de tiempo, volumen y gasto | Por diagnóstico y por mes, configurables | `motor/presupuesto.py`, `config.py` | Hecho |
| Sección 6: adaptador de proveedor | Interfaz neutral; adaptadores de Claude y simulado | `proveedores/` | Un proveedor real; el segundo, en fase 2 |
| Sección 8: los datos inspeccionados no dan instrucciones | Evidencias etiquetadas como datos; el modelo no tiene herramientas de escritura | `motor/instrucciones.py`, `herramientas/registro.py` | Hecho |
| Sección 8: toda lectura controlada y auditada | Una fila de auditoría por intento, permitido o denegado | `almacenamiento/` | Hecho |
| Sección 9: evaluación con incidencias conocidas | Casos en YAML y metas de 80 % y 100 % | `evaluacion/` | Hecho con 2 casos ficticios; faltan los reales |
| Sección 3: autenticación con Keycloak | Hoy, clave de API; Keycloak en la fase 7 | `api/app.py` | Pendiente |

## 4. Mejoras sobre la propuesta inicial

1. **Modo sin IA.** Con `AGENTE_PROVEEDOR=ninguno` el agente recolecta evidencias y señales sin llamar a
   ningún modelo. Permite probar todos los conectores en QA antes de tener la autorización para usar un
   proveedor externo: nada sale de la institución.
2. **Recolección inicial determinista.** Antes de llamar al modelo, el motor hace hasta cinco consultas
   fijas según los datos de la incidencia (la ruta, el código ORA, los logs). Ahorra ciclos y costo, y da
   la misma base de evidencia en cada corrida.
3. **Evidencias con identificador y verificador.** Cada fragmento recibe un id (`EV-0001`). El modelo debe
   citarlos y el motor rechaza las referencias que no existen; le da una oportunidad de corregir. Así se
   mide la meta de 100 % de referencias trazables.
4. **Señales deterministas.** Las herramientas devuelven hechos comprobados por código, como
   `ruta_no_existe` o `columna_no_existe`. Sirven sin IA y se pueden exigir en la evaluación.
5. **Diagnóstico de rutas más fino.** `buscar_endpoint` distingue cuatro casos: la ruta no existe, existe
   con otro método, le falta un tramo al final o le falta un tramo intermedio. Salió de un caso real en el
   que un frontend llamaba a una dirección incompleta.
6. **Versión desplegada a la vista.** Cada evidencia de logs incluye la imagen del pod. Un caso real mostró
   que el código analizado puede no ser el desplegado. Con `revision_por_imagen` en el catálogo,
   `obtener_logs` compara la imagen del contenedor de la app (la de `contenedor`, no la de un sidecar) con la
   revisión de la copia del código (su `.revision`) y emite `codigo_distinto_al_desplegado` solo cuando está
   seguro: lo que no se puede comparar (un número de svn contra un commit, o en git con `ruta` un commit de
   todo el repositorio que pudo cambiar solo otras carpetas) queda `codigo_sin_verificar_contra_imagen`. Lo
   mismo si la copia no viene del `origen_codigo` del catálogo (otro tipo, otra `url` u otra `ruta`, como
   al cambiar de rama sin volver a sincronizar): la misma revisión de otra rama es otro código. El
   catálogo rechaza ramas, etiquetas y `HEAD` en el mapa. Si alguien vuelve a sincronizar con el servicio
   arriba, el analizador se crea de nuevo: la señal y el índice de rutas siempre son de la misma copia. Sin
   el mapa, el agente lo anota en «pendientes».
7. **Depurar antes de guardar, no solo antes de enviar.** La incidencia, las evidencias y los argumentos de
   auditoría se guardan ya depurados. La base del agente no acumula secretos ni datos personales.
8. **Aplicaciones relacionadas.** El ámbito de una incidencia incluye las apps que el catálogo declara
   relacionadas, por ejemplo un portal y el servicio que consume. Los errores entre frontend y backend
   necesitan ver los dos lados.
9. **Límites en seis dimensiones.** Ciclos, consultas, tokens, tiempo, volumen de evidencia y gasto por
   diagnóstico, más un presupuesto mensual. En el último ciclo el motor avisa al modelo para que entregue.
10. **Defensa ante instrucciones dentro de los datos.** Los fragmentos viajan en etiquetas `<evidencia>`
    declaradas como datos; una etiqueta falsa dentro del contenido, en mayúsculas o minúsculas, se
    neutraliza. Aunque un log lograra engañar al modelo, no hay herramientas de escritura que pueda usar.
11. **Sesiones por proveedor.** Cada adaptador guarda el historial en el formato nativo de su API. El motor
    no conoce ese formato, así que cambiar de proveedor no toca el motor ni las herramientas.
12. **Proveedor simulado.** Sigue un guion. Permite pruebas automáticas y evaluación sin costo y sin red.
13. **Retroalimentación.** Quien revisa el diagnóstico marca si fue correcto. Es la base para medir el
    acierto real y mejorar instrucciones y herramientas.
14. **Claude Code con límites.** `.claude/settings.json` le impide leer la configuración real, los
    repositorios de las apps y los casos reales.
15. **Logs fuera de Kubernetes.** Si una app deja sus logs en el servidor de bitácoras, el catálogo declara
    su carpeta y un patrón de archivos (`bitacoras`). `obtener_logs` lee por SFTP las tres más recientes,
    desde el final y con el mismo filtro y contexto que los pods. Es la fuente por omisión de una app sin
    namespace; con namespace, el modelo la pide con `fuente: bitacoras` cuando necesita más historia.
16. **Comandos para probar los accesos.** `agente-probar-oracle` entra a la base sin leer datos y
    `agente-probar-bitacoras` registra la llave del servidor tras confirmar su huella. Los corre una
    persona, piden la contraseña sin mostrarla e imprimen las líneas de `.env` sin ella.

## 5. Controles de seguridad

| Riesgo | Control | Dónde |
| --- | --- | --- |
| El agente modifica algo | No existen operaciones de escritura en conectores ni herramientas; RBAC de solo lectura | `conectores/`, `despliegue/k8s/01-rbac-lectura.yaml` |
| El servicio ejecuta comandos | `agente-sincronizar`, lo único que escribe y corre svn y git, vive fuera de `conectores/` y no va en la imagen, ni compilado; una prueba revisa que el código del servicio no importe `subprocess` ni el sincronizador ni llame a `os.system`, `os.popen` o los subprocesos de asyncio, tampoco dentro de una función, con un alias de `os`, con `from os import` o con `getattr`; otra revisa que el `Dockerfile` y `.dockerignore` dejen fuera el módulo, su `__pycache__` y el código fuente | `sincronizador.py`, `Dockerfile`, `.dockerignore`, `tests/test_sincronizador.py` |
| El conector de bitácoras ejecuta algo en el servidor | Solo usa el subsistema SFTP: lista y abre archivos en modo lectura; nunca `exec_command`, `invoke_shell` ni `get_pty`, y la misma prueba de comandos lo revisa | `conectores/bitacoras.py`, `conectores/bitacoras_sftp.py`, `tests/test_sincronizador.py` |
| Lectura fuera de la carpeta de bitácoras | Carpeta absoluta y patrón validados en el catálogo y otra vez en la sesión. La carpeta tiene que ser su ruta real, sin enlaces; el recorrido va tramo por tramo y salta los enlaces del listado; antes de listar una subcarpeta o de abrir un archivo, lstat revisa que cada tramo siga siendo carpeta o archivo regular, y lo abierto tiene que coincidir en tipo, permisos, dueño y grupo. Solo se leen archivos que la misma consulta listó; topes de entradas (el listado se deja de leer al pasarlo), subcarpetas, archivos y bytes. Es de mejor esfuerzo: SFTP no abre sin seguir enlaces, y la protección completa es que TI confine la cuenta (sección 8) | `catalogo.py`, `conectores/bitacoras.py`, `conectores/bitacoras_sftp.py` |
| Nombres de archivos que imitan instrucciones o etiquetas | Los nombres de bitácoras con espacios, comillas, «<», «>», «\\», acento grave o caracteres ilegibles no se listan; en las notas van entre «»; en el atributo `origen` de la evidencia se escapan comillas, «<» y «>» | `conectores/bitacoras.py`, `herramientas/logs.py`, `herramientas/registro.py` |
| El servidor de bitácoras no responde | Tiempo de espera al conectar, al abrir el canal SFTP (un vigía cierra la conexión si tarda) y en cada lectura; keepalive para detectar una conexión muerta | `conectores/bitacoras_sftp.py` |
| Suplantación del servidor de bitácoras | La llave del servidor se compara con un archivo propio de llaves conocidas, fuera del proyecto; sin agente de SSH ni llaves del equipo. Si el servidor no está registrado o su llave cambió, no se conecta ni envía la contraseña. La llave se registra con `agente-probar-bitacoras` después de que una persona confirma su huella | `conectores/bitacoras_sftp.py`, `probar_bitacoras.py` |
| El modelo pide algo fuera de alcance | Lista cerrada de herramientas, validación de argumentos y de ámbito | `herramientas/registro.py` |
| SQL arbitrario | No hay herramienta de SQL; identificadores validados y variables de enlace | `herramientas/datos.py`, `conectores/oracle_real.py` |
| Salida de secretos o datos personales | Depuración antes de guardar y de enviar: tokens, contraseñas, llaves, RFC, CURP, correos, IP y hosts internos | `seguridad/depurador.py` |
| Instrucciones ocultas en logs o archivos | Evidencia etiquetada como dato; reglas en las instrucciones; sin herramientas de escritura | `motor/instrucciones.py` |
| Lectura de archivos fuera del repositorio | El analizador y el sincronizador solo recorren su raíz y no siguen enlaces simbólicos ni uniones de Windows | `conectores/repositorio.py`, `sincronizador.py` |
| Secretos en la copia del código | Solo la subcarpeta del código; siempre se excluyen `.env` y sus variantes (también `*.env`), llaves y almacenes de llaves, wallets de Oracle, archivos de credenciales y manifiestos o plantillas con `kind: Secret` o con el `secretGenerator` de kustomize (en UTF-8, UTF-16 o UTF-32, aunque svn o git hayan convertido sus fines de línea; un manifiesto de más de 2 MB que menciona `Secret`, aunque sea en un comentario, o que lleva una etiqueta que puede valer `!!binary`, tampoco se copia porque no se revisa); archivos de solo lectura. El clon completo va a la carpeta temporal del sistema, nunca junto a las copias; si no se puede borrar, la corrida termina con problemas | `sincronizador.py` |
| Código de las apps en un repositorio público o al alcance de Claude Code | `repos/` se ignora a cualquier nivel; dentro de una copia de trabajo de git o svn, el sincronizador solo copia en `repos/` de su raíz (la carpeta que Claude Code tiene negada) y, con git, solo si git la ignora; no reemplaza una carpeta ajena ni una copia de trabajo y rechaza carpetas compartidas o anidadas entre apps | `.gitignore`, `.claude/settings.json`, `sincronizador.py` |
| Credenciales de svn o git | Nunca en el catálogo ni en la línea de comandos; modo no interactivo; sin las variables que apuntarían git a otro repositorio ni las del agente; servidores y usuarios que empiezan con «-» rechazados | `sincronizador.py`, `catalogo.py` |
| Gasto sin control | Límites por diagnóstico y por mes; consumo registrado por llamada | `motor/presupuesto.py` |
| Diagnóstico sin sustento | Verificador de referencias; estado «no verificado» visible | `motor/agente.py` |
| Acceso a la API | Clave de API hoy; Keycloak en la fase 7; QA no arranca sin autenticación | `api/app.py` |
| Falta de rastro | Auditoría de cada lectura, permitida o denegada, con argumentos depurados | `almacenamiento/` |

La depuración automática reduce el riesgo, pero no sustituye la clasificación institucional de los datos
ni la autorización para enviar información a un proveedor externo (sección 8).

## 6. Modelo de datos

Todas las tablas viven en una base o esquema exclusivo del agente y llevan el prefijo `agente_`.

| Tabla | Contenido |
| --- | --- |
| `agente_incidencias` | La incidencia ya depurada y su estado |
| `agente_evidencias` | Fragmentos depurados y reducidos, con id citable, origen y conteo de datos eliminados |
| `agente_auditoria` | Cada intento de lectura: herramienta, argumentos, permitido o no, evidencias, duración |
| `agente_consumo` | Tokens y costo de cada llamada al modelo |
| `agente_diagnosticos` | El resultado: diagnóstico, verificación, observaciones y consumo |
| `agente_retroalimentacion` | La opinión de quien revisó el diagnóstico |

Estados de una incidencia: `recibida`, `en_proceso`, `evidencias_recolectadas` (modo sin IA),
`diagnosticada`, `sin_diagnostico`, `limite_alcanzado`, `rechazada` y `error`.

## 7. Decisiones de diseño

- **Ciclo propio en lugar de un marco de agentes.** El documento pide herramientas acotadas, límites y
  auditoría. Un ciclo propio, en un solo archivo, es más fácil de revisar por seguridad que un marco completo.
- **Sin Claude Agent SDK en el agente.** Ese SDK trae terminal y edición de archivos, y ata el agente a un
  proveedor. El documento descarta la terminal y pide poder cambiar de modelo.
- **La entrega es una herramienta.** El modelo termina llamando a `entregar_diagnostico`. No se fuerza la
  elección de herramienta, porque los modelos actuales lo rechazan: se pide en las instrucciones y el motor
  lo recuerda una vez.
- **Análisis de código sin ejecutarlo.** El analizador lee el árbol sintáctico de Python y patrones de
  TypeScript. No importa ni corre código de las aplicaciones.
- **Texto JSON en lugar de columnas JSON.** Las mismas tablas funcionan en SQLite, PostgreSQL y Oracle.
- **Depuración por reglas.** Es predecible y auditable. Una librería de detección de datos personales se
  puede sumar después como una regla más.

## 8. Lo que falta y riesgos conocidos

- **Conectores reales sin probar.** Los de Kubernetes, Oracle y bitácoras siguen la API de sus librerías,
  pero no se han ejecutado contra QA. Es lo primero que hay que validar con accesos. El 8 de diciembre la
  base de QA respondía por la VPN y el servidor de bitácoras no.
- **Bitácoras.** No dicen qué imagen corría, así que con ellas no se compara la versión del código. El filtro
  de minutos descarta archivos por su fecha de modificación, no líneas. Los archivos comprimidos no se leen.
  Una carpeta con más de 20 000 entradas se rechaza: hay que apuntar a una subcarpeta o usar un patrón con
  subcarpetas. El contenido se lee como UTF-8 o, si no lo es, como Windows-1252.
- **Enlaces en el servidor de bitácoras.** SFTP (versión 3) no permite abrir sin seguir enlaces: entre la
  revisión con lstat y la apertura queda una ventana. Alguien que pueda escribir en la carpeta de bitácoras
  podría cambiar un archivo por un enlace a otro del mismo dueño, grupo y permisos, y el agente lo leería
  (depurado, como cualquier bitácora). La protección completa está en el servidor: pedir a TI que la cuenta
  del agente quede confinada a la carpeta de bitácoras (`ChrootDirectory`) y en solo lectura
  (`ForceCommand internal-sftp -R`).
- **Un solo proveedor real.** Solo está el adaptador de Claude, probado con el SDK real sobre un transporte
  simulado, sin llamadas reales. El documento pide comparar al menos dos proveedores.
- **Plataformas de nube.** Bedrock, Vertex y Foundry están previstos en el adaptador, pero sin probar.
- **Sincronización del código.** `agente-sincronizar` está probado con repositorios locales y una
  persona lo corrió el 2 de diciembre con el SVN institucional para la app piloto; falta llenar
  `revision_por_imagen`. En git con `ruta`, `.revision` guarda el commit de
  todo el repositorio: si difiere del de la imagen, la señal queda «sin verificar» hasta sincronizar con ese
  commit. Dentro de una copia de trabajo de git o svn las copias solo van en `repos/` de su raíz; el
  sincronizador revisa que git ignore el destino, pero no revisa `svn:ignore` (en este proyecto `repos` está
  en `svn:ignore` y en `svn:global-ignores`). Si el proyecto no es una copia de trabajo, no hay raíz con qué
  comparar: una copia en otra carpeta del proyecto, como `config/repos`, quedaría al alcance de Claude Code,
  porque `.claude/settings.json` solo niega `./repos/**`. Los archivos que un `secretGenerator` de kustomize
  nombra en `envs` o `files` se copian si no están en la lista base (como `*.env` o `*.key`) ni en `excluir`.
  La dirección de una llamada HTTP del frontend se arma solo con lo que hay en el mismo archivo: lo que viene
  de `environment` queda sin resolver.
- **Autenticación.** Falta Keycloak; hoy la API usa una clave compartida.
- **Trabajo en segundo plano.** Los diagnósticos corren dentro del mismo proceso de la API. Para el piloto
  basta; con más carga conviene una cola.
- **Analizador.** Reconoce FastAPI y, por patrones, TypeScript. Las rutas armadas dinámicamente quedan
  marcadas como tales.
- **Depurador.** Las reglas son conservadoras, pero un formato nuevo de secreto puede escapar. Hay que
  revisarlas con seguridad usando logs reales antes de activar un proveedor.
- **Reporte para personas.** El diagnóstico sale en JSON; falta el reporte legible (fase 6).
