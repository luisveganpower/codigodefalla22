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
        POL --> CR["Analizador de repositorios (d)"]
        POL --> CO["Conector Oracle (e)"]
        POL --> CC["Configuraciones (f)"]
        REG --> DEP["Depurador y reductor (g)"]
        DEP --> BD[("Base propia (h): evidencias, auditoría y consumo")]
    end

    AD -->|"HTTPS de salida: solo fragmentos depurados"| PROV["Proveedor de IA externo"]
    CK -.->|"solo lectura"| K8S[("Pods, logs y eventos")]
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
| 4 (c) Conector Kubernetes | Pods, logs, eventos y ConfigMaps con el cliente oficial | `conectores/kubernetes_real.py` | Escrito; falta probar en QA |
| 4 (d) Analizador de repositorios | Tabla de rutas FastAPI con prefijos, funciones y SQL en Python y TypeScript | `conectores/repositorio.py` | Hecho; falta la sincronización del código |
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
   que el código analizado puede no ser el desplegado; el agente lo anota en «pendientes». Resolver la
   versión de forma automática queda para la fase 4.
7. **Depurar antes de guardar, no solo antes de enviar.** La incidencia, las evidencias y los argumentos de
   auditoría se guardan ya depurados. La base del agente no acumula secretos ni datos personales.
8. **Aplicaciones relacionadas.** El ámbito de una incidencia incluye las apps que el catálogo declara
   relacionadas, por ejemplo un portal y el servicio que consume. Los errores entre frontend y backend
   necesitan ver los dos lados.
9. **Límites en seis dimensiones.** Ciclos, consultas, tokens, tiempo, volumen de evidencia y gasto por
   diagnóstico, más un presupuesto mensual. En el último ciclo el motor avisa al modelo para que entregue.
10. **Defensa ante instrucciones dentro de los datos.** Los fragmentos viajan en etiquetas `<evidencia>`
    declaradas como datos; un cierre de etiqueta falso se neutraliza. Aunque un log lograra engañar al
    modelo, no hay herramientas de escritura que pueda usar.
11. **Sesiones por proveedor.** Cada adaptador guarda el historial en el formato nativo de su API. El motor
    no conoce ese formato, así que cambiar de proveedor no toca el motor ni las herramientas.
12. **Proveedor simulado.** Sigue un guion. Permite pruebas automáticas y evaluación sin costo y sin red.
13. **Retroalimentación.** Quien revisa el diagnóstico marca si fue correcto. Es la base para medir el
    acierto real y mejorar instrucciones y herramientas.
14. **Claude Code con límites.** `.claude/settings.json` le impide leer la configuración real, los
    repositorios de las apps y los casos reales.

## 5. Controles de seguridad

| Riesgo | Control | Dónde |
| --- | --- | --- |
| El agente modifica algo | No existen operaciones de escritura en conectores ni herramientas; RBAC de solo lectura | `conectores/`, `despliegue/k8s/01-rbac-lectura.yaml` |
| El modelo pide algo fuera de alcance | Lista cerrada de herramientas, validación de argumentos y de ámbito | `herramientas/registro.py` |
| SQL arbitrario | No hay herramienta de SQL; identificadores validados y variables de enlace | `herramientas/datos.py`, `conectores/oracle_real.py` |
| Salida de secretos o datos personales | Depuración antes de guardar y de enviar: tokens, contraseñas, llaves, RFC, CURP, correos, IP y hosts internos | `seguridad/depurador.py` |
| Instrucciones ocultas en logs o archivos | Evidencia etiquetada como dato; reglas en las instrucciones; sin herramientas de escritura | `motor/instrucciones.py` |
| Lectura de archivos fuera del repositorio | El analizador solo recorre la raíz configurada y no sigue enlaces simbólicos | `conectores/repositorio.py` |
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

- **Conectores reales sin probar.** Los de Kubernetes y Oracle siguen la API de sus librerías, pero no se
  han ejecutado contra QA. Es lo primero que hay que validar con accesos.
- **Un solo proveedor real.** Solo está el adaptador de Claude, probado con el SDK real sobre un transporte
  simulado, sin llamadas reales. El documento pide comparar al menos dos proveedores.
- **Plataformas de nube.** Bedrock, Vertex y Foundry están previstos en el adaptador, pero sin probar.
- **Sincronización del código.** Falta el mecanismo que deja en `/repos` el código de la versión desplegada.
- **Autenticación.** Falta Keycloak; hoy la API usa una clave compartida.
- **Trabajo en segundo plano.** Los diagnósticos corren dentro del mismo proceso de la API. Para el piloto
  basta; con más carga conviene una cola.
- **Analizador.** Reconoce FastAPI y, por patrones, TypeScript. Las rutas armadas dinámicamente quedan
  marcadas como tales.
- **Depurador.** Las reglas son conservadoras, pero un formato nuevo de secreto puede escapar. Hay que
  revisarlas con seguridad usando logs reales antes de activar un proveedor.
- **Reporte para personas.** El diagnóstico sale en JSON; falta el reporte legible (fase 6).
