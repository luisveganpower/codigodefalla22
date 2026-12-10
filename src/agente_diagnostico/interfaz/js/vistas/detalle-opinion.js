/**
 * Pestaña «Tu opinión» del detalle: quien revisó el diagnóstico dice si fue correcto. Las opiniones sirven
 * para medir qué tan seguido acierta el agente. Solo se puede opinar cuando el diagnóstico ya terminó.
 */

import { el, icono, mostrar, poner } from '../dom.js';
import { aFecha, esEstadoFinal, numero } from '../formato.js';
import { aviso, campo, cargando, fecha, largoDe, mensajeDe, nuevoId, panelDeError, seIgnora } from './comunes.js';

const MAXIMO_COMENTARIO = 2000;
const MAXIMO_AUTOR = 120;

function crearOpinion(opinion) {
  const correcto = opinion.correcto === true;
  return el(
    'li',
    { class: 'opinion' },
    el(
      'div',
      { class: 'opinion__cabecera' },
      el(
        'span',
        { class: ['etiqueta', correcto ? 'etiqueta--ok' : 'etiqueta--error'] },
        el('span', { class: 'etiqueta__punto', 'aria-hidden': 'true' }),
        correcto ? 'Sí fue correcto' : 'No fue correcto',
      ),
      el('span', null, icono('usuario'), ' ', opinion.autor || 'Sin nombre'),
      fecha(opinion.momento),
    ),
    opinion.comentario ? el('p', { class: 'texto-largo' }, opinion.comentario) : el('p', { class: 'suave' }, 'Sin comentario.'),
  );
}

/**
 * Crea el panel. alCambiarTotal(n) recibe cuántas opiniones hay (para el contador de la pestaña).
 * Devuelve { nodo, actualizar({ incidencia }), limpiar() }.
 */
export function crearPanelOpinion({ contexto, id, alCambiarTotal }) {
  const control = new AbortController();
  let final = false;
  let hayDiagnostico = false;
  let enviando = false;

  /* ---------------------------------------------------------------- Formulario */

  const idPregunta = nuevoId('pregunta');
  const idErrorRespuesta = `${idPregunta}-error`;
  const nombreDeGrupo = nuevoId('correcto');
  const radioSi = el('input', { type: 'radio', name: nombreDeGrupo, value: 'si' });
  const radioNo = el('input', { type: 'radio', name: nombreDeGrupo, value: 'no' });
  const textoErrorRespuesta = el('span');
  const errorRespuesta = el('p', { class: 'campo__error', id: idErrorRespuesta, hidden: true }, icono('error'), textoErrorRespuesta);
  const grupoRespuesta = el(
    'div',
    { class: 'campo', role: 'radiogroup', 'aria-labelledby': idPregunta, 'aria-required': 'true' },
    el('span', { class: 'campo__etiqueta', id: idPregunta }, '¿El diagnóstico fue correcto?'),
    el('div', { class: 'opciones' }, el('label', { class: 'opcion' }, radioSi, 'Sí'), el('label', { class: 'opcion' }, radioNo, 'No')),
    errorRespuesta,
  );
  const entradaComentario = el('textarea', { class: 'control control--bajo', name: 'comentario', rows: '3', placeholder: 'Qué acertó, qué faltó o cuál fue la causa real.' });
  const entradaAutor = el('input', { class: 'control control--corto', type: 'text', name: 'autor', autocomplete: 'off' });
  const campoComentario = campo({ etiqueta: 'Comentario', opcional: true, control: entradaComentario, maximo: MAXIMO_COMENTARIO });
  const campoAutor = campo({
    etiqueta: 'Tu nombre o tu área',
    opcional: true,
    control: entradaAutor,
    ayuda: 'Lo que escribas se depura antes de guardarse, igual que las incidencias.',
  });
  const botonEnviar = el('button', { class: 'boton boton--primario', type: 'submit' }, 'Enviar opinión');
  const zonaDeMensaje = el('div', { hidden: true });
  const notaDeEstado = el('div', { hidden: true });
  const controles = el(
    'fieldset',
    null,
    el('div', { class: 'pila' }, grupoRespuesta, campoComentario.nodo, campoAutor.nodo, zonaDeMensaje, el('div', { class: 'formulario__acciones' }, botonEnviar)),
  );
  const formulario = el(
    'form',
    { class: 'tarjeta', novalidate: true, 'aria-label': 'Tu opinión sobre el diagnóstico' },
    el('p', { class: 'suave' }, 'Tu respuesta ayuda a medir qué tan seguido acierta el agente y en qué casos falla.'),
    notaDeEstado,
    controles,
  );

  /* ---------------------------------------------------------------- Lista */

  const tituloDeLista = el('h2', null, 'Opiniones registradas');
  const zonaDeLista = el('div', { class: 'pila' });
  const nodo = el('div', { class: 'pila pila--amplia' }, formulario, el('section', { class: 'seccion' }, tituloDeLista, zonaDeLista));

  function errorDeRespuesta(mensaje) {
    textoErrorRespuesta.textContent = mensaje || '';
    mostrar(errorRespuesta, Boolean(mensaje));
    for (const radio of [radioSi, radioNo]) {
      if (mensaje) {
        radio.setAttribute('aria-invalid', 'true');
        radio.setAttribute('aria-describedby', idErrorRespuesta);
      } else {
        radio.removeAttribute('aria-invalid');
        radio.removeAttribute('aria-describedby');
      }
    }
  }

  function mensaje(nodoDeMensaje) {
    poner(zonaDeMensaje, nodoDeMensaje);
    mostrar(zonaDeMensaje, Boolean(nodoDeMensaje));
  }

  function ocupado(valor) {
    enviando = valor;
    botonEnviar.disabled = valor;
    poner(botonEnviar, valor ? [el('span', { class: 'giro', 'aria-hidden': 'true' }), 'Enviando…'] : 'Enviar opinión');
  }

  function pintarDisponibilidad() {
    controles.disabled = !final;
    if (!final) {
      poner(notaDeEstado, aviso('curso', { discreto: true, texto: 'Podrás opinar cuando termine el diagnóstico.' }));
    } else if (!hayDiagnostico) {
      poner(
        notaDeEstado,
        aviso('info', {
          discreto: true,
          texto: 'Esta incidencia terminó sin diagnóstico. Responde «No» si esperabas uno y cuéntanos en el comentario qué faltó.',
        }),
      );
    }
    mostrar(notaDeEstado, !final || !hayDiagnostico);
  }

  async function cargarLista(opciones = {}) {
    if (!opciones.silenciosa) poner(zonaDeLista, cargando('Cargando las opiniones…', 1));
    try {
      const recibidas = await contexto.api.retroalimentacion(id, { senal: control.signal });
      const lista = (Array.isArray(recibidas) ? recibidas : []).filter(Boolean);
      // Las más recientes primero.
      lista.sort((a, b) => (aFecha(b.momento) || 0) - (aFecha(a.momento) || 0));
      tituloDeLista.textContent = lista.length ? `Opiniones registradas (${numero(lista.length)})` : 'Opiniones registradas';
      if (alCambiarTotal) alCambiarTotal(lista.length);
      poner(
        zonaDeLista,
        lista.length
          ? el('ul', { class: 'opiniones' }, lista.map(crearOpinion))
          : el('p', { class: 'suave' }, 'Todavía no hay opiniones sobre esta incidencia.'),
      );
    } catch (error) {
      if (seIgnora(error)) return;
      poner(zonaDeLista, panelDeError(error, { titulo: 'No se pudieron cargar las opiniones', alReintentar: () => cargarLista() }));
    }
  }

  async function enviar(evento) {
    evento.preventDefault();
    if (enviando || !final) return;
    mensaje(null);

    const comentario = entradaComentario.value.trim();
    const autor = entradaAutor.value.trim();
    const sinRespuesta = !radioSi.checked && !radioNo.checked;
    const errores = {
      comentario: largoDe(comentario) > MAXIMO_COMENTARIO ? `El comentario admite hasta ${numero(MAXIMO_COMENTARIO)} caracteres (llevas ${numero(largoDe(comentario))}).` : null,
      autor: largoDe(autor) > MAXIMO_AUTOR ? `Este dato admite hasta ${MAXIMO_AUTOR} caracteres (llevas ${numero(largoDe(autor))}).` : null,
    };
    errorDeRespuesta(sinRespuesta ? 'Elige una respuesta.' : null);
    campoComentario.error(errores.comentario);
    campoAutor.error(errores.autor);
    if (sinRespuesta) {
      radioSi.focus();
      return;
    }
    if (errores.comentario) {
      entradaComentario.focus();
      return;
    }
    if (errores.autor) {
      entradaAutor.focus();
      return;
    }

    const cuerpo = { correcto: radioSi.checked };
    if (comentario) cuerpo.comentario = comentario;
    if (autor) cuerpo.autor = autor;

    ocupado(true);
    try {
      await contexto.api.enviarRetroalimentacion(id, cuerpo, { senal: control.signal });
      radioSi.checked = false;
      radioNo.checked = false;
      entradaComentario.value = '';
      campoComentario.actualizarContador();
      // El nombre se conserva: quien opina sobre varias incidencias no tiene que escribirlo cada vez.
      mensaje(aviso('ok', { discreto: true, texto: 'Gracias. Tu opinión quedó registrada.' }));
      contexto.anunciar('Tu opinión quedó registrada.');
      ocupado(false);
      await cargarLista({ silenciosa: true });
    } catch (error) {
      if (seIgnora(error)) return;
      ocupado(false);
      const campos = error.campos || {};
      if (campos.correcto) errorDeRespuesta(campos.correcto);
      if (campos.comentario) campoComentario.error(campos.comentario);
      if (campos.autor) campoAutor.error(campos.autor);
      const sinConexion = Boolean(error.sinRespuesta);
      mensaje(
        aviso('error', {
          rol: 'alert',
          titulo: sinConexion ? 'No se pudo conectar con el servicio' : 'No se pudo registrar tu opinión',
          texto: sinConexion ? 'Lo que escribiste sigue aquí. Revisa tu conexión e inténtalo de nuevo.' : mensajeDe(error),
        }),
      );
    }
  }

  formulario.addEventListener('submit', enviar);
  for (const radio of [radioSi, radioNo]) radio.addEventListener('change', () => errorDeRespuesta(null));
  entradaComentario.addEventListener('input', () => {
    if (entradaComentario.getAttribute('aria-invalid') === 'true') campoComentario.error(null);
  });
  entradaAutor.addEventListener('input', () => {
    if (entradaAutor.getAttribute('aria-invalid') === 'true') campoAutor.error(null);
  });

  pintarDisponibilidad();
  cargarLista();

  return {
    nodo,
    actualizar({ incidencia }) {
      const ahoraFinal = Boolean(incidencia) && esEstadoFinal(incidencia.estado);
      const ahoraHayDiagnostico = Boolean(incidencia && incidencia.resultado && incidencia.resultado.diagnostico);
      if (ahoraFinal === final && ahoraHayDiagnostico === hayDiagnostico) return;
      final = ahoraFinal;
      hayDiagnostico = ahoraHayDiagnostico;
      pintarDisponibilidad();
    },
    limpiar() {
      control.abort();
    },
  };
}
