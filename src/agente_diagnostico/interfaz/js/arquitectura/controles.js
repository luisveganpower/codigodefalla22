// Controles que flotan sobre el lienzo: la barra de botones, el control de separación de capas, la tarjeta que
// acompaña al cursor y la franja del recorrido con su texto grande. Todo se arma con DOM.

import { PIEZAS, RECORRIDO, SEPARACION, capaDePieza, nombreDeCapa } from './datos.js';
import { crear, boton, icono, cambiarIcono, ponerTexto } from './dom.js';

let serie = 0;

// acciones = { recorrido(), inicio(), giro(), completa(), panel(), separar(valor), anterior(), siguiente(),
//              reproducir(), terminar(), irAPaso(n) }
export function crearControles(acciones, senal) {
  const opciones = { signal: senal };
  serie += 1;
  const alPulsar = (nodo, accion) => {
    nodo.addEventListener('click', accion, opciones);
    return nodo;
  };

  // Barra principal
  const bRecorrido = alPulsar(
    boton('arq-boton-principal', 'recorrido', 'Recorrido', { title: 'Recorrido guiado: qué le pasa a una incidencia, en ocho pasos' }),
    () => acciones.recorrido(),
  );
  const bInicio = alPulsar(
    boton('', 'inicio', 'Vista inicial', { title: 'Volver a la vista inicial (también con doble clic)' }),
    () => acciones.inicio(),
  );
  const bGiro = alPulsar(boton('', 'giro', 'Giro automático', { 'aria-pressed': 'false' }), () => acciones.giro());
  const bCompleta = alPulsar(boton('', 'completa', 'Pantalla completa', { 'aria-pressed': 'false' }), () => acciones.completa());
  const bPanel = alPulsar(boton('', 'panel', 'Panel', { 'aria-pressed': 'true' }), () => acciones.panel());
  const idSeparar = `arq-separar-${serie}`;
  const deslizador = crear('input', {
    type: 'range', id: idSeparar, clase: 'arq-deslizador',
    min: SEPARACION.minima, max: SEPARACION.maxima, step: 2, value: SEPARACION.inicial,
  });
  deslizador.addEventListener('input', () => acciones.separar(Number(deslizador.value)), opciones);
  const separar = crear('div', { clase: 'arq-separar' },
    crear('label', { for: idSeparar, clase: 'arq-separar-nombre' }, icono('capas'), crear('span', { clase: 'arq-boton-texto' }, 'Separar capas')),
    deslizador);
  const barra = crear('div', { clase: 'arq-barra', role: 'toolbar', 'aria-label': 'Controles de la vista' },
    bRecorrido, bInicio, bGiro, separar, bCompleta, bPanel);

  // Notas discretas
  const nota = crear('p', { clase: 'arq-nota' });
  const ayuda = crear('p', { clase: 'arq-ayuda' },
    'Arrastra para girar · rueda o pellizco para acercar · clic en una pieza para fijarla');

  // Tarjeta junto al cursor
  const tCapa = crear('span');
  const tMuestra = crear('span', { clase: 'arq-muestra', 'aria-hidden': 'true' });
  const tNombre = crear('p', { clase: 'arq-tarjeta-nombre' });
  const tResumen = crear('p', { clase: 'arq-tarjeta-resumen' });
  const tEstado = crear('p', { clase: 'arq-estado' });
  const tarjeta = crear('div', { clase: 'arq-tarjeta', role: 'tooltip', hidden: true },
    crear('p', { clase: 'arq-tarjeta-capa' }, tMuestra, tCapa), tNombre, tResumen, tEstado);
  let piezaEnTarjeta = -1;

  // Franja del recorrido
  const rPaso = crear('p', { clase: 'arq-recorrido-paso' });
  const rTitulo = crear('p', { clase: 'arq-recorrido-titulo' });
  const rAclaracion = crear('p', { clase: 'arq-recorrido-aclaracion', hidden: true });
  const rAvance = crear('span', { clase: 'arq-recorrido-avance' });
  const puntos = RECORRIDO.map((paso, n) => alPulsar(
    crear('button', { type: 'button', clase: 'arq-recorrido-punto', 'aria-label': `Ir al paso ${n + 1}: ${paso.titulo}` }),
    () => acciones.irAPaso(n),
  ));
  const bAnterior = alPulsar(boton('', 'anterior', 'Anterior'), () => acciones.anterior());
  const bReproducir = alPulsar(boton('', 'reproducir', 'Reproducir', { 'aria-pressed': 'false' }), () => acciones.reproducir());
  const bSiguiente = alPulsar(boton('arq-boton-principal', 'siguiente', 'Siguiente'), () => acciones.siguiente());
  const bTerminar = alPulsar(boton('', 'cerrar', 'Terminar'), () => acciones.terminar());
  const recorrido = crear('section', { clase: 'arq-recorrido', 'aria-label': 'Recorrido guiado', hidden: true },
    crear('div', { clase: 'arq-recorrido-texto', 'aria-live': 'polite' }, rPaso, rTitulo, rAclaracion),
    crear('div', { clase: 'arq-recorrido-pie' },
      crear('div', { clase: 'arq-recorrido-botones' }, bAnterior, bReproducir, bSiguiente, bTerminar),
      crear('div', { clase: 'arq-recorrido-puntos' }, puntos),
      crear('div', { clase: 'arq-recorrido-linea', 'aria-hidden': 'true' }, rAvance)));

  function ponerRecorrido(estado) {
    recorrido.hidden = !estado.activo;
    ayuda.hidden = estado.activo;
    bRecorrido.setAttribute('aria-pressed', estado.activo ? 'true' : 'false');
    ponerTexto(bRecorrido.lastChild, estado.activo ? 'Salir del recorrido' : 'Recorrido');
    if (!estado.activo) return;
    const paso = RECORRIDO[estado.paso];
    ponerTexto(rPaso, `Paso ${estado.paso + 1} de ${RECORRIDO.length}`);
    ponerTexto(rTitulo, paso.titulo);
    ponerTexto(rAclaracion, estado.aclaracion || '');
    rAclaracion.hidden = !estado.aclaracion;
    puntos.forEach((punto, n) => {
      punto.classList.toggle('arq-recorrido-punto-hecho', n < estado.paso);
      if (n === estado.paso) punto.setAttribute('aria-current', 'step');
      else punto.removeAttribute('aria-current');
    });
    bAnterior.disabled = estado.paso === 0;
    bSiguiente.disabled = estado.paso === RECORRIDO.length - 1;
    bReproducir.setAttribute('aria-pressed', estado.reproduciendo ? 'true' : 'false');
    cambiarIcono(bReproducir.firstChild, estado.reproduciendo ? 'pausa' : 'reproducir');
    ponerTexto(bReproducir.lastChild, estado.reproduciendo ? 'Pausa' : 'Reproducir');
    recorrido.classList.toggle('arq-recorrido-en-marcha', Boolean(estado.reproduciendo));
  }

  // Avance del paso en reproducción automática (0 a 1).
  function ponerAvance(fraccion) {
    rAvance.style.transform = `scaleX(${fraccion < 0 ? 0 : fraccion > 1 ? 1 : fraccion})`;
  }

  function ponerBarra(estado) {
    bGiro.setAttribute('aria-pressed', estado.giro ? 'true' : 'false');
    bGiro.disabled = Boolean(estado.sinMovimiento);
    bGiro.title = estado.sinMovimiento
      ? 'Apagado: tu sistema pide reducir el movimiento'
      : 'Gira despacio la escena cuando nadie la toca';
    bCompleta.hidden = !estado.puedeCompleta;
    bCompleta.setAttribute('aria-pressed', estado.completa ? 'true' : 'false');
    cambiarIcono(bCompleta.firstChild, estado.completa ? 'reducir' : 'completa');
    ponerTexto(bCompleta.lastChild, estado.completa ? 'Salir de pantalla completa' : 'Pantalla completa');
    bCompleta.title = estado.completa ? 'Salir de pantalla completa' : 'Ver a pantalla completa';
    bPanel.setAttribute('aria-pressed', estado.panel ? 'true' : 'false');
    bPanel.title = estado.panel ? 'Ocultar el panel lateral' : 'Mostrar el panel lateral';
    if (Number(deslizador.value) !== estado.separacion) deslizador.value = String(estado.separacion);
  }

  // Muestra la tarjeta de una pieza cerca del punto (x, y) sin salirse del recuadro de ancho × alto.
  function mostrarTarjeta(i, x, y, ancho, alto, vivo) {
    if (i !== piezaEnTarjeta) {
      const pieza = PIEZAS[i];
      const estado = vivo && vivo.piezas[pieza.id];
      tMuestra.className = `arq-muestra arq-cat-${pieza.categoria}`;
      ponerTexto(tCapa, nombreDeCapa(capaDePieza(pieza)));
      ponerTexto(tNombre, pieza.nombre);
      ponerTexto(tResumen, pieza.resumen);
      ponerTexto(tEstado, estado ? estado.etiqueta : '');
      tEstado.className = `arq-estado${estado ? ` arq-estado-${estado.tono}` : ''}`;
      tEstado.hidden = !estado;
      piezaEnTarjeta = i;
    }
    tarjeta.hidden = false;
    const w = tarjeta.offsetWidth;
    const h = tarjeta.offsetHeight;
    let px = x + 18;
    let py = y + 20;
    if (px + w > ancho - 8) px = x - w - 14;
    if (py + h > alto - 8) py = y - h - 14;
    px = Math.max(8, Math.min(ancho - w - 8, px));
    py = Math.max(8, Math.min(alto - h - 8, py));
    tarjeta.style.transform = `translate(${Math.round(px)}px, ${Math.round(py)}px)`;
  }

  function ocultarTarjeta() {
    if (!tarjeta.hidden) tarjeta.hidden = true;
  }

  function ponerNota(texto) {
    ponerTexto(nota, texto);
    nota.hidden = !texto;
  }

  return {
    barra, nota, ayuda, tarjeta, recorrido,
    ponerBarra, ponerRecorrido, ponerAvance, mostrarTarjeta, ocultarTarjeta, ponerNota,
  };
}
