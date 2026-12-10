# Despliegue en Kubernetes de QA

Plantillas para que infraestructura las revise y adapte. **No están probadas contra un clúster**:
se validó solo su sintaxis. Los valores en MAYÚSCULAS son marcadores por reemplazar.

| Archivo | Qué crea | Quién lo revisa |
| --- | --- | --- |
| `k8s/01-rbac-lectura.yaml` | Cuenta de servicio y permisos de solo lectura por namespace | Infraestructura y seguridad |
| `k8s/02-configuracion.yaml` | Ajustes no sensibles, el catálogo de apps y la llave conocida del servidor de bitácoras | Equipo del agente |
| `k8s/03-secretos.ejemplo.yaml` | Ejemplo de los secretos; los crea el gestor de secretos | Seguridad |
| `k8s/04-despliegue.yaml` | El servicio del agente, sin privilegios y con disco de solo lectura | Infraestructura |
| `k8s/05-red.yaml` | Red cerrada: solo API de Kubernetes, Oracle, servidor de bitácoras, base propia y proxy | Redes y seguridad |

## Orden sugerido

1. Crear el namespace `agente-diagnostico`.
2. Aplicar `01-rbac-lectura.yaml` (un Role y un RoleBinding por cada namespace de aplicación).
3. Comprobar los permisos con los comandos `kubectl auth can-i` que trae el archivo.
4. Crear los secretos con el gestor institucional.
5. Aplicar configuración, despliegue y red.
6. Arrancar en **modo sin IA** (`AGENTE_PROVEEDOR=ninguno`) para validar los conectores sin que nada salga.
7. Con la autorización por escrito, cambiar el proveedor y abrir la salida por el proxy.

## Bitácoras fuera de Kubernetes (SFTP)

El agente también lee archivos de log de un servidor de bitácoras, por SFTP y en solo lectura. Las plantillas
lo traen apagado (`AGENTE_CONECTOR_BITACORAS: "simulado"`). Para activarlo:

1. En una laptop con la VPN, correr `agente-probar-bitacoras` (ver `docs/INSTALACION.md`): comprueba la cuenta
   y, después de comparar la huella con TI, registra la llave del servidor en `~/.ssh/known_hosts_agente`.
2. Copiar esa línea al ConfigMap `agente-diagnostico-hosts-conocidos` de `02-configuracion.yaml`. Es una llave
   pública, no un secreto, pero lleva el nombre del servidor: el archivo real no se sube al repositorio.
3. Poner la cuenta y su contraseña en el Secret (`AGENTE_BITACORAS_USUARIO` y `AGENTE_BITACORAS_CLAVE`).
4. En `02-configuracion.yaml`: el servidor en `AGENTE_BITACORAS_SERVIDOR` y `AGENTE_CONECTOR_BITACORAS: "real"`.
5. En `05-red.yaml`: la dirección del servidor en la regla del puerto 22.

Sin la llave registrada el servicio no arranca con el conector real: prefiere fallar a confiar en un servidor
desconocido. Con un conector en `simulado` dentro del ambiente `qa`, el agente lo avisa en el log al arrancar:
esas lecturas no vienen de QA.

## Interfaz web

El mismo servicio sirve la interfaz en `/ui/` (puerto 8000 del contenedor, 80 del Service). No abre nada nuevo
en la red ni agrega permisos: usa la API con la misma credencial. Con `AGENTE_INTERFAZ_WEB: "false"` queda
solo la API.

## Pendiente de definir con infraestructura

- Cómo se llena el volumen `/repos` con el código de la versión desplegada (fase 4 del plan).
- La base propia del agente: PostgreSQL o un esquema Oracle exclusivo.
- La imagen base aprobada y el registro de imágenes.
