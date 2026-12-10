// Panel lateral: el detalle de la pieza fijada y la lista de piezas por capa. La lista es la alternativa
// accesible al lienzo (se recorre con teclado) y sirve de leyenda de colores. Todo se arma con DOM.

import { PIEZAS, CAPAS, CONEXIONES, capaDePieza, nombreDeCapa, indiceDePieza } from './datos.js';
import { crear, vaciar, icono, boton, ponerTexto } from './dom.js';

function muestra(categoria) {
  return crear('span', { clase: `arq-muestra arq-cat-${categoria}`, 'aria-hidden': 'true' });
}

// acciones = { elegir(i), resaltar(i o -1), soltar() }. «senal» corta todos los oyentes al desmontar.
export function crearPanel(acciones, senal) {
  const opciones = { signal: senal };
  const detalle = crear('section', { clase: 'arq-detalle', 'aria-live': 'polite' });
  const botones = [];
  const etiquetas = [];
  let vivo = null;
  let fijada = -1;

  function botonDePieza(i, clase, prefijo) {
    const pieza = PIEZAS[i];
    const nodo = crear(
      'button', { type: 'button', clase, 'data-pieza': pieza.id },
      muestra(pieza.categoria),
      prefijo ? crear('span', { clase: 'arq-sentido', 'aria-hidden': 'true' }, prefijo) : null,
      crear('span', { clase: 'arq-lista-nombre' }, pieza.nombre),
    );
    nodo.addEventListener('click', () => acciones.elegir(i), opciones);
    nodo.addEventListener('focus', () => acciones.resaltar(i), opciones);
    nodo.addEventListener('blur', () => acciones.resaltar(-1), opciones);
    nodo.addEventListener('pointerenter', () => acciones.resaltar(i), opciones);
    nodo.addEventListener('pointerleave', () => acciones.resaltar(-1), opciones);
    return nodo;
  }

  const lista = crear('nav', { clase: 'arq-lista', 'aria-label': 'Piezas de la arquitectura' },
    crear('h2', { clase: 'arq-panel-subtitulo' }, 'Piezas'));
  CAPAS.forEach((capa) => {
    const renglones = crear('ul', { clase: 'arq-lista-grupo' });
    PIEZAS.forEach((pieza, i) => {
      if (pieza.capa !== capa.id) return;
      const nodo = botonDePieza(i, 'arq-lista-pieza', '');
      nodo.setAttribute('aria-pressed', 'false');
      const etiqueta = crear('span', { clase: 'arq-lista-etiqueta' });
      nodo.appendChild(etiqueta);
      botones[i] = nodo;
      etiquetas[i] = etiqueta;
      renglones.appendChild(crear('li', null, nodo));
    });
    lista.appendChild(crear('section', { clase: 'arq-lista-capa' },
      crear('h3', { clase: 'arq-lista-titulo' }, nombreDeCapa(capa)), renglones));
  });

  const notaVivo = crear('p', { clase: 'arq-leyenda-nota' });
  const leyenda = crear('footer', { clase: 'arq-leyenda' },
    crear('p', { clase: 'arq-leyenda-renglon' },
      crear('span', { clase: 'arq-trazo arq-trazo-continuo', 'aria-hidden': 'true' }), 'Flujo dentro del agente'),
    crear('p', { clase: 'arq-leyenda-renglon' },
      crear('span', { clase: 'arq-trazo arq-trazo-punteado', 'aria-hidden': 'true' }),
      'Cruza la frontera del agente o corre fuera del servicio'),
    notaVivo);

  const nodo = crear('aside', { clase: 'arq-panel', 'aria-label': 'Detalle y lista de piezas' }, detalle, lista, leyenda);

  function pintarPresentacion() {
    detalle.appendChild(crear('h2', { clase: 'arq-panel-titulo' }, 'Arquitectura del agente'));
    detalle.appendChild(crear('p', { clase: 'arq-panel-texto' },
      'Recibe una incidencia, reúne evidencias en QA con herramientas de solo lectura y entrega un diagnóstico ' +
      'con referencias. No corrige nada.'));
    detalle.appendChild(crear('p', { clase: 'arq-panel-ayuda' },
      'Pasa el cursor sobre una pieza para ver qué hace y haz clic para fijarla. El recorrido cuenta, paso a ' +
      'paso, qué le pasa a una incidencia.'));
  }

  function pintarVivo(pieza) {
    const estado = vivo && vivo.piezas[pieza.id];
    const datos = vivo && vivo.detalle[pieza.id];
    if (!estado && !datos) return;
    const bloque = crear('div', { clase: 'arq-ficha-vivo' },
      crear('h3', { clase: 'arq-ficha-subtitulo' }, 'En este servicio'));
    if (estado && estado.etiqueta) {
      bloque.appendChild(crear('p', { clase: `arq-estado arq-estado-${estado.tono}` }, estado.etiqueta));
    }
    if (datos) {
      datos.frases.forEach((frase) => bloque.appendChild(crear('p', { clase: 'arq-ficha-frase' }, frase)));
      if (datos.filas.length) {
        const tabla = crear('dl', { clase: 'arq-ficha-filas' });
        datos.filas.forEach(([nombre, valor]) => {
          tabla.appendChild(crear('dt', null, nombre));
          tabla.appendChild(crear('dd', null, valor));
        });
        bloque.appendChild(tabla);
      }
      if (datos.fichas.length) {
        const fichas = crear('ul', { clase: 'arq-ficha-fichas' });
        datos.fichas.forEach((texto) => fichas.appendChild(crear('li', null, texto)));
        if (datos.resto) fichas.appendChild(crear('li', { clase: 'arq-ficha-resto' }, datos.resto));
        bloque.appendChild(fichas);
      }
    }
    detalle.appendChild(bloque);
  }

  function pintarConexiones(i) {
    const id = PIEZAS[i].id;
    const renglones = crear('ul', { clase: 'arq-ficha-conexiones' });
    CONEXIONES.forEach((conexion) => {
      if (conexion.de !== id && conexion.a !== id) return;
      const sale = conexion.de === id;
      const otra = indiceDePieza(sale ? conexion.a : conexion.de);
      const flecha = conexion.doble ? '↔' : sale ? '→' : '←';
      const enlace = botonDePieza(otra, 'arq-ficha-enlace', flecha);
      const sentido = conexion.doble ? 'Intercambia con' : sale ? 'Envía a' : 'Recibe de';
      enlace.setAttribute('aria-label', `${sentido} ${PIEZAS[otra].nombre}`);
      renglones.appendChild(crear('li', null, enlace));
    });
    if (!renglones.firstChild) return;
    detalle.appendChild(crear('div', { clase: 'arq-ficha-bloque' },
      crear('h3', { clase: 'arq-ficha-subtitulo' }, 'Se conecta con'), renglones));
  }

  function pintarPieza(i) {
    const pieza = PIEZAS[i];
    const capa = capaDePieza(pieza);
    detalle.appendChild(crear('p', { clase: 'arq-ficha-capa' }, muestra(pieza.categoria), nombreDeCapa(capa)));
    detalle.appendChild(crear('h2', { clase: 'arq-panel-titulo', tabindex: '-1' }, pieza.nombre));
    detalle.appendChild(crear('p', { clase: 'arq-panel-texto' }, pieza.detalle));
    if (pieza.control) {
      detalle.appendChild(crear('div', { clase: 'arq-ficha-control' },
        icono('escudo'),
        crear('div', null,
          crear('h3', { clase: 'arq-ficha-subtitulo' }, 'Control de seguridad'),
          crear('p', { clase: 'arq-ficha-frase' }, pieza.control))));
    }
    pintarVivo(pieza);
    pintarConexiones(i);
    const soltar = boton('arq-boton-suave arq-soltar', 'cerrar', 'Soltar la pieza');
    soltar.addEventListener('click', () => acciones.soltar(), opciones);
    detalle.appendChild(soltar);
  }

  // Muestra el detalle de la pieza fijada (-1 = ninguna).
  function mostrar(i) {
    fijada = i;
    vaciar(detalle);
    if (i >= 0) pintarPieza(i);
    else pintarPresentacion();
    botones.forEach((b, k) => {
      b.setAttribute('aria-pressed', k === i ? 'true' : 'false');
    });
    if (i >= 0 && nodo.scrollTop > 0) nodo.scrollTop = 0;
  }

  // Marca en la lista la pieza que está resaltada en el lienzo (-1 = ninguna).
  function marcar(i) {
    botones.forEach((b, k) => {
      b.classList.toggle('arq-lista-pieza-sobre', k === i);
    });
  }

  function actualizarVivo(nuevo) {
    vivo = nuevo;
    PIEZAS.forEach((pieza, i) => {
      const estado = vivo && vivo.piezas[pieza.id];
      ponerTexto(etiquetas[i], estado ? estado.tono : '');
      etiquetas[i].className = `arq-lista-etiqueta${estado ? ` arq-estado-${estado.tono}` : ''}`;
      const completa = estado && estado.etiqueta ? `${pieza.nombre} (${estado.etiqueta})` : pieza.nombre;
      botones[i].setAttribute('aria-label', completa);
    });
    ponerTexto(notaVivo, vivo ? vivo.nota : '');
    mostrar(fijada);
  }

  mostrar(-1);
  return { nodo, mostrar, marcar, actualizarVivo, botones };
}
