/**
 * Piezas para dibujar diagramas SVG con nodos, sin HTML en texto.
 *
 * Los colores y los trazos viven en css/stack.css (clases «dg-»): aquí solo se decide la forma y la posición,
 * así los diagramas siguen el tema claro u oscuro de la aplicación y cumplen la política de contenido
 * (sin atributos de estilo).
 */

import { el } from '../../dom.js';
import { nuevoId } from '../comunes.js';

const ESPACIO_SVG = 'http://www.w3.org/2000/svg';

/** Crea un elemento SVG. Los hijos que no son nodos se agregan como texto; nulos y falsos se ignoran. */
export function nodo(etiqueta, atributos, ...hijos) {
  const nuevo = document.createElementNS(ESPACIO_SVG, etiqueta);
  for (const [nombre, valor] of Object.entries(atributos || {})) {
    if (valor === null || valor === undefined || valor === false) continue;
    if (/^on/i.test(nombre) || nombre.toLowerCase() === 'style') continue; // ni manejadores ni atributo de estilos
    nuevo.setAttribute(nombre, String(valor));
  }
  agregarHijos(nuevo, hijos);
  return nuevo;
}

function agregarHijos(padre, hijos) {
  for (const hijo of hijos) {
    if (hijo === null || hijo === undefined || hijo === false || hijo === true) continue;
    if (Array.isArray(hijo)) agregarHijos(padre, hijo);
    else if (hijo instanceof Node) padre.appendChild(hijo);
    else padre.appendChild(document.createTextNode(String(hijo)));
  }
}

/**
 * Texto de una o varias líneas centrado, a la izquierda o a la derecha de «x». Cada línea es un <tspan>.
 * opciones: { ancla: 'middle' | 'start' | 'end', clase, interlineado }
 */
export function texto(x, y, lineas, opciones = {}) {
  const lista = Array.isArray(lineas) ? lineas : [lineas];
  const interlineado = opciones.interlineado ?? 14;
  const arranque = y - ((lista.length - 1) * interlineado) / 2;
  return nodo(
    'text',
    { x, y: arranque, 'text-anchor': opciones.ancla || 'middle', class: opciones.clase || 'dg-texto', 'dominant-baseline': 'central' },
    lista.map((linea, indice) => nodo('tspan', { x, dy: indice === 0 ? 0 : interlineado }, linea)),
  );
}

/** Lienzo SVG con título y descripción accesibles, y la punta de flecha que usan los diagramas. */
export function lienzo({ ancho, alto, titulo, descripcion, hijos }) {
  const idTitulo = nuevoId('dg-titulo');
  const idDescripcion = nuevoId('dg-desc');
  const idPunta = nuevoId('dg-punta');
  const idPuntaSuave = nuevoId('dg-punta-suave');
  const punta = (id, clase) =>
    nodo(
      'marker',
      { id, viewBox: '0 0 10 10', refX: 9, refY: 5, markerWidth: 8, markerHeight: 8, orient: 'auto-start-reverse' },
      nodo('path', { d: 'M0,0 L10,5 L0,10 z', class: clase }),
    );
  const svg = nodo(
    'svg',
    {
      viewBox: `0 0 ${ancho} ${alto}`,
      class: 'dg',
      role: 'img',
      'aria-labelledby': `${idTitulo} ${idDescripcion}`,
      focusable: 'false',
    },
    nodo('title', { id: idTitulo }, titulo),
    nodo('desc', { id: idDescripcion }, descripcion),
    nodo('defs', null, punta(idPunta, 'dg-punta'), punta(idPuntaSuave, 'dg-punta dg-punta--suave')),
  );
  const contexto = { punta: `url(#${idPunta})`, puntaSuave: `url(#${idPuntaSuave})` };
  agregarHijos(svg, typeof hijos === 'function' ? hijos(contexto) : hijos);
  svg.dataset.ancho = String(ancho);
  return svg;
}

/**
 * Figura con el diagrama dentro de un contenedor que se desplaza en pantallas angostas, y un pie.
 * El diagrama no se achica por debajo de «anchoMinimo» para que el texto siga legible.
 */
export function figura(svg, pie, anchoMinimo = 720) {
  const base = Number(svg.dataset.ancho) || anchoMinimo;
  const envoltura = el('div', { class: 'stack-lienzo', tabindex: '0', role: 'group', 'aria-label': 'Diagrama; se desplaza si no cabe en la pantalla' }, svg);
  envoltura.style.setProperty('--ancho-minimo', `${Math.min(anchoMinimo, base)}px`);
  return el('figure', { class: 'stack-figura' }, envoltura, pie ? el('figcaption', { class: 'stack-figura__pie' }, pie) : null);
}

/** Flecha entre dos puntos (o a lo largo de una ruta). opciones: { punteada, suave, sinPunta, inicio } */
export function flecha(ruta, contexto, opciones = {}) {
  return nodo('path', {
    d: ruta,
    class: ['dg-flecha', opciones.punteada && 'dg-flecha--punteada', opciones.suave && 'dg-flecha--suave'].filter(Boolean).join(' '),
    'marker-end': opciones.sinPunta ? null : opciones.suave ? contexto.puntaSuave : contexto.punta,
    'marker-start': opciones.inicio ? contexto.punta : null,
  });
}
