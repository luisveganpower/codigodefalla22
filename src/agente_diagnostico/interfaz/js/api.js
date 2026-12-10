/**
 * Cliente de la API del agente.
 *
 * - Todas las direcciones son relativas a la raíz del servicio (un nivel arriba de la interfaz), para que
 *   funcione igual detrás de un proxy con prefijo.
 * - La credencial solo vive en la pestaña (sessionStorage) y viaja en el encabezado X-API-Key: nunca en la
 *   dirección ni en la consola.
 * - Cada petición tiene un tiempo de espera y se puede cancelar con una señal de AbortController.
 * - Los errores salen normalizados como ErrorApi, con un mensaje legible en español.
 */

/** Raíz del servicio. Desde /ui/… apunta un nivel arriba. */
export const BASE = new URL('../', document.baseURI);

const CLAVE_CREDENCIAL = 'agente.credencial';
const ESPERA_NORMAL_MS = 15000;
const ESPERA_REGISTRO_MS = 60000;

/** Se dispara en «document» cuando el servicio rechaza la credencial (401) en una petición normal. */
export const EVENTO_CREDENCIAL_RECHAZADA = 'agente:credencial-rechazada';

/* ------------------------------------------------------------------ Credencial */

let credencialEnMemoria = '';

/** La credencial guardada en la pestaña, o un texto vacío. */
export function leerCredencial() {
  try {
    return window.sessionStorage.getItem(CLAVE_CREDENCIAL) || credencialEnMemoria;
  } catch {
    return credencialEnMemoria; // el navegador puede tener bloqueado el almacenamiento
  }
}

export function guardarCredencial(valor) {
  credencialEnMemoria = valor;
  try {
    window.sessionStorage.setItem(CLAVE_CREDENCIAL, valor);
  } catch {
    // Sin almacenamiento disponible, la credencial dura lo que dure la página.
  }
}

export function borrarCredencial() {
  credencialEnMemoria = '';
  try {
    window.sessionStorage.removeItem(CLAVE_CREDENCIAL);
  } catch {
    // Nada que borrar.
  }
}

/** Un encabezado HTTP solo admite caracteres imprimibles de un byte. */
function esValorDeEncabezado(valor) {
  return typeof valor === 'string' && /^[\x20-\x7e\xa0-\xff]+$/.test(valor);
}

/* ------------------------------------------------------------------ Errores */

/**
 * Error normalizado de la API.
 *   estatus: código HTTP, o 0 si no hubo respuesta.
 *   mensaje: texto legible en español.
 *   tipo: 'http' | 'red' | 'tiempo' | 'cancelada'.
 *   campos: en errores de validación (422), el mensaje de cada campo: { titulo: '…' }.
 */
export class ErrorApi extends Error {
  constructor(estatus, mensaje, extra = {}) {
    super(mensaje);
    this.name = 'ErrorApi';
    this.estatus = estatus;
    this.mensaje = mensaje;
    this.tipo = extra.tipo || 'http';
    this.campos = extra.campos || {};
  }

  /** La canceló quien la pidió (por ejemplo, al salir de la vista): no hay nada que mostrar. */
  get cancelada() {
    return this.tipo === 'cancelada';
  }

  /** No hubo respuesta del servicio: conviene ofrecer «Reintentar». */
  get sinRespuesta() {
    return this.tipo === 'red' || this.tipo === 'tiempo';
  }
}

const NOMBRES_DE_CAMPO = {
  app: 'Aplicación',
  titulo: 'Título',
  descripcion: 'Descripción',
  metodo: 'Método',
  url: 'Dirección o ruta',
  estatus_http: 'Estatus HTTP',
  codigo_error: 'Código de error',
  mensaje_error: 'Mensaje de error',
  reportada_por: 'Quién reporta',
  correcto: 'Respuesta',
  comentario: 'Comentario',
  autor: 'Nombre',
  anio: 'Año',
  mes: 'Mes',
  estado: 'Estado',
  limite: 'Tamaño de página',
  desplazamiento: 'Página',
};

/** Frases que el marco del servicio manda en inglés: se cambian por el mensaje del estatus. */
const FRASES_DEL_MARCO = new Set([
  'not found',
  'method not allowed',
  'internal server error',
  'not authenticated',
  'unauthorized',
  'forbidden',
  'bad request',
  'unprocessable entity',
  'unprocessable content',
  'service unavailable',
  'bad gateway',
  'gateway timeout',
]);

function mensajeDeEstatus(estatus) {
  switch (estatus) {
    case 400:
      return 'El servicio no entendió la petición.';
    case 401:
      return 'Credencial inválida o ausente.';
    case 403:
      return 'No tienes permiso para hacer esto.';
    case 404:
      return 'No se encontró lo que buscabas.';
    case 405:
      return 'El servicio no permite esa operación.';
    case 408:
    case 504:
      return 'El servicio tardó demasiado en responder.';
    case 413:
      return 'Lo que enviaste es demasiado grande.';
    case 422:
      return 'El servicio rechazó los datos enviados.';
    case 429:
      return 'Hay demasiadas peticiones. Espera un momento e inténtalo de nuevo.';
    case 500:
      return 'El servicio tuvo un error interno.';
    case 502:
    case 503:
      return 'El servicio no está disponible en este momento.';
    default:
      return `El servicio respondió con un error (${estatus}).`;
  }
}

/** Traduce un error de validación del servicio (viene en inglés) a una frase en español. */
function traducirValidacion(error) {
  const ctx = (error && error.ctx) || {};
  switch (error && error.type) {
    case 'missing':
      return 'Este dato es obligatorio.';
    case 'string_too_short':
      return ctx.min_length ? `Debe tener al menos ${ctx.min_length} caracteres.` : 'Es demasiado corto.';
    case 'string_too_long':
      return ctx.max_length ? `Debe tener como máximo ${ctx.max_length} caracteres.` : 'Es demasiado largo.';
    case 'string_pattern_mismatch':
      return 'No tiene el formato esperado.';
    case 'string_type':
      return 'Debe ser un texto.';
    case 'int_parsing':
    case 'int_type':
    case 'int_from_float':
      return 'Debe ser un número entero.';
    case 'float_parsing':
    case 'float_type':
      return 'Debe ser un número.';
    case 'bool_parsing':
    case 'bool_type':
      return 'Debe ser sí o no.';
    case 'greater_than_equal':
      return `Debe ser mayor o igual a ${ctx.ge}.`;
    case 'greater_than':
      return `Debe ser mayor que ${ctx.gt}.`;
    case 'less_than_equal':
      return `Debe ser menor o igual a ${ctx.le}.`;
    case 'less_than':
      return `Debe ser menor que ${ctx.lt}.`;
    case 'enum':
    case 'literal_error':
      return 'No es una de las opciones permitidas.';
    case 'extra_forbidden':
      return 'El servicio no reconoce este dato.';
    case 'json_invalid':
      return 'El contenido enviado no tiene el formato correcto.';
    default:
      return 'El valor no es válido.';
  }
}

/** El campo al que se refiere un error de validación: el último tramo con nombre de «loc». */
function campoDeValidacion(error) {
  const loc = Array.isArray(error && error.loc) ? error.loc : [];
  const tramos = loc.filter((tramo, indice) => !(indice === 0 && ['body', 'query', 'path', 'header'].includes(tramo)));
  const primero = tramos[0];
  return typeof primero === 'string' ? primero : null;
}

/** Convierte el cuerpo de un error del servicio en { mensaje, campos }. */
export function interpretarError(estatus, cuerpo) {
  const detalle = cuerpo && typeof cuerpo === 'object' ? cuerpo.detail : null;
  if (typeof detalle === 'string' && detalle.trim()) {
    const esDelMarco = FRASES_DEL_MARCO.has(detalle.trim().toLowerCase());
    return { mensaje: esDelMarco ? mensajeDeEstatus(estatus) : detalle.trim(), campos: {} };
  }
  if (Array.isArray(detalle) && detalle.length) {
    const campos = {};
    const frases = [];
    for (const error of detalle.slice(0, 12)) {
      const campo = campoDeValidacion(error);
      const frase = traducirValidacion(error);
      if (campo) {
        if (!campos[campo]) campos[campo] = frase;
        frases.push(`${NOMBRES_DE_CAMPO[campo] || campo}: ${frase}`);
      } else {
        frases.push(frase);
      }
    }
    return { mensaje: `Revisa los datos. ${frases.join(' ')}`, campos };
  }
  return { mensaje: mensajeDeEstatus(estatus), campos: {} };
}

/* ------------------------------------------------------------------ Peticiones */

async function leerJson(respuesta) {
  const contenido = await respuesta.text();
  if (!contenido) return null;
  try {
    return JSON.parse(contenido);
  } catch {
    return undefined; // no era JSON (por ejemplo, la página de error de un proxy)
  }
}

/**
 * Hace una petición a la API.
 * opciones: { metodo, consulta, cuerpo, senal, espera, comoTexto, credencial, silenciosa }
 *   credencial: undefined usa la guardada; '' no manda encabezado.
 *   silenciosa: un 401 no dispara el evento de credencial rechazada (se usa al comprobar el acceso).
 */
async function pedir(ruta, opciones = {}) {
  const { metodo = 'GET', consulta, cuerpo, senal, espera = ESPERA_NORMAL_MS, comoTexto = false, silenciosa = false } = opciones;
  if (senal && senal.aborted) throw new ErrorApi(0, 'La petición se canceló.', { tipo: 'cancelada' });

  const direccion = new URL(ruta, BASE);
  for (const [clave, valor] of Object.entries(consulta || {})) {
    if (valor !== undefined && valor !== null && valor !== '') direccion.searchParams.set(clave, String(valor));
  }

  const encabezados = { Accept: comoTexto ? 'text/markdown, text/plain' : 'application/json' };
  const credencial = opciones.credencial === undefined ? leerCredencial() : opciones.credencial;
  if (credencial) {
    if (!esValorDeEncabezado(credencial)) throw new ErrorApi(401, mensajeDeEstatus(401));
    encabezados['X-API-Key'] = credencial;
  }
  const peticion = { method: metodo, headers: encabezados, cache: 'no-store', credentials: 'same-origin' };
  if (cuerpo !== undefined) {
    encabezados['Content-Type'] = 'application/json';
    peticion.body = JSON.stringify(cuerpo);
  }

  const control = new AbortController();
  peticion.signal = control.signal;
  let agotada = false;
  const reloj = setTimeout(() => {
    agotada = true;
    control.abort();
  }, espera);
  const alCancelar = () => control.abort();
  if (senal) senal.addEventListener('abort', alCancelar, { once: true });

  try {
    const respuesta = await fetch(direccion, peticion);
    if (respuesta.ok) {
      if (comoTexto) return await respuesta.text();
      const datos = await leerJson(respuesta);
      if (datos === undefined) {
        throw new ErrorApi(respuesta.status, 'El servicio respondió algo que no se pudo interpretar.');
      }
      return datos;
    }
    const { mensaje, campos } = interpretarError(respuesta.status, await leerJson(respuesta));
    if (respuesta.status === 401 && !silenciosa) {
      document.dispatchEvent(new CustomEvent(EVENTO_CREDENCIAL_RECHAZADA));
    }
    throw new ErrorApi(respuesta.status, mensaje, { campos });
  } catch (error) {
    if (error instanceof ErrorApi) throw error;
    if (senal && senal.aborted) throw new ErrorApi(0, 'La petición se canceló.', { tipo: 'cancelada' });
    if (agotada) throw new ErrorApi(0, 'El servicio tardó demasiado en responder.', { tipo: 'tiempo' });
    throw new ErrorApi(0, 'No se pudo conectar con el servicio.', { tipo: 'red' });
  } finally {
    clearTimeout(reloj);
    if (senal) senal.removeEventListener('abort', alCancelar);
  }
}

function rutaDeIncidencia(id, resto = '') {
  return `incidencias/${encodeURIComponent(id)}${resto}`;
}

/** Las operaciones de la API. El último argumento de cada una es { senal } para poder cancelarla. */
export const api = Object.freeze({
  salud: (opciones) => pedir('salud', opciones),
  catalogo: (opciones) => pedir('catalogo', opciones),
  configuracion: (opciones) => pedir('configuracion', opciones),
  ejemplos: (opciones) => pedir('ejemplos', opciones),

  /** filtros: { limite, desplazamiento, app, estado }; los vacíos no se envían. */
  incidencias: (filtros = {}, opciones = {}) =>
    pedir('incidencias', {
      ...opciones,
      consulta: {
        limite: filtros.limite,
        desplazamiento: filtros.desplazamiento,
        app: filtros.app,
        estado: filtros.estado,
      },
    }),
  incidencia: (id, opciones) => pedir(rutaDeIncidencia(id), opciones),
  evidencias: (id, opciones) => pedir(rutaDeIncidencia(id, '/evidencias'), opciones),
  auditoria: (id, opciones) => pedir(rutaDeIncidencia(id, '/auditoria'), opciones),
  reporte: (id, opciones = {}) => pedir(rutaDeIncidencia(id, '/reporte'), { ...opciones, comoTexto: true }),
  retroalimentacion: (id, opciones) => pedir(rutaDeIncidencia(id, '/retroalimentacion'), opciones),
  enviarRetroalimentacion: (id, cuerpo, opciones = {}) =>
    pedir(rutaDeIncidencia(id, '/retroalimentacion'), { ...opciones, metodo: 'POST', cuerpo }),

  /** Registra una incidencia; el diagnóstico corre en segundo plano y la respuesta llega enseguida. */
  registrarIncidencia: (cuerpo, opciones = {}) =>
    pedir('incidencias', { ...opciones, metodo: 'POST', cuerpo, espera: ESPERA_REGISTRO_MS }),

  consumo: (anio, mes, opciones = {}) => pedir('consumo', { ...opciones, consulta: { anio, mes } }),
});

/**
 * Averigua si el servicio pide credencial: GET catalogo sin encabezado.
 * Devuelve { requerida: false, catalogo } si responde 200 o { requerida: true } si responde 401.
 * Cualquier otro error se propaga.
 */
export async function sondearAcceso(opciones = {}) {
  try {
    const catalogo = await pedir('catalogo', { ...opciones, credencial: '', silenciosa: true });
    return { requerida: false, catalogo };
  } catch (error) {
    if (error instanceof ErrorApi && error.estatus === 401) return { requerida: true, catalogo: null };
    throw error;
  }
}

/**
 * Comprueba una credencial con GET catalogo. Devuelve { valida: true, catalogo } o { valida: false }.
 * No la guarda: eso lo decide quien llama.
 */
export async function probarCredencial(valor, opciones = {}) {
  if (!esValorDeEncabezado(valor)) return { valida: false, catalogo: null };
  try {
    const catalogo = await pedir('catalogo', { ...opciones, credencial: valor, silenciosa: true });
    return { valida: true, catalogo };
  } catch (error) {
    if (error instanceof ErrorApi && error.estatus === 401) return { valida: false, catalogo: null };
    throw error;
  }
}
