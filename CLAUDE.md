# Reglas del proyecto para Claude Code

Agente de diagnóstico de incidencias: servicio en Python y FastAPI que reúne evidencias en QA con
herramientas de solo lectura y entrega un diagnóstico con referencias. Lee `docs/ARQUITECTURA.md` antes de
cambiar el motor, las herramientas o los conectores.

## Comandos

```bash
uv pip install -e ".[dev]"     # instalar
pytest                         # pruebas (deben pasar todas, sin red)
ruff format . && ruff check .  # formato y revisión
agente-catalogo --catalogo ejemplos/apps.yaml  # revisa el catálogo; con el real lo corre una persona
agente-sincronizar --catalogo ejemplos/apps.yaml  # termina en 1: ninguna app de ejemplo declara origen_codigo; con el real lo corre una persona
agente-probar-oracle --servidor HOST --puerto PUERTO --base BASE --usuario CUENTA  # lo corre una persona
agente-probar-bitacoras --servidor HOST --usuario CUENTA --carpeta /ruta  # SFTP y llave del servidor; lo corre una persona
agente-evaluar evaluacion/casos
uvicorn agente_diagnostico.api.app:crear_app --factory
```

## Reglas que no se rompen

1. **Solo lectura.** Ningún conector ni herramienta escribe, borra, reinicia, ejecuta comandos o recibe SQL
   libre. No agregues una terminal ni un ejecutor genérico.
2. **Todo pasa por `RegistroHerramientas`.** Ahí se validan argumentos y ámbito, se depura, se reduce y se
   audita. Ninguna lectura lo esquiva.
3. **Nada llega al modelo sin depurar.** Lo que se guarda en la base también va depurado.
4. **Sin datos reales en el repositorio.** Nada de nombres de sistemas, direcciones, usuarios, logs ni
   código de las aplicaciones. Los ejemplos son ficticios y deben seguir siéndolo.
5. **No leas** `.env`, `config/*.local.yaml`, `repos/`, `evaluacion/casos-reales/` ni `conocimiento/`.
6. **El motor no conoce a ningún proveedor.** Lo específico de un SDK vive en su adaptador, dentro de
   `proveedores/`. Usa el SDK oficial de cada proveedor y consulta su documentación vigente.
7. **Las instrucciones del sistema son fijas.** No les agregues fechas, identificadores ni nada que cambie
   entre corridas: rompe la caché del proveedor. Lo variable va en el primer mensaje.

## Convenciones

- Código, comentarios y documentos en español. Nombres del dominio como en el documento: incidencia,
  evidencia, diagnóstico, herramienta.
- Cada cambio de comportamiento lleva su prueba. Las pruebas usan los conectores simulados y el proveedor
  simulado: nunca la red ni QA.
- Los errores esperados de una herramienta se lanzan como `ErrorHerramienta` o `ErrorConector`: el modelo
  los recibe como resultado con error y puede corregir su consulta.
- Una herramienta nueva: hereda de `Herramienta`, declara `Argumentos` con `extra="forbid"`, devuelve
  `EvidenciaCruda` y se registra en `herramientas/__init__.py`.
- Un proveedor nuevo: cumple `ProveedorIA` y `SesionModelo`, guarda el historial en formato nativo y trae
  pruebas con un cliente falso.

## Antes de terminar

Corre `pytest` y `ruff check .`. Di con claridad qué probaste y qué no; lo que dependa de QA o de un
proveedor real queda señalado como pendiente.

## Subir al SVN

El repositorio oficial es la rama de mantenimiento del SVN institucional. La carpeta del proyecto es su copia
de trabajo y git ya no se usa para entregar. Al terminar cada cambio, súbelo:

1. `pytest`, `ruff check .` y `ruff format --check .` pasan.
2. `svn status`: incluye con `svn add RUTA` cada archivo nuevo que sea del proyecto. No uses `svn add *` ni
   `--no-ignore`: lo que se nombra o entra por un comodín se agrega aunque el SVN lo ignore. Nunca subas
   `.env` ni otro `.env.*` (salvo `.env.example`), `config/*.local.yaml`, `repos/`,
   `evaluacion/casos-reales/`, `conocimiento/`, `.venv` ni cachés.
3. Revisa solo lo que se va a subir, nunca la carpeta entera: `svn diff | gitleaks stdin --redact` no
   encuentra secretos, y la revisión del prompt C de `docs/PROMPTS.md` no encuentra nombres reales,
   direcciones ni datos personales (regla 4), que gitleaks no detecta. No uses `gitleaks git` ni
   `gitleaks detect` (revisan el historial del `.git` viejo) ni `gitleaks dir .` (lee `repos/` y
   `config/*.local.yaml`).
4. `svn commit` con un mensaje en español que diga qué cambió y qué se revisó, sin nombres reales,
   direcciones ni cuentas: el mensaje queda en el historial. Después, `svn update`.

Necesita la VPN. Si el SVN no responde, pide una contraseña o pide aceptar un certificado, no lo resuelvas
tú (nada de `--password` ni `--trust-server-cert-failures`): dilo y deja la subida pendiente para que la
atienda una persona. La dirección del SVN no va en el repositorio.
