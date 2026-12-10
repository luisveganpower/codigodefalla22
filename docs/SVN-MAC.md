# SVN en Mac: equivalente del manual de TortoiseSVN

Adaptación para macOS del manual «Manual de Instalación, Configuración y Uso del SVN – TortoiseSVN»
(VCS 2024.01, noviembre de 2024) de la Dirección General de Tecnologías y Seguridad de la Información.

**Por qué hace falta esta guía.** TortoiseSVN solo existe para Windows: se integra con el Explorador y su
instalador es un `.msi`. En Mac no hay menú de clic derecho en Finder. Lo que sí hay es el mismo Subversion
por línea de comandos (`svn`), que habla con el mismo servidor y el mismo repositorio. Cada acción del manual
tiene su comando equivalente.

> Este documento no contiene direcciones, usuarios ni nombres reales. Los valores entre `< >` los da el
> equipo de control de versiones (VCS).

## 1. Qué pedir antes de empezar

| Dato | Para qué |
| --- | --- |
| `<IP del servidor>` o nombre del servidor SVN | URL del repositorio |
| Ruta del repositorio (`/svn/<repositorio>/<directorios del proyecto>`) | Qué proyecto bajar |
| Usuario y contraseña de SVN | Autenticación |
| VPN o red interna desde donde se alcanza el servidor | Conexión |
| Autorización de TI para instalar software en la Mac | Política de software |

Pregunta también si el servidor usa **HTTP o HTTPS** (el manual dice `http://`). Si usa HTTPS con un
certificado interno, hará falta el certificado de la institución.

## 2. Instalación (reemplaza la sección 4 del manual)

No hay que ejecutar nada de `\\HSDPROD\Control_de_Versiones\SW\`: esa ruta es de Windows. Elige **una** opción.

### Opción A. Homebrew (la más común)

```bash
brew install subversion
svn --version --quiet
```

En macOS 13 o anterior, Homebrew ya no ofrece binarios y compila desde el código fuente: puede tardar y pedir
las Command Line Tools actualizadas. Si falla, usa la opción B.

### Opción B. MacPorts

Instala MacPorts desde macports.org y luego:

```bash
sudo port install subversion
svn --version --quiet
```

### Opción C. Con interfaz gráfica

Existen clientes de pago como Cornerstone o Versions. Antes de usarlos, TI debe aprobarlos, igual que se
justificaron las demás herramientas del proyecto.

### Opción D. Visual Studio Code

La extensión **SVN** de Chris Johnston da una vista de cambios, diff y commit dentro de VS Code, pero necesita
el comando `svn` de las opciones A o B.

## 3. Primera conexión

```bash
svn info http://<IP del servidor>/svn/<repositorio>/<directorios del proyecto>
```

La primera vez pide usuario y contraseña, y puede preguntar si guarda la contraseña en el llavero de macOS.
Si el certificado es interno y pide confiar en él, revisa la huella con seguridad antes de aceptar.

## 4. Equivalencias con TortoiseSVN

| Acción del manual (clic derecho) | Comando en Mac |
| --- | --- |
| **SVN Checkout** (copia local de trabajo) | `svn checkout <URL> <carpeta>` |
| **SVN Update** | `svn update` |
| **SVN Commit** | `svn commit -m "mensaje"` |
| Marcar archivos nuevos para agregar | `svn add <archivo>` |
| Borrar del control de versiones | `svn delete <archivo>` |
| Renombrar o mover | `svn move <origen> <destino>` |
| Ver qué cambió (iconos rojo, verde) | `svn status` |
| **Show Log** (historial) | `svn log -l 20 <archivo o carpeta>` |
| **Diff previous version** | `svn diff <archivo>` |
| Comparar con una revisión | `svn diff -r <n>:<m> <archivo>` |
| Resolver conflicto: **Resolved** | `svn resolve --accept working <archivo>` |
| Descartar mis cambios locales | `svn revert <archivo>` |

### Flujo diario

```bash
cd <copia local>
svn update                 # 1. siempre actualizar primero
svn status                 # 2. ver qué cambió
svn diff                   # 3. revisar los cambios
svn commit -m "Descripción clara del cambio"
```

**El mensaje de commit es obligatorio.** El servidor tiene un hook `pre-commit` que rechaza el commit sin
mensaje; en el manual aparece como `'pre-commit' hook failed`. Si usas `svn commit` sin `-m`, se abre un
editor: escribe el mensaje antes de guardar.

## 5. Conflictos (sección 5.4 del manual)

Si `svn update` marca una `C`, hay un conflicto. Subversion crea archivos junto al original con la revisión
al final (por ejemplo `.mine`, `.r123`, `.r124`). **No los borres a mano**: se necesitan para resolver.

```bash
svn status                                  # los conflictos salen con C
svn diff <archivo>                          # ver el choque
# edita el archivo y deja la versión correcta, sin marcas <<<<<<< ======= >>>>>>>
svn resolve --accept working <archivo>      # declara el conflicto resuelto
svn commit -m "Resuelve conflicto en <archivo>"
```

Opciones de `--accept`: `working` (el archivo que dejaste), `mine-full` (todo lo tuyo),
`theirs-full` (todo lo del repositorio). Las dos últimas descartan cambios del otro lado.

## 6. Estados de archivo (sección 6 del manual, en lugar de los iconos)

En Mac no hay iconos sobre los archivos. `svn status` los muestra con una letra:

| Letra | Significa | Icono equivalente en Windows |
| --- | --- | --- |
| (nada) | Sin cambios y actualizado | Verde, estado normal |
| `M` | Modificado localmente | Rojo con exclamación |
| `A` | Programado para agregarse | Azul |
| `D` | Programado para borrarse | Cruz |
| `C` | En conflicto | Amarillo |
| `?` | Sin versionar (no está en el control) | (sin icono) |
| `!` | Falta en disco | Exclamación |
| `L` | Bloqueado | Candado |

Para ver también qué cambió **en el servidor** y aún no se baja: `svn status -u`
(un `*` indica que hay una revisión más nueva).

## 7. Cómo encaja con el agente de diagnóstico

El agente solo lee una **copia de solo lectura del código desplegado** (`repositorio:` en el catálogo y
volumen `/repos`). Para llenarla desde SVN sin riesgo de escribir de vuelta:

```bash
svn export --force http://<IP del servidor>/svn/<repositorio>/<directorios del proyecto>@<revisión> repos/<nombre-de-la-app>
```

`svn export` baja los archivos **sin** la carpeta oculta `.svn`, así que esa copia no puede hacer commit.
Usa la revisión o etiqueta que esté **desplegada en QA**, no la más reciente. La carpeta `repos/` está
excluida de Git y el agente nunca la sube a ningún lado.

Esto cubre la decisión 4 del plan («repositorios alineados con lo desplegado»). El comando que sincroniza el
código desde Git o SVN sigue pendiente en `docs/PLAN.md` (fase 4).

## 8. Problemas frecuentes

| Síntoma | Causa probable | Qué hacer |
| --- | --- | --- |
| `svn: command not found` | No está instalado | Ver sección 2 |
| `Unable to connect` o tiempo agotado | Sin VPN o red | Conectar la VPN |
| `Authorization failed` | Usuario o clave incorrectos | Revisar con VCS; `svn auth` lista lo guardado |
| `'pre-commit' hook failed` | Commit sin mensaje | Repetir con `-m "..."` |
| `Working copy locked` | Operación interrumpida | `svn cleanup` |
| `Server certificate verification failed` | Certificado interno | Pedir el certificado a seguridad |
| `Node remains in conflict` | Conflicto sin resolver | Ver sección 5 |

## 9. Lo que no tiene equivalente directo

- **Integración con Finder y menú contextual:** no existe. Se usa Terminal o VS Code.
- **Comparador de Word y Excel** de TortoiseSVN: en Mac se abre cada versión por separado (`svn export -r`).
- **Iconos sobreimpresionados:** ver la sección 6.
