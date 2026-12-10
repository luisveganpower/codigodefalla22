/**
 * Pestaña «Auditoría» del detalle: la línea de tiempo de cada lectura que el agente intentó hacer en QA,
 * se haya permitido o no, con sus argumentos, su resultado y las evidencias que produjo.
 */

import { agregar, el, poner } from '../dom.js';
import { ORIGENES_AUDITORIA, bytes, contar, duracionMs, esEstadoFinal, fechaCompleta, horaLocal } from '../formato.js';
import { actividad, cargando, chipDeEvidencia, estadoVacio, panelDeError } from './comunes.js';

/** Un argumento de la herramienta como texto: tal cual llegó, sin interpretarlo. */
function valorLegible(valor) {
  if (valor === null || valor === undefined) return '—';
  if (typeof valor === 'boolean') return valor ? 'sí' : 'no';
  if (typeof valor === 'string') return valor === '' ? '(vacío)' : valor;
  if (typeof valor === 'number') return String(valor);
  try {
    return JSON.stringify(valor);
  } catch {
    return String(valor);
  }
}

/**
 * Cómo terminó una lectura: permitida, denegada (con su motivo) o permitida pero con error.
 * El servicio marca el error de una lectura permitida con el motivo «error: …» o «error interno».
 */
function resultadoDe(lectura) {
  const motivo = typeof lectura.motivo === 'string' ? lectura.motivo.trim() : '';
  if (!lectura.permitido) {
    return { clase: 'denegada', tono: 'error', texto: 'Denegada', detalle: motivo || 'el servicio no registró el motivo.' };
  }
  const conPrefijo = /^error\s*:\s*([\s\S]*)$/i.exec(motivo);
  if (conPrefijo) {
    return { clase: 'error', tono: 'alerta', texto: 'Error', detalle: conPrefijo[1].trim() || 'la herramienta falló sin dar detalle.' };
  }
  if (/^error\b/i.test(motivo)) {
    return { clase: 'error', tono: 'alerta', texto: 'Error', detalle: motivo.replace(/^error\s*/i, '').trim() || 'la herramienta falló sin dar detalle.' };
  }
  return { clase: 'permitida', tono: 'ok', texto: 'Permitida', detalle: '', nota: motivo };
}

function crearLectura(lectura, indice, existentes, alElegirEvidencia) {
  const resultado = resultadoDe(lectura);
  const numeroDeLectura = indice + 1;
  const argumentos = lectura.argumentos && typeof lectura.argumentos === 'object' ? Object.entries(lectura.argumentos) : [];
  const producidas = Array.isArray(lectura.evidencias) ? lectura.evidencias : [];

  const pie = el('div', { class: 'lectura__pie' });
  if (producidas.length) {
    agregar(
      pie,
      el(
        'span',
        { class: 'chips' },
        producidas.length === 1 ? 'Evidencia:' : 'Evidencias:',
        producidas.map((id) => chipDeEvidencia(id, { existe: existentes ? existentes.has(id) : true, alElegir: alElegirEvidencia })),
      ),
    );
  } else if (resultado.clase === 'permitida') {
    agregar(pie, el('span', null, 'No produjo evidencias'));
  }
  if (typeof lectura.bytes_devueltos === 'number' && resultado.clase !== 'denegada') {
    agregar(pie, el('span', null, `${bytes(lectura.bytes_devueltos)} devueltos`));
  }
  if (typeof lectura.duracion_ms === 'number') agregar(pie, el('span', null, `Duración: ${duracionMs(lectura.duracion_ms)}`));

  return el(
    'li',
    { class: ['lectura', `lectura--${resultado.clase}`] },
    el('span', { class: 'lectura__numero', 'aria-hidden': 'true' }, numeroDeLectura),
    el(
      'div',
      { class: 'lectura__cuerpo' },
      el(
        'div',
        { class: 'lectura__cabecera' },
        el(
          'h3',
          { class: 'lectura__herramienta' },
          el('span', { class: 'oculto-visual' }, `Lectura ${numeroDeLectura}: `),
          lectura.herramienta || 'herramienta sin nombre',
        ),
        el('span', { class: 'pastilla' }, ORIGENES_AUDITORIA[lectura.origen] || String(lectura.origen ?? 'Origen desconocido')),
        el(
          'span',
          { class: ['etiqueta', `etiqueta--${resultado.tono}`] },
          el('span', { class: 'etiqueta__punto', 'aria-hidden': 'true' }),
          resultado.texto,
        ),
        el(
          'time',
          { class: 'lectura__hora', datetime: typeof lectura.momento === 'string' ? lectura.momento : null, title: fechaCompleta(lectura.momento) || null },
          horaLocal(lectura.momento),
        ),
      ),
      argumentos.length
        ? el(
            'ul',
            { class: 'argumentos', 'aria-label': 'Argumentos de la consulta' },
            argumentos.map(([clave, valor]) => el('li', null, el('span', { class: 'argumentos__clave' }, `${clave}: `), valorLegible(valor))),
          )
        : el('p', { class: 'suave' }, 'Sin argumentos.'),
      resultado.detalle ? el('p', { class: 'lectura__motivo' }, el('strong', null, `${resultado.texto}: `), resultado.detalle) : null,
      resultado.nota ? el('p', { class: 'lectura__motivo suave' }, resultado.nota) : null,
      pie.childNodes.length ? pie : null,
    ),
  );
}

/** «4 lecturas: 3 permitidas, 1 denegada». */
function resumir(lecturas) {
  const cuenta = { permitida: 0, denegada: 0, error: 0 };
  for (const lectura of lecturas) cuenta[resultadoDe(lectura).clase] += 1;
  const partes = [];
  if (cuenta.permitida) partes.push(cuenta.permitida === 1 ? '1 permitida' : `${cuenta.permitida} permitidas`);
  if (cuenta.denegada) partes.push(cuenta.denegada === 1 ? '1 denegada' : `${cuenta.denegada} denegadas`);
  if (cuenta.error) partes.push(`${cuenta.error} con error`);
  return `${contar(lecturas.length, 'lectura', 'lecturas')}: ${partes.join(', ')}.`;
}

/**
 * Crea el panel. alElegirEvidencia(id) abre esa evidencia; alReintentar() vuelve a pedir la auditoría.
 * Devuelve { nodo, actualizar({ incidencia, auditoria, error, evidencias }) }.
 */
export function crearPanelAuditoria({ alElegirEvidencia, alReintentar }) {
  const zona = el('div', { class: 'pila' });
  const nodo = el(
    'div',
    { class: 'pila' },
    el('p', null, 'Todo lo que el agente intentó leer queda registrado aquí, se haya permitido o no.'),
    zona,
  );
  let firma = null;

  function actualizar({ incidencia, auditoria, error, evidencias }) {
    const final = Boolean(incidencia) && esEstadoFinal(incidencia.estado);
    const ids = Array.isArray(evidencias) ? evidencias.map((e) => e.id) : null;
    const nuevaFirma = JSON.stringify([auditoria, ids, final, error ? error.mensaje : null]);
    if (nuevaFirma === firma) return;
    firma = nuevaFirma;

    if (!Array.isArray(auditoria)) {
      poner(zona, error ? panelDeError(error, { titulo: 'No se pudo cargar la auditoría', alReintentar }) : cargando('Cargando la auditoría…', 2));
      return;
    }
    if (!auditoria.length) {
      poner(
        zona,
        final
          ? estadoVacio({
              compacto: true,
              titulo: 'No se registró ninguna lectura',
              texto: 'El agente no llegó a consultar ninguna fuente para esta incidencia.',
            })
          : el('div', { class: 'estado-vacio estado-vacio--compacto' }, actividad('Todavía no hay lecturas. Aparecerán aquí conforme el agente consulte QA.')),
      );
      return;
    }
    const existentes = ids ? new Set(ids) : null;
    poner(
      zona,
      el('p', { class: 'suave' }, resumir(auditoria)),
      el(
        'ol',
        { class: 'linea-tiempo' },
        auditoria.map((lectura, indice) => crearLectura(lectura || {}, indice, existentes, alElegirEvidencia)),
      ),
    );
  }

  return { nodo, actualizar };
}
