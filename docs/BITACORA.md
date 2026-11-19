# Bitácora del proyecto

Resumen de lo trabajado y de dónde vive cada cosa, para retomar el proyecto en cualquier equipo. La
historia viva (qué falta, criterios de aceptación) está en [PLAN.md](PLAN.md); el diseño, en
[ARQUITECTURA.md](ARQUITECTURA.md). Este archivo es el mapa general.

## Qué es este repositorio

El código del **agente de diagnóstico de incidencias**: un servicio en Python y FastAPI que reúne
evidencias en QA con herramientas de solo lectura y entrega un diagnóstico con referencias. No contiene
datos, nombres de sistemas ni código reales de la institución; todo lo de `ejemplos/` es ficticio.

## Estado al 19 de noviembre de 2026

Funciona, con 71 pruebas que pasan sin red:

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
