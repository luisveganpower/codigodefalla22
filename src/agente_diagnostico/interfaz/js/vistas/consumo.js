/**
 * Vista «Consumo» (#/consumo): cuánto se ha gastado en el mes frente al límite mensual y cuáles son los
 * límites de cada diagnóstico. El servicio lleva el gasto por mes en hora universal (UTC).
 */

import { agregar, el, mostrar, poner, propiedad } from '../dom.js';
import { MESES, dolares, mesActualUtc, modoDelProveedor, numero } from '../formato.js';
import { aviso, boton, campo, cargando, encabezadoDeVista, enlaceBoton, panelDeError, seIgnora, selector, tablaDeLimites } from './comunes.js';

const PRIMER_ANIO = 2024; // el más antiguo que acepta el servicio
const SIGNO = '\u00a0%'; // con espacio duro: el signo no se separa de la cifra

function nombreDelMes(anio, mes) {
  return `${MESES[mes - 1]} de ${anio}`;
}

/** «0.05 %», «7.5 %», «82 %»: más decimales mientras más chico es el porcentaje. */
function porcentajeLegible(valor) {
  if (!(valor > 0)) return `0${SIGNO}`;
  if (valor < 0.01) return `menos de 0.01${SIGNO}`;
  if (valor < 1) return `${numero(valor, 2)}${SIGNO}`;
  if (valor < 10) return `${numero(valor, 1)}${SIGNO}`;
  return `${numero(valor, 0)}${SIGNO}`;
}

/** Lee ?anio=&mes= de la dirección; si no son válidos, el mes en curso. */
function leerMes(consulta) {
  const actual = mesActualUtc();
  const anio = Number.parseInt(consulta.get('anio') || '', 10);
  const mes = Number.parseInt(consulta.get('mes') || '', 10);
  const valido = Number.isInteger(anio) && Number.isInteger(mes) && anio >= PRIMER_ANIO && anio <= actual.anio && mes >= 1 && mes <= 12;
  return valido ? { anio, mes } : actual;
}

export function montar(contenedor, parametros, contexto) {
  contenedor.classList.add('vista--angosta');
  const control = new AbortController();
  const actual = mesActualUtc();
  const elegido = leerMes(parametros.consulta);
  let secuencia = 0;

  /* ---------------------------------------------------------------- Estructura fija */

  const ultimoAnio = Math.max(actual.anio, PRIMER_ANIO);
  const anios = [];
  for (let anio = ultimoAnio; anio >= PRIMER_ANIO; anio -= 1) anios.push({ valor: String(anio), texto: String(anio) });
  const selectorMes = selector(MESES.map((nombre, indice) => ({ valor: String(indice + 1), texto: nombre.charAt(0).toUpperCase() + nombre.slice(1) })));
  const selectorAnio = selector(anios);
  selectorMes.value = String(elegido.mes);
  selectorAnio.value = String(elegido.anio);
  const botonMesActual = boton('Mes en curso', { clase: 'boton--fantasma', alPulsar: irAlMesActual, hidden: true });
  const zonaDeGasto = el('div', { class: 'pila' });
  const zonaDeModo = el('div', { hidden: true });
  const zonaDeLimites = el('div', { class: 'pila' });

  agregar(
    contenedor,
    encabezadoDeVista({
      titulo: 'Consumo',
      descripcion: 'Lo que han costado los diagnósticos del mes frente al presupuesto mensual, y los límites que detienen cada diagnóstico.',
    }),
    zonaDeModo,
    el(
      'section',
      { class: 'tarjeta', 'aria-labelledby': 'titulo-gasto' },
      el('h2', { id: 'titulo-gasto' }, 'Gasto del mes'),
      el(
        'div',
        { class: 'mes', role: 'group', 'aria-label': 'Mes consultado' },
        campo({ etiqueta: 'Mes', control: selectorMes }).nodo,
        campo({ etiqueta: 'Año', control: selectorAnio }).nodo,
        botonMesActual,
      ),
      zonaDeGasto,
      el('p', { class: 'suave' }, 'El servicio suma el gasto por mes en hora universal (UTC).'),
    ),
    el('section', { class: 'seccion', 'aria-labelledby': 'titulo-limites' }, el('h2', { id: 'titulo-limites' }, 'Límites por diagnóstico'), zonaDeLimites),
  );

  selectorMes.addEventListener('change', alElegirMes);
  selectorAnio.addEventListener('change', alElegirMes);

  /* ---------------------------------------------------------------- Mes elegido */

  function alElegirMes() {
    elegido.mes = Number(selectorMes.value);
    elegido.anio = Number(selectorAnio.value);
    const esActual = elegido.anio === actual.anio && elegido.mes === actual.mes;
    contexto.reemplazarHash(esActual ? '#/consumo' : `#/consumo?anio=${elegido.anio}&mes=${elegido.mes}`);
    cargar();
  }

  function irAlMesActual() {
    selectorMes.value = String(actual.mes);
    selectorAnio.value = String(actual.anio);
    alElegirMes();
    selectorMes.focus();
  }

  /* ---------------------------------------------------------------- Gasto */

  function pintarGasto(datos) {
    const costo = typeof datos.costo_usd === 'number' && Number.isFinite(datos.costo_usd) ? Math.max(0, datos.costo_usd) : 0;
    const limite = typeof datos.limite_usd === 'number' && datos.limite_usd > 0 ? datos.limite_usd : null;
    const mes = nombreDelMes(elegido.anio, elegido.mes);
    const esActual = elegido.anio === actual.anio && elegido.mes === actual.mes;

    if (limite === null) {
      poner(
        zonaDeGasto,
        el('div', { class: 'medidor' }, el('div', { class: 'medidor__texto' }, el('span', { class: 'medidor__valor' }, dolares(costo)), el('span', { class: 'suave' }, `gastados en ${mes}`))),
        aviso('neutro', { discreto: true, texto: 'El servicio no informó un límite mensual.' }),
      );
      return;
    }

    const usado = (costo / limite) * 100;
    const tono = usado >= 100 ? 'error' : usado >= 80 ? 'alerta' : null;
    const avance = el('div', { class: 'medidor__avance' });
    propiedad(avance, '--avance', `${Math.min(100, usado).toFixed(2)}%`);
    const descripcion = `${dolares(costo)} de ${dolares(limite)}: ${porcentajeLegible(usado)} del límite mensual`;
    const partes = [
      el(
        'div',
        { class: ['medidor', tono && `medidor--${tono}`, costo > 0 && 'medidor--minimo'] },
        el(
          'div',
          { class: 'medidor__texto' },
          el('span', null, el('span', { class: 'medidor__valor' }, dolares(costo)), ` de ${dolares(limite)}`),
          el('span', { class: ['etiqueta', tono && `etiqueta--${tono}`] }, `${porcentajeLegible(usado)} del límite`),
        ),
        el(
          'div',
          {
            class: 'medidor__pista',
            role: 'meter',
            'aria-label': `Gasto de ${mes}`,
            'aria-valuemin': '0',
            'aria-valuemax': String(limite),
            'aria-valuenow': String(Math.min(costo, limite)),
            'aria-valuetext': descripcion,
          },
          avance,
        ),
      ),
    ];

    if (usado >= 100) {
      partes.push(
        aviso('error', {
          titulo: 'Se alcanzó el presupuesto mensual',
          texto: esActual
            ? 'Las incidencias nuevas reúnen sus evidencias, pero no se llama al modelo hasta el próximo mes o hasta que se amplíe el límite.'
            : 'Ese mes se llegó al límite: las incidencias que entraron después se quedaron sin análisis del modelo.',
        }),
      );
    } else if (usado >= 80) {
      partes.push(
        aviso('alerta', {
          titulo: 'El gasto pasó del 80 % del presupuesto mensual',
          texto: esActual ? `Quedan ${dolares(limite - costo)} para lo que resta del mes.` : null,
        }),
      );
    } else if (costo === 0) {
      partes.push(el('p', { class: 'suave' }, esActual ? 'Todavía no hay gasto registrado este mes.' : `No hay gasto registrado en ${mes}.`));
    } else if (esActual) {
      partes.push(el('p', { class: 'suave' }, `Quedan ${dolares(limite - costo)} del presupuesto de este mes.`));
    }
    poner(zonaDeGasto, partes);
  }

  async function cargar() {
    secuencia += 1;
    const pedido = secuencia;
    mostrar(botonMesActual, !(elegido.anio === actual.anio && elegido.mes === actual.mes));
    poner(zonaDeGasto, cargando('Cargando el consumo…', 1));
    try {
      const datos = await contexto.api.consumo(elegido.anio, elegido.mes, { senal: control.signal });
      if (pedido !== secuencia) return;
      pintarGasto(datos && typeof datos === 'object' ? datos : {});
      contexto.anunciar(`Consumo de ${nombreDelMes(elegido.anio, elegido.mes)} cargado.`);
    } catch (error) {
      if (seIgnora(error) || pedido !== secuencia) return;
      poner(zonaDeGasto, panelDeError(error, { titulo: 'No se pudo cargar el consumo', alReintentar: cargar }));
    }
  }

  /* ---------------------------------------------------------------- Modo y límites */

  function pintarModo() {
    const configuracion = contexto.configuracion;
    const modo = modoDelProveedor(configuracion && configuracion.proveedor);
    if (modo.clave === 'sin-ia') {
      poner(zonaDeModo, aviso('info', { texto: 'En modo sin IA no hay gasto: no se llama a ningún modelo.' }));
    } else if (modo.clave === 'simulado') {
      poner(
        zonaDeModo,
        aviso('alerta', {
          titulo: 'Cifras simuladas.',
          texto: 'El proveedor simulado no llama a ningún modelo: los tokens y el costo salen de su guion y no representan un gasto real.',
        }),
      );
    } else {
      poner(zonaDeModo);
    }
    mostrar(zonaDeModo, modo.clave === 'sin-ia' || modo.clave === 'simulado');
  }

  function pintarLimites() {
    const limites = contexto.configuracion && contexto.configuracion.limites;
    if (!limites || typeof limites !== 'object') {
      poner(
        zonaDeLimites,
        aviso('alerta', {
          discreto: true,
          texto: 'No se pudo consultar la configuración del servicio.',
          acciones: [boton('Reintentar', { clase: 'boton--pequeno', icono: 'actualizar', alPulsar: recargarConfiguracion })],
        }),
      );
      return;
    }
    poner(
      zonaDeLimites,
      el('p', { class: 'suave' }, 'Un diagnóstico se detiene en cuanto llega a cualquiera de estos límites y entrega lo que tenga.'),
      tablaDeLimites(limites, { conMensual: false }),
      el('p', { class: 'fila' }, enlaceBoton('Ver el estado del servicio', '#/estado', { clase: 'boton--fantasma', icono: 'pulso' })),
    );
  }

  async function recargarConfiguracion() {
    poner(zonaDeLimites, cargando('Cargando la configuración…', 1));
    try {
      await contexto.recargarServicio({ senal: control.signal });
    } catch (error) {
      if (seIgnora(error)) return;
    }
    if (control.signal.aborted) return;
    pintarModo();
    pintarLimites();
  }

  pintarModo();
  pintarLimites();
  cargar();

  return function limpiar() {
    control.abort();
  };
}
