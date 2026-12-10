/**
 * Formatos de presentación (fechas, duraciones, números, tamaños, dinero) y las tablas del dominio:
 * estados de una incidencia, señales de las herramientas, tipos de evidencia y límites.
 *
 * Son funciones puras: no tocan el documento ni la red.
 */

const MESES_CORTOS = ['ene', 'feb', 'mar', 'abr', 'may', 'jun', 'jul', 'ago', 'sep', 'oct', 'nov', 'dic'];

export const MESES = [
  'enero', 'febrero', 'marzo', 'abril', 'mayo', 'junio',
  'julio', 'agosto', 'septiembre', 'octubre', 'noviembre', 'diciembre',
];

const SIN_DATO = '—';
const ESPACIO_DURO = '\u00a0';

function dosDigitos(n) {
  return String(n).padStart(2, '0');
}

/** Convierte un texto ISO 8601 (o una fecha) en Date; null si no es una fecha válida. */
export function aFecha(valor) {
  if (valor === null || valor === undefined || valor === '') return null;
  const fecha = valor instanceof Date ? valor : new Date(valor);
  return Number.isNaN(fecha.getTime()) ? null : fecha;
}

/** «10 dic 2026, 10:04», en la hora local del navegador. */
export function fechaLocal(valor) {
  const f = aFecha(valor);
  if (!f) return SIN_DATO;
  return `${f.getDate()} ${MESES_CORTOS[f.getMonth()]} ${f.getFullYear()}, ${dosDigitos(f.getHours())}:${dosDigitos(f.getMinutes())}`;
}

/** «10:04:57», en la hora local del navegador. */
export function horaLocal(valor) {
  const f = aFecha(valor);
  if (!f) return SIN_DATO;
  return `${dosDigitos(f.getHours())}:${dosDigitos(f.getMinutes())}:${dosDigitos(f.getSeconds())}`;
}

/** «10 de diciembre de 2026, 10:04:57 (UTC−06:00)»: la fecha completa, para el texto de ayuda. */
export function fechaCompleta(valor) {
  const f = aFecha(valor);
  if (!f) return '';
  const desfase = -f.getTimezoneOffset();
  const signo = desfase < 0 ? '−' : '+';
  const zona = `UTC${signo}${dosDigitos(Math.floor(Math.abs(desfase) / 60))}:${dosDigitos(Math.abs(desfase) % 60)}`;
  return `${f.getDate()} de ${MESES[f.getMonth()]} de ${f.getFullYear()}, ${horaLocal(f)} (${zona})`;
}

/** «hace 3 min», «hace 2 h», «hace 5 días». Una fecha futura (relojes desfasados) cuenta como «hace un momento». */
export function tiempoRelativo(valor, ahora = Date.now()) {
  const f = aFecha(valor);
  if (!f) return SIN_DATO;
  const segundos = Math.max(0, Math.floor((ahora - f.getTime()) / 1000));
  if (segundos < 45) return 'hace un momento';
  const minutos = Math.max(1, Math.round(segundos / 60));
  if (minutos < 60) return `hace ${minutos} min`;
  const horas = Math.floor(minutos / 60);
  if (horas < 24) return `hace ${horas} h`;
  const dias = Math.floor(horas / 24);
  if (dias < 30) return dias === 1 ? 'hace 1 día' : `hace ${dias} días`;
  const meses = Math.floor(dias / 30);
  if (meses < 12) return meses === 1 ? 'hace 1 mes' : `hace ${meses} meses`;
  const anios = Math.floor(dias / 365);
  return anios <= 1 ? 'hace 1 año' : `hace ${anios} años`;
}

/** Número con separador de miles («2,400») y, si se piden, decimales («0.016»). */
export function numero(valor, decimales = 0) {
  if (typeof valor !== 'number' || !Number.isFinite(valor)) return SIN_DATO;
  const fijo = Math.abs(valor).toFixed(decimales);
  const [entero, fraccion] = fijo.split('.');
  const agrupado = entero.replace(/\B(?=(\d{3})+(?!\d))/g, ',');
  const negativo = valor < 0 && Number(fijo) > 0;
  return (negativo ? '−' : '') + agrupado + (fraccion ? `.${fraccion}` : '');
}

/** «3 evidencias», «1 evidencia». */
export function contar(cantidad, singular, plural) {
  return `${numero(cantidad)} ${cantidad === 1 ? singular : plural}`;
}

/** Duración a partir de segundos: «0.2 s», «45 s», «2 min 05 s», «10 min», «1 h 02 min». */
export function duracion(segundos) {
  if (typeof segundos !== 'number' || !Number.isFinite(segundos) || segundos < 0) return SIN_DATO;
  if (segundos < 0.05) return 'menos de 0.1 s';
  if (segundos < 10) return `${segundos.toFixed(1)} s`;
  const total = Math.round(segundos);
  if (total < 60) return `${total} s`;
  if (total < 3600) {
    const resto = total % 60;
    return resto === 0 ? `${total / 60} min` : `${Math.floor(total / 60)} min ${dosDigitos(resto)} s`;
  }
  const minutos = Math.floor((total % 3600) / 60);
  const horas = Math.floor(total / 3600);
  return minutos === 0 ? `${horas} h` : `${horas} h ${dosDigitos(minutos)} min`;
}

/** Duración a partir de milisegundos: «58 ms», «1.2 s». */
export function duracionMs(milisegundos) {
  if (typeof milisegundos !== 'number' || !Number.isFinite(milisegundos) || milisegundos < 0) return SIN_DATO;
  if (milisegundos < 1000) return `${Math.round(milisegundos)} ms`;
  return duracion(milisegundos / 1000);
}

/** Tamaño: «246 bytes», «12 kB», «1.2 MB» (unidades decimales). */
export function bytes(cantidad) {
  if (typeof cantidad !== 'number' || !Number.isFinite(cantidad) || cantidad < 0) return SIN_DATO;
  if (cantidad < 1000) return cantidad === 1 ? '1 byte' : `${Math.round(cantidad)} bytes`;
  const unidades = ['kB', 'MB', 'GB'];
  let valor = cantidad / 1000;
  let indice = 0;
  while (valor >= 1000 && indice < unidades.length - 1) {
    valor /= 1000;
    indice += 1;
  }
  const redondeado = valor >= 100 ? String(Math.round(valor)) : valor.toFixed(1).replace(/\.0$/, '');
  return `${redondeado} ${unidades[indice]}`;
}

/** Dólares: «USD 100.00», «USD 1.50»; las cantidades menores a un dólar llevan hasta cuatro decimales («USD 0.016»). */
export function dolares(valor) {
  if (typeof valor !== 'number' || !Number.isFinite(valor)) return SIN_DATO;
  if (valor !== 0 && Math.abs(valor) < 1) {
    const fino = numero(valor, 4).replace(/0{1,2}$/, '');
    return `USD ${fino}`;
  }
  return `USD ${numero(valor, 2)}`;
}

/** «95 %» a partir de una fracción (0.95). */
export function porcentaje(fraccion, decimales = 0) {
  if (typeof fraccion !== 'number' || !Number.isFinite(fraccion)) return SIN_DATO;
  return `${numero(fraccion * 100, decimales)}${ESPACIO_DURO}%`;
}

/** El mes en curso según la hora universal (el servicio lleva el gasto mensual en UTC). */
export function mesActualUtc(ahora = new Date()) {
  return { anio: ahora.getUTCFullYear(), mes: ahora.getUTCMonth() + 1 };
}

/* ------------------------------------------------------------------ Identificadores */

const PATRON_ID_INCIDENCIA = /^INC-[A-Za-z0-9]{4,40}$/;
const PATRON_ID_EVIDENCIA = /^EV-\d{4,8}$/;

export function esIdIncidencia(valor) {
  return typeof valor === 'string' && PATRON_ID_INCIDENCIA.test(valor);
}

export function esIdEvidencia(valor) {
  return typeof valor === 'string' && PATRON_ID_EVIDENCIA.test(valor);
}

/* ------------------------------------------------------------------ Estados de una incidencia */

/** tono: neutro | curso | info | ok | alerta | error (da la clase «etiqueta--<tono>»). */
export const ESTADOS = Object.freeze({
  recibida: { texto: 'Recibida', final: false, tono: 'neutro' },
  en_proceso: { texto: 'En proceso', final: false, tono: 'curso' },
  evidencias_recolectadas: { texto: 'Evidencias recolectadas (sin IA)', final: true, tono: 'info' },
  diagnosticada: { texto: 'Diagnosticada', final: true, tono: 'ok' },
  sin_diagnostico: { texto: 'Sin diagnóstico', final: true, tono: 'alerta' },
  limite_alcanzado: { texto: 'Límite alcanzado', final: true, tono: 'alerta' },
  rechazada: { texto: 'Rechazada por el proveedor', final: true, tono: 'alerta' },
  error: { texto: 'Error', final: true, tono: 'error' },
});

/** El orden en que se ofrecen en los filtros. */
export const ORDEN_ESTADOS = Object.freeze(Object.keys(ESTADOS));

/** Datos de presentación de un estado. Uno desconocido se muestra tal cual y se trata como final. */
export function estadoDe(estado) {
  return ESTADOS[estado] || { texto: String(estado ?? 'Desconocido'), final: true, tono: 'neutro' };
}

export function esEstadoFinal(estado) {
  return estadoDe(estado).final;
}

/* ------------------------------------------------------------------ Señales de las herramientas */

/**
 * Hechos que las herramientas comprobaron sin IA. Cada frase sale del código que emite la señal
 * (herramientas/codigo.py, datos.py y logs.py). Una señal que no esté aquí se muestra sin explicación.
 */
const SENALES = Object.freeze({
  ruta_existe: 'El backend tiene un endpoint para ese método y esa ruta.',
  ruta_no_existe: 'El backend no tiene un endpoint con ese método para esa dirección.',
  ruta_existe_con_otro_metodo: 'La dirección existe en el backend, pero con otro método HTTP.',
  ruta_con_prefijo_distinto: 'El final de la dirección coincide con rutas que sí existen si cambia el prefijo.',
  hay_rutas_hijas: 'Hay rutas que cuelgan de esa dirección: a quien llama puede faltarle un tramo al final.',
  ruta_con_mismo_final: 'Hay rutas que terminan igual: a la petición puede faltarle un tramo intermedio.',
  sin_rutas_backend: 'No se encontraron rutas de backend en el repositorio de la aplicación (puede ser un frontend).',
  llamada_http_no_encontrada: 'No se encontraron llamadas HTTP con ese filtro en el código de la aplicación.',
  funcion_no_encontrada: 'No se encontró código con ese nombre o ese texto en el repositorio de la aplicación.',
  tabla_no_existe: 'La tabla o vista no existe en el esquema consultado, o la cuenta de metadatos no la ve.',
  columnas_no_visibles: 'El objeto existe, pero la cuenta de metadatos no ve sus columnas: no se pudo verificar la columna (eso no significa que falte).',
  columna_existe: 'La columna existe en la tabla o vista consultada.',
  columna_no_existe: 'La columna no existe en la tabla o vista consultada.',
  configuracion_sin_claves: 'La configuración consultada no tiene claves visibles.',
  sin_pods: 'No hay pods de la aplicación en su espacio de Kubernetes.',
  sin_bitacoras: 'No hay bitácoras de la aplicación (o ninguna modificada en el lapso pedido).',
  codigo_corresponde_al_desplegado: 'El código analizado corresponde a la imagen desplegada.',
  codigo_distinto_al_desplegado: 'El código analizado no es el desplegado: la imagen es de otra revisión.',
  codigo_sin_verificar_contra_imagen: 'No se pudo comprobar si el código analizado es el de la imagen desplegada.',
});

/** Señales que llevan el nombre de la aplicación después de dos puntos. */
const SENALES_CON_APP = Object.freeze({
  sin_coincidencias_en_logs: (app) => `Se buscó un texto en los logs de ${app} y ninguna línea lo contiene.`,
  logs_incompletos: (app) => `No se pudieron leer todos los logs de ${app}: la evidencia de logs está incompleta.`,
});

/** Devuelve { codigo, explicacion }; la explicación es null si la señal no se conoce. */
export function explicarSenal(senal) {
  const codigo = String(senal ?? '');
  if (Object.prototype.hasOwnProperty.call(SENALES, codigo)) return { codigo, explicacion: SENALES[codigo] };
  const corte = codigo.indexOf(':');
  if (corte > 0) {
    const base = codigo.slice(0, corte);
    const app = codigo.slice(corte + 1);
    if (app && Object.prototype.hasOwnProperty.call(SENALES_CON_APP, base)) {
      return { codigo, explicacion: SENALES_CON_APP[base](app) };
    }
  }
  return { codigo, explicacion: null };
}

/* ------------------------------------------------------------------ Evidencias */

export const TIPOS_EVIDENCIA = Object.freeze({
  log: { nombre: 'Log', icono: 'log' },
  evento: { nombre: 'Evento', icono: 'evento' },
  codigo: { nombre: 'Código', icono: 'codigo' },
  ruta: { nombre: 'Ruta', icono: 'ruta' },
  oracle: { nombre: 'Oracle', icono: 'oracle' },
  configuracion: { nombre: 'Configuración', icono: 'configuracion' },
});

export function tipoDeEvidencia(tipo) {
  return TIPOS_EVIDENCIA[tipo] || { nombre: String(tipo ?? 'Otro'), icono: 'documento' };
}

/** Marcas que deja el depurador dentro de los textos. */
export const PATRON_MARCAS_DEPURACION =
  /\[(?:SECRETO_OMITIDO|TOKEN_OMITIDO|ENCABEZADO_OMITIDO|LLAVE_PRIVADA_OMITIDA|BLOQUE_CODIFICADO_OMITIDO|CORREO_OMITIDO|RFC_OMITIDO|CURP_OMITIDA|IP_OMITIDA|HOST_INTERNO)\]/g;

/** Nombre legible de cada regla del depurador (las claves de «depuraciones» en una evidencia). */
const CATEGORIAS_DEPURACION = Object.freeze({
  llave_privada: 'llaves privadas',
  cadena_conexion: 'contraseñas en cadenas de conexión',
  token_bearer: 'tokens de autorización',
  token_jwt: 'tokens JWT',
  encabezado: 'encabezados sensibles',
  clave_valor: 'contraseñas y secretos',
  curp: 'CURP',
  rfc: 'RFC',
  correo: 'correos',
  ip: 'direcciones IP',
  host_interno: 'servidores internos',
  bloque_codificado: 'bloques codificados',
});

export function categoriaDepuracion(clave) {
  return CATEGORIAS_DEPURACION[clave] || String(clave);
}

/** Resume «depuraciones»: { total, desglose: 'direcciones IP: 2, correos: 1' }. */
export function resumirDepuraciones(depuraciones) {
  const partes = [];
  let total = 0;
  for (const [clave, cantidad] of Object.entries(depuraciones || {})) {
    const n = Number(cantidad);
    if (!Number.isFinite(n) || n <= 0) continue;
    total += n;
    partes.push(`${categoriaDepuracion(clave)}: ${numero(n)}`);
  }
  return { total, desglose: partes.join(', ') };
}

/* ------------------------------------------------------------------ Diagnóstico */

/** Palabra y tono de la confianza: baja (< 50 %), media (< 80 %) o alta. */
export function nivelDeConfianza(confianza) {
  const valor = typeof confianza === 'number' && Number.isFinite(confianza) ? Math.min(1, Math.max(0, confianza)) : 0;
  if (valor < 0.5) return { valor, palabra: 'baja', tono: 'alerta' };
  if (valor < 0.8) return { valor, palabra: 'media', tono: 'neutro' };
  return { valor, palabra: 'alta', tono: 'ok' };
}

export const ORIGENES_AUDITORIA = Object.freeze({
  recoleccion_inicial: 'Recolección inicial',
  modelo: 'Modelo',
});

/* ------------------------------------------------------------------ Límites y modos del servicio */

/** Los límites de GET configuracion, en el orden en que se muestran. */
export const LIMITES = Object.freeze([
  { clave: 'max_ciclos', nombre: 'Ciclos con el modelo', formato: (v) => numero(v) },
  { clave: 'max_llamadas_herramienta', nombre: 'Consultas a herramientas', formato: (v) => numero(v) },
  { clave: 'max_tokens_totales', nombre: 'Tokens', formato: (v) => numero(v) },
  { clave: 'max_segundos', nombre: 'Tiempo', formato: (v) => duracion(v) },
  { clave: 'max_bytes_por_resultado', nombre: 'Tamaño de cada resultado', formato: (v) => bytes(v) },
  { clave: 'max_bytes_evidencia', nombre: 'Volumen total de evidencia', formato: (v) => bytes(v) },
  { clave: 'max_usd_por_diagnostico', nombre: 'Gasto por diagnóstico', formato: (v) => dolares(v) },
  { clave: 'max_usd_mes', nombre: 'Gasto mensual', formato: (v) => dolares(v), mensual: true },
]);

/** Cómo se nombra y se explica cada modo del proveedor de IA. */
export function modoDelProveedor(proveedor) {
  const nombre = proveedor && proveedor.nombre;
  if (nombre === 'ninguno') {
    return {
      clave: 'sin-ia',
      insignia: 'Modo sin IA',
      explicacion: 'El agente solo recolecta evidencias y señales: no llama a ningún modelo y nada sale de la institución.',
    };
  }
  if (nombre === 'simulado') {
    return {
      clave: 'simulado',
      insignia: 'Demostración · proveedor simulado',
      explicacion: 'El proveedor simulado sigue un guion fijo para las incidencias de ejemplo. No interviene ningún modelo de IA.',
    };
  }
  if (nombre === 'anthropic') {
    const modelo = proveedor.modelo ? String(proveedor.modelo) : 'modelo sin nombre';
    return {
      clave: 'ia',
      insignia: `IA activa · ${modelo}`,
      explicacion: 'Un modelo de IA externo analiza las evidencias ya depuradas y pide consultas acotadas.',
    };
  }
  return {
    clave: 'desconocido',
    insignia: nombre ? `Proveedor: ${nombre}` : 'Modo desconocido',
    explicacion: 'No se pudo determinar el modo del servicio.',
  };
}

export const TIPOS_DE_APP = Object.freeze({ backend: 'Backend', frontend: 'Frontend', otro: 'Otro' });

export const FUENTES_DE_APP = Object.freeze([
  { clave: 'codigo', nombre: 'Código' },
  { clave: 'logs', nombre: 'Logs' },
  { clave: 'bitacoras', nombre: 'Bitácoras' },
  { clave: 'oracle', nombre: 'Oracle' },
  { clave: 'configuracion', nombre: 'Configuración' },
]);

const NUMEROS_EN_LETRA = ['cero', 'una', 'dos', 'tres', 'cuatro', 'cinco', 'seis', 'siete', 'ocho', 'nueve', 'diez'];

/** «cinco» para 5; los números fuera de 0 a 10 se dejan en cifras. En femenino: cuenta «consultas». */
export function numeroEnLetra(n) {
  return Number.isInteger(n) && n >= 0 && n <= 10 ? NUMEROS_EN_LETRA[n] : numero(n);
}
