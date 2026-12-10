/**
 * Vista «Incidencias» (#/): la lista de lo registrado, con filtros, paginación y actualización automática
 * mientras haya diagnósticos en curso en la página visible.
 */

import { agregar, el, icono, mostrar, poner } from '../dom.js';
import { ESTADOS, ORDEN_ESTADOS, contar, esEstadoFinal, numero } from '../formato.js';
import {
  aviso,
  boton,
  campo,
  cargando,
  crearSondeo,
  encabezadoDeVista,
  enlaceBoton,
  estadoVacio,
  etiquetaDeEstado,
  haceCuanto,
  hashDeIncidencia,
  panelDeError,
  refrescarTiempos,
  seIgnora,
  selector,
} from './comunes.js';

const TAMANO_DE_PAGINA = 25;
const INTERVALO_MS = 3000;
const ID_DE_EJEMPLO = /^[\w.-]{1,80}$/;

/** Lee los filtros de la dirección (#/?app=…&estado=…&pagina=2) y descarta lo que no sea válido. */
function leerFiltros(consulta, catalogo) {
  const app = (consulta.get('app') || '').slice(0, 63);
  const estado = consulta.get('estado') || '';
  const pagina = Number.parseInt(consulta.get('pagina') || '1', 10);
  const nombres = catalogo && Array.isArray(catalogo.apps) ? catalogo.apps.map((a) => a.nombre) : null;
  return {
    app: app && (!nombres || nombres.includes(app)) ? app : '',
    estado: Object.prototype.hasOwnProperty.call(ESTADOS, estado) ? estado : '',
    pagina: Number.isInteger(pagina) && pagina >= 1 && pagina <= 40000 ? pagina : 1,
  };
}

function hashDeLista(filtros) {
  const consulta = new URLSearchParams();
  if (filtros.app) consulta.set('app', filtros.app);
  if (filtros.estado) consulta.set('estado', filtros.estado);
  if (filtros.pagina > 1) consulta.set('pagina', String(filtros.pagina));
  const cola = consulta.toString();
  return cola ? `#/?${cola}` : '#/';
}

function normalizar(respuesta) {
  const incidencias = respuesta && Array.isArray(respuesta.incidencias) ? respuesta.incidencias : [];
  const total = respuesta && Number.isInteger(respuesta.total) ? respuesta.total : incidencias.length;
  return { total, incidencias };
}

export function montar(contenedor, parametros, contexto) {
  const control = new AbortController();
  const filtros = leerFiltros(parametros.consulta, contexto.catalogo);
  let datos = null;
  let firmaPintada = null;
  let secuencia = 0;

  /* ---------------------------------------------------------------- Estructura fija */

  const botonActualizar = boton('Actualizar', { icono: 'actualizar', alPulsar: () => cargar({ anunciar: true }) });
  const indicador = el(
    'span',
    { class: 'cargando', hidden: true },
    el('span', { class: 'pulso', 'aria-hidden': 'true' }),
    'Se actualiza sola cada 3 s mientras haya diagnósticos en curso',
  );

  const apps = contexto.catalogo && Array.isArray(contexto.catalogo.apps) ? contexto.catalogo.apps : [];
  const selectorApp = selector([{ valor: '', texto: 'Todas' }, ...apps.map((a) => ({ valor: a.nombre, texto: a.nombre }))]);
  selectorApp.value = filtros.app;
  const selectorEstado = selector([{ valor: '', texto: 'Todos' }, ...ORDEN_ESTADOS.map((e) => ({ valor: e, texto: ESTADOS[e].texto }))]);
  selectorEstado.value = filtros.estado;
  const botonQuitar = boton('Quitar filtros', { clase: 'boton--fantasma', icono: 'cerrar', alPulsar: quitarFiltros, hidden: true });

  const avisoDeActualizacion = el('div', { hidden: true });
  const resultados = el('div', { class: 'pila', 'aria-live': 'off' });

  agregar(
    contenedor,
    encabezadoDeVista({
      titulo: 'Incidencias',
      descripcion: 'Lo que se ha registrado y en qué va su diagnóstico. Abre una incidencia para revisar cada afirmación contra su evidencia.',
      acciones: [botonActualizar, enlaceBoton('Registrar una incidencia', '#/nueva', { clase: 'boton--primario', icono: 'mas' })],
    }),
    el(
      'div',
      { class: 'barra-filtros', role: 'group', 'aria-label': 'Filtros' },
      campo({ etiqueta: 'Aplicación', control: selectorApp }).nodo,
      campo({ etiqueta: 'Estado', control: selectorEstado }).nodo,
      el('div', { class: 'barra-filtros__resto' }, botonQuitar, indicador),
    ),
    avisoDeActualizacion,
    resultados,
  );

  selectorApp.addEventListener('change', () => cambiarFiltros({ app: selectorApp.value }));
  selectorEstado.addEventListener('change', () => cambiarFiltros({ estado: selectorEstado.value }));

  /* ---------------------------------------------------------------- Filtros y páginas */

  function hayFiltros() {
    return Boolean(filtros.app || filtros.estado);
  }

  function cambiarFiltros(cambios) {
    Object.assign(filtros, cambios, { pagina: 1 });
    contexto.reemplazarHash(hashDeLista(filtros));
    cargar({ anunciar: true });
  }

  function quitarFiltros() {
    selectorApp.value = '';
    selectorEstado.value = '';
    cambiarFiltros({ app: '', estado: '' });
    selectorApp.focus();
  }

  function irAPagina(pagina) {
    filtros.pagina = pagina;
    contexto.reemplazarHash(hashDeLista(filtros));
    cargar({ anunciar: true, alTerminar: () => window.scrollTo(0, 0) });
  }

  function hayPendientes() {
    return Boolean(datos) && datos.incidencias.some((incidencia) => !esEstadoFinal(incidencia.estado));
  }

  /* ---------------------------------------------------------------- Carga */

  /** opciones: { silenciosa: no cambia lo que se ve si falla o no hay cambios; anunciar; alTerminar } */
  async function cargar(opciones = {}) {
    secuencia += 1;
    const pedido = secuencia;
    if (!opciones.silenciosa) {
      botonActualizar.disabled = true;
      resultados.setAttribute('aria-busy', 'true');
      if (!datos) poner(resultados, cargando('Cargando las incidencias…', 1));
    }
    try {
      const respuesta = await contexto.api.incidencias(
        {
          limite: TAMANO_DE_PAGINA,
          desplazamiento: (filtros.pagina - 1) * TAMANO_DE_PAGINA,
          app: filtros.app,
          estado: filtros.estado,
        },
        { senal: control.signal },
      );
      if (pedido !== secuencia) return;
      const nuevos = normalizar(respuesta);
      // La página pedida ya no existe (por ejemplo, tras cambiar los filtros en otra pestaña): ve a la última.
      if (!nuevos.incidencias.length && nuevos.total > 0 && filtros.pagina > 1) {
        filtros.pagina = Math.max(1, Math.ceil(nuevos.total / TAMANO_DE_PAGINA));
        contexto.reemplazarHash(hashDeLista(filtros));
        await cargar(opciones);
        return;
      }
      datos = nuevos;
      mostrar(avisoDeActualizacion, false);
      pintar();
      if (opciones.anunciar) contexto.anunciar(`Lista actualizada: ${contar(datos.total, 'incidencia', 'incidencias')}.`);
      if (opciones.alTerminar) opciones.alTerminar();
    } catch (error) {
      if (seIgnora(error) || pedido !== secuencia) return;
      if (datos) {
        // Ya hay una lista en pantalla: se conserva y se avisa arriba.
        poner(
          avisoDeActualizacion,
          aviso('alerta', {
            titulo: error.sinRespuesta ? 'No se pudo conectar con el servicio' : 'No se pudo actualizar la lista',
            texto: 'Se muestra lo último que se alcanzó a consultar.',
            discreto: true,
            acciones: [boton('Reintentar', { clase: 'boton--pequeno', icono: 'actualizar', alPulsar: () => cargar({ anunciar: true }) })],
          }),
        );
        mostrar(avisoDeActualizacion, true);
      } else {
        poner(resultados, panelDeError(error, { titulo: 'No se pudieron cargar las incidencias', alReintentar: () => cargar({ anunciar: true }) }));
      }
    } finally {
      if (pedido === secuencia) {
        botonActualizar.disabled = false;
        resultados.removeAttribute('aria-busy');
        actualizarControles();
        sondeo.programar();
      }
    }
  }

  function actualizarControles() {
    const automatica = hayPendientes();
    mostrar(indicador, automatica);
    mostrar(botonActualizar, !automatica);
    mostrar(botonQuitar, hayFiltros());
  }

  /* ---------------------------------------------------------------- Pintado */

  function pintar() {
    const firma = JSON.stringify([datos, filtros]);
    if (firma === firmaPintada) {
      refrescarTiempos(resultados);
      return;
    }
    firmaPintada = firma;
    if (!datos.incidencias.length) {
      poner(resultados, hayFiltros() ? vacioConFiltros() : vacioSinDatos());
      return;
    }
    // Si el foco estaba en una fila, vuelve a la misma después de repintar.
    const enfocada = document.activeElement && resultados.contains(document.activeElement) ? document.activeElement.dataset.id : null;
    poner(resultados, tabla(), paginacion());
    if (enfocada) {
      const enlace = [...resultados.querySelectorAll('a[data-id]')].find((a) => a.dataset.id === enfocada);
      if (enlace) enlace.focus({ preventScroll: true });
    }
  }

  function fila(incidencia) {
    const destino = hashDeIncidencia(incidencia.id);
    const titulo = incidencia.titulo || 'Sin título';
    const nodo = el(
      'tr',
      { role: 'row' },
      el('td', { role: 'cell', dataset: { rotulo: 'Estado' } }, etiquetaDeEstado(incidencia.estado)),
      el(
        'th',
        { role: 'rowheader', scope: 'row', dataset: { rotulo: 'Incidencia' } },
        el(
          'div',
          { class: 'tabla__principal' },
          destino ? el('a', { class: 'tabla__enlace', href: destino, dataset: { id: incidencia.id } }, titulo) : el('span', null, titulo),
          el('span', { class: 'tabla__secundario mono' }, incidencia.id || '—'),
        ),
      ),
      el('td', { role: 'cell', dataset: { rotulo: 'Aplicación' } }, incidencia.app || '—'),
      el('td', { role: 'cell', class: 'sin-salto', dataset: { rotulo: 'Registrada' } }, haceCuanto(incidencia.creada)),
    );
    if (destino) {
      // Toda la fila lleva al detalle; con teclado se usa el enlace del título.
      nodo.addEventListener('click', (evento) => {
        if (evento.defaultPrevented || evento.button !== 0) return;
        if (evento.metaKey || evento.ctrlKey || evento.shiftKey || evento.altKey) return;
        if (evento.target instanceof Element && evento.target.closest('a, button')) return;
        const seleccion = window.getSelection ? String(window.getSelection()) : '';
        if (seleccion) return; // está seleccionando texto, no abriendo la fila
        contexto.navegar(destino);
      });
    }
    return nodo;
  }

  function tabla() {
    const encabezados = ['Estado', 'Incidencia', 'Aplicación', 'Registrada'];
    return el(
      'div',
      { class: 'tabla-envoltura' },
      el(
        'table',
        { class: 'tabla tabla--incidencias tabla--enlaces tabla--tarjetas', role: 'table' },
        el('caption', { class: 'oculto-visual' }, 'Incidencias registradas, de la más reciente a la más antigua'),
        el(
          'thead',
          { role: 'rowgroup' },
          el('tr', { role: 'row' }, encabezados.map((nombre) => el('th', { role: 'columnheader', scope: 'col' }, nombre))),
        ),
        el('tbody', { role: 'rowgroup' }, datos.incidencias.map(fila)),
      ),
    );
  }

  function paginacion() {
    const primera = (filtros.pagina - 1) * TAMANO_DE_PAGINA + 1;
    const ultima = primera + datos.incidencias.length - 1;
    const paginas = Math.max(1, Math.ceil(datos.total / TAMANO_DE_PAGINA));
    const resumen =
      datos.total <= TAMANO_DE_PAGINA && filtros.pagina === 1
        ? contar(datos.total, 'incidencia', 'incidencias')
        : `${numero(primera)} a ${numero(ultima)} de ${contar(datos.total, 'incidencia', 'incidencias')}`;
    const nodo = el('nav', { class: 'paginacion', 'aria-label': 'Páginas de la lista' }, el('p', { class: 'suave' }, resumen));
    if (paginas > 1) {
      agregar(
        nodo,
        el(
          'div',
          { class: 'paginacion__botones' },
          boton('Anteriores', { icono: 'flecha-izquierda', disabled: filtros.pagina <= 1, alPulsar: () => irAPagina(filtros.pagina - 1) }),
          el('span', { class: 'suave fila' }, `Página ${numero(filtros.pagina)} de ${numero(paginas)}`),
          el(
            'button',
            { type: 'button', class: 'boton', disabled: filtros.pagina >= paginas, onclick: () => irAPagina(filtros.pagina + 1) },
            'Siguientes',
            icono('flecha-derecha'),
          ),
        ),
      );
    }
    return nodo;
  }

  function vacioConFiltros() {
    return estadoVacio({
      icono: 'buscar',
      titulo: 'Ninguna incidencia coincide con los filtros',
      texto: 'Prueba con otra aplicación u otro estado.',
      acciones: [boton('Quitar filtros', { icono: 'cerrar', alPulsar: quitarFiltros })],
    });
  }

  function vacioSinDatos() {
    const ejemplos = el('div', { class: 'estado-vacio__ejemplos', hidden: true });
    cargarEjemplos(ejemplos);
    return estadoVacio({
      titulo: 'Todavía no hay incidencias',
      texto: 'Registra la primera: el agente reúne las evidencias en QA, en solo lectura, y propone un diagnóstico con referencias.',
      acciones: [enlaceBoton('Registrar una incidencia', '#/nueva', { clase: 'boton--primario', icono: 'mas' })],
      extra: ejemplos,
    });
  }

  /** Si el servicio trae ejemplos ficticios (solo en demostración), ofrece un botón por cada uno. */
  async function cargarEjemplos(destino) {
    try {
      const lista = await contexto.ejemplos({ senal: control.signal });
      const validos = lista.filter((e) => e && ID_DE_EJEMPLO.test(String(e.id)) && e.incidencia && e.incidencia.titulo);
      if (!validos.length || control.signal.aborted) return;
      agregar(destino, el('p', { class: 'suave' }, 'O llena el formulario con datos ficticios:'));
      for (const ejemplo of validos) {
        agregar(
          destino,
          boton(`Probar con un ejemplo: ${ejemplo.incidencia.titulo}`, {
            alPulsar: () => contexto.navegar(`#/nueva?ejemplo=${encodeURIComponent(ejemplo.id)}`),
          }),
        );
      }
      mostrar(destino, true);
    } catch {
      // Los ejemplos son una ayuda opcional: si no se pueden consultar, el estado vacío queda igual.
    }
  }

  /* ---------------------------------------------------------------- Ciclo de vida */

  const sondeo = crearSondeo(() => cargar({ silenciosa: true }), () => (hayPendientes() ? INTERVALO_MS : null));
  const relojDeTiempos = window.setInterval(() => refrescarTiempos(resultados), 30000);
  cargar();

  return function limpiar() {
    control.abort();
    sondeo.detener();
    window.clearInterval(relojDeTiempos);
  };
}
