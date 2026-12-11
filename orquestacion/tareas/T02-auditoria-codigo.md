---
id: T02
titulo: Auditoría a fondo del código por un modelo distinto
fase: "7"
agente: codex
revisor: claude
depende_de: []
estado: pendiente
---

# T02. Auditoría a fondo del código por un modelo distinto

> **Antes de empezar** lee las reglas del proyecto: `CLAUDE.md` si eres Claude, `AGENTS.md` si eres Codex o
> Antigravity. Sobre todo la sección «Trabajo coordinado con Orca»: trabajas solo en tu copia y tu rama, sin
> `git push`, sin fusionar, sin `svn`, sin datos reales, sin entrar a QA y sin leer `.env`,
> `config/*.local.yaml`, `repos/`, `evaluacion/casos-reales/` ni `conocimiento/`. Al terminar corres las
> pruebas y avisas con `worker_done`, como dice esa sección.

## Objetivo

Revisar todo el código buscando errores de funcionamiento y de seguridad, con un modelo distinto del que lo
escribió (casi todo lo escribió Claude), y corregir cada hallazgo con una prueba que falle antes de la
corrección y pase después.

## Contexto

- Reglas que el código debe cumplir: «Reglas que no se rompen» de `AGENTS.md` (solo lectura, todo por
  `RegistroHerramientas`, nada sin depurar, sin datos reales, el motor no conoce proveedores).
- Diseño y controles: `docs/ARQUITECTURA.md`. Revisión anterior (25 de noviembre, 10 hallazgos):
  `docs/BITACORA.md`. `docs/PLAN.md` (fase 7) pide además repetir la revisión independiente de las
  correcciones del 4 de diciembre (lector de bitácoras y `agente-probar-oracle`).
- Áreas, en este orden:
  1. **Analizador de código:** `conectores/repositorio.py`, `herramientas/codigo.py`.
  2. **Sincronizador:** `sincronizador.py`.
  3. **Bitácoras:** `conectores/bitacoras.py`, `conectores/bitacoras_sftp.py`, `probar_bitacoras.py`.
  4. **Kubernetes y Oracle:** `conectores/kubernetes_real.py`, `conectores/oracle_real.py`,
     `herramientas/logs.py`, `herramientas/datos.py`, `probar_oracle.py`.
  5. **Motor y proveedores:** `motor/`, `proveedores/`, `fabrica.py`.
  6. **API y núcleo:** `api/app.py`, `herramientas/registro.py`, `seguridad/depurador.py`,
     `almacenamiento/`, `config.py`, `catalogo.py`, `modelos.py`, `reporte.py`, `demostracion.py`.
  7. **Despliegue:** `Dockerfile`, `despliegue/k8s/`, `scripts/` (salvo `scripts/preparar-worktree.sh`, que
     es de la orquestación: si le ves un problema, repórtalo sin cambiarlo).
  (Rutas dentro de `src/agente_diagnostico/` salvo las de la raíz.)
- Corregido el 10 de diciembre y revisado ese mismo día por segunda vez, por otros agentes de Claude: tú eres
  el primer modelo distinto que lo ve, y es tu primer punto a revisar. Con PyYAML 6.0.4 el lector rechaza mil
  niveles con un error antes de entregar los eventos, y `_yaml_demasiado_anidado` (`sincronizador.py`) daba
  por bueno un archivo con demasiados niveles; ahora acota lo que el lector alcanzó a leer con los «[» y «{»
  de ese tramo. La segunda revisión confirmó ese arreglo y encontró huecos que ya existían en el filtro de
  Secrets, cerrados el mismo día:
  - la palabra escrita con escapes (`\u0053ecret`, `\x53ecret`, un corte de línea con barra invertida);
  - `kind: !!binary …`, también detrás de un BOM a media línea;
  - una secuencia de objetos JSON (un ConfigMap y después un Secret);
  - un archivo de más de 2 MB, que no se revisa: si menciona «Secret» o lleva una etiqueta que puede valer
    `!!binary`, ahora se trata como secreto;
  - un documento ilegible después del que declara el Secret: se revisa cada trozo entre líneas «---» y, si
    hay un carácter no permitido, también lo que va antes de él.

  También se deshizo una regla del primer arreglo: un carácter no permitido (DEL, salto de página) ya no hace
  que se cuenten corchetes, así que un JSON corriente con cientos de llaves y un carácter de control ya no se
  trata como secreto. Las pruebas están en `tests/test_sincronizador.py`; las que piden un comportamiento
  nuevo fallan con el código anterior. Intenta romperlo con las dos versiones (6.0.3 y 6.0.4) y con el lector
  en Python puro. Lo que quedó a propósito o sin comprobar, para que lo juzgues:
  - nada se probó contra kubectl ni go-yaml, que no estaban instalados: lo que el código y sus comentarios
    dicen de cómo leen un archivo es razonamiento;
  - un manifiesto de más de 2 MB que solo menciona «Secret» en un comentario ya no se copia;
  - `kind: '\x53ecret'` (entre comillas simples o sin comillas, donde YAML no resuelve escapes) se marca de
    más;
  - la holgura de 8 posiciones puede dar por «demasiado anidado» un YAML inválido con 185 a 200 niveles;
  - una clave `!!binary` justo después de «?» en un flujo no hace que el archivo se lea como YAML (no se
    encontró cómo declarar un Secret solo con eso);
  - los trozos solo se separan con «---» después de un salto de línea `\n`, y no se revisó si alguna capa de
    Go lee «KIND» como `kind` en un JSON;
  - un archivo hostil de 2 MB con miles de líneas «---» tarda unos 8 segundos en una laptop de 2017 (antes,
    unos 5).

## Qué entregar

1. Un commit por hallazgo, con su prueba (que falla antes de la corrección) y un mensaje que diga qué fallaba.
2. En el reporte, una tabla por área: hallazgo, gravedad (alta, media, baja), archivo y línea, corrección y
   prueba. Las áreas sin hallazgos se dicen explícitamente.
3. Lo que encuentres pero no corrijas (por ser una decisión de diseño o por salir del alcance), en una lista
   aparte con la razón.

## Criterios de aceptación

- Las 7 áreas quedan revisadas y reportadas.
- La prueba de PyYAML pasa en una copia nueva sin instalar a mano otra versión.
- `.venv/bin/python -m pytest -q`, `.venv/bin/ruff check .` y `.venv/bin/ruff format --check .` pasan.
- Ninguna corrección agrega escritura, ejecución de comandos o SQL libre al alcance del modelo.

## Fuera de alcance

- Funciones nuevas, cambios de diseño o reescrituras grandes.
- Probar contra QA o con datos reales.
- Instalar analizadores fuera del `.venv`; si hacen falta (bandit, pip-audit), pregúntalo antes.
- La interfaz web (la prueba T01).
