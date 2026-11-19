# Instalación en tu laptop con Visual Studio Code

Esta guía deja el proyecto instalado, abierto en Visual Studio Code y sincronizado con GitHub. Hay dos
caminos: que Claude lo haga en tu computadora (opción A) o hacerlo tú con unos cuantos comandos (opción B).

Dirección del repositorio: `https://github.com/luisveganpower/codigodefalla22.git`

## Antes de empezar

| Necesitas | Para qué | Cómo comprobarlo |
| --- | --- | --- |
| Git | Descargar el proyecto y sincronizarlo | `git --version` |
| Visual Studio Code | Editar y correr el proyecto | Abrirlo desde el menú Inicio |
| uv | Instalar Python y las librerías | `uv --version` |
| WSL 2 con Ubuntu (recomendado) | Trabajar en Linux, igual que el servidor | `wsl -l -v` en PowerShell |

En una laptop institucional, instalar Git, VS Code o WSL puede requerir a TI. La lista completa y su
justificación está en el documento de software para TI.

---

## Opción A. Que Claude lo instale en tu computadora

Claude solo puede usar tu computadora desde una sesión que corra en ella.

1. Instala la app de escritorio de Claude en la laptop y entra con tu cuenta.
2. Abre la pestaña **Code** y elige como carpeta de trabajo tu carpeta de usuario.
3. Pega este texto y aprueba cada comando que te proponga:

```text
Clona https://github.com/luisveganpower/codigodefalla22.git en esta carpeta, entra al proyecto y lee
CLAUDE.md y docs/INSTALACION.md.
Instálalo con el script de este sistema: scripts/instalar.sh en Linux, macOS o WSL, o
scripts\instalar.ps1 en Windows sin WSL.
Si falta Git, uv o VS Code, dime el comando exacto para instalarlo y espera a que yo confirme.
Al final abre el proyecto en VS Code con `code .` y dime qué extensiones recomendadas debo aceptar.
No cambies código y no uses datos reales de la institución.
```

---

## Opción B. Hacerlo tú, paso a paso

### Con WSL (recomendado)

1. Abre **Ubuntu** desde el menú Inicio de Windows.
2. Descarga el proyecto. Copia y pega estas líneas, una por una, y presiona Enter:

   ```bash
   cd ~
   git clone https://github.com/luisveganpower/codigodefalla22.git
   cd codigodefalla22
   ```

3. Instálalo:

   ```bash
   bash scripts/instalar.sh
   ```

   Tarda unos minutos la primera vez. Al final debe decir que las pruebas pasaron y «Listo».
4. Ábrelo en VS Code:

   ```bash
   code .
   ```

   VS Code se abre conectado a Ubuntu. Si pregunta por las **extensiones recomendadas**, pulsa
   **Install All**.

### Sin WSL (Windows directo)

1. Abre VS Code.
2. Pulsa `Ctrl+Shift+P`, escribe **Git: Clone** y presiona Enter.
3. Pega la dirección del repositorio, elige una carpeta (por ejemplo, Documentos) y pulsa **Open**.
4. Abre una terminal en VS Code con el menú **Terminal → New Terminal** y escribe:

   ```powershell
   powershell -ExecutionPolicy Bypass -File scripts\instalar.ps1
   ```

5. Pulsa `Ctrl+Shift+P`, escribe **Python: Select Interpreter** y elige el que diga `.venv`.

---

## Usar el proyecto en VS Code

El proyecto ya trae la configuración de VS Code, así que no hay que preparar nada.

| Quieres | Cómo |
| --- | --- |
| Correr las pruebas | `Ctrl+Shift+P` → **Tasks: Run Task** → **Pruebas**. También desde el ícono del matraz, a la izquierda |
| Levantar la API | **Tasks: Run Task** → **API local (modo sin IA)** y abre `http://127.0.0.1:8000/docs` |
| Depurar la API | Pulsa `F5` y elige **API del agente (modo sin IA)** |
| Correr la evaluación | **Tasks: Run Task** → **Evaluación con casos de ejemplo** |
| Revisar el código | **Tasks: Run Task** → **Revisar el código (ruff)** |
| Ver los diagramas | Abre `docs/ARQUITECTURA.md` y pulsa `Ctrl+Shift+V` |

En Swagger (`/docs`), escribe `demo-local` en el campo `x-api-key` de cada operación.

## Sincronizar con GitHub

1. Abre el panel de control de versiones con `Ctrl+Shift+G`.
2. La primera vez, VS Code pide entrar a GitHub: acepta y autoriza en el navegador.
3. Para **traer** los cambios que subió otra persona: pulsa **Sync Changes**.
4. Para **subir** tus cambios: escribe un mensaje que diga qué cambiaste, pulsa **Commit** y luego
   **Sync Changes**.

La rama del proyecto es `claude/adele-project-feasibility-3t14qu`. Es la rama principal del repositorio,
así que VS Code la abre sola.

**Antes de subir cualquier cambio:** el repositorio es público. Nunca subas `.env`, el catálogo real
(`config/apps.local.yaml`), logs, código de las aplicaciones ni datos de la institución. Esos archivos ya
están excluidos, pero revisa la lista del panel antes de pulsar **Commit**.

## Si algo falla

| Síntoma | Qué hacer |
| --- | --- |
| `git` o `code` no se reconoce | Instala Git o VS Code y abre una terminal nueva. En WSL, instala la extensión **WSL** en VS Code |
| `uv` no se reconoce | Instálalo con el comando que muestra el script y abre una terminal nueva |
| Error de certificado al descargar | La red institucional inspecciona HTTPS. Pide a TI el certificado raíz o prueba con `UV_SYSTEM_CERTS=1 bash scripts/instalar.sh` |
| `git clone` responde 403 o no conecta | La red bloquea GitHub; pide a TI que lo permita o usa la VPN indicada |
| PowerShell no deja correr el script | La política de ejecución está bloqueada por TI; usa WSL o pide una excepción |
| Fallan pruebas | Copia el error completo y pégalo en Claude Code o envíalo al equipo |
