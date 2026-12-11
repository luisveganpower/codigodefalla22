/**
 * Utilidades para construir la interfaz con nodos, sin HTML en texto.
 *
 * Todo lo que llega del servidor (títulos, evidencias, diagnósticos) se agrega con nodos de texto: el
 * navegador nunca lo interpreta como marcado. Los estilos se cambian con clases o con propiedades
 * personalizadas; nunca con el atributo de estilos, que la política de contenido bloquea.
 */

const ESPACIO_SVG = 'http://www.w3.org/2000/svg';

/** Atributos que llevan una dirección: solo aceptan direcciones propias (ver esDireccionPropia). */
const ATRIBUTOS_DIRECCION = new Set(['href', 'src', 'action', 'formaction', 'poster', 'data', 'ping']);

/** Atributos que se asignan como propiedad del nodo, después de agregar a los hijos. */
const PROPIEDADES = new Set(['value', 'checked', 'selected', 'indeterminate']);

const DIRECCION_PROPIA = /^(?:#[\w\-./?=&%~+]*|blob:[\w\-./:%]+|[\w-]+(?:\/[\w-]+)*\.(?:html|svg))$/;

/**
 * Una dirección es propia si es un fragmento de la aplicación (#/…), un archivo de esta misma carpeta
 * (arquitectura.html) o un objeto local que creó el navegador (blob:). Nada más llega a un href o a un src.
 */
export function esDireccionPropia(valor) {
  return typeof valor === 'string' && valor.length <= 600 && DIRECCION_PROPIA.test(valor);
}

function aplicarEstilos(nodo, estilos) {
  if (!estilos || typeof estilos !== 'object') return; // un texto de estilos se ignora a propósito
  for (const [propiedad, valor] of Object.entries(estilos)) {
    if (valor === null || valor === undefined || valor === false) nodo.style.removeProperty(propiedad);
    else nodo.style.setProperty(propiedad, String(valor));
  }
}

function aplicarAtributos(nodo, atributos) {
  const pendientes = [];
  if (!atributos) return pendientes;
  for (const [nombre, valor] of Object.entries(atributos)) {
    if (valor === null || valor === undefined || valor === false) continue;
    if (nombre === 'class') {
      const clases = (Array.isArray(valor) ? valor : [valor]).filter(Boolean).join(' ');
      if (clases) nodo.setAttribute('class', clases);
    } else if (nombre === 'dataset') {
      for (const [clave, dato] of Object.entries(valor)) {
        if (dato !== null && dato !== undefined && dato !== false) nodo.dataset[clave] = String(dato);
      }
    } else if (nombre === 'style') {
      aplicarEstilos(nodo, valor);
    } else if (/^on/i.test(nombre)) {
      // Solo funciones: jamás un manejador escrito como texto.
      if (typeof valor === 'function') nodo.addEventListener(nombre.slice(2).toLowerCase(), valor);
    } else if (PROPIEDADES.has(nombre)) {
      pendientes.push([nombre, valor]);
    } else if (ATRIBUTOS_DIRECCION.has(nombre.toLowerCase())) {
      if (esDireccionPropia(valor)) nodo.setAttribute(nombre, valor);
    } else if (valor === true) {
      nodo.setAttribute(nombre, '');
    } else {
      nodo.setAttribute(nombre, String(valor));
    }
  }
  return pendientes;
}

/** Agrega hijos a un nodo. Acepta nodos, textos, números y listas (anidadas); ignora nulos y falsos. */
export function agregar(nodo, ...hijos) {
  for (const hijo of hijos) {
    if (hijo === null || hijo === undefined || hijo === false || hijo === true) continue;
    if (Array.isArray(hijo)) agregar(nodo, ...hijo);
    else if (hijo instanceof Node) nodo.appendChild(hijo);
    else nodo.appendChild(document.createTextNode(String(hijo)));
  }
  return nodo;
}

/**
 * Crea un elemento. Ejemplo: el('button', { class: 'boton', type: 'button', onclick: fn }, 'Texto').
 * Los hijos que no son nodos se agregan como texto.
 */
export function el(etiqueta, atributos, ...hijos) {
  const nodo = document.createElement(etiqueta);
  const pendientes = aplicarAtributos(nodo, atributos);
  agregar(nodo, hijos);
  for (const [nombre, valor] of pendientes) nodo[nombre] = valor;
  return nodo;
}

/** Nodo de texto. */
export function texto(valor) {
  return document.createTextNode(valor === null || valor === undefined ? '' : String(valor));
}

/** Quita todos los hijos de un nodo. */
export function vaciar(nodo) {
  while (nodo.firstChild) nodo.removeChild(nodo.firstChild);
  return nodo;
}

/** Reemplaza el contenido de un nodo. */
export function poner(nodo, ...hijos) {
  vaciar(nodo);
  return agregar(nodo, hijos);
}

/** Muestra u oculta un nodo con el atributo «hidden». */
export function mostrar(nodo, visible) {
  if (visible) nodo.removeAttribute('hidden');
  else nodo.setAttribute('hidden', '');
  return nodo;
}

/** Cambia una propiedad personalizada (por ejemplo --avance) sin tocar el atributo de estilos. */
export function propiedad(nodo, nombre, valor) {
  nodo.style.setProperty(nombre, String(valor));
  return nodo;
}

/* ------------------------------------------------------------------ Iconos */

/**
 * Iconos propios, de trazo simple, sobre una cuadrícula de 24 × 24. Cada uno es una lista de figuras:
 * un texto es el «d» de un trazo; un arreglo es [etiqueta, atributos].
 */
const ICONOS = {
  lista: ['M9 6h11', 'M9 12h11', 'M9 18h11', ['circle', { cx: 4.5, cy: 6, r: 1 }], ['circle', { cx: 4.5, cy: 12, r: 1 }], ['circle', { cx: 4.5, cy: 18, r: 1 }]],
  mas: ['M12 5v14', 'M5 12h14'],
  capas: ['M12 3 3 8l9 5 9-5-9-5z', 'M3 12.5l9 5 9-5', 'M3 17l9 5 9-5'],
  stack: [['rect', { x: 3, y: 4, width: 18, height: 5, rx: 1.5 }], ['rect', { x: 3, y: 10, width: 18, height: 5, rx: 1.5 }], ['rect', { x: 3, y: 16, width: 18, height: 4, rx: 1.5 }], 'M7 6.5h.01', 'M7 12.5h.01'],
  barras: ['M5 20v-9', 'M12 20V4', 'M19 20v-6', 'M3 20h18'],
  pulso: ['M3 12h4l2.5-6 4 12 2.5-6h5'],
  sol: [['circle', { cx: 12, cy: 12, r: 4 }], 'M12 2.5v2.5', 'M12 19v2.5', 'M2.5 12H5', 'M19 12h2.5', 'M5.3 5.3l1.8 1.8', 'M16.9 16.9l1.8 1.8', 'M5.3 18.7l1.8-1.8', 'M16.9 7.1l1.8-1.8'],
  luna: ['M20 14.5A8 8 0 1 1 9.5 4a6.5 6.5 0 0 0 10.5 10.5z'],
  salir: ['M10 4H6a2 2 0 0 0-2 2v12a2 2 0 0 0 2 2h4', 'M15 8l4 4-4 4', 'M19 12H9'],
  actualizar: ['M20 11a8 8 0 0 0-14.3-4.3L4 8.5', 'M4 4v4.5h4.5', 'M4 13a8 8 0 0 0 14.3 4.3L20 15.5', 'M20 20v-4.5h-4.5'],
  copiar: [['rect', { x: 9, y: 9, width: 11, height: 11, rx: 2 }], 'M5 15V6a2 2 0 0 1 2-2h9'],
  descargar: ['M12 4v11', 'M7.5 11l4.5 4.5 4.5-4.5', 'M5 20h14'],
  buscar: [['circle', { cx: 11, cy: 11, r: 6.5 }], 'M16 16l4.5 4.5'],
  verificado: ['M12 3l7 3v5.5c0 4.5-3 8-7 9.5-4-1.5-7-5-7-9.5V6l7-3z', 'M8.8 12l2.4 2.4 4.2-4.6'],
  correcto: [['circle', { cx: 12, cy: 12, r: 9 }], 'M8 12.3l2.7 2.7L16 9.5'],
  alerta: ['M12 4 2.8 19.5h18.4L12 4z', 'M12 10v4.5', 'M12 17.2v.1'],
  error: [['circle', { cx: 12, cy: 12, r: 9 }], 'M9 9l6 6', 'M15 9l-6 6'],
  info: [['circle', { cx: 12, cy: 12, r: 9 }], 'M12 11v5.5', 'M12 7.6v.1'],
  reloj: [['circle', { cx: 12, cy: 12, r: 9 }], 'M12 7v5l3.2 2'],
  'flecha-izquierda': ['M19 12H5', 'M11 6l-6 6 6 6'],
  'flecha-derecha': ['M5 12h14', 'M13 6l6 6-6 6'],
  expandir: ['M6 9l6 6 6-6'],
  contraer: ['M6 15l6-6 6 6'],
  presentacion: [['rect', { x: 3, y: 4, width: 18, height: 12, rx: 1.5 }], 'M12 16v4', 'M8 20h8'],
  usuario: [['circle', { cx: 12, cy: 8, r: 3.5 }], 'M5 20c1-3.5 4-5 7-5s6 1.5 7 5'],
  candado: [['rect', { x: 5, y: 11, width: 14, height: 9, rx: 2 }], 'M8 11V8a4 4 0 0 1 8 0v3'],
  log: ['M6 3h9l4 4v14H6z', 'M9 9h3', 'M9 13h7', 'M9 17h7'],
  evento: ['M13 3 5 13.5h6L10 21l8-10.5h-6L13 3z'],
  codigo: ['M8.5 7l-5 5 5 5', 'M15.5 7l5 5-5 5', 'M13.5 5l-3 14'],
  ruta: [['circle', { cx: 6, cy: 6, r: 2 }], ['circle', { cx: 18, cy: 18, r: 2 }], 'M6 8v4a4 4 0 0 0 4 4h6', 'M6 16v2', ['circle', { cx: 6, cy: 20, r: 0.6 }]],
  oracle: [['ellipse', { cx: 12, cy: 6, rx: 7, ry: 3 }], 'M5 6v12c0 1.7 3.1 3 7 3s7-1.3 7-3V6', 'M5 12c0 1.7 3.1 3 7 3s7-1.3 7-3'],
  configuracion: ['M4 7h10', 'M18 7h2', 'M4 17h2', 'M10 17h10', ['circle', { cx: 16, cy: 7, r: 2 }], ['circle', { cx: 8, cy: 17, r: 2 }]],
  herramienta: ['M14.5 6.5a4 4 0 0 0-5.2 5.2L4 17l3 3 5.3-5.3a4 4 0 0 0 5.2-5.2l-2.6 2.6-2.4-.6-.6-2.4 2.6-2.6z'],
  documento: ['M7 3h7l5 5v13H7z', 'M14 3v5h5', 'M10 13h6', 'M10 17h6'],
  opinion: ['M5 5h14a1 1 0 0 1 1 1v9a1 1 0 0 1-1 1h-7l-4 4v-4H5a1 1 0 0 1-1-1V6a1 1 0 0 1 1-1z'],
  bandeja: ['M4 13l2.5-8h11L20 13v5a1 1 0 0 1-1 1H5a1 1 0 0 1-1-1v-5z', 'M4 13h4.5l1 2.5h5l1-2.5H20'],
  cerrar: ['M6 6l12 12', 'M18 6 6 18'],
  ajuste: ['M4 6h16', 'M4 12h13a3 3 0 0 1 0 6h-4', 'M4 18h5', 'M15 15.5 12.5 18l2.5 2.5'],
  brujula: [['circle', { cx: 12, cy: 12, r: 9 }], 'M15.5 8.5l-2 5-5 2 2-5 5-2z'],
  escudo: ['M12 3l7 3v5.5c0 4.5-3 8-7 9.5-4-1.5-7-5-7-9.5V6l7-3z'],
  aplicacion: [['rect', { x: 3.5, y: 4.5, width: 17, height: 15, rx: 2 }], 'M3.5 9h17', 'M7 6.8v.1', 'M10 6.8v.1'],
};

/**
 * Crea un icono SVG decorativo (oculto para lectores de pantalla). Con «titulo» deja de ser decorativo.
 * opciones: { clase, titulo }.
 */
export function icono(nombre, opciones = {}) {
  const figuras = ICONOS[nombre] || ICONOS.info;
  const svg = document.createElementNS(ESPACIO_SVG, 'svg');
  svg.setAttribute('viewBox', '0 0 24 24');
  svg.setAttribute('class', ['icono', opciones.clase].filter(Boolean).join(' '));
  svg.setAttribute('focusable', 'false');
  if (opciones.titulo) {
    svg.setAttribute('role', 'img');
    svg.setAttribute('aria-label', opciones.titulo);
  } else {
    svg.setAttribute('aria-hidden', 'true');
  }
  for (const figura of figuras) {
    const [etiqueta, atributos] = typeof figura === 'string' ? ['path', { d: figura }] : figura;
    const nodo = document.createElementNS(ESPACIO_SVG, etiqueta);
    for (const [clave, valor] of Object.entries(atributos)) nodo.setAttribute(clave, String(valor));
    svg.appendChild(nodo);
  }
  return svg;
}

/** Los nombres de icono disponibles (para pruebas). */
export const NOMBRES_DE_ICONO = Object.freeze(Object.keys(ICONOS));
