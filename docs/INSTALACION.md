# Instalación en tu laptop con Visual Studio Code

Esta guía deja el proyecto instalado, abierto en Visual Studio Code y sincronizado con su repositorio
oficial, que está en el SVN de la institución. Hay dos caminos: que Claude lo haga en tu computadora
(opción A) o hacerlo tú con unos cuantos comandos (opción B).

El proyecto vive en la rama de mantenimiento del SVN institucional. Pide su dirección al equipo: en esta guía
aparece como `DIRECCION-DE-LA-RAMA`. Para llegar a ella necesitas la VPN conectada y tu cuenta de SVN. El
repositorio de GitHub dejó de actualizarse: no lo uses.

## Antes de empezar

| Necesitas | Para qué | Cómo comprobarlo |
| --- | --- | --- |
| VPN de la institución | Llegar al SVN y a QA | Que la VPN diga que está conectada |
| Subversion (svn) | Descargar el proyecto y sincronizarlo | `svn --version --quiet` |
| Visual Studio Code | Editar y correr el proyecto | Abrirlo desde el menú Inicio |
| uv | Instalar Python y las librerías | `uv --version` |
| WSL 2 con Ubuntu (recomendado) | Trabajar en Linux, igual que el servidor | `wsl -l -v` en PowerShell |

En una laptop institucional, instalar Subversion, VS Code o WSL puede requerir a TI. La lista completa y su
justificación está en el documento de software para TI.

---

## Opción A. Que Claude lo instale en tu computadora

Claude solo puede usar tu computadora desde una sesión que corra en ella.

1. Descarga el proyecto tú, como indica la opción B (en Ubuntu o en PowerShell): svn te pide tu contraseña
   y esa solo la escribes tú.
2. Instala la app de escritorio de Claude en la laptop y entra con tu cuenta.
3. Abre la pestaña **Code** y elige como carpeta de trabajo la carpeta del proyecto.
4. Pega este texto y aprueba cada comando que te proponga:

```text
Lee CLAUDE.md y docs/INSTALACION.md.
Instala el proyecto con el script de este sistema: scripts/instalar.sh en Linux, macOS o WSL, o
scripts\instalar.ps1 en Windows sin WSL.
Si falta uv o VS Code, dime el comando exacto para instalarlo y espera a que yo confirme.
Al final abre el proyecto en VS Code con `code .` y dime qué extensiones recomendadas debo aceptar.
No cambies código y no uses datos reales de la institución.
```

---

## Opción B. Hacerlo tú, paso a paso

### Con WSL (recomendado)

1. Abre **Ubuntu** desde el menú Inicio de Windows.
2. Con la VPN conectada, descarga el proyecto. Copia y pega estas líneas, una por una, y presiona Enter
   (cambia `DIRECCION-DE-LA-RAMA` por la dirección que te dio el equipo):

   ```bash
   cd ~
   svn checkout DIRECCION-DE-LA-RAMA codigodefalla22
   cd codigodefalla22
   ```

   La primera vez svn pide aceptar el certificado del servidor y tu contraseña. Si `svn` no se reconoce,
   instálalo con `sudo apt install subversion`.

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

1. Con la VPN conectada, abre PowerShell y descarga el proyecto (cambia `DIRECCION-DE-LA-RAMA` por la
   dirección que te dio el equipo). La primera vez svn pide aceptar el certificado del servidor y tu
   contraseña:

   ```powershell
   cd ~
   svn checkout DIRECCION-DE-LA-RAMA codigodefalla22
   cd codigodefalla22
   ```

2. Instálalo:

   ```powershell
   powershell -ExecutionPolicy Bypass -File scripts\instalar.ps1
   ```

3. Ábrelo en VS Code con `code .`.
4. Pulsa `Ctrl+Shift+P`, escribe **Python: Select Interpreter** y elige el que diga `.venv`.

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

## Sincronizar con el SVN

Con la VPN conectada, abre una terminal en la carpeta del proyecto:

| Quieres | Comando |
| --- | --- |
| Traer lo que subió otra persona | `svn update` |
| Ver qué cambiaste | `svn status` y `svn diff` |
| Incluir un archivo nuevo | `svn add RUTA-DEL-ARCHIVO` |
| Subir tus cambios | `svn commit -m "Qué cambiaste"` |

En `svn status`, `M` es un archivo modificado y `?` uno nuevo que todavía no se sube: inclúyelo con `svn add`
si es parte del proyecto.

**Antes de subir cualquier cambio:** corre `pytest`, `ruff check .` y `svn diff | gitleaks stdin --redact`,
y revisa la lista de `svn status`. Nunca subas `.env`, el catálogo real (`config/apps.local.yaml`), logs,
código de las aplicaciones ni datos de la institución: aunque el SVN es interno, Claude Code lee este
proyecto. El SVN solo ignora `.env` y `.env.*`, `config/*.local.yaml`, `repos/`, `evaluacion/casos-reales/`,
`conocimiento/` y los `*.log`: un log, código o dato con otro nombre o en otra carpeta sí se sube si lo
agregas. No uses `svn add *`: agrega cada archivo por su nombre.

## Probar los accesos de QA

Estos dos comandos los corres tú, no Claude Code. Piden la contraseña al correr y no se ve al escribirla:
nunca la escribas en el comando ni en un chat. Necesitan la VPN y el soporte de Oracle y de SFTP:

```bash
uv pip install -e ".[dev,oracle,sftp]"
```

**Base Oracle de QA.** Entra con la cuenta y toma la versión de la base, sin leer datos. Si conecta, imprime
las líneas que van en `.env`; la contraseña la escribes tú ahí:

```bash
agente-probar-oracle --servidor IP-DEL-SERVIDOR --puerto PUERTO --base NOMBRE-DE-LA-BASE --usuario CUENTA
```

**Servidor de bitácoras (logs fuera de Kubernetes).** La primera vez muestra la huella de la llave del
servidor: compárala con la que te dé TI y escribe `si` para registrarla en `~/.ssh/known_hosts_agente`. Desde
entonces el agente rechaza cualquier servidor con otra llave. Después lista la carpeta, sin leer archivos, e
imprime las líneas para `.env` y para el catálogo real:

```bash
agente-probar-bitacoras --servidor IP-DEL-SERVIDOR --usuario CUENTA --carpeta /ruta/de/las/bitacoras
```

Lo que muestran (nombres de archivos, versiones) son datos de QA: no los pegues en un chat de IA mientras no
exista la autorización. Basta con decir si conectó o el mensaje de error.

## Si algo falla

| Síntoma | Qué hacer |
| --- | --- |
| `svn` o `code` no se reconoce | Instala Subversion o VS Code y abre una terminal nueva. En WSL, instala svn con `sudo apt install subversion` y la extensión **WSL** en VS Code |
| `uv` no se reconoce | Instálalo con el comando que muestra el script y abre una terminal nueva |
| Error de certificado al descargar | La red institucional inspecciona HTTPS. Pide a TI el certificado raíz o prueba con `UV_SYSTEM_CERTS=1 bash scripts/instalar.sh` |
| `svn` no conecta o tarda y falla | Conecta la VPN y vuelve a intentar. Si sigue, pide a TI que revise tu acceso al SVN |
| PowerShell no deja correr el script | La política de ejecución está bloqueada por TI; usa WSL o pide una excepción |
| Fallan pruebas | Copia el error completo y pégalo en Claude Code o envíalo al equipo |
