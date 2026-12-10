/**
 * Vista «Nueva incidencia» (#/nueva): el formulario para registrar una incidencia.
 *
 * Valida con los mismos límites que el servicio, asigna a cada campo los errores que el servicio devuelva
 * y nunca pierde lo escrito: el borrador vive en memoria mientras la página siga abierta.
 */

import { agregar, el, icono, mostrar, poner } from '../dom.js';
import { TIPOS_DE_APP, numero } from '../formato.js';
import {
  aviso,
  boton,
  campo,
  cargando,
  encabezadoDeVista,
  hashDeIncidencia,
  largoDe,
  mensajeDe,
  panelDeError,
  pastillasDeFuentes,
  seIgnora,
  selector,
} from './comunes.js';

const METODOS = ['GET', 'POST', 'PUT', 'PATCH', 'DELETE', 'OPTIONS', 'HEAD'];
const NOMBRES = ['app', 'titulo', 'descripcion', 'metodo', 'url', 'estatus_http', 'codigo_error', 'mensaje_error', 'reportada_por'];
const MAXIMOS = { titulo: 200, descripcion: 8000, url: 2000, codigo_error: 40, mensaje_error: 4000, reportada_por: 120 };
const MINIMO_DE_TEXTO = 3;
const ROTULOS = {
  titulo: 'El título',
  descripcion: 'La descripción',
  url: 'La dirección',
  codigo_error: 'El código de error',
  mensaje_error: 'El mensaje de error',
  reportada_por: 'Este dato',
};

/** Lo escrito y todavía no registrado. Solo en memoria: se pierde al cerrar o recargar la página. */
let borrador = null;

function listaDeApps(catalogo) {
  return catalogo && Array.isArray(catalogo.apps) ? catalogo.apps : [];
}

export function montar(contenedor, parametros, contexto) {
  const control = new AbortController();
  contenedor.classList.add('vista--angosta');
  const zona = el('div', { class: 'pila pila--amplia' });
  agregar(
    contenedor,
    encabezadoDeVista({
      titulo: 'Nueva incidencia',
      descripcion: 'Describe lo que falla. El agente reúne las evidencias en QA, en solo lectura, y propone un diagnóstico que una persona revisa.',
    }),
    zona,
  );

  if (listaDeApps(contexto.catalogo).length) armarFormulario();
  else cargarCatalogo();

  /** Sin catálogo no hay a qué aplicación asignar la incidencia: se vuelve a pedir. */
  async function cargarCatalogo() {
    poner(zona, cargando('Cargando el catálogo de aplicaciones…', 1));
    try {
      await contexto.recargarServicio({ senal: control.signal });
      if (control.signal.aborted) return;
      if (listaDeApps(contexto.catalogo).length) armarFormulario();
      else {
        poner(
          zona,
          aviso('alerta', {
            titulo: 'El catálogo no tiene aplicaciones',
            texto: 'Para registrar una incidencia, quien administra el servicio debe declarar al menos una aplicación en el catálogo.',
          }),
        );
      }
    } catch (error) {
      if (seIgnora(error)) return;
      poner(zona, panelDeError(error, { titulo: 'No se pudo cargar el catálogo de aplicaciones', alReintentar: cargarCatalogo }));
    }
  }

  function armarFormulario() {
    const apps = listaDeApps(contexto.catalogo);

    /* -------------------------------------------------------------- Controles */

    const controles = {
      app: selector([{ valor: '', texto: 'Elige una aplicación…' }, ...apps.map((a) => ({ valor: a.nombre, texto: a.nombre }))], {
        name: 'app',
        'aria-required': 'true',
      }),
      titulo: el('input', { class: 'control', type: 'text', name: 'titulo', autocomplete: 'off', 'aria-required': 'true', placeholder: 'Por ejemplo: Error 500 al listar contratos vigentes' }),
      descripcion: el('textarea', { class: 'control', name: 'descripcion', rows: '5', 'aria-required': 'true', placeholder: 'Qué estabas haciendo, qué esperabas y qué pasó.' }),
      metodo: selector([{ valor: '', texto: 'Sin especificar' }, ...METODOS.map((m) => ({ valor: m, texto: m }))], { name: 'metodo' }),
      url: el('input', { class: 'control control--mono', type: 'text', name: 'url', autocomplete: 'off', spellcheck: 'false', autocapitalize: 'none', placeholder: '/svc-docs/documentos?id=…' }),
      estatus_http: el('input', { class: 'control control--mono', type: 'text', name: 'estatus_http', inputmode: 'numeric', autocomplete: 'off', placeholder: '500' }),
      codigo_error: el('input', { class: 'control control--mono', type: 'text', name: 'codigo_error', autocomplete: 'off', spellcheck: 'false', placeholder: 'ORA-00904' }),
      mensaje_error: el('textarea', { class: 'control control--mono control--bajo', name: 'mensaje_error', rows: '3', spellcheck: 'false', placeholder: 'El texto del error, tal como aparece.' }),
      reportada_por: el('input', { class: 'control', type: 'text', name: 'reportada_por', autocomplete: 'off', placeholder: 'Tu nombre o tu área' }),
    };

    const campos = {
      app: campo({ etiqueta: 'Aplicación', control: controles.app, ayuda: 'La aplicación donde se ve la falla.' }),
      titulo: campo({ etiqueta: 'Título', control: controles.titulo, maximo: MAXIMOS.titulo, ayuda: 'Una frase que resuma la falla.' }),
      descripcion: campo({ etiqueta: 'Descripción', control: controles.descripcion, maximo: MAXIMOS.descripcion, ayuda: 'Entre más contexto, mejor.' }),
      metodo: campo({ etiqueta: 'Método', control: controles.metodo }),
      url: campo({ etiqueta: 'Dirección o ruta', control: controles.url, ancho: true, ayuda: 'La dirección completa o solo la ruta de la petición que falla.' }),
      estatus_http: campo({ etiqueta: 'Estatus HTTP', control: controles.estatus_http, ayuda: 'De 100 a 599.' }),
      codigo_error: campo({ etiqueta: 'Código de error', control: controles.codigo_error }),
      mensaje_error: campo({ etiqueta: 'Mensaje de error', control: controles.mensaje_error, maximo: MAXIMOS.mensaje_error, ancho: true }),
      reportada_por: campo({ etiqueta: 'Quién reporta', opcional: true, control: controles.reportada_por }),
    };

    const appElegida = el('div', { class: 'app-elegida', hidden: true, 'aria-live': 'polite' });
    const zonaDeError = el('div', { hidden: true });
    const botonRegistrar = el('button', { class: 'boton boton--primario', type: 'submit' }, 'Registrar incidencia');
    const botonLimpiar = boton('Limpiar formulario', { clase: 'boton--fantasma', alPulsar: limpiarFormulario });
    const zonaDeEjemplos = el('section', { class: 'tarjeta ejemplos', hidden: true, 'aria-labelledby': 'titulo-ejemplos' });
    let enviando = false;

    const formulario = el(
      'form',
      { class: 'formulario', novalidate: true, 'aria-label': 'Registrar una incidencia' },
      el(
        'div',
        { class: 'tarjeta' },
        campos.app.nodo,
        appElegida,
        campos.titulo.nodo,
        campos.descripcion.nodo,
      ),
      el(
        'fieldset',
        { class: 'grupo' },
        el('legend', { class: 'grupo__leyenda' }, 'Datos de la petición que falla (opcionales, pero ayudan mucho)'),
        el('div', { class: 'formulario__rejilla' }, campos.metodo.nodo, campos.estatus_http.nodo, campos.codigo_error.nodo, campos.url.nodo, campos.mensaje_error.nodo),
      ),
      el('div', { class: 'tarjeta' }, campos.reportada_por.nodo),
      zonaDeError,
      el('div', { class: 'formulario__acciones' }, botonRegistrar, botonLimpiar),
      el(
        'p',
        { class: 'nota' },
        icono('escudo'),
        'Lo que escribas se depura antes de guardarse: se quitan contraseñas, tokens y datos personales. Aun así, no pegues credenciales.',
      ),
    );

    poner(zona, zonaDeEjemplos, formulario);

    /* -------------------------------------------------------------- Aplicación elegida */

    function pintarApp() {
      const app = apps.find((a) => a.nombre === controles.app.value);
      if (!app) {
        mostrar(appElegida, false);
        poner(appElegida);
        return;
      }
      const relacionadas = Array.isArray(app.relacionadas) ? app.relacionadas : [];
      poner(
        appElegida,
        el(
          'div',
          { class: 'fila' },
          el('span', { class: 'pastilla' }, TIPOS_DE_APP[app.tipo] || 'Otro'),
          el('span', null, app.descripcion || 'Sin descripción en el catálogo.'),
        ),
        el('div', { class: 'fila' }, el('span', { class: 'suave' }, 'Fuentes que el agente puede consultar:'), pastillasDeFuentes(app.fuentes)),
        relacionadas.length
          ? el('p', { class: 'suave' }, 'El diagnóstico también puede consultar sus aplicaciones relacionadas: ', el('span', { class: 'mono' }, relacionadas.join(', ')), '.')
          : null,
      );
      mostrar(appElegida, true);
    }

    /* -------------------------------------------------------------- Valores, borrador y ejemplos */

    function leerValores() {
      const valores = {};
      for (const nombre of NOMBRES) valores[nombre] = controles[nombre].value;
      return valores;
    }

    function ponerValores(valores) {
      for (const nombre of NOMBRES) {
        const valor = valores && valores[nombre] !== null && valores[nombre] !== undefined ? String(valores[nombre]) : '';
        controles[nombre].value = valor;
        // Una aplicación o un método que no están en la lista se quedan sin elegir.
        if (controles[nombre].tagName === 'SELECT' && controles[nombre].value !== valor) controles[nombre].value = '';
        campos[nombre].error(null);
        campos[nombre].actualizarContador();
      }
      pintarApp();
      ocultarError();
    }

    function guardarBorrador() {
      const valores = leerValores();
      borrador = NOMBRES.some((nombre) => valores[nombre].trim()) ? valores : null;
    }

    function limpiarFormulario() {
      ponerValores({});
      borrador = null;
      contexto.anunciar('Formulario vacío.');
      controles.app.focus();
    }

    function usarEjemplo(ejemplo, opciones = {}) {
      ponerValores(ejemplo.incidencia);
      guardarBorrador();
      contexto.anunciar(`Formulario lleno con el ejemplo «${ejemplo.incidencia.titulo}». Revísalo y regístralo cuando quieras.`);
      if (opciones.enfocar) botonRegistrar.focus();
    }

    async function cargarEjemplos() {
      const pedido = parametros.consulta.get('ejemplo');
      try {
        const lista = (await contexto.ejemplos({ senal: control.signal })).filter((e) => e && e.incidencia && e.incidencia.titulo);
        if (control.signal.aborted) return;
        if (lista.length) {
          poner(
            zonaDeEjemplos,
            el('h2', { id: 'titulo-ejemplos' }, 'Ejemplos ficticios'),
            el('p', { class: 'suave' }, 'Llenan el formulario con una incidencia de causa conocida. No se envía nada hasta que tú la registres.'),
            el(
              'div',
              { class: 'ejemplos__lista' },
              lista.map((ejemplo) => boton(ejemplo.incidencia.titulo, { icono: 'documento', alPulsar: () => usarEjemplo(ejemplo, { enfocar: true }) })),
            ),
          );
          mostrar(zonaDeEjemplos, true);
        }
        if (pedido) {
          const elegido = lista.find((e) => String(e.id) === pedido);
          if (elegido) usarEjemplo(elegido);
          else mostrarError(aviso('alerta', { texto: 'No encontramos ese ejemplo. Puedes llenar el formulario a mano.', discreto: true }));
          // El ejemplo ya está en el formulario (y en el borrador): si la vista se vuelve a montar, no lo pisa.
          parametros.consulta.delete('ejemplo');
          contexto.reemplazarHash('#/nueva');
        }
      } catch (error) {
        if (seIgnora(error)) return;
        if (pedido) mostrarError(aviso('alerta', { texto: 'No se pudieron consultar los ejemplos. Puedes llenar el formulario a mano.', discreto: true }));
      }
    }

    /* -------------------------------------------------------------- Validación */

    function validarTexto(nombre, valor, obligatorio) {
      const largo = largoDe(valor);
      if (obligatorio && largo < MINIMO_DE_TEXTO) {
        return largo === 0 ? 'Este dato es obligatorio.' : `Escribe al menos ${MINIMO_DE_TEXTO} caracteres.`;
      }
      if (largo > MAXIMOS[nombre]) {
        return `${ROTULOS[nombre]} admite hasta ${numero(MAXIMOS[nombre])} caracteres (llevas ${numero(largo)}).`;
      }
      return null;
    }

    /** Devuelve { errores: { campo: mensaje }, cuerpo } con los opcionales vacíos omitidos. */
    function validar() {
      const crudos = leerValores();
      const v = {};
      for (const nombre of NOMBRES) v[nombre] = crudos[nombre].trim();
      const errores = {};
      const cuerpo = {};

      if (!v.app) errores.app = 'Elige la aplicación.';
      else if (!apps.some((a) => a.nombre === v.app)) errores.app = 'Esa aplicación no está en el catálogo.';
      else cuerpo.app = v.app;

      for (const nombre of ['titulo', 'descripcion']) {
        const problema = validarTexto(nombre, v[nombre], true);
        if (problema) errores[nombre] = problema;
        else cuerpo[nombre] = v[nombre];
      }

      if (v.metodo) {
        if (METODOS.includes(v.metodo)) cuerpo.metodo = v.metodo;
        else errores.metodo = 'Elige un método de la lista.';
      }

      if (v.estatus_http) {
        const estatus = /^\d{3}$/.test(v.estatus_http) ? Number(v.estatus_http) : NaN;
        if (Number.isInteger(estatus) && estatus >= 100 && estatus <= 599) cuerpo.estatus_http = estatus;
        else errores.estatus_http = 'Debe ser un número entero entre 100 y 599.';
      }

      for (const nombre of ['url', 'codigo_error', 'mensaje_error', 'reportada_por']) {
        if (!v[nombre]) continue;
        const problema = validarTexto(nombre, v[nombre], false);
        if (problema) errores[nombre] = problema;
        else cuerpo[nombre] = v[nombre];
      }
      return { errores, cuerpo };
    }

    /** Pinta los errores junto a su campo y lleva el foco al primero. Devuelve cuántos hubo. */
    function mostrarErroresDeCampo(errores) {
      let primero = null;
      let cuantos = 0;
      for (const nombre of NOMBRES) {
        const mensaje = errores[nombre] || null;
        campos[nombre].error(mensaje);
        if (mensaje) {
          cuantos += 1;
          if (!primero) primero = controles[nombre];
        }
      }
      if (primero) primero.focus();
      return cuantos;
    }

    function mostrarError(nodo) {
      poner(zonaDeError, nodo);
      mostrar(zonaDeError, true);
    }

    function ocultarError() {
      poner(zonaDeError);
      mostrar(zonaDeError, false);
    }

    /* -------------------------------------------------------------- Envío */

    function ocupado(valor) {
      enviando = valor;
      botonRegistrar.disabled = valor;
      botonLimpiar.disabled = valor;
      poner(botonRegistrar, valor ? [el('span', { class: 'giro', 'aria-hidden': 'true' }), 'Registrando…'] : 'Registrar incidencia');
    }

    async function enviar(evento) {
      evento.preventDefault();
      if (enviando) return;
      ocultarError();
      const { errores, cuerpo } = validar();
      const cuantos = mostrarErroresDeCampo(errores);
      if (cuantos) {
        contexto.anunciar(cuantos === 1 ? 'Hay un dato por corregir.' : `Hay ${cuantos} datos por corregir.`);
        return;
      }
      ocupado(true);
      try {
        const respuesta = await contexto.api.registrarIncidencia(cuerpo, { senal: control.signal });
        borrador = null;
        contexto.anunciar('Incidencia registrada. El diagnóstico ya está en marcha.');
        contexto.navegar(hashDeIncidencia(respuesta && respuesta.id) || '#/');
      } catch (error) {
        if (seIgnora(error)) return; // lo escrito sigue en el borrador
        ocupado(false);
        // Los errores de validación del servicio van junto a su campo; lo demás, arriba del botón.
        const deCampo = {};
        const sueltos = [];
        for (const [nombre, mensaje] of Object.entries(error.campos || {})) {
          if (NOMBRES.includes(nombre)) deCampo[nombre] = mensaje;
          else sueltos.push(`${nombre}: ${mensaje}`);
        }
        const cuantosDelServicio = mostrarErroresDeCampo(deCampo);
        const sinRespuesta = Boolean(error.sinRespuesta);
        mostrarError(
          aviso('error', {
            titulo: sinRespuesta ? 'No se pudo conectar con el servicio' : 'No se pudo registrar la incidencia',
            texto: sinRespuesta
              ? 'Lo que escribiste sigue aquí. Revisa tu conexión e inténtalo de nuevo.'
              : cuantosDelServicio && !sueltos.length
                ? 'El servicio rechazó algunos datos: revisa los campos marcados.'
                : [mensajeDe(error), ...sueltos],
            rol: 'alert',
          }),
        );
        if (!cuantosDelServicio) botonRegistrar.focus();
      }
    }

    /* -------------------------------------------------------------- Conexiones */

    formulario.addEventListener('submit', enviar);
    formulario.addEventListener('input', (evento) => {
      guardarBorrador();
      // Al corregir un campo marcado, su error se quita; se vuelve a validar al enviar.
      const nombre = evento.target && evento.target.name;
      if (nombre && campos[nombre] && controles[nombre].getAttribute('aria-invalid') === 'true') campos[nombre].error(null);
    });
    controles.app.addEventListener('change', pintarApp);

    if (borrador && !parametros.consulta.get('ejemplo')) ponerValores(borrador);
    else pintarApp();
    cargarEjemplos();
  }

  return function limpiar() {
    control.abort();
  };
}
