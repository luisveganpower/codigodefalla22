/**
 * Pestaña «Reporte» del detalle: el reporte en Markdown tal como lo entrega el servicio, para copiarlo o
 * descargarlo. Se muestra como texto plano dentro de <pre>: el Markdown no se convierte en marcado.
 */

import { el, mostrar, poner } from '../dom.js';
import { esEstadoFinal, esIdIncidencia } from '../formato.js';
import { aviso, boton, botonDeCopiar, cargando, estadoVacio, panelDeError, seIgnora } from './comunes.js';

/**
 * Crea el panel. Pide el reporte la primera vez que se muestra y otra vez cuando el diagnóstico termina.
 * Devuelve { nodo, actualizar({ incidencia }), visible(valor), limpiar() }.
 */
export function crearPanelReporte({ contexto, id }) {
  const control = new AbortController();
  const direccionesPorLiberar = new Set();
  let incidencia = null;
  let seVe = false;
  let texto = null;
  let firmaCargada = null;
  let firmaFallida = null;
  let pidiendo = false;

  const bloque = el('pre', { class: 'bloque bloque--ajustado bloque--alto', tabindex: '0', 'aria-label': 'Reporte en Markdown' });
  const enCurso = el('div', { hidden: true });
  const acciones = el(
    'div',
    { class: 'fila' },
    botonDeCopiar({
      etiqueta: 'Copiar',
      que: 'el reporte',
      obtener: () => texto,
      respaldo: () => bloque,
      anunciar: contexto.anunciar,
    }),
    boton('Descargar .md', { icono: 'descargar', alPulsar: descargar }),
  );
  const contenido = el(
    'div',
    { class: 'pila', hidden: true },
    el(
      'div',
      { class: 'fila fila--separada' },
      el('p', { class: 'suave' }, 'El reporte en Markdown, listo para pegarlo en el seguimiento de la incidencia.'),
      acciones,
    ),
    enCurso,
    bloque,
  );
  const zona = el('div', { class: 'pila' });
  const nodo = el('div', { class: 'pila' }, zona, contenido);

  /** Cambia cuando hay que volver a pedir el reporte: al terminar el diagnóstico o si la incidencia cambia. */
  function firmaActual() {
    if (!incidencia) return null;
    return esEstadoFinal(incidencia.estado) ? `final|${incidencia.estado}|${incidencia.actualizada}` : 'en-curso';
  }

  function descargar() {
    if (!texto || !esIdIncidencia(id)) return;
    const archivo = new Blob([texto], { type: 'text/markdown;charset=utf-8' });
    const direccion = URL.createObjectURL(archivo);
    direccionesPorLiberar.add(direccion);
    const nombre = `diagnostico-${id}.md`;
    const enlace = el('a', { download: nombre, hidden: true });
    enlace.href = direccion; // dirección local que acaba de crear el navegador, no un texto del servicio
    document.body.appendChild(enlace);
    enlace.click();
    enlace.remove();
    // El navegador necesita un instante para empezar la descarga antes de liberar la dirección.
    setTimeout(() => {
      URL.revokeObjectURL(direccion);
      direccionesPorLiberar.delete(direccion);
    }, 4000);
    contexto.anunciar(`Se generó el archivo ${nombre}.`);
  }

  async function cargar() {
    if (pidiendo || !incidencia) return;
    const firma = firmaActual();
    pidiendo = true;
    firmaFallida = null;
    if (texto === null) {
      mostrar(contenido, false);
      poner(zona, cargando('Cargando el reporte…', 1));
      mostrar(zona, true);
    }
    try {
      const recibido = await contexto.api.reporte(id, { senal: control.signal });
      texto = typeof recibido === 'string' ? recibido : '';
      firmaCargada = firma;
      pintar();
    } catch (error) {
      // Un reporte que falló no se vuelve a pedir solo: queda el botón «Reintentar».
      firmaFallida = firma;
      if (seIgnora(error)) return;
      if (texto === null) {
        poner(zona, panelDeError(error, { titulo: 'No se pudo cargar el reporte', alReintentar: cargar }));
        mostrar(zona, true);
      } else {
        poner(
          zona,
          aviso('alerta', {
            discreto: true,
            titulo: error.sinRespuesta ? 'No se pudo conectar con el servicio' : 'No se pudo actualizar el reporte',
            texto: 'Se muestra la última versión que se alcanzó a consultar.',
            acciones: [boton('Reintentar', { clase: 'boton--pequeno', icono: 'actualizar', alPulsar: cargar })],
          }),
        );
        mostrar(zona, true);
      }
    } finally {
      pidiendo = false;
      // Si el diagnóstico terminó mientras se pedía, el reporte que llegó ya es viejo: se pide otra vez.
      if (!control.signal.aborted) revisar();
    }
  }

  function pintar() {
    if (!texto.trim()) {
      mostrar(contenido, false);
      poner(zona, estadoVacio({ compacto: true, icono: 'documento', titulo: 'El reporte está vacío', texto: 'El servicio no devolvió contenido para esta incidencia.' }));
      mostrar(zona, true);
      return;
    }
    mostrar(zona, false);
    poner(zona);
    bloque.textContent = texto;
    const final = Boolean(incidencia) && esEstadoFinal(incidencia.estado);
    poner(
      enCurso,
      final
        ? null
        : aviso('curso', { discreto: true, texto: 'El diagnóstico sigue en curso: este reporte todavía está incompleto. Se actualizará solo al terminar.' }),
    );
    mostrar(enCurso, !final);
    mostrar(contenido, true);
  }

  /** Pide el reporte si alguien lo está viendo y el que hay (si hay) ya no corresponde a la incidencia. */
  function revisar() {
    if (!seVe || !incidencia || pidiendo) return;
    const firma = firmaActual();
    if (firma === firmaCargada || firma === firmaFallida) return;
    cargar();
  }

  return {
    nodo,
    actualizar(nuevos) {
      incidencia = nuevos.incidencia;
      revisar();
    },
    /** La vista avisa cuando la pestaña se muestra o se oculta: el reporte solo se pide si alguien lo ve. */
    visible(valor) {
      seVe = Boolean(valor);
      revisar();
    },
    limpiar() {
      control.abort();
      for (const direccion of direccionesPorLiberar) URL.revokeObjectURL(direccion);
      direccionesPorLiberar.clear();
    },
  };
}
