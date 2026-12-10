/**
 * Pestaña «Evidencias» del detalle: una tarjeta por evidencia, con filtro por tipo y búsqueda de texto.
 *
 * El contenido viene de logs, código y metadatos de QA: se pinta siempre con nodos de texto. Las
 * coincidencias de la búsqueda se envuelven en <mark> creado con el documento, nunca con marcado en texto.
 */

import { agregar, el, icono, mostrar, poner, vaciar } from '../dom.js';
import {
  PATRON_MARCAS_DEPURACION,
  bytes,
  contar,
  esEstadoFinal,
  fechaCompleta,
  horaLocal,
  numero,
  resumirDepuraciones,
  tipoDeEvidencia,
} from '../formato.js';
import { actividad, aviso, boton, botonDeCopiar, campo, cargando, estadoVacio, nuevoId, panelDeError, selector } from './comunes.js';

/** A partir de este tamaño el contenido no cabe en el alto inicial del bloque y se ofrece «Ver completa». */
const LINEAS_VISIBLES = 16;
const CARACTERES_VISIBLES = 1600;

/** Expresión que busca el texto tal cual, sin distinguir mayúsculas; null si no hay nada que buscar. */
function patronDeBusqueda(termino) {
  const limpio = termino.trim();
  if (!limpio) return null;
  return new RegExp(limpio.replace(/[.*+?^${}()|[\]\\]/g, '\\$&'), 'giu');
}

/** Agrega el texto a «destino» con las coincidencias dentro de <mark>. Devuelve cuántas hubo. */
function agregarResaltado(destino, texto, patron) {
  if (!patron) {
    destino.appendChild(document.createTextNode(texto));
    return 0;
  }
  let cursor = 0;
  let cuantas = 0;
  for (const coincidencia of texto.matchAll(patron)) {
    if (!coincidencia[0]) continue;
    if (coincidencia.index > cursor) destino.appendChild(document.createTextNode(texto.slice(cursor, coincidencia.index)));
    destino.appendChild(el('mark', null, coincidencia[0]));
    cursor = coincidencia.index + coincidencia[0].length;
    cuantas += 1;
  }
  if (cursor < texto.length) destino.appendChild(document.createTextNode(texto.slice(cursor)));
  return cuantas;
}

/** Parte el contenido en tramos normales y marcas del depurador ([IP_OMITIDA], [SECRETO_OMITIDO]…). */
function tramosDe(contenido) {
  const tramos = [];
  let cursor = 0;
  for (const marca of contenido.matchAll(PATRON_MARCAS_DEPURACION)) {
    if (marca.index > cursor) tramos.push({ texto: contenido.slice(cursor, marca.index), depurado: false });
    tramos.push({ texto: marca[0], depurado: true });
    cursor = marca.index + marca[0].length;
  }
  if (cursor < contenido.length) tramos.push({ texto: contenido.slice(cursor), depurado: false });
  return tramos;
}

/** «Citada en el hallazgo 2», «Citada en los hallazgos 1, 2 y 3». */
function fraseDeCitas(numeros) {
  if (!numeros || !numeros.length) return '';
  if (numeros.length === 1) return `Citada en el hallazgo ${numeros[0]}`;
  const inicio = numeros.slice(0, -1).join(', ');
  return `Citada en los hallazgos ${inicio} y ${numeros[numeros.length - 1]}`;
}

/** En qué hallazgos del diagnóstico se cita cada evidencia: Map(id → [números de hallazgo]). */
function citasDe(incidencia) {
  const citas = new Map();
  const diagnostico = incidencia && incidencia.resultado && incidencia.resultado.diagnostico;
  const hallazgos = diagnostico && Array.isArray(diagnostico.hallazgos) ? diagnostico.hallazgos : [];
  hallazgos.forEach((hallazgo, indice) => {
    for (const id of Array.isArray(hallazgo.evidencias) ? hallazgo.evidencias : []) {
      if (!citas.has(id)) citas.set(id, []);
      if (!citas.get(id).includes(indice + 1)) citas.get(id).push(indice + 1);
    }
  });
  return citas;
}

/**
 * Crea el panel. alReintentar() vuelve a pedir las evidencias cuando no se pudieron cargar.
 * Devuelve { nodo, actualizar({ incidencia, evidencias, error }), seleccionar(id), limpiar() }.
 */
export function crearPanelEvidencias({ contexto, alReintentar }) {
  const tarjetas = new Map();
  let datos = { incidencia: null, evidencias: null, error: null };
  let filtroTipo = '';
  let busqueda = '';
  let ajustar = typeof window.matchMedia === 'function' && window.matchMedia('(max-width: 719.98px)').matches;
  let seleccionada = null;
  let relojDeBusqueda = null;
  let firmaDeTipos = '';

  /* ---------------------------------------------------------------- Barra de filtros */

  const selectorTipo = selector([{ valor: '', texto: 'Todos los tipos' }]);
  const entradaBusqueda = el('input', {
    class: 'control',
    type: 'search',
    autocomplete: 'off',
    spellcheck: 'false',
    placeholder: 'Un texto, una ruta, un código de error…',
  });
  const casillaAjustar = el('input', { type: 'checkbox', checked: ajustar });
  const resumen = el('p', { class: 'suave', role: 'status' });
  const campoBusqueda = campo({ etiqueta: 'Buscar en las evidencias', control: entradaBusqueda });
  campoBusqueda.nodo.classList.add('campo--crece');
  const barra = el(
    'div',
    { class: 'barra-filtros', role: 'group', 'aria-label': 'Filtros de las evidencias', hidden: true },
    campo({ etiqueta: 'Tipo', control: selectorTipo }).nodo,
    campoBusqueda.nodo,
    el('div', { class: 'barra-filtros__resto' }, el('label', { class: 'casilla' }, casillaAjustar, 'Ajustar líneas largas')),
  );
  const zona = el('div', { class: 'pila' });
  const lista = el('ul', { class: 'evidencias', hidden: true });
  const nodo = el(
    'div',
    { class: 'pila' },
    el('p', { class: 'suave' }, 'Lo que el agente leyó en QA, ya depurado. Cada hallazgo del diagnóstico cita evidencias de esta lista.'),
    barra,
    resumen,
    zona,
    lista,
  );

  selectorTipo.addEventListener('change', () => {
    filtroTipo = selectorTipo.value;
    aplicarFiltros();
  });
  entradaBusqueda.addEventListener('input', () => {
    if (relojDeBusqueda !== null) clearTimeout(relojDeBusqueda);
    relojDeBusqueda = setTimeout(() => {
      relojDeBusqueda = null;
      busqueda = entradaBusqueda.value;
      aplicarFiltros();
    }, 160);
  });
  casillaAjustar.addEventListener('change', () => {
    ajustar = casillaAjustar.checked;
    for (const tarjeta of tarjetas.values()) tarjeta.pre.classList.toggle('bloque--ajustado', ajustar);
  });

  function quitarFiltros() {
    if (relojDeBusqueda !== null) clearTimeout(relojDeBusqueda);
    relojDeBusqueda = null;
    filtroTipo = '';
    busqueda = '';
    selectorTipo.value = '';
    entradaBusqueda.value = '';
    aplicarFiltros();
  }

  /* ---------------------------------------------------------------- Tarjetas */

  function crearTarjeta(evidencia) {
    const contenido = typeof evidencia.contenido === 'string' ? evidencia.contenido : '';
    const tipo = tipoDeEvidencia(evidencia.tipo);
    const idTitulo = nuevoId('evidencia');
    const titulo = el('h3', { class: 'evidencia__id', id: idTitulo, tabindex: '-1' }, evidencia.id);
    const origen = el('p', { class: 'evidencia__origen' });
    const pre = el('pre', {
      class: ['bloque', ajustar && 'bloque--ajustado'],
      tabindex: '0',
      'aria-label': `Contenido de la evidencia ${evidencia.id}`,
    });
    const citada = el('span', { class: 'suave' });
    const larga = contenido.split('\n').length > LINEAS_VISIBLES || contenido.length > CARACTERES_VISIBLES;
    const rotuloCompleta = el('span', null, 'Ver completa');
    const figuraCompleta = el('span', { class: 'fila', 'aria-hidden': 'true' }, icono('expandir'));
    const botonCompleta = el(
      'button',
      { type: 'button', class: 'boton boton--pequeno', 'aria-expanded': 'false', hidden: !larga },
      figuraCompleta,
      rotuloCompleta,
    );
    botonCompleta.addEventListener('click', () => {
      const completa = pre.classList.toggle('bloque--completo');
      botonCompleta.setAttribute('aria-expanded', completa ? 'true' : 'false');
      rotuloCompleta.textContent = completa ? 'Ver menos' : 'Ver completa';
      poner(figuraCompleta, icono(completa ? 'contraer' : 'expandir'));
      if (!completa) tarjeta.nodo.scrollIntoView({ block: 'nearest' });
    });

    const insignias = el('div', { class: 'evidencia__insignias' });
    if (typeof evidencia.bytes_originales === 'number') {
      agregar(insignias, el('span', { class: 'pastilla' }, `Tamaño original: ${bytes(evidencia.bytes_originales)}`));
    }
    if (evidencia.truncada) {
      agregar(
        insignias,
        el('span', { class: 'pastilla pastilla--alerta', title: 'El contenido superaba el límite de tamaño por resultado y se recortó.' }, 'Recortada por tamaño'),
      );
    }
    const depuraciones = resumirDepuraciones(evidencia.depuraciones);
    if (depuraciones.total > 0) {
      agregar(
        insignias,
        el(
          'span',
          { class: 'pastilla pastilla--ajustable' },
          `Depurada: ${depuraciones.total === 1 ? '1 dato omitido' : `${numero(depuraciones.total)} datos omitidos`}`,
          depuraciones.desglose ? ` (${depuraciones.desglose})` : null,
        ),
      );
    }

    const tarjeta = {
      evidencia,
      contenido,
      tramos: tramosDe(contenido),
      titulo,
      origen,
      pre,
      citada,
      patronPintado: null,
      coincidencias: 0,
      nodo: el(
        'li',
        { class: 'evidencia', 'aria-labelledby': idTitulo },
        el(
          'div',
          { class: 'evidencia__cabecera' },
          titulo,
          el('span', { class: 'evidencia__tipo' }, icono(tipo.icono), tipo.nombre),
          evidencia.app ? el('span', { class: 'evidencia__app' }, evidencia.app) : null,
          evidencia.creada
            ? el('time', { class: 'suave', datetime: evidencia.creada, title: fechaCompleta(evidencia.creada) || null }, horaLocal(evidencia.creada))
            : null,
        ),
        origen,
        insignias,
        pre,
        el(
          'div',
          { class: 'evidencia__pie' },
          citada,
          el(
            'div',
            { class: 'fila' },
            botonCompleta,
            botonDeCopiar({
              etiqueta: 'Copiar',
              clase: 'boton--pequeno',
              que: `el contenido de ${evidencia.id}`,
              obtener: () => contenido,
              respaldo: () => pre,
              anunciar: contexto.anunciar,
            }),
          ),
        ),
      ),
    };
    return tarjeta;
  }

  /** Pinta el origen y el contenido con la búsqueda resaltada. Devuelve el número de coincidencias. */
  function pintar(tarjeta, patron) {
    let cuantas = 0;
    vaciar(tarjeta.origen);
    cuantas += agregarResaltado(tarjeta.origen, String(tarjeta.evidencia.origen ?? ''), patron);
    vaciar(tarjeta.pre);
    if (!tarjeta.contenido) {
      tarjeta.pre.appendChild(el('span', { class: 'suave' }, '(sin contenido)'));
    }
    for (const tramo of tarjeta.tramos) {
      if (tramo.depurado) {
        const marca = el('span', { class: 'marca-depurada', title: 'Dato omitido por el depurador antes de guardarse' });
        cuantas += agregarResaltado(marca, tramo.texto, patron);
        tarjeta.pre.appendChild(marca);
      } else {
        cuantas += agregarResaltado(tarjeta.pre, tramo.texto, patron);
      }
    }
    return cuantas;
  }

  /** Crea las tarjetas nuevas, quita las que ya no están y deja la lista en el orden del servicio. */
  function sincronizarTarjetas(evidencias) {
    const vigentes = new Set();
    let cambio = false;
    for (const evidencia of evidencias) {
      if (!evidencia || typeof evidencia.id !== 'string') continue;
      vigentes.add(evidencia.id);
      const anterior = tarjetas.get(evidencia.id);
      if (anterior && anterior.contenido === (typeof evidencia.contenido === 'string' ? evidencia.contenido : '')) continue;
      const nueva = crearTarjeta(evidencia);
      if (anterior) anterior.nodo.replaceWith(nueva.nodo);
      else lista.appendChild(nueva.nodo);
      tarjetas.set(evidencia.id, nueva);
      cambio = true;
    }
    for (const [id, tarjeta] of tarjetas) {
      if (vigentes.has(id)) continue;
      tarjeta.nodo.remove();
      tarjetas.delete(id);
      cambio = true;
    }
    return cambio;
  }

  function actualizarTipos() {
    const cuenta = new Map();
    for (const tarjeta of tarjetas.values()) cuenta.set(tarjeta.evidencia.tipo, (cuenta.get(tarjeta.evidencia.tipo) || 0) + 1);
    const firma = JSON.stringify([...cuenta]);
    if (firma === firmaDeTipos) return;
    firmaDeTipos = firma;
    poner(selectorTipo, el('option', { value: '' }, `Todos los tipos (${numero(tarjetas.size)})`));
    for (const [tipo, cuantas] of cuenta) {
      agregar(selectorTipo, el('option', { value: String(tipo) }, `${tipoDeEvidencia(tipo).nombre} (${numero(cuantas)})`));
    }
    if (filtroTipo && !cuenta.has(filtroTipo)) filtroTipo = '';
    selectorTipo.value = filtroTipo;
  }

  function actualizarCitas() {
    const citas = citasDe(datos.incidencia);
    for (const [id, tarjeta] of tarjetas) {
      const frase = fraseDeCitas(citas.get(id));
      const hayDiagnostico = citas.size > 0;
      tarjeta.citada.textContent = frase || (hayDiagnostico ? 'Ningún hallazgo la cita' : '');
    }
  }

  function aplicarFiltros() {
    const patron = patronDeBusqueda(busqueda);
    const clave = patron ? patron.source : '';
    let visibles = 0;
    let coincidencias = 0;
    for (const tarjeta of tarjetas.values()) {
      const deTipo = !filtroTipo || tarjeta.evidencia.tipo === filtroTipo;
      if (deTipo && tarjeta.patronPintado !== clave) {
        tarjeta.coincidencias = pintar(tarjeta, patron);
        tarjeta.patronPintado = clave;
      }
      const visible = deTipo && (!patron || tarjeta.coincidencias > 0);
      mostrar(tarjeta.nodo, visible);
      if (visible) {
        visibles += 1;
        coincidencias += tarjeta.coincidencias;
      }
    }

    const total = tarjetas.size;
    const hayFiltros = Boolean(filtroTipo || patron);
    if (!total) {
      resumen.textContent = '';
    } else if (!hayFiltros) {
      resumen.textContent = contar(total, 'evidencia', 'evidencias');
    } else {
      const partes = [`${numero(visibles)} de ${contar(total, 'evidencia', 'evidencias')}`];
      if (patron) partes.push(contar(coincidencias, 'coincidencia', 'coincidencias'));
      resumen.textContent = partes.join(' · ');
    }

    if (total && !visibles) {
      poner(
        zona,
        estadoVacio({
          icono: 'buscar',
          compacto: true,
          titulo: 'Ninguna evidencia coincide',
          texto: 'Prueba con otro texto u otro tipo.',
          acciones: [boton('Quitar filtros', { icono: 'cerrar', alPulsar: () => { quitarFiltros(); entradaBusqueda.focus(); } })],
        }),
      );
      mostrar(zona, true);
    } else if (total) {
      avisarSeleccionInexistente();
    }
  }

  /** Si la dirección pide una evidencia que no existe (y ya no van a llegar más), se dice arriba de la lista. */
  function avisarSeleccionInexistente() {
    const falta = seleccionada && !tarjetas.has(seleccionada) && datos.incidencia && esEstadoFinal(datos.incidencia.estado);
    if (falta) {
      poner(zona, aviso('alerta', { discreto: true, texto: `La evidencia ${seleccionada} no existe en esta incidencia.` }));
      mostrar(zona, true);
    } else {
      vaciar(zona);
      mostrar(zona, false);
    }
  }

  /* ---------------------------------------------------------------- Selección */

  function resaltarSeleccion(opciones = {}) {
    for (const [id, tarjeta] of tarjetas) {
      if (id !== seleccionada) tarjeta.nodo.classList.remove('evidencia--resaltada');
    }
    const tarjeta = seleccionada ? tarjetas.get(seleccionada) : null;
    if (!tarjeta) return false;
    if (tarjeta.nodo.hidden) quitarFiltros();
    if (opciones.desplazar === false) {
      tarjeta.nodo.classList.add('evidencia--resaltada');
      return true;
    }
    // Quitar y volver a poner la clase repite la animación aunque sea la misma evidencia.
    tarjeta.nodo.classList.remove('evidencia--resaltada');
    void tarjeta.nodo.offsetWidth;
    tarjeta.nodo.classList.add('evidencia--resaltada');
    const sinMovimiento = typeof window.matchMedia === 'function' && window.matchMedia('(prefers-reduced-motion: reduce)').matches;
    tarjeta.nodo.scrollIntoView({ block: 'start', behavior: sinMovimiento ? 'auto' : 'smooth' });
    tarjeta.titulo.focus({ preventScroll: true });
    return true;
  }

  /**
   * Marca una evidencia y, salvo que se pida lo contrario con { desplazar: false }, lleva la página hasta
   * ella. Con null quita la marca. Si la evidencia todavía no llega, se marca en cuanto aparezca.
   */
  function seleccionar(id, opciones = {}) {
    seleccionada = id || null;
    const encontrada = resaltarSeleccion({ desplazar: opciones.desplazar !== false });
    if (tarjetas.size && [...tarjetas.values()].some((tarjeta) => !tarjeta.nodo.hidden)) avisarSeleccionInexistente();
    return encontrada;
  }

  /* ---------------------------------------------------------------- Actualización */

  function actualizar(nuevos) {
    datos = { ...datos, ...nuevos };
    const { incidencia, evidencias, error } = datos;
    const final = Boolean(incidencia) && esEstadoFinal(incidencia.estado);

    if (!Array.isArray(evidencias)) {
      mostrar(barra, false);
      mostrar(lista, false);
      resumen.textContent = '';
      poner(zona, error ? panelDeError(error, { titulo: 'No se pudieron cargar las evidencias', alReintentar }) : cargando('Cargando las evidencias…', 2));
      mostrar(zona, true);
      return;
    }

    const habia = tarjetas.size;
    const pendiente = seleccionada && !tarjetas.has(seleccionada);
    sincronizarTarjetas(evidencias);
    actualizarTipos();
    actualizarCitas();

    if (!tarjetas.size) {
      mostrar(barra, false);
      mostrar(lista, false);
      resumen.textContent = '';
      poner(
        zona,
        final
          ? estadoVacio({
              compacto: true,
              titulo: 'Esta incidencia no tiene evidencias',
              texto: 'El agente no guardó ninguna lectura con contenido. La pestaña Auditoría muestra lo que intentó consultar.',
            })
          : el('div', { class: 'estado-vacio estado-vacio--compacto' }, actividad('Todavía no hay evidencias. Aparecerán aquí conforme el agente las reúna.')),
      );
      mostrar(zona, true);
      return;
    }

    mostrar(barra, true);
    mostrar(lista, true);
    aplicarFiltros();
    // La evidencia pedida en la dirección acaba de llegar: ahora sí se puede ir a ella.
    if (pendiente && tarjetas.has(seleccionada)) resaltarSeleccion({ desplazar: !nodo.closest('[hidden]') });
    else if (seleccionada && tarjetas.size !== habia) resaltarSeleccion({ desplazar: false });
  }

  return {
    nodo,
    actualizar,
    seleccionar,
    /** Cuántas evidencias hay cargadas; null si todavía no se sabe. */
    cuantas: () => (Array.isArray(datos.evidencias) ? tarjetas.size : null),
    limpiar() {
      if (relojDeBusqueda !== null) clearTimeout(relojDeBusqueda);
      relojDeBusqueda = null;
    },
  };
}
