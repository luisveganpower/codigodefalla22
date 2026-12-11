# Orquestación del trabajo con Orca

Este documento explica cómo se reparte el trabajo pendiente del proyecto entre varias inteligencias
artificiales (IA) usando **Orca**, una aplicación de escritorio que abre a cada IA en su propia copia del
proyecto y lleva la cuenta de qué tarea tiene cada quien. Está escrito para el dueño del proyecto, que no
necesita saber programar para seguirlo.

## Para qué sirve

- **Avanzar en paralelo sin que una IA pise el trabajo de otra.** Cada tarea se hace en una copia aparte del
  proyecto (Orca la llama *worktree* o espacio de trabajo), con su propia rama. Nada se mezcla con la versión
  buena hasta que una persona lo aprueba.
- **Que siempre revise alguien distinto.** Toda tarea la hace una IA y la revisa otra. Una IA no se revisa a
  sí misma.
- **Que la persona decida lo importante.** Las IA proponen; la persona aprueba cada fusión, cada subida y
  todo lo que toque datos o accesos reales.

## Papeles

| Papel | Quién | Qué hace | Qué no hace |
| --- | --- | --- | --- |
| Coordinador | Claude Code, abierto dentro de Orca | Crea las tareas, las despacha, vigila que se cumplan las reglas, organiza la revisión cruzada y pide el visto bueno de la persona | No programa las tareas grandes, no fusiona sin permiso, no sube nada |
| Trabajador | Claude, Codex o Antigravity, cada uno en su copia | Hace una tarea, corre las pruebas y avisa que terminó | No sale de su copia, no fusiona, no sube, no toca datos reales |
| Revisor | Una IA distinta de la que hizo la tarea | Lee el trabajo, corre las pruebas y reporta hallazgos | No cambia el código que revisa |
| Persona | Dueño del proyecto | Aprueba o rechaza cada fusión, hace los clics de configuración, consigue accesos y sube al SVN | — |

Las reglas que sigue cada IA están en `CLAUDE.md` (Claude), `AGENTS.md` (Codex y Antigravity) y `GEMINI.md`
(Gemini). Los tres tienen el mismo texto en las reglas y en la sección «Trabajo coordinado con Orca»; una
prueba automática (`tests/test_orquestacion.py`) falla si dejan de coincidir.

## Qué falta y quién lo hace

Se basa en [PLAN.md](PLAN.md) y [BITACORA.md](BITACORA.md). Cada tarea tiene su ficha en
`orquestacion/tareas/` con el objetivo, los archivos, lo que hay que entregar y cómo se comprueba.

| Fase | Qué falta | IA responsable | IA revisora | Estado |
| --- | --- | --- | --- | --- |
| Todas | T00: integrar las ramas de trabajo que quedaron fuera (`feat/antigravity-fases-6-7-8-gemini` y `feat/claude20-fases-2b-3-5`) antes de repetir trabajo | Claude | Codex | Bloqueada: las ramas no están en GitHub ni en esta Mac |
| 0 | Accesos de solo lectura, kubeconfig, prueba de la cuenta de Oracle, ruta de la VPN al servidor de bitácoras, autorización del proveedor de IA | Solo personas | — | En curso |
| 1 | Catálogo real (`config/apps.local.yaml`) y responsables de cada servicio | Solo personas | — | En curso |
| 2 | Primera corrida con un modelo real (casos ficticios) y registro de tokens y costo reales | Solo personas | — | Espera la autorización del proveedor |
| 2b | T04: segundo proveedor, OpenAI | Codex | Claude | Espera T00 |
| 2b | T05: proveedor Gemini | Antigravity | Codex | Espera T00 |
| 3, 4 y 5 | Pruebas contra QA de Kubernetes, bitácoras, código desplegado y Oracle, y ligar la copia del código con la imagen desplegada | Solo personas, guiadas con [PROMPT-MAESTRO.md](PROMPT-MAESTRO.md) | — | Esperan accesos |
| 6 | T06: correlación entre frontend y backend en el reporte | Antigravity | Claude | Espera T00 |
| 7 | T07: autenticación institucional (Keycloak, OIDC) | Codex | Claude | Espera T00 |
| 7 | T02: auditoría a fondo del código por un modelo distinto al que lo escribió (incluye repetir la revisión de las correcciones del 4 de diciembre) | Codex | Claude | Espera la autorización de OpenAI |
| 7 | Revisión del depurador con logs reales, política de red y proxy, configuración permitida de Keycloak y firma de seguridad | Solo personas, con el responsable de seguridad | — | Esperan accesos y la decisión 5 del plan |
| 8 | T08: más casos ficticios de evaluación | Antigravity | Codex | Espera T00 |
| 8 | Casos reales y comparación de modelos con datos de la institución | Solo personas | — | Esperan accesos y autorización |
| 9 | T01: prueba completa de la interfaz web y la vista 3D, y corrección de defectos | Antigravity | Codex | Espera la autorización de Google |
| 9 | T09: notas por aplicación y cola de trabajos | Claude | Codex | Lista para empezar |
| 9 | Más aplicaciones en el catálogo real y notas reales de cada app | Solo personas | — | Después del piloto |
| Todas | T03: poner al día BITACORA, README, ARQUITECTURA, PLAN, INSTALACION y PROMPTS | Claude | Antigravity | Va al final de la jornada |
| Todas | T10: reporte de estatus para el cliente | Claude (coordinador) | Persona | Al cierre |

Al cierre del 10 de diciembre de 2026 Orca encuentra instalados a los tres (`claude`, `codex` y
`antigravity`), y Codex y Antigravity ya tienen su sesión iniciada. Los clics de permisos quedaron hechos el
11 de diciembre (sección «Clics de una sola vez»), así que las tareas de Claude ya se pueden despachar. A
Codex y a Antigravity **no se les despacha nada** hasta que la persona confirme que la autorización
institucional cubre a OpenAI y a Google. Una tarea cuyo agente no está instalado **queda en espera**: el
coordinador no se la pasa a otra IA por su cuenta. Solo la persona puede reasignarla.

## Lo que solo hacen personas

Ninguna IA hace esto, aunque se lo pidan:

- **Fase 0:** pedir y probar accesos (VPN, kubeconfig de solo lectura, cuentas de Oracle y del servidor de
  bitácoras).
- **Pruebas contra QA** de las fases 3, 4 y 5. Se guían con [PROMPT-MAESTRO.md](PROMPT-MAESTRO.md).
- **Datos reales:** el catálogo real, los casos reales de evaluación y cualquier log, nombre o dirección de la
  institución.
- **Subir al SVN** (y cualquier `git push`).
- **La autorización institucional** para mandar información a un proveedor de IA.
- **Aprobar cada fusión** a la rama base (`claude/interfaz-web-e-integracion`).

## El flujo, paso a paso

1. **La persona abre al coordinador** (ver «Cómo arrancar»). El coordinador lee
   `orquestacion/COORDINADOR.md` y las fichas de `orquestacion/tareas/`.
2. **El coordinador registra el trabajo en Orca:** crea un *Run* (la jornada de trabajo) y una tarea por
   ficha de T00 a T09, con sus dependencias. Las que esperan algo quedan marcadas como bloqueadas. T10 no
   se registra: la hace el coordinador al cierre.
3. **Despacha a lo más 2 tareas a la vez.** Cada una se va a su agente, en una copia nueva que Orca crea a
   partir de la rama base. Orca prepara la copia sola (crea el entorno de Python e instala lo necesario, sin
   copiar `.env`).
4. **El trabajador hace su tarea**, corre `pytest`, `ruff check` y `ruff format --check`, y avisa que
   terminó con un reporte. Si tiene una duda, pregunta al coordinador; si el coordinador no sabe la
   respuesta, le pregunta a la persona.
5. **Revisión cruzada.** El coordinador despacha la revisión a la IA revisora de esa ficha, sobre la misma
   copia. Si hay hallazgos, se los devuelve a quien hizo la tarea; se repite hasta que la revisión queda
   limpia.
6. **Visto bueno de la persona (decision gate).** El coordinador le presenta a la persona un resumen: qué
   cambió, qué se probó, qué dijo la revisión. La persona elige fusionar, devolver con cambios o dejar en
   espera. Sin esa respuesta no se fusiona nada.
7. **Fusión.** Solo con la aprobación expresa, el coordinador fusiona la rama de la tarea en la rama base,
   vuelve a correr las pruebas y borra la copia. Solo entonces despacha las tareas que dependían de ella:
   Orca las marca como listas en cuanto la dependencia avisa que terminó, pero el coordinador espera a que
   esté fusionada.
8. **Cierre.** El coordinador prepara el reporte de estatus (T10) y la persona decide qué se sube al SVN.
   Nada se sube a GitHub ni al SVN sin que la persona lo haga.

## Límites de esta Mac

Es una Mac Intel de 2 núcleos y 8 GB de memoria, con mucha carga. Por eso:

- **A lo más 2 trabajadores a la vez**, además del coordinador. Una tarea más espera turno.
- Una copia nueva tarda unos minutos en prepararse (crea `.venv` e instala 43 paquetes) y ocupa espacio en
  disco. Las copias terminadas se borran.
- Cada copia vive fuera del proyecto, en `~/orca/workspaces/codigodefalla22/<nombre>`, con una rama del mismo
  nombre.
- Conviene cerrar pestañas del navegador y programas pesados antes de una jornada con agentes.

## Cómo arrancar

Antes de la primera vez, haz los clics de la sección siguiente. Los comandos se escriben en la Terminal.

**Comprobar que Orca está listo** (comandos ya probados en esta Mac):

```bash
orca status                 # debe decir runtimeState ready
orca repo list --json       # debe aparecer codigodefalla22 con el id 459d7c81-c0f8-41c7-bf0a-b97caa8f2ce7
orca agent installed --json # qué agentes encuentra Orca (desde el 10 de diciembre: claude, codex y antigravity)
```

**Abrir al coordinador.** En Orca, en la barra de la izquierda, elige el proyecto `codigodefalla22`, abre su
carpeta principal y abre una pestaña nueva de Claude. Escríbele:

```text
Lee orquestacion/COORDINADOR.md y síguelo al pie de la letra.
```

Antes, cierra en Orca las pestañas de chats de Claude que sigan abiertas en la carpeta principal (por
ejemplo, la de la prueba del 11 de diciembre), para que el coordinador no se confunda de chat. Si el
coordinador se detiene (por ejemplo, por el límite de uso), escríbele «continúa» en el mismo chat; si abres
otro, dale el mismo encargo: el coordinador revisa primero si ya hay una jornada en curso. Si un trabajador
terminó o pide algo y el coordinador no reacciona, escríbele en su chat: «revisa los avisos».

Lo mismo por comando (probado el 11 de diciembre de 2026 con una pregunta de prueba, no con este encargo):

```bash
orca agent launch --agent claude --worktree "path:$HOME/codigodefalla22" --prompt "Lee orquestacion/COORDINADOR.md y síguelo al pie de la letra." --json
```

Con los ajustes de hoy, Orca abre al agente como un **chat** dentro de su ventana, no como una terminal, y
los permisos que pida aparecen en ese chat. Para elegir el modelo de Claude (por ejemplo, uno más económico
cuando el límite semanal del más caro está por agotarse) se agrega `--model <id>`: se probaron
`claude-sonnet-5-5` y `claude-haiku-5-5`. Lo que dijo un agente se lee con
`orca agent read orca_session_id:<id>` (el id sale de `orca agent list --json`); `orca terminal read` no
sirve con un chat. Esta versión no trae un comando para cerrar un chat: se cierra su pestaña en la ventana
de Orca.

**Comandos ya probados en esta Mac** (10 de diciembre de 2026), por si hace falta repetir la configuración:

```bash
ln -s /Applications/Orca.app/Contents/Resources/bin/orca ~/.local/bin/orca
orca repo add --path "$HOME/codigodefalla22" --json
orca repo set-base-ref --repo id:459d7c81-c0f8-41c7-bf0a-b97caa8f2ce7 --ref claude/interfaz-web-e-integracion --json
cd ~ && orca worktree create --repo id:459d7c81-c0f8-41c7-bf0a-b97caa8f2ce7 --name prueba-orca --no-parent --setup run --json
orca terminal list --worktree "id:459d7c81-c0f8-41c7-bf0a-b97caa8f2ce7::$HOME/orca/workspaces/codigodefalla22/prueba-orca" --json
orca worktree rm --worktree "id:459d7c81-c0f8-41c7-bf0a-b97caa8f2ce7::$HOME/orca/workspaces/codigodefalla22/prueba-orca" --delete-branch --json
orca orchestration worker-list --environment local --json
orca agent list --json
```

La preparación de una copia corre en una pestaña «Setup» que se queda abierta al terminar. Para saber si
acabó, lee esa pestaña (`orca terminal read --terminal <pestaña> --screen --json`) y busca la palabra
«Listo.».

**Prueba real del reparto (11 de diciembre de 2026), con una tarea mínima que no cambia nada.** Funcionó
de principio a fin: `run-create`, `task-create` (con `--task-title`, `--spec-file` y `--deps`),
`worker-start` (copia nueva, preparación y arranque de Claude), el aviso `worker_done`, `gate-create`,
`gate-resolve`, `task-update` (completar, bloquear con motivo y cancelar), `worker-release` y
`worktree rm`. Lo que enseñó:

- El trabajador arrancó pidiendo permisos (sin `--dangerously-skip-permissions`; se comprobó en el
  proceso). Para mandar su `worker_done` tuvo que pedir permiso: la pregunta apareció en su chat de Orca,
  el coordinador recibió un aviso `escalation` («Worker is waiting for permission») y la aprobó la persona.
  El coordinador no puede aprobar; solo negar.
- En un trabajo real, cada comando del trabajador (las pruebas, `git commit`, el aviso final) pide permiso
  a la persona, salvo los que ya estén permitidos en los ajustes de Claude Code. Hay que estar frente a
  Orca mientras trabajan.
- Mientras una compuerta espera respuesta, Orca pone la tarea en `blocked`; al resolverla la deja en
  `ready`, como si faltara hacerla: hay que volver a marcarla (sección 5 de `orquestacion/COORDINADOR.md`).
- Las dependencias funcionan: una tarea creada con `--deps` nació en `pending` y pasó sola a `ready` cuando
  su dependencia quedó en `completed`. Como Orca marca `completed` en cuanto llega el `worker_done`, antes
  de la revisión y de la fusión, que una tarea aparezca en `ready` no basta para despacharla.
- Los comandos de orquestación que cambian algo solo funcionan desde el chat o la terminal de Orca del
  coordinador. Si ese chat se cierra, el Run se queda sin coordinador y otro lo retoma con
  `orca orchestration run-use --id <run_id> --json`.

Lo que **sigue sin probarse**: una tarea real con cambios de código, la revisión cruzada con Codex o
Antigravity, la fusión, los mensajes entre agentes (`send`, `reply`), negar un permiso (`deny`), coordinar
desde un chat de Orca (en la prueba el coordinador fue una terminal), que Orca despierte a un coordinador que
es chat, y qué pasa si el coordinador se queda sin límite de uso a media corrida.

Comprobación sin ejecutar (10 de diciembre de 2026): los 26 comandos `orca` distintos que aparecían ese día
en este documento y en `orquestacion/COORDINADOR.md`, con cada una de sus opciones, existen en la ayuda de
la versión instalada (1.4.304). De los que se agregaron el 11 de diciembre, `orca agent read` y
`orca orchestration run-use` se ejecutaron en la prueba; `orca orchestration deny` solo se comprobó en la
ayuda.

## Clics de una sola vez

La línea de comandos de Orca no puede cambiar estos ajustes; se hacen a mano, una sola vez:

1. **Telemetría (datos de uso que Orca manda a sus creadores).** Menú Orca > Settings (⌘,) > en la lista de
   la izquierda «Privacy & telemetry» > apagar «Share anonymous usage data». Hecho el 11 de
   diciembre de 2026 (comprobado).
2. **Permisos de los agentes.** Settings > «Agents» > sección «Permissions» > elegir «Agents' own settings».
   Hecho el 11 de diciembre de 2026 (comprobado). Antes decía «Full access», que arranca a Claude sin pedir
   permiso para nada (`--dangerously-skip-permissions`). No elijas «Approve for me». Después, en la lista de agentes de esa
   misma pantalla, revisa que la fila de Claude diga «Same as all agents» y no «Custom arguments».
3. **Orquestación.** No hay que activar nada: funciona sin interruptor. En Settings > «Orchestration» deja
   apagado «Let coordinators approve worker permission prompts», para que solo una persona apruebe permisos.

Los tres quedaron hechos y comprobados el 11 de diciembre de 2026, y ese día se hicieron las dos pruebas
pendientes (un agente y un trabajador). Si se reinstala Orca o se usa otra máquina, hay que repetirlos antes
de lanzar agentes.

**No cambies de rama la carpeta principal desde Orca.** La carpeta principal (`~/codigodefalla22`) debe
seguir en `claude/interfaz-web-e-integracion`. El 10 de diciembre quedó en `main` por un cambio hecho desde
la ventana de Orca, y la interfaz web y la vista 3D dejaron de abrir (el servidor respondía «no
encontrado»), porque `main` todavía no tiene ese trabajo. Si vuelve a pasar y `git status` no muestra
cambios sin guardar: `git -C ~/codigodefalla22 checkout claude/interfaz-web-e-integracion`.

## Cómo sumar a Codex y a Antigravity

El 10 de diciembre de 2026 quedaron hechos en esta Mac los pasos 1 a 3: `orca agent installed --json` lista
`claude`, `codex` y `antigravity`, y los dos nuevos tienen su sesión iniciada. La lista marca a
`antigravity` como «default» (el agente que Orca abre si no se le indica otro): el coordinador se abre
siempre con Claude. Faltan el paso 4 (el ajuste general de permisos ya se cambió el 11 de diciembre; falta
ver en pantalla las filas de Codex y Antigravity) y el 5. Los pasos completos, por si hay que repetirlos en
otra máquina:

1. **Instalar su programa de terminal** con el instalador oficial de cada empresa (Codex de OpenAI; para
   Antigravity, su herramienta de terminal `agy`, de Google). Lo instala la persona.
2. **Iniciar sesión** en cada uno con la cuenta del proyecto. La sesión la abre la persona; ninguna IA
   escribe contraseñas.
3. **Comprobar** que Orca los ve: `orca agent installed --json` debe listar `codex` y `antigravity`.
4. **Revisar los permisos** de cada uno en Settings > «Agents»: igual que Claude, «Same as all agents».
5. **Avisar al coordinador**: las tareas que esperaban a ese agente pasan a la lista para despachar.

Antes de mandarles código del proyecto, confirma que la autorización institucional cubre a OpenAI y a
Google: el código y los documentos del repositorio salen hacia ellos.

## Seguridad

- **Sin `.env` en las copias.** La preparación de cada copia (`orca.yaml` y `scripts/preparar-worktree.sh`)
  no copia `.env` ni ningún otro archivo ignorado, y a propósito no existe un `.worktreeinclude`. Una prueba
  automática lo vigila.
- **Permisos sin saltos.** Ningún agente arranca con «Full access» ni con `--dangerously-skip-permissions`.
  El clic de permisos se hizo el 11 de diciembre de 2026, y la prueba de ese día confirmó que los agentes de
  Claude arrancan pidiendo permisos. Si ese ajuste vuelve a «Full access», no se lanza ningún agente. En
  esta Mac hay además un candado en los ajustes de Claude Code del usuario (`~/.claude/settings.json`,
  `permissions.disableBypassPermissionsMode`), que según su documentación impide a Claude arrancar sin
  pedir permisos aunque se lo pidan. El candado no se ha puesto a prueba (habría que lanzar un agente sin
  permisos), no cubre a Codex ni a Antigravity y puede no cubrir los chats propios de Orca: lo que cuenta
  es el ajuste de Orca.
- **Telemetría apagada** con el clic de arriba.
- **Suscripción compartida.** Los agentes de Claude que abre Orca gastan la misma suscripción que la app de
  Claude. Con 2 trabajadores y el coordinador, el límite de uso se agota más rápido: conviene revisar el
  uso antes de una jornada larga.
- **Nada sale sin la persona.** Ningún agente hace `git push`, usa `svn`, toca `main`, entra a QA ni trabaja
  con datos reales.
- **Archivos de orquestación protegidos.** Los trabajadores no pueden cambiar estas reglas (`CLAUDE.md`,
  `AGENTS.md`, `GEMINI.md`, este documento, `orquestacion/`, `orca.yaml`, `scripts/preparar-worktree.sh`,
  `tests/test_orquestacion.py` ni `.claude/settings.json`); los cambia la persona, o el coordinador con su
  permiso.
