/**
 * Pestaña «Diagnóstico» del detalle: causa probable, confianza, componente, hallazgos con sus evidencias,
 * acción correctiva, verificación de referencias, señales automáticas y resumen de ejecución.
 *
 * Todo el texto viene del servicio (lo escribió un modelo o salió de QA): se pinta siempre como texto.
 */

import { agregar, el, poner, propiedad } from '../dom.js';
import { dolares, duracion, estadoDe, explicarSenal, nivelDeConfianza, numero, porcentaje } from '../formato.js';
import { aviso, chipDeEvidencia } from './comunes.js';

function seccion(titulo, ...hijos) {
  return el('section', { class: 'seccion' }, el('h2', null, titulo), hijos);
}

/** Insignia o aviso de la verificación automática de referencias. */
function verificacion(resultado) {
  if (resultado.verificado) {
    return aviso('ok', {
      icono: 'verificado',
      discreto: true,
      texto: el('p', null, el('strong', null, 'Referencias verificadas: '), 'cada hallazgo cita evidencias que existen.'),
    });
  }
  const invalidas = Array.isArray(resultado.referencias_invalidas) ? resultado.referencias_invalidas : [];
  return aviso('alerta', {
    titulo: 'Este diagnóstico no pasó la verificación automática de referencias. Revísalo con cuidado.',
    rol: 'alert',
    texto: [
      invalidas.length
        ? el(
            'div',
            { class: 'chips' },
            el('span', null, 'Evidencias citadas que no existen:'),
            invalidas.map((id) => chipDeEvidencia(id, { existe: false })),
          )
        : null,
      resultado.mensaje ? el('p', { class: 'texto-largo' }, resultado.mensaje) : null,
    ],
  });
}

function medidorDeConfianza(confianza) {
  const nivel = nivelDeConfianza(confianza);
  const avance = el('div', { class: 'medidor__avance' });
  propiedad(avance, '--avance', `${Math.round(nivel.valor * 100)}%`);
  return el(
    'div',
    { class: ['medidor', nivel.tono !== 'neutro' && `medidor--${nivel.tono}`] },
    el(
      'div',
      { class: 'medidor__texto' },
      el('span', { class: 'medidor__valor' }, porcentaje(nivel.valor)),
      el('span', { class: ['etiqueta', `etiqueta--${nivel.tono}`] }, `Confianza ${nivel.palabra}`),
    ),
    el('div', { class: 'medidor__pista', 'aria-hidden': 'true' }, avance),
    el('p', { class: 'suave' }, 'Es la estimación de quien elaboró el diagnóstico, no una medición. Baja: menos de 50 %; media: menos de 80 %; alta: 80 % o más.'),
  );
}

function componente(datos) {
  const c = datos || {};
  return el(
    'dl',
    { class: 'datos' },
    el('dt', null, 'Aplicación'),
    el('dd', null, c.app || '—'),
    el('dt', null, 'Archivo'),
    el('dd', null, c.archivo ? el('span', { class: 'mono' }, c.archivo) : el('span', { class: 'suave' }, 'No se identificó')),
    el('dt', null, 'Función'),
    el('dd', null, c.funcion ? el('span', { class: 'mono' }, c.funcion) : el('span', { class: 'suave' }, 'No se identificó')),
  );
}

function hallazgos(lista, existentes, alElegirEvidencia) {
  const nodo = el('ol', { class: 'hallazgos' });
  for (const hallazgo of lista) {
    const citadas = Array.isArray(hallazgo.evidencias) ? hallazgo.evidencias : [];
    agregar(
      nodo,
      el(
        'li',
        { class: 'hallazgo' },
        el(
          'div',
          { class: 'hallazgo__cuerpo' },
          el('p', { class: 'texto-largo' }, hallazgo.afirmacion || ''),
          el(
            'div',
            { class: 'hallazgo__evidencias' },
            el('span', null, citadas.length === 1 ? 'Evidencia:' : 'Evidencias:'),
            citadas.length
              ? citadas.map((id) => chipDeEvidencia(id, { existe: existentes ? existentes.has(id) : true, alElegir: alElegirEvidencia }))
              : el('span', null, 'ninguna citada'),
          ),
        ),
      ),
    );
  }
  return nodo;
}

function partesDelDiagnostico(resultado, existentes, alElegirEvidencia) {
  const d = resultado.diagnostico;
  const lista = Array.isArray(d.hallazgos) ? d.hallazgos : [];
  const pendientes = Array.isArray(d.pendientes) ? d.pendientes.filter(Boolean) : [];
  return [
    verificacion(resultado),
    el(
      'section',
      { class: 'tarjeta tarjeta--destacada', 'aria-label': 'Causa probable' },
      el('h2', { class: 'tarjeta__sobretitulo' }, 'Causa probable'),
      el('p', { class: 'texto-destacado texto-largo' }, d.causa_probable || ''),
    ),
    el(
      'div',
      { class: 'confianza' },
      el('section', { class: 'tarjeta' }, el('h2', { class: 'tarjeta__sobretitulo' }, 'Confianza'), medidorDeConfianza(d.confianza)),
      el('section', { class: 'tarjeta' }, el('h2', { class: 'tarjeta__sobretitulo' }, 'Componente'), componente(d.componente)),
    ),
    seccion(`Hallazgos (${numero(lista.length)})`, hallazgos(lista, existentes, alElegirEvidencia)),
    el(
      'section',
      { class: 'tarjeta' },
      el('h2', null, 'Acción correctiva propuesta'),
      el('p', { class: 'texto-largo' }, d.accion_correctiva || ''),
      aviso('info', { discreto: true, texto: 'El agente no aplica ningún cambio: es una propuesta para que la revise una persona.' }),
    ),
    pendientes.length
      ? el(
          'section',
          { class: 'tarjeta' },
          el('h2', null, 'Pendiente de confirmar'),
          el('ul', { class: 'lista-simple' }, pendientes.map((texto) => el('li', null, texto))),
        )
      : null,
  ];
}

/** Panel para los estados finales sin diagnóstico: sin_diagnostico, limite_alcanzado, rechazada y error. */
function sinDiagnostico(incidencia, resultado, proveedor) {
  const estado = estadoDe(incidencia.estado);
  const mensaje = (resultado && resultado.mensaje) || incidencia.mensaje_estado || 'El servicio no dio más detalle.';
  const simulado = proveedor === 'simulado' && incidencia.estado === 'sin_diagnostico';
  return aviso(estado.tono === 'error' ? 'error' : 'alerta', {
    titulo: estado.texto,
    texto: [
      el('p', { class: 'texto-largo' }, mensaje),
      simulado ? 'El proveedor simulado solo tiene guion para las incidencias de ejemplo.' : null,
      'Lo que sí se reunió sigue disponible en las pestañas Evidencias y Auditoría.',
    ],
  });
}

function senales(observaciones) {
  const lista = el('ul', { class: 'senales' });
  for (const observacion of observaciones) {
    const { codigo, explicacion } = explicarSenal(observacion);
    agregar(
      lista,
      el(
        'li',
        { class: 'senal' },
        el('code', { class: 'senal__codigo' }, codigo),
        explicacion ? el('span', { class: 'senal__explicacion' }, explicacion) : null,
      ),
    );
  }
  return lista;
}

function cifra(nombre, valor, detalle) {
  return el(
    'div',
    { class: 'cifra' },
    el('span', { class: 'cifra__valor' }, valor),
    el('span', { class: 'cifra__nombre' }, nombre),
    detalle ? el('span', { class: 'cifra__nombre' }, detalle) : null,
  );
}

function resumenDeEjecucion(resultado, consumo, proveedor) {
  const c = consumo || {};
  const llamadas = Number(c.llamadas_modelo) || 0;
  const tokens = (Number(c.tokens_entrada) || 0) + (Number(c.tokens_salida) || 0) + (Number(c.tokens_cache_lectura) || 0) + (Number(c.tokens_cache_escritura) || 0);
  const cifras = el(
    'div',
    { class: 'cifras' },
    cifra('Ciclos con el modelo', numero(Number(resultado.ciclos) || 0)),
    cifra('Consultas a herramientas', numero(Number(resultado.llamadas_herramienta) || 0)),
    cifra('Duración', duracion(Number(resultado.duracion_s) || 0)),
  );
  const notas = [];
  if (llamadas === 0) {
    notas.push(aviso('info', { discreto: true, texto: 'No se llamó a ningún modelo de IA.' }));
  } else {
    agregar(
      cifras,
      cifra('Llamadas al modelo', numero(llamadas)),
      cifra(
        'Tokens',
        numero(tokens),
        `entrada ${numero(Number(c.tokens_entrada) || 0)} · salida ${numero(Number(c.tokens_salida) || 0)} · caché ${numero((Number(c.tokens_cache_lectura) || 0) + (Number(c.tokens_cache_escritura) || 0))}`,
      ),
      cifra('Costo estimado', dolares(Number(c.costo_usd) || 0)),
    );
    if (proveedor === 'simulado') {
      notas.push(
        aviso('alerta', {
          discreto: true,
          texto: 'Los tokens y el costo son simulados: con el proveedor simulado no se llama a ningún modelo real.',
        }),
      );
    }
  }
  return seccion('Resumen de ejecución', cifras, notas);
}

/**
 * Crea el panel. alElegirEvidencia(id) abre la pestaña de evidencias en esa evidencia.
 * Devuelve { nodo, actualizar({ incidencia, evidencias }), hallazgos(incidencia) }; «evidencias» es la lista
 * cargada o null si todavía no llega.
 */
export function crearPanelDiagnostico({ contexto, alElegirEvidencia }) {
  const nodo = el('div', { class: 'pila pila--amplia' });
  let firma = null;

  function actualizar({ incidencia, evidencias }) {
    const proveedor = contexto.configuracion && contexto.configuracion.proveedor ? contexto.configuracion.proveedor.nombre : null;
    // Mientras las evidencias no llegan no se sabe cuáles existen: ninguna cita se marca como inválida.
    const ids = Array.isArray(evidencias) ? evidencias.map((e) => e.id) : null;
    const nuevaFirma = JSON.stringify([incidencia.estado, incidencia.mensaje_estado, incidencia.resultado, incidencia.consumo, ids, proveedor]);
    if (nuevaFirma === firma) return;
    firma = nuevaFirma;

    const estado = estadoDe(incidencia.estado);
    const resultado = incidencia.resultado;
    const partes = [];

    if (!estado.final) {
      partes.push(
        aviso('curso', {
          titulo: 'El diagnóstico todavía no termina',
          texto: 'Aquí aparecerá el resultado. Mientras tanto puedes revisar las evidencias y la auditoría conforme llegan.',
        }),
      );
    } else if (resultado && resultado.diagnostico) {
      partes.push(...partesDelDiagnostico(resultado, ids ? new Set(ids) : null, alElegirEvidencia));
    } else if (incidencia.estado === 'evidencias_recolectadas') {
      partes.push(
        aviso('info', {
          texto: [
            el('p', { class: 'aviso__titulo' }, 'Modo sin IA: se reunieron las evidencias y las señales, pero ningún modelo las analizó.'),
            'Revisa las señales automáticas de abajo y las pestañas Evidencias y Auditoría: es lo que el agente alcanzó a comprobar por sí solo.',
          ],
        }),
      );
    } else if (incidencia.estado === 'diagnosticada') {
      partes.push(aviso('alerta', { titulo: 'No hay diagnóstico guardado', texto: 'La incidencia figura como diagnosticada, pero el servicio no devolvió el diagnóstico.' }));
    } else {
      partes.push(sinDiagnostico(incidencia, resultado, proveedor));
    }

    if (resultado) {
      const observaciones = Array.isArray(resultado.observaciones) ? resultado.observaciones : [];
      partes.push(
        seccion(
          'Señales automáticas',
          el('p', { class: 'suave' }, 'Hechos que las herramientas comprobaron sin IA, tal como los emitieron.'),
          observaciones.length
            ? senales(observaciones)
            : el('p', { class: 'suave' }, 'Las herramientas no emitieron ninguna señal en esta incidencia.'),
        ),
        resumenDeEjecucion(resultado, resultado.consumo || incidencia.consumo, proveedor),
      );
    } else if (estado.final) {
      partes.push(aviso('neutro', { discreto: true, texto: 'El servicio no guardó un resultado para esta incidencia.' }));
    }

    poner(nodo, partes);
  }

  return {
    nodo,
    actualizar,
    /** Cuántos hallazgos tiene el diagnóstico actual (para el contador de la pestaña); null si no hay. */
    hallazgos(incidencia) {
      const d = incidencia && incidencia.resultado && incidencia.resultado.diagnostico;
      return d && Array.isArray(d.hallazgos) ? d.hallazgos.length : null;
    },
  };
}
