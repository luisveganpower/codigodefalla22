/**
 * Vista para una dirección que la aplicación no reconoce, o para un identificador de incidencia mal formado.
 */

import { agregar, el } from '../dom.js';
import { encabezadoDeVista, enlaceBoton, estadoVacio } from './comunes.js';

export function montar(contenedor, parametros) {
  contenedor.classList.add('vista--angosta');
  const porIdentificador = parametros && parametros.motivo === 'identificador';
  agregar(
    contenedor,
    encabezadoDeVista({ titulo: 'No encontramos esa página' }),
    estadoVacio({
      icono: 'brujula',
      titulo: porIdentificador ? 'Ese identificador de incidencia no es válido' : 'La dirección no corresponde a ninguna sección',
      texto: porIdentificador
        ? [
            'Un identificador se escribe ',
            el('span', { class: 'mono' }, 'INC-'),
            ' seguido de letras y números. Búscala en la lista de incidencias.',
          ]
        : 'Puede que el enlace esté incompleto o que la sección haya cambiado de lugar.',
      acciones: [enlaceBoton('Ir a Incidencias', '#/', { clase: 'boton--primario', icono: 'lista' })],
    }),
  );
  return function limpiar() {};
}
