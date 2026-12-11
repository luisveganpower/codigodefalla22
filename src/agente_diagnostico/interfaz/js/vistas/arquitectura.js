/**
 * Vista «Arquitectura» (#/arquitectura): el contenedor de la vista 3D.
 *
 * La vista 3D es un módulo aparte (js/arquitectura/vista.js) que se carga solo al entrar aquí. Si no se puede
 * cargar o falla al iniciar, se dice con un mensaje y el resto de la aplicación sigue funcionando.
 */

import { agregar, el, poner, propiedad } from '../dom.js';
import { actividad, aviso, boton, encabezadoDeVista, enlaceBoton } from './comunes.js';

const ALTO_MINIMO_PX = 560;

/**
 * Cargas fallidas del módulo 3D. El navegador recuerda un `import()` que falló, así que solo después de una
 * falla se pide el módulo con otra dirección; mientras no falle, cada visita reutiliza el que ya se cargó.
 */
let fallos = 0;

function desmontar(instancia) {
  try {
    if (instancia && typeof instancia.desmontar === 'function') instancia.desmontar();
  } catch {
    // La vista 3D falló al cerrarse; ya no está en pantalla y no hay nada que mostrar.
  }
}

export function montar(contenedor, parametros, contexto) {
  contenedor.classList.add('vista--ancha');
  let vigente = true;
  let instancia = null;
  let cargandoModulo = false;

  const lienzo = el('div', { class: 'arquitectura__lienzo' });
  const encabezado = encabezadoDeVista({
    titulo: 'Arquitectura',
    descripcion: 'Cómo está armado el agente y por dónde pasa cada dato: de la incidencia a las consultas de solo lectura en QA, la depuración y el diagnóstico.',
    acciones: [enlaceBoton('Abrir en modo presentación', 'arquitectura.html', { icono: 'presentacion' })],
  });
  agregar(contenedor, encabezado, el('section', { class: 'arquitectura', 'aria-label': 'Vista 3D de la arquitectura' }, lienzo));

  /* ---------------------------------------------------------------- Alto del contenedor */

  /** El contenedor ocupa todo el alto que queda bajo el encabezado, sin bajar del mínimo. */
  function ajustarAlto() {
    if (!vigente) return;
    const arriba = lienzo.getBoundingClientRect().top + window.scrollY;
    const principal = contenedor.parentElement;
    const margen = principal ? Number.parseFloat(window.getComputedStyle(principal).paddingBottom) || 0 : 0;
    const alto = Math.max(ALTO_MINIMO_PX, Math.floor(window.innerHeight - arriba - margen));
    propiedad(lienzo, '--alto-lienzo', `${alto}px`);
  }

  // El alto disponible cambia con la ventana y cuando el encabezado de la vista o la cabecera cambian de renglones.
  const observador = typeof ResizeObserver === 'function' ? new ResizeObserver(ajustarAlto) : null;
  if (observador) {
    observador.observe(encabezado);
    const cabecera = document.getElementById('cabecera');
    if (cabecera) observador.observe(cabecera);
  }
  window.addEventListener('resize', ajustarAlto);
  ajustarAlto();

  /* ---------------------------------------------------------------- Carga de la vista 3D */

  function mostrarFallo() {
    poner(
      lienzo,
      el(
        'div',
        { class: 'arquitectura__aviso' },
        aviso('error', {
          rol: 'alert',
          titulo: 'No se pudo cargar la vista 3D',
          texto: 'El resto de la aplicación funciona con normalidad. Si al reintentar sigue igual, vuelve a cargar la página.',
          acciones: [
            boton('Reintentar', { icono: 'actualizar', alPulsar: cargarVista }),
            boton('Volver a cargar la página', { clase: 'boton--fantasma', alPulsar: () => window.location.reload() }),
          ],
        }),
      ),
    );
  }

  async function cargarVista() {
    if (cargandoModulo || !vigente) return;
    cargandoModulo = true;
    poner(lienzo, el('div', { class: 'arquitectura__aviso' }, actividad('Cargando la vista 3D…')));
    try {
      const ruta = fallos === 0 ? '../arquitectura/vista.js' : `../arquitectura/vista.js?intento=${fallos + 1}`;
      const modulo = await import(ruta);
      if (!vigente) return;
      if (typeof modulo.montarArquitectura !== 'function') throw new TypeError('El módulo de la vista 3D no ofrece montarArquitectura.');
      poner(lienzo);
      const creada = await modulo.montarArquitectura(lienzo, {
        configuracion: contexto.configuracion || null,
        catalogo: contexto.catalogo || null,
      });
      if (!vigente) {
        desmontar(creada);
        return;
      }
      instancia = creada;
    } catch {
      // No hay nada útil que registrar aquí: el fallo se explica en pantalla y se puede reintentar.
      fallos += 1;
      if (vigente) mostrarFallo();
    } finally {
      cargandoModulo = false;
    }
  }

  cargarVista();

  return function limpiar() {
    vigente = false;
    window.removeEventListener('resize', ajustarAlto);
    if (observador) observador.disconnect();
    desmontar(instancia);
    instancia = null;
  };
}
