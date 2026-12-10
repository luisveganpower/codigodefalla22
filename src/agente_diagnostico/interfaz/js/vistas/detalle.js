/**
 * Vista del detalle de una incidencia (#/incidencias/INC-…).
 *
 * Carga la incidencia, sus evidencias y su auditoría; mientras el diagnóstico no termina consulta el avance
 * cada segundo (cada vez más espaciado) y muestra lo que va llegando. La pestaña activa y la evidencia
 * elegida viven en la dirección (?pestana=…&ev=EV-0001) para poder compartirla.
 */

import { agregar, el, icono, mostrar, poner } from '../dom.js';
import { duracion, esEstadoFinal, esIdEvidencia, estadoDe, fechaLocal } from '../formato.js';
import {
  aviso,
  boton,
  botonDeCopiar,
  cargando,
  crearPestanas,
  crearSondeo,
  enlaceBoton,
  estadoVacio,
  etiquetaDeEstado,
  fecha,
  hashDeIncidencia,
  panelDeError,
  seIgnora,
} from './comunes.js';
import { crearPanelAuditoria } from './detalle-auditoria.js';
import { crearPanelDiagnostico } from './detalle-diagnostico.js';
import { crearPanelEvidencias } from './detalle-evidencias.js';
import { crearPanelOpinion } from './detalle-opinion.js';
import { crearPanelReporte } from './detalle-reporte.js';

const PESTANAS = [
  { id: 'diagnostico', nombre: 'Diagnóstico', icono: 'verificado' },
  { id: 'evidencias', nombre: 'Evidencias', icono: 'documento' },
  { id: 'auditoria', nombre: 'Auditoría', icono: 'lista' },
  { id: 'reporte', nombre: 'Reporte', icono: 'log' },
  { id: 'opinion', nombre: 'Tu opinión', icono: 'opinion' },
];

/** Después de este tiempo consultando el avance, se deja de consultar y se ofrece «Seguir esperando». */
const LIMITE_DE_VIGILANCIA_S = 900;

const PASOS = {
  recibida: { nombre: 'Recibida', explicacion: 'La incidencia está en la fila: el diagnóstico empieza en un momento.' },
  recoleccion: {
    nombre: 'Recolectando evidencias',
    explicacion: 'El agente consulta rutas, logs, código y metadatos de QA, siempre en solo lectura.',
  },
  analisis: {
    nombre: 'Analizando',
    explicacion: 'Se analizan las evidencias ya depuradas; el agente puede pedir más consultas acotadas.',
  },
  resultado: { nombre: 'Resultado', explicacion: '' },
};

/** Lee de la dirección qué pestaña y qué evidencia se piden; lo que no sea válido se descarta. */
function leerSeleccion(consulta) {
  const ev = esIdEvidencia(consulta.get('ev')) ? consulta.get('ev') : null;
  const pedida = consulta.get('pestana');
  const pestana = PESTANAS.some((p) => p.id === pedida) ? pedida : ev ? 'evidencias' : 'diagnostico';
  return { pestana, ev: pestana === 'evidencias' ? ev : null };
}

function claseDeEstatus(estatus) {
  if (estatus >= 500) return 'error';
  if (estatus >= 400) return 'alerta';
  if (estatus >= 200) return 'ok';
  return null;
}

function tarjetaDeDescripcion(incidencia) {
  return el(
    'section',
    { class: 'tarjeta' },
    el('h2', null, 'Descripción'),
    incidencia.descripcion
      ? el('p', { class: 'texto-largo' }, incidencia.descripcion)
      : el('p', { class: 'suave' }, 'La incidencia se registró sin descripción.'),
  );
}

function tarjetaDePeticion(incidencia) {
  const d = incidencia.datos && typeof incidencia.datos === 'object' ? incidencia.datos : {};
  const tarjeta = el('section', { class: 'tarjeta' }, el('h2', null, 'Petición que falla'));
  const hayPeticion = Boolean(d.metodo || d.url || d.estatus_http);
  const hayError = Boolean(d.codigo_error || d.mensaje_error);
  if (!hayPeticion && !hayError) {
    return agregar(tarjeta, el('p', { class: 'suave' }, 'No se capturaron datos de la petición.'));
  }
  if (hayPeticion) {
    const clase = typeof d.estatus_http === 'number' ? claseDeEstatus(d.estatus_http) : null;
    agregar(
      tarjeta,
      el(
        'p',
        { class: 'peticion' },
        d.metodo ? el('span', { class: 'peticion__metodo' }, d.metodo) : null,
        d.url ? el('span', { class: 'peticion__direccion' }, d.url) : null,
        d.estatus_http
          ? el(
              'span',
              { class: ['peticion__estatus', clase && `peticion__estatus--${clase}`] },
              el('span', { class: 'oculto-visual' }, 'Estatus HTTP '),
              d.estatus_http,
            )
          : null,
      ),
    );
  }
  if (hayError) {
    agregar(
      tarjeta,
      el(
        'dl',
        { class: 'datos' },
        d.codigo_error ? [el('dt', null, 'Código de error'), el('dd', null, el('span', { class: 'mono' }, d.codigo_error))] : null,
        d.mensaje_error ? [el('dt', null, 'Mensaje de error'), el('dd', { class: 'mono texto-largo' }, d.mensaje_error)] : null,
      ),
    );
  }
  return tarjeta;
}

export function montar(contenedor, parametros, contexto) {
  const id = parametros.id;
  const control = new AbortController();
  const senal = control.signal;

  let incidencia = null;
  let evidencias = null;
  let auditoria = null;
  let errorEvidencias = null;
  let errorAuditoria = null;
  let fallos = 0;
  let pausado = false;
  let completa = false; // ya se pidieron evidencias y auditoría después del estado final
  let seleccion = leerSeleccion(parametros.consulta);
  let pestanas = null;
  let paneles = null;
  let inicioDeVigilancia = performance.now();
  let inicioDeReloj = performance.now();
  let edadInicial = 0;
  let ultimoCambioDeAuditoria = performance.now();
  let relojDeTiempo = null;
  let firmaDeCabecera = null;
  let firmaDeProgreso = null;

  /* ---------------------------------------------------------------- Estructura fija */

  const titulo = el('h1', { tabindex: '-1' }, `Incidencia ${id}`);
  const zonaDeEstado = el('span');
  const nodoId = el('span', null, id);
  const meta = el('div', { class: 'fila suave' });
  const zona = el('div', { class: 'pila pila--amplia' });
  const avisoDeActualizacion = el('div', { hidden: true });
  const progreso = el('section', { class: 'progreso', 'aria-label': 'Avance del diagnóstico', hidden: true });
  const tiempo = el('span', { class: 'progreso__tiempo' });
  const resumen = el('div', { class: 'rejilla rejilla--dos' });

  agregar(
    contenedor,
    el(
      'header',
      { class: 'detalle__cabecera' },
      el('a', { class: 'migas', href: '#/' }, icono('flecha-izquierda'), 'Incidencias'),
      el('div', { class: 'detalle__titulo' }, titulo, zonaDeEstado),
      meta,
    ),
    zona,
  );

  function identificador() {
    return el(
      'span',
      { class: 'identificador' },
      nodoId,
      botonDeCopiar({
        etiqueta: 'Copiar el identificador',
        soloIcono: true,
        clase: 'boton--pequeno boton--fantasma',
        que: 'el identificador',
        obtener: () => id,
        respaldo: () => nodoId,
        anunciar: contexto.anunciar,
      }),
    );
  }

  poner(meta, identificador());

  /* ---------------------------------------------------------------- Pestañas */

  function proveedor() {
    return contexto.configuracion && contexto.configuracion.proveedor ? contexto.configuracion.proveedor.nombre : null;
  }

  function escribirDireccion() {
    contexto.reemplazarHash(hashDeIncidencia(id, { pestana: seleccion.pestana, ev: seleccion.pestana === 'evidencias' ? seleccion.ev : null }));
  }

  /** Lo que cambia junto con la pestaña activa, la haya elegido la persona o la dirección. */
  function alMostrarPestana(pestana) {
    seleccion = { pestana, ev: seleccion.ev };
    paneles.reporte.visible(pestana === 'reporte');
  }

  /** Abre la pestaña de evidencias en una evidencia concreta (desde un hallazgo o desde la auditoría). */
  function abrirEvidencia(idEvidencia) {
    if (!esIdEvidencia(idEvidencia)) return;
    pestanas.activar('evidencias');
    alMostrarPestana('evidencias');
    seleccion.ev = idEvidencia;
    escribirDireccion();
    paneles.evidencias.seleccionar(idEvidencia);
  }

  function armarContenido() {
    pestanas = crearPestanas({
      etiqueta: 'Secciones de la incidencia',
      definicion: PESTANAS,
      alCambiar: (pestana) => {
        alMostrarPestana(pestana);
        escribirDireccion();
      },
    });
    paneles = {
      diagnostico: crearPanelDiagnostico({ contexto, alElegirEvidencia: abrirEvidencia }),
      evidencias: crearPanelEvidencias({ contexto, alReintentar: reintentar }),
      auditoria: crearPanelAuditoria({ alElegirEvidencia: abrirEvidencia, alReintentar: reintentar }),
      reporte: crearPanelReporte({ contexto, id }),
      opinion: crearPanelOpinion({ contexto, id, alCambiarTotal: (total) => pestanas.contador('opinion', total) }),
    };
    for (const pestana of PESTANAS) agregar(pestanas.panel(pestana.id), paneles[pestana.id].nodo);
    poner(zona, avisoDeActualizacion, progreso, resumen, el('div', { class: 'pila pila--amplia' }, pestanas.lista, pestanas.paneles()));
    pestanas.activar(seleccion.pestana);
    alMostrarPestana(seleccion.pestana);
    if (seleccion.ev) paneles.evidencias.seleccionar(seleccion.ev);
  }

  /* ---------------------------------------------------------------- Pintado */

  function pintarCabecera() {
    const firma = JSON.stringify([incidencia.titulo, incidencia.estado, incidencia.app, incidencia.creada, incidencia.actualizada, incidencia.reportada_por]);
    if (firma === firmaDeCabecera) return;
    firmaDeCabecera = firma;
    titulo.textContent = incidencia.titulo || `Incidencia ${id}`;
    contexto.titulo(incidencia.titulo ? `${incidencia.titulo} · ${id}` : `Incidencia ${id}`);
    poner(zonaDeEstado, etiquetaDeEstado(incidencia.estado, { grande: true }));
    poner(
      meta,
      incidencia.app ? el('span', { class: 'pastilla' }, icono('aplicacion'), incidencia.app) : null,
      identificador(),
      el('span', null, 'Registrada: ', fecha(incidencia.creada)),
      incidencia.actualizada && fechaLocal(incidencia.actualizada) !== fechaLocal(incidencia.creada)
        ? el('span', null, 'Actualizada: ', fecha(incidencia.actualizada))
        : null,
      incidencia.reportada_por ? el('span', null, icono('usuario'), ' Reportó: ', incidencia.reportada_por) : null,
    );
  }

  function pintarResumen() {
    if (resumen.childNodes.length) return; // la descripción y la petición no cambian después de registrarse
    poner(resumen, tarjetaDeDescripcion(incidencia), tarjetaDePeticion(incidencia));
  }

  function segundosTranscurridos() {
    return edadInicial + (performance.now() - inicioDeReloj) / 1000;
  }

  function pintarTiempo() {
    tiempo.textContent = duracion(Math.floor(segundosTranscurridos()));
  }

  /** En qué paso va el diagnóstico. Sin proveedor de IA no hay paso de análisis. */
  function pasosDelAvance() {
    const conAnalisis = proveedor() !== 'ninguno';
    const lista = conAnalisis ? [PASOS.recibida, PASOS.recoleccion, PASOS.analisis, PASOS.resultado] : [PASOS.recibida, PASOS.recoleccion, PASOS.resultado];
    if (incidencia.estado === 'recibida') return { lista, actual: 0 };
    const lecturas = auditoria || [];
    const llamoAlModelo = Boolean(incidencia.consumo && incidencia.consumo.llamadas_modelo > 0) || lecturas.some((l) => l && l.origen === 'modelo');
    const lecturasQuietas = lecturas.length > 0 && performance.now() - ultimoCambioDeAuditoria >= 3000;
    return { lista, actual: conAnalisis && (llamoAlModelo || lecturasQuietas) ? 2 : 1 };
  }

  function pintarProgreso() {
    const final = esEstadoFinal(incidencia.estado);
    mostrar(progreso, !final);
    if (final) {
      if (relojDeTiempo !== null) window.clearInterval(relojDeTiempo);
      relojDeTiempo = null;
      return;
    }
    const { lista, actual } = pasosDelAvance();
    const firma = JSON.stringify([lista.length, actual, pausado]);
    if (firma !== firmaDeProgreso) {
      firmaDeProgreso = firma;
      poner(
        progreso,
        el(
          'div',
          { class: 'progreso__titulo' },
          pausado ? icono('reloj') : el('span', { class: 'giro', 'aria-hidden': 'true' }),
          el('strong', null, pausado ? 'El diagnóstico sigue sin terminar' : 'Diagnosticando…'),
          tiempo,
        ),
        el(
          'ol',
          { class: 'pasos' },
          lista.map((paso, indice) =>
            el(
              'li',
              { class: ['paso', indice < actual && 'paso--hecho', indice === actual && 'paso--actual'], 'aria-current': indice === actual ? 'step' : null },
              el('span', { class: 'paso__marca', 'aria-hidden': 'true' }),
              el('span', null, paso.nombre, el('span', { class: 'oculto-visual' }, indice < actual ? ' (completado)' : indice === actual ? ' (en curso)' : ' (pendiente)')),
            ),
          ),
        ),
        el('p', { class: 'suave' }, lista[actual].explicacion),
        pausado
          ? aviso('alerta', {
              titulo: 'Dejamos de consultar el avance',
              texto: 'Llevamos 15 minutos consultando y el diagnóstico no termina. Puedes seguir esperando o volver más tarde: el resultado se guarda.',
              acciones: [boton('Seguir esperando', { icono: 'actualizar', alPulsar: seguirEsperando })],
            })
          : null,
      );
    }
    pintarTiempo();
    if (relojDeTiempo === null) relojDeTiempo = window.setInterval(pintarTiempo, 1000);
  }

  function pintar() {
    pintarCabecera();
    pintarResumen();
    pintarProgreso();
    paneles.diagnostico.actualizar({ incidencia, evidencias });
    paneles.evidencias.actualizar({ incidencia, evidencias, error: errorEvidencias });
    paneles.auditoria.actualizar({ incidencia, auditoria, error: errorAuditoria, evidencias });
    paneles.reporte.actualizar({ incidencia });
    paneles.opinion.actualizar({ incidencia });
    pestanas.contador('diagnostico', paneles.diagnostico.hallazgos(incidencia));
    pestanas.contador('evidencias', Array.isArray(evidencias) ? evidencias.length : null);
    pestanas.contador('auditoria', Array.isArray(auditoria) ? auditoria.length : null);
  }

  /* ---------------------------------------------------------------- Carga y consulta periódica */

  async function pedirEvidencias() {
    try {
      const lista = await contexto.api.evidencias(id, { senal });
      evidencias = Array.isArray(lista) ? lista : [];
      errorEvidencias = null;
    } catch (error) {
      if (!seIgnora(error)) errorEvidencias = error;
    }
  }

  async function pedirAuditoria() {
    try {
      const lista = await contexto.api.auditoria(id, { senal });
      const nueva = Array.isArray(lista) ? lista : [];
      if (!auditoria || nueva.length !== auditoria.length) ultimoCambioDeAuditoria = performance.now();
      auditoria = nueva;
      errorAuditoria = null;
    } catch (error) {
      if (!seIgnora(error)) errorAuditoria = error;
    }
  }

  function mostrarFalloInicial(error) {
    if (error.estatus === 404) {
      titulo.textContent = 'No encontramos esa incidencia';
      contexto.titulo('Incidencia no encontrada');
      poner(
        zona,
        estadoVacio({
          icono: 'buscar',
          titulo: 'No existe la incidencia',
          texto: 'Puede que el identificador esté mal escrito o que la incidencia se haya registrado en otro ambiente.',
          acciones: [enlaceBoton('Ver todas las incidencias', '#/', { icono: 'lista' })],
        }),
      );
      return;
    }
    poner(zona, panelDeError(error, { titulo: 'No se pudo cargar la incidencia', alReintentar: reintentar }));
  }

  function mostrarFalloDeActualizacion(error) {
    poner(
      avisoDeActualizacion,
      aviso('alerta', {
        discreto: true,
        titulo: error.sinRespuesta ? 'No se pudo conectar con el servicio' : 'No se pudo actualizar la incidencia',
        texto: 'Se muestra lo último que se alcanzó a consultar.',
        acciones: [boton('Reintentar', { clase: 'boton--pequeno', icono: 'actualizar', alPulsar: reintentar })],
      }),
    );
    mostrar(avisoDeActualizacion, true);
  }

  /** Pide la incidencia y, mientras no esté completa, también sus evidencias y su auditoría. */
  async function refrescar() {
    let nueva;
    try {
      nueva = await contexto.api.incidencia(id, { senal });
    } catch (error) {
      if (seIgnora(error)) return;
      if (!incidencia) {
        mostrarFalloInicial(error);
      } else {
        fallos += 1;
        mostrarFalloDeActualizacion(error);
      }
      return;
    }
    if (senal.aborted || !nueva || typeof nueva !== 'object') return;

    const estadoAnterior = incidencia ? incidencia.estado : null;
    const primera = !incidencia;
    incidencia = nueva;
    fallos = 0;
    mostrar(avisoDeActualizacion, false);
    if (primera) {
      const creada = Date.parse(incidencia.creada);
      edadInicial = Number.isFinite(creada) ? Math.max(0, (Date.now() - creada) / 1000) : 0;
      inicioDeReloj = performance.now();
      armarContenido();
    }
    pintar();

    if (estadoAnterior && estadoAnterior !== incidencia.estado) {
      const estado = estadoDe(incidencia.estado);
      contexto.anunciar(estado.final ? `El diagnóstico terminó. Estado: ${estado.texto}.` : `Estado de la incidencia: ${estado.texto}.`);
    }

    if (!completa) {
      const final = esEstadoFinal(incidencia.estado);
      await Promise.all([pedirEvidencias(), pedirAuditoria()]);
      if (senal.aborted) return;
      if (final && !errorEvidencias && !errorAuditoria) completa = true;
      pintar();
    }
  }

  function intervalo() {
    if (!incidencia || pausado || esEstadoFinal(incidencia.estado)) return null;
    const vigilando = (performance.now() - inicioDeVigilancia) / 1000;
    if (vigilando >= LIMITE_DE_VIGILANCIA_S) {
      pausado = true;
      pintarProgreso();
      contexto.anunciar('Dejamos de consultar el avance: el diagnóstico lleva más de 15 minutos sin terminar.');
      return null;
    }
    let espera = 1000;
    if (vigilando >= 75) espera = 5000;
    else if (vigilando >= 60) espera = 4000;
    else if (vigilando >= 45) espera = 3000;
    else if (vigilando >= 30) espera = 2000;
    return fallos > 0 ? Math.max(espera, 5000) : espera;
  }

  const sondeo = crearSondeo(refrescar, intervalo);

  function reintentar() {
    if (!incidencia) poner(zona, cargando('Cargando la incidencia…', 2));
    refrescar().finally(() => sondeo.programar());
  }

  function seguirEsperando() {
    pausado = false;
    inicioDeVigilancia = performance.now();
    pintarProgreso();
    reintentar();
  }

  poner(zona, cargando('Cargando la incidencia…', 2));
  refrescar().finally(() => sondeo.programar());

  /* ---------------------------------------------------------------- Ciclo de vida */

  function limpiar() {
    control.abort();
    sondeo.detener();
    if (relojDeTiempo !== null) window.clearInterval(relojDeTiempo);
    relojDeTiempo = null;
    if (paneles) {
      paneles.evidencias.limpiar();
      paneles.reporte.limpiar();
      paneles.opinion.limpiar();
    }
  }

  /** La dirección cambió sin salir de esta incidencia (atrás, adelante o editada a mano). */
  limpiar.actualizar = (nuevos) => {
    const pedida = leerSeleccion(nuevos.consulta);
    if (!pestanas) {
      seleccion = pedida;
      return;
    }
    pestanas.activar(pedida.pestana);
    alMostrarPestana(pedida.pestana);
    if (pedida.pestana === 'evidencias') {
      seleccion.ev = pedida.ev;
      paneles.evidencias.seleccionar(pedida.ev);
    }
  };

  return limpiar;
}
