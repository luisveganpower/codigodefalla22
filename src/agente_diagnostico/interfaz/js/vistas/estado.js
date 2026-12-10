/**
 * Vista «Estado» (#/estado): qué versión corre, en qué ambiente y modo, con qué conectores, qué puede
 * consultar el agente, con qué límites y sobre qué aplicaciones. Todo sale de salud, configuracion y catalogo.
 */

import { agregar, el, icono, poner } from '../dom.js';
import { TIPOS_DE_APP, contar, dolares, modoDelProveedor, numeroEnLetra } from '../formato.js';
import { aviso, boton, cargando, encabezadoDeVista, enlaceBoton, panelDeError, pastillasDeFuentes, seIgnora, tablaDeLimites } from './comunes.js';

const AMBIENTES = {
  local: { nombre: 'Local', explicacion: 'Para desarrollo y demostraciones: no pide credencial si no se configuró una clave.' },
  qa: { nombre: 'QA', explicacion: 'Conectado al ambiente de pruebas, siempre en solo lectura.' },
};

const CONECTORES = [
  { clave: 'kubernetes', nombre: 'Kubernetes', detalle: 'pods, logs y configuración' },
  { clave: 'oracle', nombre: 'Oracle', detalle: 'metadatos de tablas y columnas' },
  { clave: 'bitacoras', nombre: 'Bitácoras', detalle: 'archivos del servidor de bitácoras' },
];

function tarjeta(titulo, ...hijos) {
  return el('section', { class: 'tarjeta' }, el('h2', { class: 'tarjeta__sobretitulo' }, titulo), hijos);
}

function tarjetaDeServicio(salud, configuracion) {
  const version = (configuracion && configuracion.version) || (salud && salud.version) || null;
  const ambiente = (configuracion && configuracion.ambiente) || (salud && salud.ambiente) || null;
  const datosDeAmbiente = AMBIENTES[ambiente] || { nombre: ambiente ? String(ambiente) : 'Desconocido', explicacion: '' };
  const enServicio = salud && salud.estado === 'ok';
  return tarjeta(
    'Servicio',
    el(
      'p',
      { class: 'fila' },
      salud
        ? el(
            'span',
            { class: ['etiqueta', enServicio ? 'etiqueta--ok' : 'etiqueta--alerta'] },
            el('span', { class: 'etiqueta__punto', 'aria-hidden': 'true' }),
            enServicio ? 'En servicio' : `Estado: ${String(salud.estado ?? 'desconocido')}`,
          )
        : el('span', { class: 'etiqueta etiqueta--alerta' }, el('span', { class: 'etiqueta__punto', 'aria-hidden': 'true' }), 'Sin respuesta de salud'),
    ),
    el(
      'dl',
      { class: 'datos' },
      el('dt', null, 'Versión'),
      el('dd', null, version ? el('span', { class: 'mono' }, version) : '—'),
      el('dt', null, 'Ambiente'),
      el('dd', null, datosDeAmbiente.nombre),
    ),
    datosDeAmbiente.explicacion ? el('p', { class: 'suave' }, datosDeAmbiente.explicacion) : null,
  );
}

function tarjetaDeProveedor(configuracion, salud) {
  const proveedor = configuracion ? configuracion.proveedor : salud && salud.proveedor ? { nombre: salud.proveedor } : null;
  const modo = modoDelProveedor(proveedor);
  const clases = { 'sin-ia': 'etiqueta--info', simulado: 'etiqueta--alerta', ia: 'etiqueta--curso' };
  const nombres = { 'sin-ia': 'Modo sin IA', simulado: 'Proveedor simulado', ia: 'IA activa', desconocido: modo.insignia };
  return tarjeta(
    'Proveedor de IA',
    el('p', { class: 'fila' }, el('span', { class: ['etiqueta', clases[modo.clave]] }, el('span', { class: 'etiqueta__punto', 'aria-hidden': 'true' }), nombres[modo.clave])),
    el('p', null, modo.explicacion),
    modo.clave === 'ia'
      ? [
          el('dl', { class: 'datos' }, el('dt', null, 'Modelo'), el('dd', null, el('span', { class: 'mono' }, (proveedor && proveedor.modelo) || '—'))),
          aviso('alerta', { discreto: true, texto: 'Cada envío a un proveedor de IA requiere autorización institucional.' }),
        ]
      : null,
    modo.clave === 'simulado' ? el('p', { class: 'suave' }, 'Sirve para demostraciones y pruebas: no sale ningún dato y no hay costo real.') : null,
  );
}

function tarjetaDeConectores(configuracion) {
  const conectores = configuracion && configuracion.conectores && typeof configuracion.conectores === 'object' ? configuracion.conectores : null;
  if (!conectores) return tarjeta('Conectores', el('p', { class: 'suave' }, 'No se pudo consultar la configuración.'));
  const lista = el('ul', { class: 'conectores' });
  let haySimulados = false;
  for (const conector of CONECTORES) {
    const modo = conectores[conector.clave];
    if (modo === 'simulado') haySimulados = true;
    agregar(
      lista,
      el(
        'li',
        null,
        el('span', null, el('strong', null, conector.nombre), el('span', { class: 'suave' }, ` · ${conector.detalle}`)),
        modo === 'real'
          ? el('span', { class: 'pastilla pastilla--real' }, 'real')
          : modo === 'simulado'
            ? el('span', { class: 'pastilla pastilla--alerta' }, 'simulado')
            : el('span', { class: 'pastilla' }, modo ? String(modo) : 'sin dato'),
      ),
    );
  }
  return tarjeta(
    'Conectores',
    lista,
    el(
      'p',
      { class: 'suave' },
      haySimulados
        ? 'Un conector simulado responde con datos ficticios de ejemplo; uno real consulta QA en solo lectura.'
        : 'Los conectores reales consultan QA en solo lectura.',
    ),
  );
}

function seccionDeHerramientas(configuracion) {
  const herramientas = configuracion && Array.isArray(configuracion.herramientas) ? configuracion.herramientas.filter(Boolean) : [];
  const cuantas = herramientas.length;
  const frase =
    cuantas === 1
      ? 'El agente solo puede hacer esta consulta. No tiene terminal, SQL libre ni operaciones de escritura.'
      : `El agente solo puede hacer estas ${numeroEnLetra(cuantas)} consultas. No tiene terminal, SQL libre ni operaciones de escritura.`;
  return el(
    'section',
    { class: 'seccion', 'aria-labelledby': 'titulo-herramientas' },
    el('h2', { id: 'titulo-herramientas' }, 'Herramientas del agente'),
    cuantas
      ? [
          el('p', null, frase),
          el(
            'ul',
            { class: 'herramientas' },
            herramientas.map((herramienta) =>
              el(
                'li',
                { class: 'herramienta' },
                el('span', { class: 'herramienta__nombre' }, icono('herramienta'), herramienta.nombre || 'sin nombre'),
                el('span', { class: 'herramienta__descripcion' }, herramienta.descripcion || 'Sin descripción.'),
              ),
            ),
          ),
        ]
      : el('p', { class: 'suave' }, 'El servicio no informó ninguna herramienta.'),
  );
}

function seccionDeLimites(configuracion) {
  const limites = configuracion && configuracion.limites && typeof configuracion.limites === 'object' ? configuracion.limites : null;
  return el(
    'section',
    { class: 'seccion', 'aria-labelledby': 'titulo-limites-estado' },
    el('h2', { id: 'titulo-limites-estado' }, 'Límites por diagnóstico'),
    limites
      ? [
          el('p', { class: 'suave' }, 'Un diagnóstico se detiene en cuanto llega a cualquiera de estos límites y entrega lo que tenga.'),
          tablaDeLimites(limites, { conMensual: false }),
          el(
            'p',
            { class: 'fila' },
            typeof limites.max_usd_mes === 'number' ? el('span', null, 'Presupuesto mensual: ', el('strong', null, dolares(limites.max_usd_mes)), '.') : null,
            enlaceBoton('Ver el consumo del mes', '#/consumo', { clase: 'boton--fantasma', icono: 'barras' }),
          ),
        ]
      : el('p', { class: 'suave' }, 'No se pudo consultar la configuración.'),
  );
}

function filaDeApp(app) {
  const relacionadas = Array.isArray(app.relacionadas) ? app.relacionadas : [];
  return el(
    'tr',
    null,
    el(
      'th',
      { scope: 'row', dataset: { rotulo: 'Aplicación' } },
      el('span', { class: 'pila pila--compacta' }, el('span', { class: 'mono' }, app.nombre || '—'), app.descripcion ? el('span', { class: 'suave' }, app.descripcion) : null),
    ),
    el('td', { dataset: { rotulo: 'Tipo' } }, TIPOS_DE_APP[app.tipo] || String(app.tipo ?? '—')),
    el('td', { dataset: { rotulo: 'Prefijo de API' } }, app.prefijo_api ? el('span', { class: 'mono' }, app.prefijo_api) : el('span', { class: 'suave' }, 'No tiene')),
    el('td', { dataset: { rotulo: 'Relacionadas' } }, relacionadas.length ? el('span', { class: 'mono' }, relacionadas.join(', ')) : el('span', { class: 'suave' }, 'Ninguna')),
    el('td', { dataset: { rotulo: 'Fuentes' } }, pastillasDeFuentes(app.fuentes)),
  );
}

function seccionDeApps(catalogo, errorDeCatalogo, alReintentar) {
  const apps = catalogo && Array.isArray(catalogo.apps) ? catalogo.apps.filter(Boolean) : null;
  let cuerpo;
  if (!apps) {
    cuerpo = panelDeError(errorDeCatalogo, { titulo: 'No se pudo cargar el catálogo', alReintentar });
  } else if (!apps.length) {
    cuerpo = el('p', { class: 'suave' }, 'El catálogo no tiene aplicaciones declaradas.');
  } else {
    cuerpo = [
      el('p', { class: 'suave' }, `${contar(apps.length, 'aplicación', 'aplicaciones')}. El agente solo consulta las aplicaciones declaradas aquí y sus fuentes disponibles.`),
      el(
        'div',
        { class: 'tabla-envoltura' },
        el(
          'table',
          { class: 'tabla tabla--tarjetas' },
          el('caption', { class: 'oculto-visual' }, 'Aplicaciones del catálogo'),
          el('thead', null, el('tr', null, ['Aplicación', 'Tipo', 'Prefijo de API', 'Relacionadas', 'Fuentes'].map((nombre) => el('th', { scope: 'col' }, nombre)))),
          el('tbody', null, apps.map(filaDeApp)),
        ),
      ),
    ];
  }
  return el('section', { class: 'seccion', 'aria-labelledby': 'titulo-apps' }, el('h2', { id: 'titulo-apps' }, 'Aplicaciones del catálogo'), cuerpo);
}

export function montar(contenedor, parametros, contexto) {
  const control = new AbortController();
  const botonActualizar = boton('Actualizar', { icono: 'actualizar', alPulsar: () => cargar({ anunciar: true }) });
  const zona = el('div', { class: 'pila pila--amplia' });
  let hayDatos = false;

  agregar(
    contenedor,
    encabezadoDeVista({
      titulo: 'Estado',
      descripcion: 'Cómo está configurado el servicio en este momento: modo, conectores, herramientas, límites y aplicaciones.',
      acciones: [botonActualizar],
    }),
    zona,
  );

  async function cargar(opciones = {}) {
    botonActualizar.disabled = true;
    if (!hayDatos) poner(zona, cargando('Cargando el estado del servicio…', 3));
    const senal = control.signal;
    const [salud, configuracion, catalogo] = await Promise.allSettled([
      contexto.api.salud({ senal }),
      contexto.api.configuracion({ senal }),
      contexto.api.catalogo({ senal }),
    ]);
    if (senal.aborted) return;
    botonActualizar.disabled = false;
    const fallos = [salud, configuracion, catalogo].filter((r) => r.status === 'rejected').map((r) => r.reason);
    if (fallos.some(seIgnora)) return; // la aplicación ya está pidiendo la credencial

    if (fallos.length === 3 || configuracion.status === 'rejected') {
      // Sin configuración no hay nada confiable que mostrar.
      hayDatos = false;
      poner(zona, panelDeError(configuracion.reason || fallos[0], { titulo: 'No se pudo cargar el estado del servicio', alReintentar: () => cargar() }));
      return;
    }

    hayDatos = true;
    const datosDeSalud = salud.status === 'fulfilled' ? salud.value : null;
    const datosDeCatalogo = catalogo.status === 'fulfilled' ? catalogo.value : null;
    contexto.aplicarServicio({ configuracion: configuracion.value, catalogo: datosDeCatalogo || undefined });
    poner(
      zona,
      salud.status === 'rejected'
        ? aviso('alerta', { discreto: true, texto: 'No se pudo consultar la salud del servicio; el resto de los datos sí llegó.' })
        : null,
      el(
        'div',
        { class: 'rejilla' },
        tarjetaDeServicio(datosDeSalud, configuracion.value),
        tarjetaDeProveedor(configuracion.value, datosDeSalud),
        tarjetaDeConectores(configuracion.value),
      ),
      seccionDeHerramientas(configuracion.value),
      seccionDeLimites(configuracion.value),
      seccionDeApps(datosDeCatalogo, catalogo.status === 'rejected' ? catalogo.reason : null, () => cargar()),
    );
    if (opciones.anunciar) contexto.anunciar('Estado del servicio actualizado.');
  }

  cargar();

  return function limpiar() {
    control.abort();
  };
}
