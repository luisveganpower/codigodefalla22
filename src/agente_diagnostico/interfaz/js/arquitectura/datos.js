// Lo que muestra la vista 3D: capas, piezas, conexiones y los pasos del recorrido.
// Los hechos salen de docs/ARQUITECTURA.md; aquí no se inventa ninguno.
//
// Posiciones en unidades del mundo: x a la derecha, z hacia quien mira; «nivel» es la altura (1 arriba, 5 abajo).
// Cada pieza es una caja de ancho (x) × alto (y) × fondo (z) apoyada en su plataforma.

export const CAPAS = [
  { id: 'entrada', numero: 1, nombre: 'Personas y entrada', categoria: 'entrada' },
  { id: 'motor', numero: 2, nombre: 'Motor de diagnóstico', categoria: 'motor' },
  { id: 'control', numero: 3, nombre: 'Control de lecturas', categoria: 'control' },
  { id: 'conectores', numero: 4, nombre: 'Conectores de solo lectura', categoria: 'conector' },
  { id: 'qa', numero: 5, nombre: 'Ambiente de QA (fuera del agente)', categoria: 'entorno' },
  { id: 'lado', numero: 0, nombre: 'A un lado: externo o transversal', categoria: 'entorno' },
];

// Un color por categoría. «variable» es la propiedad CSS de donde se lee (ver css/arquitectura.css).
export const CATEGORIAS = {
  entrada: { nombre: 'Personas y entrada', variable: '--arq-cat-entrada' },
  motor: { nombre: 'Motor de diagnóstico', variable: '--arq-cat-motor' },
  control: { nombre: 'Control de lecturas', variable: '--arq-cat-control' },
  conector: { nombre: 'Conectores de solo lectura', variable: '--arq-cat-conector' },
  datos: { nombre: 'Datos propios del agente', variable: '--arq-cat-datos' },
  ia: { nombre: 'Proveedor de IA', variable: '--arq-cat-ia' },
  entorno: { nombre: 'Entorno y apoyo', variable: '--arq-cat-entorno' },
};

// Tamaño de las plataformas de la pila (las cinco capas) y de la frontera del agente.
export const PILA = { medioAncho: 290, medioFondo: 165, grosor: 14 };
export const FRONTERA = { medioAncho: 470, medioFondo: 205, nivelSuperior: 1, nivelInferior: 4 };
export const SEPARACION = { minima: 100, inicial: 140, maxima: 230 };
export const VISTA_INICIAL = { guinada: 0.42, cabeceo: 0.36 };

export const DESCRIPCION_LIENZO =
  'Diagrama en tres dimensiones de la arquitectura del agente: cinco capas apiladas, desde las personas que lo ' +
  'usan, arriba, hasta el ambiente de QA, abajo, con las piezas externas y transversales a los lados. ' +
  'La lista de piezas del panel ofrece la misma información en texto.';

export const PIEZAS = [
  // Capa 1 · Personas y entrada
  {
    id: 'persona', nombre: 'Quien reporta', capa: 'entrada', categoria: 'entrada', prioridad: 8,
    resumen: 'Mesa de ayuda, QA o desarrollo: registra la incidencia y decide qué hacer con el diagnóstico.',
    detalle: 'Mesa de ayuda, QA o desarrollo. Registra la incidencia, revisa el diagnóstico y dice si fue correcto. ' +
      'El agente propone; la persona decide.',
    control: 'Decide siempre una persona: el agente no corrige nada.',
    x: -560, z: 30, nivel: 1, ancho: 84, alto: 56, fondo: 64, base: 'persona',
  },
  {
    id: 'interfaz', nombre: 'Interfaz web', capa: 'entrada', categoria: 'entrada', prioridad: 7,
    resumen: 'Las pantallas del agente: archivos estáticos que sirve el mismo servicio.',
    detalle: 'Archivos estáticos que sirve el mismo servicio, sin recursos externos y con una política de contenido ' +
      'estricta. Usa la API con la misma credencial: no agrega permisos.',
    control: 'Usa la misma credencial que la API: no agrega permisos.',
    x: -120, z: 10, nivel: 1, ancho: 112, alto: 44, fondo: 76,
  },
  {
    id: 'api', nombre: 'API', capa: 'entrada', categoria: 'entrada', prioridad: 9,
    resumen: 'La puerta de entrada: registra incidencias y entrega los resultados.',
    detalle: 'Registra incidencias y entrega diagnóstico, evidencias, auditoría, reporte y consumo. Pide credencial ' +
      'y rechaza cualquier campo que no conozca.',
    control: 'Pide credencial y rechaza cualquier campo desconocido.',
    x: 110, z: 10, nivel: 1, ancho: 112, alto: 44, fondo: 76,
  },

  // Capa 2 · Motor de diagnóstico
  {
    id: 'motor', nombre: 'Motor', capa: 'motor', categoria: 'motor', prioridad: 10,
    resumen: 'Dirige el diagnóstico de principio a fin.',
    detalle: 'Dirige el flujo: identifica la aplicación y su ámbito, recolecta, conversa con el modelo y verifica. ' +
      'No conoce a ningún proveedor de IA.',
    x: 0, z: 0, nivel: 2, ancho: 140, alto: 56, fondo: 100,
  },
  {
    id: 'catalogo', nombre: 'Catálogo y ámbito', capa: 'motor', categoria: 'motor', prioridad: 6,
    resumen: 'Declara qué se puede consultar de cada aplicación.',
    detalle: 'Declara qué se puede consultar de cada aplicación (su espacio en Kubernetes, sus bitácoras, su código, ' +
      'sus esquemas de Oracle y sus configuraciones) y con qué aplicaciones se relaciona.',
    control: 'Niega lo que no está declarado: lo que no está en el catálogo no se puede consultar.',
    x: -185, z: -85, nivel: 2, ancho: 110, alto: 40, fondo: 70,
  },
  {
    id: 'recoleccion', nombre: 'Recolección inicial', capa: 'motor', categoria: 'motor', prioridad: 6,
    resumen: 'Hace hasta cinco consultas fijas antes de llamar a ningún modelo.',
    detalle: 'Antes de llamar a ningún modelo hace hasta cinco consultas fijas según los datos de la incidencia. ' +
      'Es la base del modo sin IA.',
    control: 'Consulta a través del registro de herramientas, como cualquier otra lectura.',
    x: 185, z: 85, nivel: 2, ancho: 110, alto: 40, fondo: 70,
  },
  {
    id: 'presupuesto', nombre: 'Límites y presupuesto', capa: 'motor', categoria: 'motor', prioridad: 6,
    resumen: 'Pone topes de ciclos, consultas, tokens, tiempo, evidencia y gasto.',
    detalle: 'Topes por diagnóstico de ciclos, consultas, tokens, tiempo, volumen de evidencia y gasto, más un tope ' +
      'mensual. Al agotarse uno, el agente se detiene y lo dice.',
    control: 'Detiene el diagnóstico cuando se agota cualquier límite.',
    x: -185, z: 85, nivel: 2, ancho: 110, alto: 40, fondo: 70,
  },
  {
    id: 'verificador', nombre: 'Verificador de referencias', capa: 'motor', categoria: 'motor', prioridad: 6,
    resumen: 'Comprueba que cada hallazgo cite evidencias que existen.',
    detalle: 'Cada hallazgo debe citar evidencias que existen (EV-0001…). Hay una oportunidad de corregir; si no, ' +
      'el diagnóstico queda marcado como no verificado.',
    control: 'Rechaza las referencias a evidencias que no existen.',
    x: 185, z: -85, nivel: 2, ancho: 110, alto: 40, fondo: 70,
  },

  // Capa 3 · Control de lecturas
  {
    id: 'registro', nombre: 'Registro de herramientas', capa: 'control', categoria: 'control', prioridad: 9,
    resumen: 'El único camino para leer QA.',
    detalle: 'El único camino para leer QA: valida argumentos y ámbito, ejecuta, depura, reduce por tamaño, guarda la ' +
      'evidencia y audita cada intento, permitido o denegado.',
    control: 'Audita cada intento de lectura, permitido o denegado.',
    x: 30, z: -55, nivel: 3, ancho: 150, alto: 50, fondo: 84,
  },
  {
    id: 'herramientas', nombre: 'Cinco herramientas acotadas', capa: 'control', categoria: 'control', prioridad: 7,
    resumen: 'Las únicas cinco consultas que el agente puede hacer.',
    detalle: 'obtener_logs, buscar_endpoint, localizar_funcion, verificar_columna y consultar_configuracion. ' +
      'Sin terminal, sin SQL libre, sin escritura.',
    control: 'Limita al agente a una lista cerrada: sin terminal, sin SQL libre, sin escritura.',
    x: 0, z: 85, nivel: 3, ancho: 440, alto: 34, fondo: 60,
  },
  {
    id: 'depurador', nombre: 'Depurador', capa: 'control', categoria: 'control', prioridad: 7,
    resumen: 'Quita secretos y datos personales de todo lo que se guarda o se envía.',
    detalle: 'Quita tokens, contraseñas, cookies, llaves, RFC, CURP, correos, direcciones IP y dominios internos de ' +
      'todo lo que se guarda o se envía. Deja marcas como [SECRETO_OMITIDO].',
    control: 'Depura antes de guardar y antes de enviar.',
    x: -195, z: -55, nivel: 3, ancho: 110, alto: 40, fondo: 70,
  },

  // Capa 4 · Conectores de solo lectura
  {
    id: 'con_kubernetes', nombre: 'Conector de Kubernetes', capa: 'conectores', categoria: 'conector', prioridad: 5,
    resumen: 'Lee logs de pods, eventos y solo las configuraciones permitidas.',
    detalle: 'Logs de pods, eventos y solo las configuraciones permitidas. Nunca secretos ni ejecución de comandos.',
    control: 'Lee sin modificar: nunca secretos ni ejecución de comandos.',
    x: -195, z: 20, nivel: 4, ancho: 104, alto: 40, fondo: 72,
  },
  {
    id: 'con_bitacoras', nombre: 'Conector de bitácoras (SFTP)', capa: 'conectores', categoria: 'conector', prioridad: 5,
    resumen: 'Lee archivos de log del servidor de bitácoras.',
    detalle: 'Lee archivos de log del servidor de bitácoras: solo la carpeta y el patrón declarados, verificando la ' +
      'llave del servidor, con topes de archivos y de bytes.',
    control: 'Verifica la llave del servidor antes de conectarse.',
    x: -65, z: 20, nivel: 4, ancho: 104, alto: 40, fondo: 72,
  },
  {
    id: 'con_oracle', nombre: 'Conector de Oracle', capa: 'conectores', categoria: 'conector', prioridad: 5,
    resumen: 'Consulta solo metadatos: columnas, sinónimos y objetos.',
    detalle: 'Solo metadatos (columnas, sinónimos y objetos) con variables de enlace. Nunca lee datos de las tablas.',
    control: 'Consulta solo metadatos: nunca lee datos de las tablas.',
    x: 65, z: 20, nivel: 4, ancho: 104, alto: 40, fondo: 72,
  },
  {
    id: 'con_codigo', nombre: 'Analizador de código', capa: 'conectores', categoria: 'conector', prioridad: 5,
    resumen: 'Indexa rutas, llamadas, funciones y texto sobre copias locales del código.',
    detalle: 'Indexa rutas, llamadas del frontend, funciones y texto sobre copias locales del código. ' +
      'No ejecuta el código.',
    control: 'Analiza el código sin ejecutarlo.',
    x: 195, z: 20, nivel: 4, ancho: 104, alto: 40, fondo: 72,
  },

  // Capa 5 · Ambiente de QA (fuera del agente)
  {
    id: 'qa_kubernetes', nombre: 'Clúster de QA', capa: 'qa', categoria: 'entorno', prioridad: 4,
    resumen: 'Pods, logs y eventos de las aplicaciones en QA.',
    detalle: 'Pods, logs y eventos de las aplicaciones. Queda fuera del agente, que solo lo consulta en modo de ' +
      'solo lectura.',
    x: -195, z: 20, nivel: 5, ancho: 104, alto: 40, fondo: 72,
  },
  {
    id: 'qa_bitacoras', nombre: 'Servidor de bitácoras', capa: 'qa', categoria: 'entorno', prioridad: 4,
    resumen: 'Guarda en archivos los logs que viven fuera de Kubernetes.',
    detalle: 'Guarda en archivos los logs que viven fuera de Kubernetes. El agente los lee por SFTP, en modo de ' +
      'solo lectura.',
    x: -65, z: 20, nivel: 5, ancho: 104, alto: 40, fondo: 72,
  },
  {
    id: 'qa_oracle', nombre: 'Base Oracle de QA', capa: 'qa', categoria: 'entorno', prioridad: 4,
    resumen: 'La base de las aplicaciones: el agente solo consulta sus metadatos.',
    detalle: 'La base de datos de las aplicaciones en QA. El agente solo consulta sus metadatos; nunca lee datos de ' +
      'las tablas.',
    x: 65, z: 20, nivel: 5, ancho: 104, alto: 40, fondo: 72,
  },
  {
    id: 'qa_codigo', nombre: 'Copias del código', capa: 'qa', categoria: 'entorno', prioridad: 4,
    resumen: 'Carpetas locales con el código de las aplicaciones.',
    detalle: 'Carpetas locales que alimenta el sincronizador. El analizador las lee sin ejecutar nada.',
    x: 195, z: 20, nivel: 5, ancho: 104, alto: 40, fondo: 72,
  },

  // A un lado: externo o transversal
  {
    id: 'almacen', nombre: 'Base propia del agente', capa: 'lado', categoria: 'datos', prioridad: 8,
    resumen: 'Guarda incidencias, evidencias y auditoría, todo ya depurado.',
    detalle: 'Seis tablas: incidencias, evidencias, auditoría, consumo, diagnósticos y retroalimentación. Todo se ' +
      'guarda ya depurado. Nunca vive en las bases de las aplicaciones.',
    control: 'Guarda todo ya depurado, en una base exclusiva del agente.',
    x: 390, z: 40, nivel: 3, ancho: 100, alto: 96, fondo: 80, base: 'almacen',
  },
  {
    id: 'proveedor', nombre: 'Adaptador de proveedor de IA', capa: 'lado', categoria: 'ia', prioridad: 6,
    resumen: 'Interfaz neutral entre el motor y el proveedor de IA.',
    detalle: 'Interfaz neutral: el motor no depende de ningún proveedor. Hoy hay un adaptador para modelos Claude y ' +
      'uno simulado para pruebas.',
    control: 'Envía solo fragmentos ya depurados.',
    x: -390, z: 0, nivel: 2, ancho: 104, alto: 44, fondo: 76, base: 'proveedor',
  },
  {
    id: 'modelo', nombre: 'Modelo de IA (externo)', capa: 'lado', categoria: 'ia', prioridad: 8,
    resumen: 'Externo al agente: solo recibe evidencia ya depurada y nunca entra a QA.',
    detalle: 'Solo recibe evidencia ya depurada. Usarlo requiere autorización institucional por escrito. ' +
      'En modo sin IA no se usa.',
    control: 'Requiere autorización institucional por escrito.',
    x: -565, z: -10, nivel: 2, ancho: 104, alto: 52, fondo: 76, base: 'modelo',
  },
  {
    id: 'reporte', nombre: 'Reporte legible', capa: 'lado', categoria: 'datos', prioridad: 6,
    resumen: 'Documento en Markdown para que lo lea una persona.',
    detalle: 'Documento en Markdown armado solo con lo que ya está guardado y depurado.',
    control: 'Usa solo lo que ya está guardado y depurado.',
    x: 390, z: -40, nivel: 1, ancho: 104, alto: 40, fondo: 72, base: 'reporte',
  },
  {
    id: 'sincronizador', nombre: 'Sincronizador de código', capa: 'lado', categoria: 'entorno', prioridad: 4,
    resumen: 'Comando aparte que copia el código desde el repositorio de fuentes.',
    detalle: 'Comando aparte (agente-sincronizar) que copia el código desde el repositorio de fuentes, excluye ' +
      'secretos y anota la revisión. Es lo único que escribe en disco y no va en la imagen del servicio.',
    control: 'Excluye secretos de la copia y no va en la imagen del servicio.',
    x: 405, z: 20, nivel: 5, ancho: 104, alto: 40, fondo: 72, base: 'apoyo',
  },
  {
    id: 'fuentes', nombre: 'Repositorio de código fuente', capa: 'lado', categoria: 'entorno', prioridad: 3,
    resumen: 'De aquí copia el sincronizador (SVN o Git).',
    detalle: 'El repositorio de donde el sincronizador copia el código de las aplicaciones (SVN o Git).',
    x: 565, z: 20, nivel: 5, ancho: 104, alto: 40, fondo: 72, base: 'apoyo',
  },
  {
    id: 'evaluacion', nombre: 'Evaluación', capa: 'lado', categoria: 'entorno', prioridad: 4,
    resumen: 'Incidencias de causa conocida que miden acierto y trazabilidad.',
    detalle: 'Incidencias de causa conocida que miden acierto y trazabilidad. Metas: al menos 80 % de acierto y ' +
      '100 % de referencias trazables.',
    x: 565, z: 0, nivel: 2, ancho: 100, alto: 40, fondo: 72, base: 'evaluacion',
  },
];

// Conexiones (origen → destino). «doble» = el flujo va en los dos sentidos. «frontera» = cruza la frontera del
// agente hacia fuera, o corre fuera del servicio: se pinta punteada. «salida» y «llegada» fuerzan la cara de la
// caja por donde sale o entra la línea ('x+', 'x-', 'y+', 'y-', 'z+', 'z-'); si faltan, se eligen solas.
export const CONEXIONES = [
  { de: 'persona', a: 'interfaz' },
  { de: 'interfaz', a: 'api' },
  { de: 'api', a: 'motor' },
  { de: 'motor', a: 'catalogo', doble: true },
  { de: 'motor', a: 'recoleccion' },
  { de: 'recoleccion', a: 'registro' },
  { de: 'motor', a: 'presupuesto' },
  { de: 'motor', a: 'verificador' },
  { de: 'motor', a: 'proveedor', doble: true },
  { de: 'proveedor', a: 'modelo', doble: true, frontera: true },
  { de: 'motor', a: 'registro' },
  { de: 'registro', a: 'herramientas' },
  { de: 'registro', a: 'depurador' },
  { de: 'registro', a: 'almacen' },
  { de: 'api', a: 'almacen', salida: 'x+', llegada: 'y+' },
  { de: 'herramientas', a: 'con_kubernetes' },
  { de: 'herramientas', a: 'con_bitacoras' },
  { de: 'herramientas', a: 'con_oracle' },
  { de: 'herramientas', a: 'con_codigo' },
  { de: 'con_kubernetes', a: 'qa_kubernetes', frontera: true },
  { de: 'con_bitacoras', a: 'qa_bitacoras', frontera: true },
  { de: 'con_oracle', a: 'qa_oracle', frontera: true },
  { de: 'con_codigo', a: 'qa_codigo', frontera: true },
  { de: 'fuentes', a: 'sincronizador', frontera: true },
  { de: 'sincronizador', a: 'qa_codigo', frontera: true },
  { de: 'almacen', a: 'reporte' },
  { de: 'reporte', a: 'api' },
  { de: 'evaluacion', a: 'motor' },
];

// Pasos del recorrido. «flujo» = pares (origen, destino) que se resaltan, con los pulsos en ese sentido.
// «camara» = desde dónde se mira el paso (guiñada y cabeceo, en radianes).
export const RECORRIDO = [
  {
    titulo: 'Una persona reporta la incidencia',
    piezas: ['persona', 'interfaz', 'api'],
    flujo: [['persona', 'interfaz'], ['interfaz', 'api']],
    camara: { guinada: 0.3, cabeceo: 0.4 },
  },
  {
    titulo: 'La API la valida, la depura y la registra',
    piezas: ['api', 'depurador', 'almacen'],
    flujo: [['api', 'almacen']],
    camara: { guinada: 0.52, cabeceo: 0.46 },
  },
  {
    titulo: 'El motor identifica la aplicación y su ámbito',
    piezas: ['motor', 'catalogo'],
    flujo: [['motor', 'catalogo'], ['catalogo', 'motor']],
    camara: { guinada: 0.25, cabeceo: 0.5 },
  },
  {
    titulo: 'Recolección inicial: consultas fijas, sin IA',
    piezas: [
      'recoleccion', 'registro', 'herramientas',
      'con_kubernetes', 'con_bitacoras', 'con_oracle', 'con_codigo',
      'qa_kubernetes', 'qa_bitacoras', 'qa_oracle', 'qa_codigo',
    ],
    flujo: [
      ['recoleccion', 'registro'], ['registro', 'herramientas'],
      ['herramientas', 'con_kubernetes'], ['herramientas', 'con_bitacoras'],
      ['herramientas', 'con_oracle'], ['herramientas', 'con_codigo'],
      ['con_kubernetes', 'qa_kubernetes'], ['con_bitacoras', 'qa_bitacoras'],
      ['con_oracle', 'qa_oracle'], ['con_codigo', 'qa_codigo'],
    ],
    camara: { guinada: 0.46, cabeceo: 0.3 },
  },
  {
    titulo: 'Toda lectura pasa por un solo punto: se valida, se depura y se audita',
    piezas: ['registro', 'depurador', 'almacen'],
    flujo: [['registro', 'depurador'], ['registro', 'almacen']],
    camara: { guinada: 0.36, cabeceo: 0.52 },
  },
  {
    titulo: 'Si hay autorización, el modelo pide consultas acotadas',
    aclaracionSinIa: 'En este servicio está apagado: modo sin IA',
    piezas: ['motor', 'proveedor', 'modelo', 'registro', 'presupuesto'],
    flujo: [
      ['motor', 'proveedor'], ['proveedor', 'motor'], ['proveedor', 'modelo'], ['modelo', 'proveedor'],
      ['motor', 'registro'], ['motor', 'presupuesto'],
    ],
    camara: { guinada: -0.3, cabeceo: 0.44 },
  },
  {
    titulo: 'El motor verifica que cada hallazgo cite evidencias reales',
    piezas: ['verificador', 'almacen'],
    flujo: [['motor', 'verificador']],
    camara: { guinada: 0.56, cabeceo: 0.46 },
  },
  {
    titulo: 'Resultado: diagnóstico con referencias, reporte y auditoría. El agente propone; una persona decide.',
    piezas: ['reporte', 'api', 'interfaz', 'persona'],
    flujo: [['reporte', 'api'], ['api', 'interfaz'], ['interfaz', 'persona']],
    camara: { guinada: 0.22, cabeceo: 0.42 },
  },
];

export function indiceDePieza(id) {
  for (let i = 0; i < PIEZAS.length; i += 1) {
    if (PIEZAS[i].id === id) return i;
  }
  return -1;
}

export function capaDePieza(pieza) {
  for (let i = 0; i < CAPAS.length; i += 1) {
    if (CAPAS[i].id === pieza.capa) return CAPAS[i];
  }
  return CAPAS[CAPAS.length - 1];
}

// «Capa 2 · Motor de diagnóstico» o, para lo que va a un lado, el nombre del grupo tal cual.
export function nombreDeCapa(capa) {
  return capa.numero > 0 ? `Capa ${capa.numero} · ${capa.nombre}` : capa.nombre;
}
