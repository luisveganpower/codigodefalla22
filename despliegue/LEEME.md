# Despliegue en Kubernetes de QA

Plantillas para que infraestructura las revise y adapte. **No están probadas contra un clúster**:
se validó solo su sintaxis. Los valores en MAYÚSCULAS son marcadores por reemplazar.

| Archivo | Qué crea | Quién lo revisa |
| --- | --- | --- |
| `k8s/01-rbac-lectura.yaml` | Cuenta de servicio y permisos de solo lectura por namespace | Infraestructura y seguridad |
| `k8s/02-configuracion.yaml` | Ajustes no sensibles y el catálogo de apps | Equipo del agente |
| `k8s/03-secretos.ejemplo.yaml` | Ejemplo de los secretos; los crea el gestor de secretos | Seguridad |
| `k8s/04-despliegue.yaml` | El servicio del agente, sin privilegios y con disco de solo lectura | Infraestructura |
| `k8s/05-red.yaml` | Red cerrada: solo API de Kubernetes, Oracle, base propia y proxy | Redes y seguridad |

## Orden sugerido

1. Crear el namespace `agente-diagnostico`.
2. Aplicar `01-rbac-lectura.yaml` (un Role y un RoleBinding por cada namespace de aplicación).
3. Comprobar los permisos con los comandos `kubectl auth can-i` que trae el archivo.
4. Crear los secretos con el gestor institucional.
5. Aplicar configuración, despliegue y red.
6. Arrancar en **modo sin IA** (`AGENTE_PROVEEDOR=ninguno`) para validar los conectores sin que nada salga.
7. Con la autorización por escrito, cambiar el proveedor y abrir la salida por el proxy.

## Pendiente de definir con infraestructura

- Cómo se llena el volumen `/repos` con el código de la versión desplegada (fase 4 del plan).
- La base propia del agente: PostgreSQL o un esquema Oracle exclusivo.
- La imagen base aprobada y el registro de imágenes.
