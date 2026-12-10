// Utilidades para crear elementos sin escribir HTML en texto. Todo texto entra como nodo de texto.

const ESPACIO_SVG = 'http://www.w3.org/2000/svg';

function agregar(nodo, hijos) {
  for (let i = 0; i < hijos.length; i += 1) {
    const hijo = hijos[i];
    if (hijo === null || hijo === undefined || hijo === false) continue;
    if (Array.isArray(hijo)) agregar(nodo, hijo);
    else if (typeof hijo === 'string' || typeof hijo === 'number') nodo.appendChild(document.createTextNode(String(hijo)));
    else nodo.appendChild(hijo);
  }
}

// crear('button', { clase: 'arq-boton', type: 'button' }, 'Texto', otroNodo)
// «clase» es el nombre de clase; un valor true pone el atributo vacío; null, undefined o false lo omiten.
export function crear(etiqueta, atributos, ...hijos) {
  const nodo = document.createElement(etiqueta);
  if (atributos) {
    Object.keys(atributos).forEach((clave) => {
      const valor = atributos[clave];
      if (valor === null || valor === undefined || valor === false) return;
      if (clave === 'clase') nodo.className = valor;
      else nodo.setAttribute(clave, valor === true ? '' : String(valor));
    });
  }
  agregar(nodo, hijos);
  return nodo;
}

export function vaciar(nodo) {
  while (nodo.firstChild) nodo.removeChild(nodo.firstChild);
}

export function ponerTexto(nodo, texto) {
  nodo.textContent = texto === null || texto === undefined ? '' : String(texto);
}

// Trazos propios y sencillos sobre una cuadrícula de 24 × 24.
const TRAZOS = {
  recorrido: 'M5 19V5l7 4.5V5l8 7-8 7v-4.5z',
  reproducir: 'M8 5.5v13l10.5-6.5z',
  pausa: 'M8 5v14M16 5v14',
  anterior: 'M14.5 6l-6 6 6 6',
  siguiente: 'M9.5 6l6 6-6 6',
  inicio: 'M12 3v4M12 17v4M3 12h4M17 12h4M12 9.5a2.5 2.5 0 1 0 0 5 2.5 2.5 0 0 0 0-5z',
  giro: 'M20 12a8 8 0 1 1-2.6-5.9M20 4v5h-5',
  completa: 'M4 9V4h5M20 9V4h-5M4 15v5h5M20 15v5h-5',
  reducir: 'M9 4v5H4M15 4v5h5M9 20v-5H4M15 20v-5h5',
  panel: 'M3.5 5h17v14h-17zM14.5 5v14',
  cerrar: 'M6 6l12 12M18 6L6 18',
  capas: 'M12 4l8.5 4.5L12 13 3.5 8.5zM3.5 13L12 17.5 20.5 13',
  escudo: 'M12 3l7 2.8v5.4c0 4.3-2.9 7.9-7 9.8-4.1-1.9-7-5.5-7-9.8V5.8z',
  sol: 'M12 8a4 4 0 1 0 0 8 4 4 0 0 0 0-8zM12 2.5v2.5M12 19v2.5M2.5 12H5M19 12h2.5M5.3 5.3L7 7M17 17l1.7 1.7M5.3 18.7L7 17M17 7l1.7-1.7',
  luna: 'M19.5 14.2A8 8 0 0 1 9.8 4.5a8 8 0 1 0 9.7 9.7z',
};

export function icono(nombre) {
  const svg = document.createElementNS(ESPACIO_SVG, 'svg');
  svg.setAttribute('viewBox', '0 0 24 24');
  svg.setAttribute('class', 'arq-icono');
  svg.setAttribute('fill', 'none');
  svg.setAttribute('stroke', 'currentColor');
  svg.setAttribute('stroke-width', '2');
  svg.setAttribute('stroke-linecap', 'round');
  svg.setAttribute('stroke-linejoin', 'round');
  svg.setAttribute('aria-hidden', 'true');
  svg.setAttribute('focusable', 'false');
  const trazo = document.createElementNS(ESPACIO_SVG, 'path');
  trazo.setAttribute('d', TRAZOS[nombre] || '');
  svg.appendChild(trazo);
  return svg;
}

// Cambia el dibujo de un icono ya creado (por ejemplo, de «reproducir» a «pausa»).
export function cambiarIcono(svg, nombre) {
  const trazo = svg.firstChild;
  if (trazo) trazo.setAttribute('d', TRAZOS[nombre] || '');
}

// Botón con icono y texto. El texto va en un <span> para poder ocultarlo en pantallas angostas.
export function boton(clase, nombreIcono, texto, atributos) {
  const nodo = crear('button', { type: 'button', clase: `arq-boton ${clase || ''}`.trim(), ...atributos });
  if (nombreIcono) nodo.appendChild(icono(nombreIcono));
  if (texto) nodo.appendChild(crear('span', { clase: 'arq-boton-texto' }, texto));
  return nodo;
}
