/**
 * Piezas que comparten las vistas: encabezado, etiquetas de estado, avisos, estados de carga, vacío y error,
 * campos de formulario, pestañas accesibles, copiado al portapapeles y consultas periódicas.
 */

import { agregar, el, icono, mostrar, poner } from '../dom.js';
import {
  FUENTES_DE_APP,
  LIMITES,
  esIdEvidencia,
  esIdIncidencia,
  estadoDe,
  fechaCompleta,
  fechaLocal,
  numero,
  tiempoRelativo,
} from '../formato.js';

let consecutivo = 0;

/** Identificador único en el documento, para enlazar etiquetas, ayudas y paneles. */
export function nuevoId(prefijo) {
  consecutivo += 1;
  return `${prefijo}-${consecutivo}`;
}

/** Los errores que una vista no muestra: la petición se canceló o la aplicación ya está pidiendo la credencial. */
export function seIgnora(error) {
  return Boolean(error) && (error.cancelada === true || error.estatus === 401);
}

/** Mensaje legible de cualquier error. */
export function mensajeDe(error) {
  if (error && typeof error.mensaje === 'string' && error.mensaje) return error.mensaje;
  return 'Ocurrió un problema inesperado en la interfaz.';
}

/* ------------------------------------------------------------------ Rutas de la aplicación */

/** Fragmento de la dirección del detalle de una incidencia; null si el identificador no es válido. */
export function hashDeIncidencia(id, opciones = {}) {
  if (!esIdIncidencia(id)) return null;
  const consulta = new URLSearchParams();
  if (opciones.pestana && opciones.pestana !== 'diagnostico') consulta.set('pestana', opciones.pestana);
  if (opciones.ev && esIdEvidencia(opciones.ev)) consulta.set('ev', opciones.ev);
  const cola = consulta.toString();
  return `#/incidencias/${id}${cola ? `?${cola}` : ''}`;
}

/* ------------------------------------------------------------------ Encabezado, etiquetas y avisos */

/**
 * Encabezado de una vista. El título recibe el foco al cambiar de ruta.
 * opciones: { titulo, descripcion, acciones: [nodos], antes: nodo (por ejemplo, el enlace para volver) }
 */
export function encabezadoDeVista({ titulo, descripcion, acciones, antes }) {
  const h1 = el('h1', { tabindex: '-1' }, titulo);
  const titulos = el('div', { class: 'vista__titulos' }, antes, h1, descripcion ? el('p', { class: 'vista__descripcion' }, descripcion) : null);
  const nodo = el('header', { class: 'vista__encabezado' }, titulos);
  if (acciones && acciones.length) agregar(nodo, el('div', { class: 'vista__acciones' }, acciones));
  return nodo;
}

/** Etiqueta de color con el nombre del estado de una incidencia. */
export function etiquetaDeEstado(estado, opciones = {}) {
  const datos = estadoDe(estado);
  return el(
    'span',
    { class: ['etiqueta', `etiqueta--${datos.tono}`, opciones.grande && 'etiqueta--grande'] },
    el('span', { class: 'etiqueta__punto', 'aria-hidden': 'true' }),
    el('span', { class: 'etiqueta__texto' }, datos.texto),
  );
}

const ICONO_DE_TONO = { info: 'info', curso: 'reloj', ok: 'correcto', alerta: 'alerta', error: 'error', neutro: 'info' };

/**
 * Aviso con icono. tono: info | curso | ok | alerta | error | neutro.
 * opciones: { titulo, texto (o una lista de nodos), acciones: [nodos], discreto, icono, rol }
 */
export function aviso(tono, opciones = {}) {
  const cuerpo = el('div', { class: 'aviso__cuerpo' });
  if (opciones.titulo) agregar(cuerpo, el('p', { class: 'aviso__titulo' }, opciones.titulo));
  const partes = Array.isArray(opciones.texto) ? opciones.texto : [opciones.texto];
  for (const parte of partes) {
    if (parte === null || parte === undefined || parte === false || parte === '') continue;
    agregar(cuerpo, parte instanceof Node ? parte : el('p', null, parte));
  }
  if (opciones.acciones && opciones.acciones.length) agregar(cuerpo, el('div', { class: 'aviso__acciones' }, opciones.acciones));
  return el(
    'div',
    { class: ['aviso', `aviso--${tono}`, opciones.discreto && 'aviso--discreto'], role: opciones.rol || null },
    icono(opciones.icono || ICONO_DE_TONO[tono] || 'info'),
    cuerpo,
  );
}

/** Botón con icono opcional. opciones: { clase, icono, alPulsar, ...atributos } */
export function boton(etiqueta, opciones = {}) {
  const { clase, icono: nombreDeIcono, alPulsar, ...atributos } = opciones;
  return el(
    'button',
    { type: 'button', class: ['boton', clase], onclick: alPulsar, ...atributos },
    nombreDeIcono ? icono(nombreDeIcono) : null,
    etiqueta,
  );
}

/** Enlace con apariencia de botón hacia una ruta de la aplicación (#/…). */
export function enlaceBoton(etiqueta, destino, opciones = {}) {
  return el(
    'a',
    { class: ['boton', opciones.clase], href: destino },
    opciones.icono ? icono(opciones.icono) : null,
    etiqueta,
  );
}

/**
 * Panel de error con «Reintentar». Si no hubo respuesta del servicio lo dice con esas palabras.
 * opciones: { titulo, alReintentar }
 */
export function panelDeError(error, opciones = {}) {
  const sinRespuesta = Boolean(error && error.sinRespuesta);
  const titulo = sinRespuesta ? 'No se pudo conectar con el servicio' : opciones.titulo || 'No se pudo cargar la información';
  const detalle = sinRespuesta
    ? error.tipo === 'tiempo'
      ? 'El servicio tardó demasiado en responder. Revisa tu conexión e inténtalo de nuevo.'
      : 'Revisa tu conexión o que el servicio esté en marcha, e inténtalo de nuevo.'
    : mensajeDe(error);
  return aviso('error', {
    titulo,
    texto: detalle,
    rol: 'alert',
    acciones: opciones.alReintentar ? [boton('Reintentar', { icono: 'actualizar', alPulsar: opciones.alReintentar })] : [],
  });
}

/** Estado vacío. opciones: { icono, titulo, texto, acciones: [nodos], extra: nodo, compacto } */
export function estadoVacio(opciones) {
  return el(
    'div',
    { class: ['estado-vacio', opciones.compacto && 'estado-vacio--compacto'] },
    icono(opciones.icono || 'bandeja'),
    el('p', { class: 'estado-vacio__titulo' }, opciones.titulo),
    opciones.texto ? el('p', { class: 'estado-vacio__texto' }, opciones.texto) : null,
    opciones.acciones && opciones.acciones.length ? el('div', { class: 'estado-vacio__acciones' }, opciones.acciones) : null,
    opciones.extra || null,
  );
}

/** Marcador de carga discreto: una tarjeta con líneas grises. */
export function esqueleto(lineas = 3, opciones = {}) {
  const anchos = ['esqueleto--medio', '', 'esqueleto--corto'];
  const nodo = el('div', { class: 'tarjeta', 'aria-hidden': 'true' });
  if (opciones.titulo) agregar(nodo, el('span', { class: 'esqueleto esqueleto--titulo' }));
  for (let i = 0; i < lineas; i += 1) agregar(nodo, el('span', { class: ['esqueleto', anchos[i % anchos.length]] }));
  return nodo;
}

/** Varias tarjetas de carga más un texto para lectores de pantalla. */
export function cargando(textoAccesible = 'Cargando…', tarjetas = 2) {
  const nodo = el('div', { class: 'pila', role: 'status' }, el('span', { class: 'oculto-visual' }, textoAccesible));
  for (let i = 0; i < tarjetas; i += 1) agregar(nodo, esqueleto(3, { titulo: i === 0 }));
  return nodo;
}

/** Indicador de actividad en línea: un giro y un texto. */
export function actividad(textoVisible) {
  return el('span', { class: 'cargando', role: 'status' }, el('span', { class: 'giro', 'aria-hidden': 'true' }), textoVisible);
}

/* ------------------------------------------------------------------ Fechas */

/** <time> con la fecha local y, como ayuda, la fecha completa. */
export function fecha(valor) {
  return el('time', { datetime: typeof valor === 'string' ? valor : null, title: fechaCompleta(valor) || null }, fechaLocal(valor));
}

/** <time> con «hace 3 min»; se mantiene al día con refrescarTiempos(). */
export function haceCuanto(valor) {
  return el(
    'time',
    { datetime: typeof valor === 'string' ? valor : null, title: fechaCompleta(valor) || null, dataset: { relativo: typeof valor === 'string' ? valor : null } },
    tiempoRelativo(valor),
  );
}

/** Vuelve a calcular los «hace cuánto» que haya dentro de un contenedor. */
export function refrescarTiempos(contenedor) {
  for (const nodo of contenedor.querySelectorAll('time[data-relativo]')) {
    const nuevo = tiempoRelativo(nodo.dataset.relativo);
    if (nodo.textContent !== nuevo) nodo.textContent = nuevo;
  }
}

/* ------------------------------------------------------------------ Evidencias, fuentes y límites */

/**
 * Botón-etiqueta de una evidencia (EV-0001). Si la evidencia no existe se muestra tachada y no hace nada.
 * opciones: { existe, alElegir(id) }
 */
export function chipDeEvidencia(id, opciones = {}) {
  const nombre = String(id);
  if (opciones.existe === false) {
    return el('span', { class: 'chip chip--invalida', title: 'Esta evidencia no existe' }, nombre, el('span', { class: 'oculto-visual' }, ' (no existe)'));
  }
  return el(
    'button',
    { type: 'button', class: 'chip', 'aria-label': `Ver la evidencia ${nombre}`, onclick: () => opciones.alElegir && opciones.alElegir(nombre) },
    nombre,
  );
}

/** Las cinco fuentes de una aplicación como pastillas: las que tiene y las que no. */
export function pastillasDeFuentes(fuentes) {
  const lista = el('ul', { class: 'fuentes', role: 'list' });
  for (const fuente of FUENTES_DE_APP) {
    const disponible = Boolean(fuentes && fuentes[fuente.clave]);
    agregar(
      lista,
      el(
        'li',
        { class: ['pastilla', disponible ? 'pastilla--activa' : 'pastilla--apagada'] },
        fuente.nombre,
        el('span', { class: 'oculto-visual' }, disponible ? ': disponible' : ': no disponible'),
      ),
    );
  }
  return lista;
}

/**
 * Tabla legible de los límites de GET configuracion.
 * opciones: { conMensual: incluye el gasto mensual (por omisión, sí) }
 */
export function tablaDeLimites(limites, opciones = {}) {
  const cuerpo = el('tbody');
  for (const limite of LIMITES) {
    if (limite.mensual && opciones.conMensual === false) continue;
    const valor = limites ? limites[limite.clave] : undefined;
    agregar(
      cuerpo,
      el('tr', null, el('th', { scope: 'row' }, limite.nombre), el('td', { class: 'tabla__numero' }, typeof valor === 'number' ? limite.formato(valor) : '—')),
    );
  }
  return el(
    'div',
    { class: 'tabla-envoltura' },
    el(
      'table',
      { class: 'tabla tabla--definiciones' },
      el('caption', { class: 'oculto-visual' }, 'Límites configurados'),
      el('thead', null, el('tr', null, el('th', { scope: 'col' }, 'Límite'), el('th', { scope: 'col', class: 'tabla__numero' }, 'Valor'))),
      cuerpo,
    ),
  );
}

/* ------------------------------------------------------------------ Formularios */

/**
 * Arma un campo: etiqueta visible, control, ayuda y lugar para el error.
 * opciones: { etiqueta, opcional, ayuda, control (nodo), maximo (muestra contador), ancho }
 * Devuelve { nodo, control, error(mensaje | null), actualizarContador() }.
 */
export function campo(opciones) {
  const id = opciones.control.id || nuevoId('campo');
  opciones.control.id = id;
  const idAyuda = `${id}-ayuda`;
  const idError = `${id}-error`;
  const textoError = el('span');
  const nodoError = el('p', { class: 'campo__error', id: idError, hidden: true }, icono('error'), textoError);
  const contador = opciones.maximo ? el('span', { class: 'campo__contador', 'aria-hidden': 'true' }) : null;
  const ayuda = opciones.ayuda ? el('span', { class: 'campo__ayuda', id: idAyuda }, opciones.ayuda) : null;

  function describir(conError) {
    const ids = [ayuda ? idAyuda : null, conError ? idError : null].filter(Boolean).join(' ');
    if (ids) opciones.control.setAttribute('aria-describedby', ids);
    else opciones.control.removeAttribute('aria-describedby');
  }

  function actualizarContador() {
    if (!contador) return;
    const largo = [...opciones.control.value].length;
    contador.textContent = `${numero(largo)} / ${numero(opciones.maximo)}`;
    contador.classList.toggle('campo__contador--excedido', largo > opciones.maximo);
  }

  function error(mensaje) {
    if (mensaje) {
      textoError.textContent = mensaje;
      mostrar(nodoError, true);
      opciones.control.setAttribute('aria-invalid', 'true');
      describir(true);
    } else {
      textoError.textContent = '';
      mostrar(nodoError, false);
      opciones.control.removeAttribute('aria-invalid');
      describir(false);
    }
  }

  describir(false);
  if (contador) {
    opciones.control.addEventListener('input', actualizarContador);
    actualizarContador();
  }

  const nodo = el(
    'div',
    { class: ['campo', opciones.ancho && 'campo--ancho'] },
    el(
      'label',
      { class: 'campo__etiqueta', for: id },
      opciones.etiqueta,
      opciones.opcional ? el('span', { class: 'campo__opcional' }, ' (opcional)') : null,
    ),
    opciones.control,
    ayuda || contador ? el('div', { class: 'campo__pie' }, ayuda, contador) : null,
    nodoError,
  );
  return { nodo, control: opciones.control, error, actualizarContador };
}

/** Lista desplegable. opciones: [{ valor, texto }]. */
export function selector(opciones, atributos = {}) {
  const nodo = el('select', { class: 'control', ...atributos });
  for (const opcion of opciones) agregar(nodo, el('option', { value: opcion.valor }, opcion.texto));
  return nodo;
}

/** Cuenta caracteres como el servicio (por símbolo, no por unidad de codificación). */
export function largoDe(valor) {
  return [...String(valor ?? '')].length;
}

/* ------------------------------------------------------------------ Pestañas */

/**
 * Pestañas accesibles (tablist): flechas izquierda y derecha, Inicio y Fin; solo la activa entra en el
 * orden de tabulación. definicion: [{ id, nombre, icono }].
 * Devuelve { lista, panel(id), activar(id, { enfocar }), contador(id, valor), activa() }.
 */
export function crearPestanas({ etiqueta, definicion, alCambiar }) {
  const base = nuevoId('pestanas');
  const lista = el('div', { class: 'pestanas', role: 'tablist', 'aria-label': etiqueta });
  const botones = new Map();
  const paneles = new Map();
  const contadores = new Map();
  const orden = definicion.map((p) => p.id);
  let actual = null;

  function activar(id, opciones = {}) {
    if (!botones.has(id)) return;
    const cambio = id !== actual;
    actual = id;
    for (const [clave, botonDePestana] of botones) {
      const elegida = clave === id;
      botonDePestana.setAttribute('aria-selected', elegida ? 'true' : 'false');
      botonDePestana.setAttribute('tabindex', elegida ? '0' : '-1');
      mostrar(paneles.get(clave), elegida);
    }
    if (opciones.enfocar) botones.get(id).focus();
    if (cambio && opciones.avisar && alCambiar) alCambiar(id);
  }

  for (const pestana of definicion) {
    const contador = el('span', { class: 'pestana__contador', hidden: true });
    const botonDePestana = el(
      'button',
      {
        type: 'button',
        class: 'pestana',
        role: 'tab',
        id: `${base}-${pestana.id}`,
        'aria-controls': `${base}-panel-${pestana.id}`,
        'aria-selected': 'false',
        tabindex: '-1',
        onclick: () => activar(pestana.id, { avisar: true }),
      },
      pestana.icono ? icono(pestana.icono) : null,
      pestana.nombre,
      contador,
    );
    const panel = el('div', {
      class: 'panel-pestana',
      role: 'tabpanel',
      id: `${base}-panel-${pestana.id}`,
      'aria-labelledby': `${base}-${pestana.id}`,
      tabindex: '0',
      hidden: true,
    });
    botones.set(pestana.id, botonDePestana);
    paneles.set(pestana.id, panel);
    contadores.set(pestana.id, contador);
    agregar(lista, botonDePestana);
  }

  lista.addEventListener('keydown', (evento) => {
    const indice = orden.indexOf(actual);
    let destino = null;
    if (evento.key === 'ArrowRight') destino = orden[(indice + 1) % orden.length];
    else if (evento.key === 'ArrowLeft') destino = orden[(indice - 1 + orden.length) % orden.length];
    else if (evento.key === 'Home') destino = orden[0];
    else if (evento.key === 'End') destino = orden[orden.length - 1];
    if (destino === null) return;
    evento.preventDefault();
    activar(destino, { enfocar: true, avisar: true });
  });

  return {
    lista,
    panel: (id) => paneles.get(id),
    paneles: () => [...paneles.values()],
    activar,
    activa: () => actual,
    /** Pone el contador de una pestaña; con null lo oculta. */
    contador(id, valor) {
      const nodo = contadores.get(id);
      if (!nodo) return;
      if (valor === null || valor === undefined) {
        mostrar(nodo, false);
        nodo.textContent = '';
      } else {
        nodo.textContent = String(valor);
        mostrar(nodo, true);
      }
    },
  };
}

/* ------------------------------------------------------------------ Portapapeles */

/** Copia un texto. Devuelve true si el navegador lo permitió. */
export async function copiarTexto(valor) {
  const portapapeles = typeof navigator !== 'undefined' ? navigator.clipboard : null;
  if (!portapapeles || typeof portapapeles.writeText !== 'function') return false;
  try {
    await portapapeles.writeText(valor);
    return true;
  } catch {
    return false; // sin permiso o fuera de un contexto seguro
  }
}

/** Selecciona el contenido de un nodo: la alternativa cuando no se puede copiar directamente. */
export function seleccionarContenido(nodo) {
  const seleccion = window.getSelection ? window.getSelection() : null;
  if (!seleccion || !nodo) return false;
  const rango = document.createRange();
  rango.selectNodeContents(nodo);
  seleccion.removeAllRanges();
  seleccion.addRange(rango);
  return true;
}

/**
 * Botón de copiar. Si el navegador no deja copiar, selecciona el texto de «respaldo» para copiarlo a mano.
 * opciones: { etiqueta, obtener: () => texto, respaldo: () => nodo, anunciar(texto), que: 'el reporte', soloIcono, clase }
 */
export function botonDeCopiar(opciones) {
  const rotulo = el('span', { class: opciones.soloIcono ? 'oculto-visual' : null }, opciones.etiqueta);
  const figura = el('span', { class: 'fila', 'aria-hidden': 'true' }, icono('copiar'));
  let reloj = null;
  const nodo = el(
    'button',
    { type: 'button', class: ['boton', opciones.soloIcono && 'boton--icono', opciones.clase], title: opciones.soloIcono ? opciones.etiqueta : null },
    figura,
    rotulo,
  );

  function restaurar() {
    reloj = null;
    poner(figura, icono('copiar'));
    rotulo.textContent = opciones.etiqueta;
  }

  nodo.addEventListener('click', async () => {
    const valor = opciones.obtener();
    if (!valor) return;
    const copiado = await copiarTexto(valor);
    const que = opciones.que || 'el texto';
    if (copiado) {
      poner(figura, icono('correcto'));
      if (!opciones.soloIcono) rotulo.textContent = 'Copiado';
      if (opciones.anunciar) opciones.anunciar(`Se copió ${que} al portapapeles.`);
    } else {
      const seleccionado = opciones.respaldo ? seleccionarContenido(opciones.respaldo()) : false;
      if (opciones.anunciar) {
        opciones.anunciar(
          seleccionado
            ? `El navegador no permitió copiar ${que}. Quedó seleccionado: cópialo con Ctrl+C o ⌘C.`
            : `El navegador no permitió copiar ${que}.`,
        );
      }
      if (!opciones.soloIcono) rotulo.textContent = seleccionado ? 'Seleccionado: usa Ctrl+C' : 'No se pudo copiar';
    }
    if (reloj !== null) clearTimeout(reloj);
    reloj = setTimeout(restaurar, 2500);
  });

  return nodo;
}

/* ------------------------------------------------------------------ Consultas periódicas */

/**
 * Repite una tarea mientras haga falta. Nunca hay dos corridas a la vez, se detiene con la pestaña oculta
 * y se reanuda de inmediato al volver.
 *   tarea: función asíncrona (debe atrapar sus propios errores).
 *   intervalo: función que devuelve los milisegundos hasta la siguiente corrida, o null para no repetir.
 * Devuelve { programar(), detener() }.
 */
export function crearSondeo(tarea, intervalo) {
  let reloj = null;
  let detenido = false;
  let corriendo = false;

  function programar() {
    if (detenido || corriendo || reloj !== null) return;
    const espera = intervalo();
    if (espera === null || espera === undefined) return;
    reloj = setTimeout(correr, espera);
  }

  async function correr() {
    reloj = null;
    if (detenido || corriendo) return;
    if (document.visibilityState === 'hidden') return; // se reanuda en «visibilitychange»
    corriendo = true;
    try {
      await tarea();
    } catch {
      // La tarea muestra sus propios errores; aquí solo se evita romper el ciclo.
    } finally {
      corriendo = false;
    }
    programar();
  }

  function alCambiarVisibilidad() {
    if (document.visibilityState !== 'visible' || detenido || corriendo || reloj !== null) return;
    const espera = intervalo();
    if (espera !== null && espera !== undefined) correr();
  }

  document.addEventListener('visibilitychange', alCambiarVisibilidad);

  return {
    programar,
    detener() {
      detenido = true;
      if (reloj !== null) clearTimeout(reloj);
      reloj = null;
      document.removeEventListener('visibilitychange', alCambiarVisibilidad);
    },
  };
}
