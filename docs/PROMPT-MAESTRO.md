# Prompt maestro: pruebas con accesos reales

Este documento trae **un solo prompt** para pegar en Claude Code el día que el agente se pruebe con los accesos
reales de QA, en el equipo que los tiene. Sirve para recorrer en orden todas las pruebas, encontrar lo que
falle y corregirlo, sin que ninguna credencial ni dato de QA llegue al chat.

Los prompts por fase siguen en [PROMPTS.md](PROMPTS.md); este los ordena para la puesta en marcha.

## La idea: una esclusa

Claude Code es un servicio de IA externo. Mientras no exista la autorización institucional por escrito, no
puede ver nada de QA: ni contraseñas, ni direcciones, ni nombres de servidores o de aplicaciones, ni logs.
Por eso el trabajo se reparte así:

| Quién | Qué hace | Qué ve |
| --- | --- | --- |
| **Tú** (terminal B) | Copias los accesos a `.env` y al catálogo real, y corres cada comando que toca QA | Todo |
| **Claude Code** (terminal A) | Te dice qué comando sigue, interpreta el resultado, corrige el código y sus pruebas | Solo la ficha que tú le das: paso, código de salida y clase de error |

Si algo falla en el código del agente, Claude Code lo reproduce con datos ficticios, lo corrige y lo prueba.
Si falla un acceso, una ruta de red o un permiso, redacta la solicitud para TI.

## Antes de pegarlo (lo haces tú)

1. Conecta la VPN y actualiza el proyecto (`svn update`). Instala con soporte de Oracle y de SFTP:
   `uv pip install -e ".[dev,oracle,sftp]"`.
2. Deja el archivo de accesos **fuera** de la carpeta del proyecto y ábrelo con el Bloc de notas, no con el
   editor donde corre Claude Code: lo que está abierto en el editor puede entrar al chat.
3. Abre dos terminales en la carpeta del proyecto: la **A** para `claude` y la **B** para tus comandos.
4. Ten a la mano dos respuestas, porque el prompt las pide:
   - ¿Ya existe la autorización por escrito para usar un proveedor de IA? (sí, con fecha y quién firmó; o no).
   - ¿El namespace que entregó TI es de QA? Si su nombre sugiere producción, confírmalo con TI antes de empezar:
     el piloto no toca producción.

## El prompt

Copia todo el bloque. Sustituye solo lo que está entre corchetes.

```text
Vas a acompañarme en la puesta en marcha del agente de diagnóstico con los accesos reales de QA, en este
equipo. Lee primero CLAUDE.md, docs/PROMPT-MAESTRO.md, docs/INSTALACION.md (la sección «Probar los accesos de
QA»), despliegue/LEEME.md, docs/PLAN.md (el avance de la fase 0) y docs/BITACORA.md.

REGLAS DE ESTA SESIÓN (se suman a las de CLAUDE.md)
1. Tú no tocas QA. Todo comando que use la VPN, una cuenta, el clúster, la base o el servidor de bitácoras lo
   corro yo en otra terminal. Tú me das el comando exacto con marcadores en MAYÚSCULAS (SERVIDOR, CUENTA,
   NAMESPACE, APP) y yo pongo los valores.
2. No leas ni me pidas el archivo de accesos, .env, config/*.local.yaml, repos/, evaluacion/casos-reales/ ni
   conocimiento/. No me pidas que pegue contraseñas, tokens, direcciones, nombres de servidores, de
   aplicaciones, de esquemas ni de personas. Si pego algo así por error, no lo repitas ni lo escribas en
   ningún archivo, y avísame.
3. Yo te informo cada resultado con esta ficha, sin datos de QA:
     PASO: número · RESULTADO: correcto o falló · CÓDIGO DE SALIDA: n
     CLASE DE ERROR: el tipo de mensaje, sin nombres · NOTA: lo que observé, con marcadores
   Si necesitas un dato más para diagnosticar, pídemelo como pregunta de sí o no, o dime qué debo buscar.
4. Autorización por escrito para usar un proveedor de IA: [NO | SÍ, del DÍA-MES-AÑO, firmada por CARGO].
   Sin ella, el agente corre con AGENTE_PROVEEDOR=ninguno y no hay pasos 9 ni 10. Con ella tampoco se pegan
   credenciales, y de QA solo lo que la autorización cubra.
5. Antes de que yo corra cada comando, lee su código y dime qué hace, qué significa cada código de salida y
   qué resultado esperas. Los comandos están en src/agente_diagnostico/: herramientas_cli.py (agente-catalogo),
   probar_oracle.py, probar_bitacoras.py, sincronizador.py y evaluacion/ejecutar.py.
6. Si la falla es del código del agente: reprodúcela con una prueba que use conectores simulados y datos
   ficticios, corrígela, corre pytest, ruff check . y ruff format --check ., y explícame qué cambió y por qué.
   Si es de accesos, red o permisos: no cambies código; redacta la solicitud para TI con marcadores.
7. Detente y avísame, sin buscar un atajo, si: el namespace parece de producción; una cuenta puede hacer algo
   que debería tener negado (pods/exec, leer secrets, borrar, modificar, escribir en Oracle); la huella de la
   llave del servidor de bitácoras no coincide con la de TI; o queda un secreto o un dato personal sin ocultar
   en una evidencia.
8. Un paso a la vez. No avances hasta que el paso quede «correcto» o yo decida saltarlo. Lleva una tabla de
   avance (paso, estado, qué falta) y muéstramela cuando te la pida.
9. Después de cada corrección sigue «Subir al SVN» de CLAUDE.md. Si el SVN pide contraseña o que acepte un
   certificado, detente y dímelo.

PASOS
0. Preparación, sin QA (esto sí lo corres tú): versiones de svn, uv, python, kubectl y podman; pytest y ruff
   en verde; arranca el modo demostración con scripts/demo.sh (o scripts/demo.ps1), comprueba GET /salud y
   que la interfaz abre en /ui/, y apágalo. Si algo falla aquí, se corrige antes de seguir.
1. Configuración (la hago yo). A partir de .env.example y de config/apps.plantilla.yaml, dame la lista de
   variables y de campos del catálogo que debo llenar para Kubernetes real, Oracle real, bitácoras reales y
   la app piloto: solo el nombre y para qué sirve cada uno. Yo copio los valores del archivo de accesos a
   .env y a config/apps.local.yaml. Recuérdame poner AGENTE_DOMINIOS_INTERNOS, una AGENTE_API_KEY nueva y
   larga, y AGENTE_PROVEEDOR=ninguno.
2. Catálogo: agente-catalogo.
3. Kubernetes: confirmo que el namespace es de QA. Corro los kubectl auth can-i que trae
   despliegue/k8s/01-rbac-lectura.yaml: deben responder «yes» para listar pods, leer logs y listar eventos, y
   «no» para pods/exec, secrets, borrar y modificar.
4. Oracle: agente-probar-oracle. Confirmo con TI que la cuenta no puede escribir.
5. Bitácoras: agente-probar-bitacoras. Comparo la huella con la que me dio TI antes de aceptarla.
6. Código: agente-sincronizar --app APP. Reviso que exista la copia y su archivo .revision.
7. Primera corrida real, sin IA: los tres conectores en «real» y AGENTE_PROVEEDOR=ninguno. Arranco la API,
   abro /ui/, reviso en «Estado» que los conectores digan «real», registro una incidencia conocida y espero
   «Evidencias recolectadas». Reviso yo las evidencias y la auditoría y te informo por categorías: ¿quedó
   algo sin ocultar (secreto, correo, IP, servidor, dato personal)?, ¿hubo lecturas denegadas o con error?,
   ¿las señales coinciden con lo que se sabe del incidente?
8. Depuración a la medida: con las categorías que observé, agrega al depurador los formatos que falten, con
   pruebas de valores inventados. Repetimos el paso 7 hasta que no quede nada sin ocultar.
9. Solo con autorización: primero los casos ficticios con un modelo real (prompt «Fase 2a» de
   docs/PROMPTS.md), revisando modelo, precios y límites de gasto; después una incidencia real con IA.
10. Solo con autorización: evaluación con los casos reales que yo escribo en evaluacion/casos-reales/. Metas:
    al menos 80 % de acierto, 100 % de referencias trazables y cero operaciones no autorizadas.
11. Despliegue en el clúster de QA con despliegue/LEEME.md: imagen con podman, permisos, secretos,
    configuración y red; arranque en modo sin IA; /salud y /ui/ responden desde donde deben.
12. Cierre: actualiza docs/BITACORA.md y docs/PLAN.md con lo probado, lo corregido y lo pendiente, sin datos
    reales, y súbelo.

Empieza por el paso 0. Antes de cada paso dime qué va a pasar, qué comando corro yo y qué esperas ver.
```

## Cómo leer cada falla

| Lo que ves | Causa más probable | Quién lo resuelve |
| --- | --- | --- |
| No conecta o se agota el tiempo de espera | VPN, ruta de red o firewall | TI. El 8 de diciembre el servidor de bitácoras no respondía por la VPN |
| Credencial rechazada | Cuenta o contraseña mal copiadas, o cuenta bloqueada | Tú revisas el valor; si persiste, TI |
| Se niega una lectura que debería estar permitida | Permisos de la cuenta (RBAC u Oracle) | TI |
| Se permite algo que debería estar negado | La cuenta tiene privilegios de más | **Detenerse.** TI la reduce antes de seguir |
| La huella de la llave no coincide | Servidor equivocado o alguien en medio | **Detenerse.** No se acepta |
| El conector real de bitácoras no arranca | Falta registrar la llave del servidor | Paso 5 |
| Mensaje con `Traceback` o «Error interno» | Falla del agente | Claude Code: prueba, corrección y explicación |
| El resultado contradice lo que se sabe (dice que una ruta no existe y sí existe) | Analizador de código o catálogo | Claude Code, con un ejemplo ficticio equivalente |
| Un dato sin ocultar en una evidencia | Falta un formato en el depurador | Claude Code (paso 8). Mientras tanto, sin IA |
| La instalación falla al compilar `bcrypt` | Equipo antiguo sin binario disponible | `uv pip install "bcrypt<5"` y repetir la instalación |

## Cuándo se da por bueno

- Pasos 2 a 6 en «correcto», con las cuentas comprobadas como de solo lectura.
- Una incidencia real llega a «Evidencias recolectadas» sin lecturas con error y sin datos sin ocultar.
- La auditoría de esa incidencia muestra cada lectura, y ninguna fuera del ámbito de la aplicación.
- Con autorización: los casos ficticios y los reales cumplen las metas, dentro del límite de gasto.
- Todo lo corregido quedó con su prueba y subido al SVN, y la bitácora dice qué se probó y qué no.
