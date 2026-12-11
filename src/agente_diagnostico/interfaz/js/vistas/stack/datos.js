// Lo que muestra la sección «Stack técnico»: tecnología, dependencias, despliegue, secuencia, datos, flujo y catálogo.
// Cada dato sale del código y de los manifiestos del proyecto (pyproject.toml, despliegue/k8s/, modelos.py,
// almacenamiento/tablas.py, catalogo.py, config.py y api/app.py). Aquí no se inventa ninguno: la prueba
// tests/test_interfaz_stack.py compara estas listas con el código y falla si quedan desactualizadas.

/* ------------------------------------------------------------------ Tecnología por capa */

export const CAPAS_DE_TECNOLOGIA = [
  { id: 'servicio', nombre: 'Lenguaje y servidor' },
  { id: 'api', nombre: 'API y validación' },
  { id: 'datos', nombre: 'Datos' },
  { id: 'conectores', nombre: 'Conectores de solo lectura' },
  { id: 'ia', nombre: 'Proveedor de IA' },
  { id: 'seguridad', nombre: 'Seguridad' },
  { id: 'interfaz', nombre: 'Interfaz web' },
  { id: 'despliegue', nombre: 'Contenedor y despliegue' },
  { id: 'calidad', nombre: 'Calidad y herramientas' },
];

export const TECNOLOGIAS = [
  { capa: 'servicio', nombre: 'Python', version: '3.11 o superior (imagen: 3.12)', funcion: 'Lenguaje del servicio, de los comandos y de las pruebas.', donde: 'src/agente_diagnostico/' },
  { capa: 'servicio', nombre: 'Uvicorn', version: '0.30 o superior', funcion: 'Servidor ASGI. Escucha en el puerto 8000 del contenedor.', donde: 'Dockerfile (CMD)' },

  { capa: 'api', nombre: 'FastAPI', version: '0.115 o superior', funcion: 'API REST con validación de entrada y salida y documentación Swagger en /docs.', donde: 'api/app.py' },
  { capa: 'api', nombre: 'Pydantic', version: '2.7 o superior', funcion: 'Modelos y esquemas. Los de entrada rechazan campos desconocidos (extra = forbid).', donde: 'modelos.py, catalogo.py, herramientas/' },
  { capa: 'api', nombre: 'pydantic-settings', version: '2.3 o superior', funcion: 'Configuración por variables de entorno con prefijo AGENTE_ y archivo .env.', donde: 'config.py' },

  { capa: 'datos', nombre: 'SQLAlchemy', version: '2.0 o superior', funcion: 'Acceso a la base propia del agente. Las mismas seis tablas sirven en SQLite, PostgreSQL y Oracle.', donde: 'almacenamiento/' },
  { capa: 'datos', nombre: 'SQLite', version: 'incluido en Python', funcion: 'Base por omisión (archivo local o memoria) para desarrollo, demostración y pruebas.', donde: 'config.py (bd_url)' },
  { capa: 'datos', nombre: 'PostgreSQL con psycopg 3', version: '3.1 o superior (extra postgres)', funcion: 'Base propia del agente en QA. La política de red deja el puerto 5432.', donde: 'despliegue/k8s/05-red.yaml' },
  { capa: 'datos', nombre: 'PyYAML', version: '6.0 o superior', funcion: 'Carga del catálogo de aplicaciones con yaml.safe_load.', donde: 'catalogo.py' },

  { capa: 'conectores', nombre: 'Cliente oficial de Kubernetes', version: '30 o superior (extra k8s)', funcion: 'Lee pods, logs, eventos y los ConfigMaps permitidos. Solo get, list y watch.', donde: 'conectores/kubernetes_real.py' },
  { capa: 'conectores', nombre: 'python-oracledb', version: '2.2 o superior (extra oracle)', funcion: 'Metadatos de Oracle: ALL_TAB_COLUMNS, ALL_SYNONYMS y ALL_OBJECTS, con variables de enlace.', donde: 'conectores/oracle_real.py' },
  { capa: 'conectores', nombre: 'Paramiko', version: '3.4 o superior (extra sftp)', funcion: 'SFTP de solo lectura al servidor de bitácoras, con la llave del servidor verificada.', donde: 'conectores/bitacoras_sftp.py' },
  { capa: 'conectores', nombre: 'ast (biblioteca estándar)', version: 'incluido en Python', funcion: 'El analizador de repositorios lee el árbol sintáctico de Python y busca patrones en TypeScript. No ejecuta el código de las apps.', donde: 'conectores/repositorio.py' },

  { capa: 'ia', nombre: 'anthropic (SDK oficial)', version: '1.0 o superior (extra anthropic)', funcion: 'Adaptador del proveedor. Plataformas previstas: anthropic, bedrock, vertex y foundry.', donde: 'proveedores/adaptador_anthropic.py' },
  { capa: 'ia', nombre: 'Interfaz neutral de proveedor', version: 'propia', funcion: 'El motor solo conoce ProveedorIA y SesionModelo. Cambiar de proveedor no toca el motor ni las herramientas.', donde: 'proveedores/base.py' },
  { capa: 'ia', nombre: 'Proveedor simulado', version: 'propio', funcion: 'Sigue un guion fijo. Permite demostraciones y pruebas sin red ni costo.', donde: 'proveedores/simulado.py' },

  { capa: 'seguridad', nombre: 'Depurador por reglas (re)', version: 'propio', funcion: 'Quita tokens, contraseñas, llaves, RFC, CURP, correos, IP y hosts internos antes de guardar y de enviar.', donde: 'seguridad/depurador.py' },
  { capa: 'seguridad', nombre: 'Clave de API', version: 'encabezado X-API-Key', funcion: 'Se compara en tiempo constante (hmac.compare_digest). En QA el servicio no arranca sin ella.', donde: 'api/app.py' },
  { capa: 'seguridad', nombre: 'Política de contenido (CSP)', version: 'propia', funcion: 'La interfaz solo carga archivos propios: sin scripts ni estilos en línea y sin recursos de terceros.', donde: 'api/app.py' },

  { capa: 'interfaz', nombre: 'HTML, CSS y JavaScript', version: 'módulos ES nativos', funcion: 'Sin empaquetador, sin npm y sin bibliotecas de terceros. Los archivos los sirve el mismo servicio en /ui.', donde: 'interfaz/' },
  { capa: 'interfaz', nombre: 'SVG y canvas 2D', version: 'nativos', funcion: 'Los diagramas de esta sección y la vista 3D de la arquitectura se dibujan con código propio.', donde: 'interfaz/js/' },

  { capa: 'despliegue', nombre: 'Docker', version: 'imagen base python:3.12-slim', funcion: 'Imagen sin privilegios (usuario 10001). El sincronizador de código no va en la imagen.', donde: 'Dockerfile' },
  { capa: 'despliegue', nombre: 'Kubernetes', version: 'manifiestos propios', funcion: 'Deployment de una réplica, Service, ConfigMaps, Secret, RBAC de solo lectura y NetworkPolicy.', donde: 'despliegue/k8s/' },

  { capa: 'calidad', nombre: 'pytest', version: '8 o superior', funcion: 'Pruebas sin red: usan conectores y proveedor simulados.', donde: 'tests/' },
  { capa: 'calidad', nombre: 'httpx', version: '0.27 o superior', funcion: 'Cliente de las pruebas de la API (TestClient de FastAPI).', donde: 'tests/' },
  { capa: 'calidad', nombre: 'Ruff', version: '0.5 o superior', funcion: 'Revisión y formato del código. Líneas de 110 caracteres.', donde: 'pyproject.toml' },
  { capa: 'calidad', nombre: 'Hatchling', version: 'sistema de construcción', funcion: 'Construye el paquete agente-diagnostico.', donde: 'pyproject.toml' },
  { capa: 'calidad', nombre: 'uv', version: 'instalador', funcion: 'Crea el entorno virtual e instala el proyecto: uv pip install -e ".[dev]".', donde: 'scripts/instalar.ps1' },
];

/* ------------------------------------------------------------------ Dependencias de Python (pyproject.toml) */

export const GRUPOS_DE_DEPENDENCIA = {
  nucleo: { nombre: 'Núcleo', instalacion: 'Siempre se instalan.' },
  anthropic: { nombre: 'Extra anthropic', instalacion: 'pip install ".[anthropic]"' },
  k8s: { nombre: 'Extra k8s', instalacion: 'pip install ".[k8s]"' },
  oracle: { nombre: 'Extra oracle', instalacion: 'pip install ".[oracle]"' },
  sftp: { nombre: 'Extra sftp', instalacion: 'pip install ".[sftp]"' },
  postgres: { nombre: 'Extra postgres', instalacion: 'pip install ".[postgres]"' },
  dev: { nombre: 'Desarrollo', instalacion: 'pip install -e ".[dev]"' },
};

export const DEPENDENCIAS = [
  { paquete: 'fastapi', version: '>=0.115', grupo: 'nucleo', uso: 'API REST y documentación Swagger.', donde: 'api/app.py' },
  { paquete: 'uvicorn', version: '>=0.30', grupo: 'nucleo', uso: 'Servidor ASGI.', donde: 'Dockerfile' },
  { paquete: 'pydantic', version: '>=2.7', grupo: 'nucleo', uso: 'Modelos, esquemas de las herramientas y catálogo.', donde: 'modelos.py, catalogo.py' },
  { paquete: 'pydantic-settings', version: '>=2.3', grupo: 'nucleo', uso: 'Ajustes AGENTE_* desde el entorno.', donde: 'config.py' },
  { paquete: 'sqlalchemy', version: '>=2.0', grupo: 'nucleo', uso: 'Base propia: SQLite, PostgreSQL u Oracle.', donde: 'almacenamiento/' },
  { paquete: 'pyyaml', version: '>=6.0', grupo: 'nucleo', uso: 'Lectura del catálogo de aplicaciones.', donde: 'catalogo.py' },
  { paquete: 'anthropic', version: '>=1.0', grupo: 'anthropic', uso: 'SDK oficial del proveedor de IA.', donde: 'proveedores/adaptador_anthropic.py' },
  { paquete: 'kubernetes', version: '>=30', grupo: 'k8s', uso: 'Cliente oficial de Kubernetes.', donde: 'conectores/kubernetes_real.py' },
  { paquete: 'oracledb', version: '>=2.2', grupo: 'oracle', uso: 'Controlador de Oracle.', donde: 'conectores/oracle_real.py' },
  { paquete: 'paramiko', version: '>=3.4', grupo: 'sftp', uso: 'SFTP hacia el servidor de bitácoras.', donde: 'conectores/bitacoras_sftp.py' },
  { paquete: 'psycopg[binary]', version: '>=3.1', grupo: 'postgres', uso: 'Controlador de PostgreSQL para SQLAlchemy.', donde: 'almacenamiento/ (bd_url)' },
  { paquete: 'pytest', version: '>=8', grupo: 'dev', uso: 'Pruebas.', donde: 'tests/' },
  { paquete: 'httpx', version: '>=0.27', grupo: 'dev', uso: 'Cliente de pruebas de la API.', donde: 'tests/' },
  { paquete: 'httpx2', version: '', grupo: 'dev', uso: 'Declarado en el grupo de desarrollo, sin versión mínima.', donde: 'pyproject.toml' },
  { paquete: 'ruff', version: '>=0.5', grupo: 'dev', uso: 'Revisión y formato del código.', donde: 'pyproject.toml' },
];

export const COMANDOS = [
  { nombre: 'uvicorn agente_diagnostico.api.app:crear_app --factory', uso: 'Arranca la API y la interfaz web.', quien: 'El servicio' },
  { nombre: 'agente-evaluar', uso: 'Corre los casos de causa conocida y mide el acierto.', quien: 'Desarrollo' },
  { nombre: 'agente-catalogo', uso: 'Revisa el catálogo de aplicaciones y marca lo que le falta a cada app.', quien: 'Una persona' },
  { nombre: 'agente-sincronizar', uso: 'Copia el código de cada app desde SVN o git a su carpeta de solo lectura. No va en la imagen.', quien: 'Una persona, fuera del clúster' },
  { nombre: 'agente-probar-oracle', uso: 'Prueba el acceso a Oracle sin leer datos.', quien: 'Una persona' },
  { nombre: 'agente-probar-bitacoras', uso: 'Registra la llave del servidor de bitácoras tras confirmar su huella.', quien: 'Una persona' },
];

/* ------------------------------------------------------------------ Despliegue (despliegue/k8s/ y Dockerfile) */

export const RECURSOS_K8S = [
  { tipo: 'ServiceAccount', nombre: 'agente-diagnostico', archivo: '01-rbac-lectura.yaml', nota: 'Identidad del pod. Vive en el namespace del agente.' },
  { tipo: 'Role y RoleBinding', nombre: 'agente-diagnostico-lectura', archivo: '01-rbac-lectura.yaml', nota: 'Uno por namespace de aplicación: pods, pods/log y events con get, list y watch; ConfigMaps solo los nombrados, con get. Sin exec, sin secrets y sin escritura.' },
  { tipo: 'ConfigMap', nombre: 'agente-diagnostico-config', archivo: '02-configuracion.yaml', nota: 'Variables AGENTE_* no sensibles.' },
  { tipo: 'ConfigMap', nombre: 'agente-diagnostico-catalogo', archivo: '02-configuracion.yaml', nota: 'El catálogo apps.yaml. Se monta en /config, en solo lectura.' },
  { tipo: 'ConfigMap', nombre: 'agente-diagnostico-hosts-conocidos', archivo: '02-configuracion.yaml', nota: 'Llave pública del servidor de bitácoras. Se monta en /config-ssh; el pod arranca aunque falte.' },
  { tipo: 'Secret', nombre: 'agente-diagnostico-secretos', archivo: '03-secretos.ejemplo.yaml', nota: 'Ejemplo con marcadores. El real sale del gestor de secretos institucional.' },
  { tipo: 'Deployment', nombre: 'agente-diagnostico', archivo: '04-despliegue.yaml', nota: 'Una réplica. Usuario 10001, sistema de archivos de solo lectura, sin capacidades. Solicita 100m de CPU y 256Mi; límite de 1 CPU y 1Gi. Probes GET /salud.' },
  { tipo: 'Service', nombre: 'agente-diagnostico', archivo: '04-despliegue.yaml', nota: 'Puerto 80 hacia el 8000 del contenedor.' },
  { tipo: 'PersistentVolumeClaim', nombre: 'agente-diagnostico-repos', archivo: 'referenciado en 04-despliegue.yaml', nota: 'Copias del código de las apps, montadas en /repos en solo lectura. Los manifiestos no lo crean: se prepara aparte.' },
  { tipo: 'NetworkPolicy', nombre: 'agente-diagnostico', archivo: '05-red.yaml', nota: 'Se niega todo y se abre solo lo necesario. Entrada: el 8000 desde el namespace autorizado. Salida: DNS, API de Kubernetes, Oracle, bitácoras, base propia y proxy.' },
];

export const SALIDAS_DE_RED = [
  { destino: 'DNS del clúster (kube-system)', puerto: '53 TCP y UDP', para: 'Resolver nombres.' },
  { destino: 'API de Kubernetes', puerto: '443 TCP', para: 'Leer pods, logs, eventos y ConfigMaps permitidos.' },
  { destino: 'Oracle de QA', puerto: '1521 TCP', para: 'Solo metadatos de tablas y columnas.' },
  { destino: 'Servidor de bitácoras', puerto: '22 TCP', para: 'SFTP de solo lectura. Se quita si no se usa.' },
  { destino: 'Base propia del agente', puerto: '5432 TCP', para: 'Historial, evidencias, auditoría y consumo.' },
  { destino: 'Proxy institucional', puerto: '3128 TCP (marcador)', para: 'Única salida a internet, hacia el proveedor de IA por HTTPS.' },
];

// Variables de entorno: «defecto» es el valor del código (config.py). «nombre» lleva el prefijo AGENTE_.
export const AJUSTES = [
  { grupo: 'General', nombre: 'AGENTE_AMBIENTE', defecto: 'local', opciones: 'local | qa', nota: 'En QA el servicio exige autenticación.' },
  { grupo: 'General', nombre: 'AGENTE_CATALOGO_APPS', defecto: 'ejemplos/apps.yaml', opciones: '', nota: 'Ruta del catálogo de aplicaciones. En el clúster: /config/apps.yaml.' },
  { grupo: 'General', nombre: 'AGENTE_BD_URL', defecto: 'sqlite:///./agente.db', opciones: 'SQLite, PostgreSQL u Oracle', nota: 'Base propia. En QA va en el Secret.' },
  { grupo: 'General', nombre: 'AGENTE_INTERFAZ_WEB', defecto: 'true', opciones: 'true | false', nota: 'Con false queda solo la API.' },
  { grupo: 'Proveedor de IA', nombre: 'AGENTE_PROVEEDOR', defecto: 'ninguno', opciones: 'ninguno | simulado | anthropic', nota: 'ninguno es el modo sin IA: solo recolecta evidencias.' },
  { grupo: 'Proveedor de IA', nombre: 'AGENTE_MODELO', defecto: 'claude-opus-5-5', opciones: '', nota: 'Modelo que usa el adaptador.' },
  { grupo: 'Proveedor de IA', nombre: 'AGENTE_ESFUERZO', defecto: 'high', opciones: 'low | medium | high | xhigh | max', nota: 'Profundidad de razonamiento.' },
  { grupo: 'Proveedor de IA', nombre: 'AGENTE_PLATAFORMA_ANTHROPIC', defecto: 'anthropic', opciones: 'anthropic | bedrock | vertex | foundry', nota: 'Plataforma desde la que se llama al modelo.' },
  { grupo: 'Conectores', nombre: 'AGENTE_CONECTOR_KUBERNETES', defecto: 'simulado', opciones: 'simulado | real', nota: 'Pods, logs, eventos y ConfigMaps.' },
  { grupo: 'Conectores', nombre: 'AGENTE_CONECTOR_ORACLE', defecto: 'simulado', opciones: 'simulado | real', nota: 'Metadatos de tablas y columnas.' },
  { grupo: 'Conectores', nombre: 'AGENTE_CONECTOR_BITACORAS', defecto: 'simulado', opciones: 'simulado | real', nota: 'Archivos del servidor de bitácoras por SFTP.' },
  { grupo: 'Conectores', nombre: 'AGENTE_KUBERNETES_EN_CLUSTER', defecto: 'true', opciones: 'true | false', nota: 'Con true usa la cuenta del pod; con false, un kubeconfig.' },
  { grupo: 'Límites por diagnóstico', nombre: 'AGENTE_MAX_CICLOS', defecto: '12', opciones: '1 a 50', nota: 'Vueltas con el modelo.' },
  { grupo: 'Límites por diagnóstico', nombre: 'AGENTE_MAX_LLAMADAS_HERRAMIENTA', defecto: '24', opciones: '1 a 200', nota: 'Consultas permitidas.' },
  { grupo: 'Límites por diagnóstico', nombre: 'AGENTE_MAX_TOKENS_TOTALES', defecto: '400000', opciones: '', nota: 'Tokens entre entrada, salida y caché.' },
  { grupo: 'Límites por diagnóstico', nombre: 'AGENTE_MAX_SEGUNDOS', defecto: '600', opciones: '', nota: 'Tiempo total.' },
  { grupo: 'Límites por diagnóstico', nombre: 'AGENTE_MAX_BYTES_POR_RESULTADO', defecto: '12000', opciones: '', nota: 'Tamaño máximo de cada evidencia reducida.' },
  { grupo: 'Límites por diagnóstico', nombre: 'AGENTE_MAX_BYTES_EVIDENCIA', defecto: '200000', opciones: '', nota: 'Volumen total de evidencia.' },
  { grupo: 'Límites por diagnóstico', nombre: 'AGENTE_MAX_USD_POR_DIAGNOSTICO', defecto: '1.5', opciones: '', nota: 'Gasto por diagnóstico, en dólares.' },
  { grupo: 'Límites por diagnóstico', nombre: 'AGENTE_MAX_USD_MES', defecto: '100', opciones: '', nota: 'Presupuesto mensual, en dólares.' },
  { grupo: 'Seguridad', nombre: 'AGENTE_AUTENTICACION', defecto: 'api_key', opciones: 'api_key | ninguna', nota: 'Sin autenticación solo se permite en ambiente local.' },
  { grupo: 'Seguridad', nombre: 'AGENTE_ENMASCARAR_IPS', defecto: 'true', opciones: 'true | false', nota: 'El depurador quita direcciones IP.' },
];

// Nombres de las variables que van en el Secret (03-secretos.ejemplo.yaml). Nunca llevan valor aquí.
export const SECRETOS = [
  'AGENTE_API_KEY',
  'AGENTE_BD_URL',
  'AGENTE_ORACLE_USUARIO',
  'AGENTE_ORACLE_CLAVE',
  'AGENTE_ORACLE_DSN',
  'AGENTE_BITACORAS_USUARIO',
  'AGENTE_BITACORAS_CLAVE',
  'ANTHROPIC_API_KEY',
];

/* ------------------------------------------------------------------ Secuencia de un diagnóstico */

export const PARTICIPANTES = [
  { id: 'persona', nombre: 'Persona', detalle: 'soporte, QA o desarrollo', actor: true },
  { id: 'ui', nombre: 'Interfaz web', detalle: '/ui' },
  { id: 'api', nombre: 'API', detalle: 'FastAPI' },
  { id: 'motor', nombre: 'Motor', detalle: 'motor/agente.py' },
  { id: 'registro', nombre: 'Registro de herramientas', detalle: 'único punto de lectura' },
  { id: 'conectores', nombre: 'Conectores', detalle: 'solo lectura' },
  { id: 'qa', nombre: 'Fuentes en QA', detalle: 'K8s, Oracle, bitácoras, código' },
  { id: 'ia', nombre: 'Proveedor de IA', detalle: 'HTTPS vía proxy' },
  { id: 'bd', nombre: 'Base propia', detalle: 'seis tablas agente_*' },
];

// t: m = mensaje, r = respuesta (línea punteada), a = acción propia del participante,
// inicio / sino / fin = fragmento (loop o alt). asinc: el mensaje no espera respuesta.
export const SECUENCIA = [
  { t: 'm', de: 'persona', a: 'ui', texto: 'Registra la incidencia' },
  { t: 'm', de: 'ui', a: 'api', texto: 'POST /incidencias · X-API-Key' },
  { t: 'm', de: 'api', a: 'motor', texto: 'registrar(solicitud)' },
  { t: 'a', en: 'motor', texto: 'Valida la app y depura el texto' },
  { t: 'm', de: 'motor', a: 'bd', texto: 'Guarda la incidencia · recibida' },
  { t: 'r', de: 'api', a: 'ui', texto: '202 · id de la incidencia' },
  { t: 'm', de: 'api', a: 'motor', texto: 'diagnosticar(id) en segundo plano', asinc: true },
  { t: 'm', de: 'motor', a: 'bd', texto: 'Estado · en_proceso' },

  { t: 'inicio', tipo: 'loop', etiqueta: 'Recolección inicial', condicion: 'hasta 5 consultas fijas', desde: 'motor', hasta: 'qa' },
  { t: 'm', de: 'motor', a: 'registro', texto: 'ejecutar(herramienta, args)' },
  { t: 'a', en: 'registro', texto: 'Valida herramienta, args y ámbito' },
  { t: 'm', de: 'registro', a: 'conectores', texto: 'Lectura acotada' },
  { t: 'm', de: 'conectores', a: 'qa', texto: 'Consulta de solo lectura' },
  { t: 'r', de: 'qa', a: 'conectores', texto: 'Datos' },
  { t: 'r', de: 'conectores', a: 'registro', texto: 'Evidencia cruda' },
  { t: 'a', en: 'registro', texto: 'Depura y reduce' },
  { t: 'm', de: 'registro', a: 'bd', texto: 'Evidencia EV-0001 y auditoría' },
  { t: 'r', de: 'registro', a: 'motor', texto: 'Evidencia depurada y señales' },
  { t: 'fin' },

  { t: 'inicio', tipo: 'alt', etiqueta: 'Modo', condicion: 'sin proveedor de IA', desde: 'motor', hasta: 'bd' },
  { t: 'm', de: 'motor', a: 'bd', texto: 'Estado · evidencias_recolectadas' },
  { t: 'sino', condicion: 'con proveedor de IA autorizado' },
  { t: 'm', de: 'motor', a: 'bd', texto: 'Revisa el presupuesto del mes' },
  { t: 'inicio', tipo: 'loop', etiqueta: 'Ciclo con el modelo', condicion: 'hasta entregar o agotar un límite', desde: 'motor', hasta: 'ia' },
  { t: 'm', de: 'motor', a: 'ia', texto: 'Instrucciones fijas y evidencias' },
  { t: 'r', de: 'ia', a: 'motor', texto: 'Pide una herramienta' },
  { t: 'm', de: 'motor', a: 'registro', texto: 'ejecutar(llamada) · origen modelo' },
  { t: 'r', de: 'registro', a: 'motor', texto: 'Evidencia depurada (mismo camino)' },
  { t: 'm', de: 'motor', a: 'bd', texto: 'Registra el consumo' },
  { t: 'r', de: 'ia', a: 'motor', texto: 'entregar_diagnostico(…)' },
  { t: 'fin' },
  { t: 'a', en: 'motor', texto: 'Verifica evidencias citadas y ámbito' },
  { t: 'm', de: 'motor', a: 'bd', texto: 'Resultado · diagnosticada' },
  { t: 'fin' },

  { t: 'm', de: 'ui', a: 'api', texto: 'GET /incidencias/{id} cada pocos segundos' },
  { t: 'r', de: 'api', a: 'ui', texto: 'Estado, diagnóstico y evidencias' },
  { t: 'm', de: 'persona', a: 'ui', texto: 'Revisa y da su opinión' },
  { t: 'm', de: 'ui', a: 'api', texto: 'POST …/retroalimentacion' },
  { t: 'm', de: 'api', a: 'bd', texto: 'Guarda la opinión (depurada)' },
];

/* ------------------------------------------------------------------ Datos: tablas propias del agente */

// f: pk = llave primaria, idx = índice, uq = parte de una restricción única, nulo = admite NULL,
// ref = referencia lógica a agente_incidencias.id.
export const TABLAS = [
  {
    nombre: 'agente_incidencias',
    nota: 'La incidencia, ya depurada, y su estado.',
    columnas: [
      { n: 'id', t: 'String(40)', f: ['pk'] },
      { n: 'app', t: 'String(63)', f: ['idx'] },
      { n: 'titulo', t: 'String(200)', f: [] },
      { n: 'descripcion', t: 'Text', f: [] },
      { n: 'datos', t: 'Text (JSON)', f: [] },
      { n: 'estado', t: 'String(30)', f: ['idx'] },
      { n: 'mensaje_estado', t: 'Text', f: ['nulo'] },
      { n: 'reportada_por', t: 'String(120)', f: ['nulo'] },
      { n: 'creada', t: 'DateTime', f: [] },
      { n: 'actualizada', t: 'DateTime', f: [] },
    ],
  },
  {
    nombre: 'agente_evidencias',
    nota: 'Fragmentos depurados y reducidos, con id citable (EV-0001).',
    columnas: [
      { n: 'id', t: 'Integer', f: ['pk'] },
      { n: 'incidencia_id', t: 'String(40)', f: ['idx', 'uq', 'ref'] },
      { n: 'clave', t: 'String(12)', f: ['uq'] },
      { n: 'tipo', t: 'String(20)', f: [] },
      { n: 'app', t: 'String(63)', f: [] },
      { n: 'origen', t: 'String(400)', f: [] },
      { n: 'contenido', t: 'Text', f: [] },
      { n: 'bytes_originales', t: 'Integer', f: [] },
      { n: 'truncada', t: 'Boolean', f: [] },
      { n: 'depuraciones', t: 'Text (JSON)', f: [] },
      { n: 'creada', t: 'DateTime', f: [] },
    ],
  },
  {
    nombre: 'agente_auditoria',
    nota: 'Una fila por cada intento de lectura, permitido o denegado.',
    columnas: [
      { n: 'id', t: 'Integer', f: ['pk'] },
      { n: 'incidencia_id', t: 'String(40)', f: ['idx', 'ref'] },
      { n: 'momento', t: 'DateTime', f: [] },
      { n: 'origen', t: 'String(30)', f: [] },
      { n: 'herramienta', t: 'String(60)', f: [] },
      { n: 'argumentos', t: 'Text (JSON)', f: [] },
      { n: 'permitido', t: 'Boolean', f: [] },
      { n: 'motivo', t: 'Text', f: ['nulo'] },
      { n: 'evidencias', t: 'Text (JSON)', f: [] },
      { n: 'bytes_devueltos', t: 'Integer', f: [] },
      { n: 'duracion_ms', t: 'Integer', f: [] },
    ],
  },
  {
    nombre: 'agente_consumo',
    nota: 'Tokens y costo de cada llamada al modelo.',
    columnas: [
      { n: 'id', t: 'Integer', f: ['pk'] },
      { n: 'incidencia_id', t: 'String(40)', f: ['idx', 'ref'] },
      { n: 'momento', t: 'DateTime', f: ['idx'] },
      { n: 'proveedor', t: 'String(40)', f: [] },
      { n: 'modelo', t: 'String(80)', f: [] },
      { n: 'tokens_entrada', t: 'Integer', f: [] },
      { n: 'tokens_salida', t: 'Integer', f: [] },
      { n: 'tokens_cache_lectura', t: 'Integer', f: [] },
      { n: 'tokens_cache_escritura', t: 'Integer', f: [] },
      { n: 'costo_usd', t: 'Float', f: [] },
    ],
  },
  {
    nombre: 'agente_diagnosticos',
    nota: 'El resultado completo del diagnóstico, en JSON.',
    columnas: [
      { n: 'incidencia_id', t: 'String(40)', f: ['pk', 'ref'] },
      { n: 'resultado', t: 'Text (JSON)', f: [] },
      { n: 'creado', t: 'DateTime', f: [] },
    ],
  },
  {
    nombre: 'agente_retroalimentacion',
    nota: 'La opinión de quien revisó el diagnóstico.',
    columnas: [
      { n: 'id', t: 'Integer', f: ['pk'] },
      { n: 'incidencia_id', t: 'String(40)', f: ['idx', 'ref'] },
      { n: 'momento', t: 'DateTime', f: [] },
      { n: 'correcto', t: 'Boolean', f: [] },
      { n: 'comentario', t: 'Text', f: ['nulo'] },
      { n: 'autor', t: 'String(120)', f: ['nulo'] },
    ],
  },
];

// Todas las tablas hijas apuntan a agente_incidencias.id por incidencia_id. La base no declara llaves foráneas:
// es una referencia lógica que mantiene el almacén (almacenamiento/almacen.py).
export const RELACIONES = [
  { hija: 'agente_evidencias', cardinalidad: 'N', nota: 'Única por (incidencia_id, clave)' },
  { hija: 'agente_auditoria', cardinalidad: 'N', nota: '' },
  { hija: 'agente_consumo', cardinalidad: 'N', nota: '' },
  { hija: 'agente_diagnosticos', cardinalidad: '1', nota: 'Uno por incidencia' },
  { hija: 'agente_retroalimentacion', cardinalidad: 'N', nota: '' },
];

/* ------------------------------------------------------------------ Datos: estructuras de la API (modelos.py) */

export const MODELOS = [
  {
    nombre: 'SolicitudIncidencia',
    uso: 'Cuerpo de POST /incidencias. Rechaza campos desconocidos.',
    campos: [
      { n: 'app', t: 'texto, 1 a 63', d: 'Nombre exacto de una app del catálogo.' },
      { n: 'titulo', t: 'texto, 3 a 200', d: '' },
      { n: 'descripcion', t: 'texto, 3 a 8000', d: '' },
      { n: 'metodo', t: 'GET, POST, PUT, PATCH, DELETE, OPTIONS o HEAD', d: 'Opcional.' },
      { n: 'url', t: 'texto, hasta 2000', d: 'Opcional. Ruta de la petición que falla.' },
      { n: 'estatus_http', t: 'entero, 100 a 599', d: 'Opcional.' },
      { n: 'codigo_error', t: 'texto, hasta 40', d: 'Opcional. Por ejemplo, un código ORA-.' },
      { n: 'mensaje_error', t: 'texto, hasta 4000', d: 'Opcional.' },
      { n: 'reportada_por', t: 'texto, hasta 120', d: 'Opcional.' },
    ],
  },
  {
    nombre: 'Evidencia',
    uso: 'Fragmento ya depurado y citable. Sale en GET /incidencias/{id}/evidencias.',
    campos: [
      { n: 'id', t: 'EV- y cuatro dígitos', d: 'El modelo debe citarlo.' },
      { n: 'incidencia_id', t: 'texto', d: '' },
      { n: 'tipo', t: 'log, evento, codigo, ruta, oracle o configuracion', d: '' },
      { n: 'app', t: 'texto', d: '' },
      { n: 'origen', t: 'texto', d: 'De dónde se leyó, ya depurado.' },
      { n: 'contenido', t: 'texto', d: 'Depurado y reducido.' },
      { n: 'bytes_originales', t: 'entero', d: 'Tamaño antes de reducir.' },
      { n: 'truncada', t: 'booleano', d: '' },
      { n: 'depuraciones', t: 'mapa regla a conteo', d: 'Cuántos datos quitó cada regla, nunca los valores.' },
      { n: 'creada', t: 'fecha y hora', d: '' },
    ],
  },
  {
    nombre: 'Diagnostico',
    uso: 'Lo que entrega el modelo con entregar_diagnostico. Rechaza campos desconocidos.',
    campos: [
      { n: 'causa_probable', t: 'texto, 10 a 3000', d: '' },
      { n: 'confianza', t: 'decimal, 0 a 1', d: '' },
      { n: 'componente', t: 'objeto', d: 'app, archivo (opcional) y funcion (opcional).' },
      { n: 'hallazgos', t: 'lista, al menos 1', d: 'Cada uno: afirmacion (5 a 1500) y evidencias (ids, al menos 1).' },
      { n: 'accion_correctiva', t: 'texto, 5 a 4000', d: 'Es una propuesta: el agente no la aplica.' },
      { n: 'pendientes', t: 'lista de texto', d: 'Lo que faltó confirmar.' },
    ],
  },
  {
    nombre: 'ResultadoDiagnostico',
    uso: 'El resultado completo. Se guarda en agente_diagnosticos y sale en GET /incidencias/{id}.',
    campos: [
      { n: 'incidencia_id', t: 'texto', d: '' },
      { n: 'estado', t: 'EstadoIncidencia', d: 'Uno de los ocho estados.' },
      { n: 'diagnostico', t: 'Diagnostico o nulo', d: '' },
      { n: 'verificado', t: 'booleano', d: 'Verdadero si todas las referencias existen.' },
      { n: 'referencias_invalidas', t: 'lista de ids', d: '' },
      { n: 'observaciones', t: 'lista de texto', d: 'Señales deterministas de las herramientas.' },
      { n: 'evidencias', t: 'lista de ids', d: '' },
      { n: 'consumo', t: 'objeto', d: 'Tokens de entrada, salida y caché, costo en dólares y llamadas al modelo.' },
      { n: 'ciclos', t: 'entero', d: '' },
      { n: 'llamadas_herramienta', t: 'entero', d: '' },
      { n: 'duracion_s', t: 'decimal', d: '' },
      { n: 'mensaje', t: 'texto o nulo', d: 'Por qué terminó así, cuando no hay diagnóstico.' },
    ],
  },
];

/* ------------------------------------------------------------------ API REST */

export const ENDPOINTS = [
  { metodo: 'GET', ruta: '/salud', acceso: 'pública', uso: 'Estado, versión, ambiente, apps y herramientas. Es la prueba de vida del pod.' },
  { metodo: 'GET', ruta: '/catalogo', acceso: 'clave', uso: 'Apps que el agente puede diagnosticar y qué fuentes tiene cada una.' },
  { metodo: 'GET', ruta: '/configuracion', acceso: 'clave', uso: 'Modo, conectores, límites y herramientas. Sin secretos ni direcciones.' },
  { metodo: 'GET', ruta: '/ejemplos', acceso: 'clave', uso: 'Incidencias ficticias de causa conocida. En QA la lista viene vacía.' },
  { metodo: 'POST', ruta: '/incidencias', acceso: 'clave', uso: 'Registra una incidencia y responde 202. El diagnóstico corre en segundo plano; con esperar=true responde con el resultado.' },
  { metodo: 'GET', ruta: '/incidencias', acceso: 'clave', uso: 'Resumen de incidencias, de la más reciente a la más antigua. Filtros: app, estado, limite y desplazamiento.' },
  { metodo: 'GET', ruta: '/incidencias/{incidencia_id}', acceso: 'clave', uso: 'La incidencia con su estado y, cuando existe, el resultado del diagnóstico.' },
  { metodo: 'GET', ruta: '/incidencias/{incidencia_id}/evidencias', acceso: 'clave', uso: 'Evidencias depuradas con su id citable.' },
  { metodo: 'GET', ruta: '/incidencias/{incidencia_id}/auditoria', acceso: 'clave', uso: 'Cada intento de lectura, permitido o denegado.' },
  { metodo: 'GET', ruta: '/incidencias/{incidencia_id}/reporte', acceso: 'clave', uso: 'Reporte legible en Markdown.' },
  { metodo: 'POST', ruta: '/incidencias/{incidencia_id}/retroalimentacion', acceso: 'clave', uso: 'Registra si el diagnóstico fue correcto. Responde 201.' },
  { metodo: 'GET', ruta: '/incidencias/{incidencia_id}/retroalimentacion', acceso: 'clave', uso: 'Las opiniones registradas.' },
  { metodo: 'GET', ruta: '/consumo', acceso: 'clave', uso: 'Gasto del mes frente al presupuesto. Parámetros: anio y mes.' },
];

/* ------------------------------------------------------------------ Flujo: etapas y estados */

export const ETAPAS = [
  { n: 1, nombre: 'Registro', que: 'POST /incidencias comprueba que la app esté en el catálogo (si no, responde 422), depura el texto y guarda la incidencia con estado recibida.', donde: 'api/app.py, motor/agente.py (registrar)' },
  { n: 2, nombre: 'Recolección inicial', que: 'Hasta cinco consultas fijas según la URL, el método y el código de error de la incidencia. Pasan por el mismo registro de herramientas que las del modelo, con origen recolección inicial.', donde: 'motor/recoleccion.py' },
  { n: 3, nombre: 'Decisión de modo', que: 'Sin proveedor de IA termina aquí con evidencias y señales. Con proveedor, primero revisa el presupuesto del mes.', donde: 'motor/agente.py (_ejecutar)' },
  { n: 4, nombre: 'Ciclo con el modelo', que: 'Envía las instrucciones fijas y las evidencias, y atiende lo que pide: una herramienta o la entrega. En cada vuelta revisa los límites y registra el consumo.', donde: 'motor/agente.py, motor/presupuesto.py, proveedores/' },
  { n: 5, nombre: 'Registro de herramientas', que: 'Por cada llamada: la herramienta existe, queda cupo de consultas, los argumentos son válidos y la app está en el ámbito. Si pasa, ejecuta, depura contenido y origen, reduce, guarda la evidencia y audita. Si no, deniega y también audita.', donde: 'herramientas/registro.py' },
  { n: 6, nombre: 'Verificación de la entrega', que: 'El diagnóstico cumple el formato, cada hallazgo cita evidencias que existen y el componente es una app del ámbito. Si falla, el modelo tiene una oportunidad de corregir.', donde: 'motor/agente.py (_validar_entrega)' },
  { n: 7, nombre: 'Resultado', que: 'Guarda el resultado y el estado final. La persona lo consulta por la API o la interfaz, revisa evidencias y auditoría, y registra su opinión.', donde: 'almacenamiento/, api/app.py' },
];

// Todos los estados menos recibida y en_proceso son finales. «cuando» dice qué los provoca (motor/agente.py).
export const TRANSICIONES = [
  { a: 'evidencias_recolectadas', cuando: ['No hay proveedor de IA', '(AGENTE_PROVEEDOR = ninguno)'] },
  { a: 'diagnosticada', cuando: ['El modelo entrega un diagnóstico válido', '(verificado), o con observaciones', '(no verificado) tras un reintento'] },
  { a: 'sin_diagnostico', cuando: ['El modelo no entrega con la herramienta', 'tras un recordatorio, o su entrega', 'no cumple el formato'] },
  { a: 'limite_alcanzado', cuando: ['Se agotó el presupuesto del mes', 'o un límite del diagnóstico'] },
  { a: 'rechazada', cuando: ['El proveedor declina la petición'] },
  { a: 'error', cuando: ['Falla del proveedor', 'o error interno del agente'] },
];

export const HERRAMIENTAS = [
  { nombre: 'obtener_logs', fuente: 'Kubernetes o bitácoras', argumentos: 'app, contiene, lineas, minutos, pod, incluir_eventos, fuente, archivo' },
  { nombre: 'buscar_endpoint', fuente: 'Código', argumentos: 'app, metodo, ruta' },
  { nombre: 'localizar_funcion', fuente: 'Código', argumentos: 'app, nombre, contiene, max_resultados, llamadas_http' },
  { nombre: 'verificar_columna', fuente: 'Oracle', argumentos: 'app, tabla, columna, esquema' },
  { nombre: 'consultar_configuracion', fuente: 'ConfigMaps', argumentos: 'app, nombre, clave' },
];

/* ------------------------------------------------------------------ Catálogo de aplicaciones (catalogo.py) */

export const CAMPOS_DEL_CATALOGO = [
  { campo: 'nombre', tipo: 'texto', obligatorio: true, regla: 'Minúsculas, números y guiones; empieza con letra o número; hasta 63.', habilita: 'Identifica la app. La incidencia trae este nombre exacto.' },
  { campo: 'descripcion', tipo: 'texto', obligatorio: false, regla: '', habilita: 'Solo se muestra.' },
  { campo: 'tipo', tipo: 'backend | frontend | otro', obligatorio: false, regla: 'Por omisión, backend.', habilita: 'La recolección inicial busca rutas en los backends.' },
  { campo: 'namespace', tipo: 'texto', obligatorio: false, regla: '', habilita: 'Fuente logs: pods, logs y eventos en Kubernetes.' },
  { campo: 'selector_pods', tipo: 'texto', obligatorio: false, regla: 'Selector de etiquetas.', habilita: 'Qué pods del namespace son de la app.' },
  { campo: 'contenedor', tipo: 'texto', obligatorio: false, regla: '', habilita: 'Qué contenedor se lee; también cuál imagen se compara con el código.' },
  { campo: 'bitacoras', tipo: 'objeto: carpeta, patron', obligatorio: false, regla: 'Carpeta absoluta y real, sin enlaces. Patrón por omisión: *.log.', habilita: 'Fuente bitácoras: logs en archivos, por SFTP.' },
  { campo: 'repositorio', tipo: 'ruta', obligatorio: false, regla: 'Relativa al catálogo. Una ruta en blanco no cuenta.', habilita: 'Fuente código: carpeta con la copia del código.' },
  { campo: 'prefijo_api', tipo: 'texto', obligatorio: false, regla: '', habilita: 'Elige qué backend corresponde a la URL de la incidencia.' },
  { campo: 'esquemas_oracle', tipo: 'lista de texto', obligatorio: false, regla: '', habilita: 'Fuente oracle: esquemas cuyos metadatos se pueden consultar.' },
  { campo: 'configuraciones', tipo: 'lista: nombre, tipo, claves', obligatorio: false, regla: 'Solo ConfigMaps. Sin claves: todas.', habilita: 'Fuente configuración: lo único que consultar_configuracion puede leer.' },
  { campo: 'relacionadas', tipo: 'lista de nombres', obligatorio: false, regla: 'Cada nombre debe existir en el catálogo.', habilita: 'Amplía el ámbito de la incidencia a esas apps.' },
  { campo: 'origen_codigo', tipo: 'objeto: tipo, url, revision, ruta, excluir', obligatorio: false, regla: 'Necesita repositorio. Sin usuario ni contraseña en la dirección.', habilita: 'De dónde copia el código agente-sincronizar (svn o git).' },
  { campo: 'revision_por_imagen', tipo: 'mapa etiqueta a revisión', obligatorio: false, regla: 'Revisión de svn o commit de git; nunca una rama ni HEAD.', habilita: 'Señal de que el código analizado no es el desplegado.' },
];

export const FUENTES_DEL_CATALOGO = [
  { fuente: 'Código', requiere: 'repositorio', herramientas: 'buscar_endpoint, localizar_funcion' },
  { fuente: 'Logs', requiere: 'namespace', herramientas: 'obtener_logs (fuente pods)' },
  { fuente: 'Bitácoras', requiere: 'bitacoras', herramientas: 'obtener_logs (fuente bitacoras)' },
  { fuente: 'Oracle', requiere: 'esquemas_oracle', herramientas: 'verificar_columna' },
  { fuente: 'Configuración', requiere: 'configuraciones', herramientas: 'consultar_configuracion' },
];

export const IDENTIFICACION = [
  { paso: 'La incidencia trae el nombre exacto de la app.', detalle: 'Si no está en el catálogo, la API responde 422 y lista las apps disponibles.' },
  { paso: 'El catálogo arma el ámbito.', detalle: 'La app más las que declara en relacionadas. Es lo único que el agente puede consultar en ese diagnóstico.' },
  { paso: 'La recolección inicial elige a quién preguntar.', detalle: 'Entre los backends del ámbito con repositorio, los que tienen un prefijo_api que coincide con la URL; si ninguno coincide, los primeros dos.' },
  { paso: 'Cada herramienta valida la app.', detalle: 'Si el argumento app no está en el ámbito, se deniega y la denegación queda en la auditoría.' },
  { paso: 'Las fuentes dependen de lo que la app declara.', detalle: 'Un campo que falta apaga esa fuente para esa app, sin afectar a las demás.' },
];

export const ALTA_DE_APP = [
  { paso: 'Copiar la plantilla.', detalle: 'config/apps.plantilla.yaml pasa a config/apps.local.yaml, que no se sube al repositorio.' },
  { paso: 'Declarar la app.', detalle: 'Nombre, tipo y solo las fuentes que existan: namespace y selector, bitácoras, repositorio, prefijo de API, esquemas de Oracle y ConfigMaps permitidos.' },
  { paso: 'Relacionar las apps que se llaman entre sí.', detalle: 'Un portal y el servicio que consume se declaran relacionados, para ver los dos lados del error.' },
  { paso: 'Revisar el catálogo.', detalle: 'agente-catalogo imprime una fila por app y marca lo que le falta. Con el catálogo real lo corre una persona.' },
  { paso: 'Traer el código.', detalle: 'Con origen_codigo, agente-sincronizar copia el código en solo lectura al repositorio de la app. Se corre fuera del clúster.' },
  { paso: 'Dar permiso de lectura en Kubernetes.', detalle: 'Un Role y un RoleBinding de solo lectura en el namespace de la app (despliegue/k8s/01-rbac-lectura.yaml).' },
  { paso: 'Publicar el catálogo.', detalle: 'En el clúster se monta desde el ConfigMap agente-diagnostico-catalogo como /config/apps.yaml.' },
  { paso: 'Ligar versión desplegada y código.', detalle: 'Con revision_por_imagen, obtener_logs avisa si el código analizado no es el que corre.' },
];
