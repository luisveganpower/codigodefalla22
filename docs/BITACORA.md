# Bitácora del proyecto

Resumen de lo trabajado y de dónde vive cada cosa, para retomar el proyecto en cualquier equipo. La
historia viva (qué falta, criterios de aceptación) está en [PLAN.md](PLAN.md); el diseño, en
[ARQUITECTURA.md](ARQUITECTURA.md). Este archivo es el mapa general.

## Qué es este repositorio

El código del **agente de diagnóstico de incidencias**: un servicio en Python y FastAPI que reúne
evidencias en QA con herramientas de solo lectura y entrega un diagnóstico con referencias. No contiene
datos, nombres de sistemas ni código reales de la institución; todo lo de `ejemplos/` es ficticio.

## Estado al 25 de noviembre de 2026

Funciona, con 87 pruebas que pasan sin red:

- API, motor con límites, verificación de referencias y auditoría.
- Cinco herramientas acotadas, depurador de secretos y datos personales.
- Análisis de código (rutas FastAPI, funciones, SQL, TypeScript).
- Modo sin IA (solo evidencias; nada sale de la institución).
- Reporte legible en Markdown (`GET /incidencias/{id}/reporte`).
- Adaptador de Claude (probado sin red) y proveedor simulado.
- Configuración de Visual Studio Code e instaladores para Windows, WSL, Linux y macOS.

Pendiente (detalle y criterios en PLAN.md): probar los conectores reales contra QA, la primera llamada a
un modelo real, un segundo proveedor para comparar, autenticación con Keycloak, y el comando que sincroniza
el código desde Git o SVN.

## Historia de commits

1. Servicio base del agente con pruebas.
2. Despliegue: imagen sin privilegios y plantillas de Kubernetes de solo lectura.
3. Documentación: arquitectura, plan por fases y prompts.
4. Configuración para Visual Studio Code e instaladores.
5. Reporte legible del diagnóstico (fase 6).
6. Bitácora del proyecto.
7. Revisión completa del código y corrección de 10 hallazgos, cada uno con su prueba.

## Revisión de código del 25 de noviembre de 2026

Se revisó todo el repositorio buscando errores de funcionamiento y de seguridad. Lo corregido:

| Parte | Qué fallaba | Corrección |
| --- | --- | --- |
| Analizador | Un router cuyo prefijo es una constante se daba por inexistente | El prefijo se resuelve al final, con todas las constantes cargadas |
| Analizador | Dos diagnósticos simultáneos de la misma app podían leer un índice a medias | El índice se arma con candado y se publica completo |
| Depurador | En `Cookie:` solo se ocultaba la primera cookie | Las cookies se ocultan completas; se reconocen JSESSIONID, PHPSESSID, csrftoken y similares |
| Depurador | Un secreto con paréntesis no se ocultaba | Solo se respeta una llamada completa sin comillas, como `obtener_clave()` |
| Logs | Un pod que arranca hacía perder los logs de los demás | Cada pod se lee por separado; la nota dice cuál falló y por qué |
| Oracle | Una tabla accesible por sinónimo aparecía «sin columnas» | Se siguen los sinónimos; si no se ven las columnas, se dice «no se puede verificar» |
| Base | Un título largo podía no caber después de depurarlo (PostgreSQL) | Se recorta al largo de la columna |
| Base | Quién reporta, los comentarios y el origen de la evidencia se guardaban sin depurar | Se depuran antes de guardarse |
| Evidencias | La etiqueta `</evidencia>` en mayúsculas no se neutralizaba | Se neutraliza sin importar mayúsculas ni espacios |
| Reporte | Un «\|» o un salto de línea rompían la tabla de auditoría | Las celdas se escapan |

Lo que sigue pendiente de probar contra QA (conectores reales, primera llamada a un modelo) no cambió.

## Otros entregables del proyecto (fuera de este repositorio)

Durante el análisis se produjeron documentos que **no** van en este repositorio porque son de uso interno
o contienen información de la institución. Se entregaron por el chat, en un paquete comprimido aparte, y
deben guardarse en la unidad institucional, no en GitHub:

- Análisis de costos (punto 7), calculadora y cotizador interactivo.
- Reporte de diagnóstico de un incidente concreto (confidencial).
- Presentación del proyecto.
- Documento de software y justificación de herramientas para el área de TI.
- Lista de preguntas para el líder y prompt maestro.

Si se necesitan de nuevo, están en el historial del chat del proyecto.

## Cómo continuar

- **Trabajo del código:** se sigue en este repositorio. La nube y la laptop se mantienen al día entre sí
  con GitHub: una sube (`push`) y la otra baja (`pull`).
- **Decisiones que desbloquean lo pendiente:** autorización por escrito para un proveedor de IA, elección
  del segundo proveedor (OpenAI o Gemini), y los accesos de solo lectura a QA (VPN, kubeconfig, cuenta
  Oracle de metadatos). Ver las decisiones pendientes al final de PLAN.md.
- **Instalación en la laptop:** [INSTALACION.md](INSTALACION.md).
- **Seguimiento de tareas:** el plan por fases también está cargado en un gestor de proyectos privado,
  con implementación, pruebas, entregables y requisitos de cada fase. PLAN.md sigue siendo la referencia
  dentro del repositorio.
