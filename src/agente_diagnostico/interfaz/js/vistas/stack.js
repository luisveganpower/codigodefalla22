/**
 * Vista «Stack técnico» (#/stack): cómo está armado el agente, dicho para quien trabaja en sistemas.
 *
 * Seis secciones: tecnología y dependencias, despliegue, secuencia, datos, flujo y catálogo de aplicaciones.
 * Los hechos viven en stack/datos.js (y una prueba los compara con el código); los dibujos, en stack/diagramas.js.
 * Solo el catálogo de aplicaciones sale del servicio en vivo.
 */

import { agregar, el, poner } from '../dom.js';
import { aviso, crearPestanas, encabezadoDeVista, pastillasDeFuentes } from './comunes.js';
import { TIPOS_DE_APP, contar } from '../formato.js';
import {
  diagramaDeAplicaciones,
  diagramaDespliegue,
  diagramaEntidadRelacion,
  diagramaEstados,
  diagramaEtapas,
  diagramaSecuencia,
  pasosDeLaSecuencia,
} from './stack/diagramas.js';
import {
  AJUSTES,
  ALTA_DE_APP,
  CAMPOS_DEL_CATALOGO,
  CAPAS_DE_TECNOLOGIA,
  COMANDOS,
  DEPENDENCIAS,
  ENDPOINTS,
  ETAPAS,
  FUENTES_DEL_CATALOGO,
  GRUPOS_DE_DEPENDENCIA,
  HERRAMIENTAS,
  IDENTIFICACION,
  MODELOS,
  RECURSOS_K8S,
  SALIDAS_DE_RED,
  SECRETOS,
  TABLAS,
  TECNOLOGIAS,
} from './stack/datos.js';
import { figura } from './stack/svg.js';

const PESTANAS = [
  { id: 'stack', nombre: 'Tecnología', icono: 'capas' },
  { id: 'despliegue', nombre: 'Despliegue', icono: 'bandeja' },
  { id: 'secuencia', nombre: 'Secuencia', icono: 'ruta' },
  { id: 'datos', nombre: 'Datos', icono: 'lista' },
  { id: 'flujo', nombre: 'Flujo', icono: 'pulso' },
  { id: 'apps', nombre: 'Aplicaciones', icono: 'aplicacion' },
];
const IDS = PESTANAS.map((p) => p.id);

/* ------------------------------------------------------------------ Piezas comunes */

let contadorDeSeccion = 0;

/** Sección con título, un párrafo opcional y su contenido. */
function seccion(titulo, intro, ...contenido) {
  contadorDeSeccion += 1;
  const id = `stack-seccion-${contadorDeSeccion}`;
  return el('section', { class: 'seccion', 'aria-labelledby': id }, el('h2', { id }, titulo), intro ? el('p', { class: 'suave' }, intro) : null, ...contenido);
}

/** Tabla simple. Cada celda puede ser texto o un nodo; «mono» marca las columnas que van en letra de código. */
function tabla(descripcion, columnas, filas, { mono = [] } = {}) {
  return el(
    'div',
    { class: 'tabla-envoltura' },
    el(
      'table',
      { class: 'tabla' },
      el('caption', { class: 'oculto-visual' }, descripcion),
      el('thead', null, el('tr', null, columnas.map((nombre) => el('th', { scope: 'col' }, nombre)))),
      el(
        'tbody',
        null,
        filas.map((fila) =>
          el(
            'tr',
            null,
            fila.map((celda, i) => el(i === 0 ? 'th' : 'td', { scope: i === 0 ? 'row' : null, class: mono.includes(i) ? 'mono' : null }, celda)),
          ),
        ),
      ),
    ),
  );
}

function cuadro(titulo, sobretitulo, ...contenido) {
  return el('div', { class: 'tarjeta' }, sobretitulo ? el('p', { class: 'tarjeta__sobretitulo' }, sobretitulo) : null, el('h3', null, titulo), ...contenido);
}

function listaNumerada(pasos) {
  return el('ol', { class: 'stack-pasos' }, pasos.map((p) => el('li', null, el('strong', null, p.paso), ' ', p.detalle)));
}

/* ------------------------------------------------------------------ Tecnología */

function panelDeTecnologia() {
  const capas = CAPAS_DE_TECNOLOGIA.map((capa) => {
    const filas = TECNOLOGIAS.filter((t) => t.capa === capa.id).map((t) => [t.nombre, t.version, t.funcion, t.donde]);
    return el('div', { class: 'pila' }, el('h3', null, capa.nombre), tabla(`Tecnología de la capa ${capa.nombre}`, ['Tecnología', 'Versión', 'Para qué se usa', 'Dónde'], filas, { mono: [3] }));
  });

  const grupos = Object.entries(GRUPOS_DE_DEPENDENCIA).map(([clave, grupo]) => {
    const filas = DEPENDENCIAS.filter((d) => d.grupo === clave).map((d) => [d.paquete, d.version || 'sin mínimo', d.uso, d.donde]);
    return el(
      'div',
      { class: 'pila' },
      el('h3', null, grupo.nombre),
      el('p', { class: 'suave' }, el('code', { class: 'mono' }, grupo.instalacion)),
      tabla(`Dependencias de ${grupo.nombre}`, ['Paquete', 'Versión', 'Para qué', 'Dónde'], filas, { mono: [0, 1, 3] }),
    );
  });

  return el(
    'div',
    { class: 'pila pila--amplia' },
    seccion('Tecnología por capa', 'Lo que se usa, para qué y en qué parte del código está. Sin dependencias de interfaz: el navegador carga archivos propios.', ...capas),
    seccion(
      'Dependencias de Python',
      'Salen de pyproject.toml. El núcleo es lo mínimo; cada conector real y el proveedor de IA se instalan como «extra», así la imagen solo trae lo que usa.',
      ...grupos,
    ),
    seccion(
      'Comandos del proyecto',
      'Los instala el paquete. Los que tocan QA los corre una persona, nunca el servicio.',
      tabla('Comandos del proyecto', ['Comando', 'Para qué', 'Quién lo corre'], COMANDOS.map((c) => [c.nombre, c.uso, c.quien]), { mono: [0] }),
    ),
  );
}

/* ------------------------------------------------------------------ Despliegue */

function panelDeDespliegue() {
  const grupos = [...new Set(AJUSTES.map((a) => a.grupo))];
  return el(
    'div',
    { class: 'pila pila--amplia' },
    seccion(
      'Diagrama de despliegue',
      'Una réplica en su propio namespace de QA. Entra solo tráfico del namespace autorizado; sale solo a lo que se dibuja.',
      figura(
        diagramaDespliegue(),
        'El agente lee Kubernetes con permisos de solo lectura. Oracle, bitácoras, la base propia y el proxy están fuera del clúster; el proveedor de IA solo se alcanza por el proxy.',
        1000,
      ),
    ),
    seccion(
      'Recursos de Kubernetes',
      'Los manifiestos están en despliegue/k8s/. El agente no crea nada en los namespaces de las aplicaciones: solo recibe permiso de lectura.',
      tabla('Recursos de Kubernetes', ['Tipo', 'Nombre', 'Archivo', 'Notas'], RECURSOS_K8S.map((r) => [r.tipo, r.nombre, r.archivo, r.nota]), { mono: [1, 2] }),
    ),
    seccion(
      'Salidas de red permitidas',
      'La NetworkPolicy niega todo lo demás.',
      tabla('Salidas de red', ['Destino', 'Puerto', 'Para qué'], SALIDAS_DE_RED.map((s) => [s.destino, s.puerto, s.para]), { mono: [1] }),
    ),
    seccion(
      'Configuración por variables de entorno',
      'Todas llevan el prefijo AGENTE_ y salen de config.py. Los valores que aquí se muestran son los del código, no los del servicio en marcha.',
      ...grupos.map((grupo) =>
        el(
          'div',
          { class: 'pila' },
          el('h3', null, grupo),
          tabla(
            `Variables del grupo ${grupo}`,
            ['Variable', 'Por omisión', 'Opciones', 'Notas'],
            AJUSTES.filter((a) => a.grupo === grupo).map((a) => [a.nombre, a.defecto, a.opciones || '—', a.nota]),
            { mono: [0, 1] },
          ),
        ),
      ),
    ),
    seccion(
      'Secretos',
      'Solo se muestran los nombres. Los valores salen del gestor de secretos institucional y nunca van en el repositorio.',
      el('ul', { class: 'stack-etiquetas', role: 'list' }, SECRETOS.map((s) => el('li', { class: 'pastilla mono' }, s))),
    ),
  );
}

/* ------------------------------------------------------------------ Secuencia */

function panelDeSecuencia() {
  const pasos = pasosDeLaSecuencia();
  return el(
    'div',
    { class: 'pila pila--amplia' },
    seccion(
      'Diagrama de secuencia de un diagnóstico',
      'Quién le pide qué a quién, desde que la persona registra la incidencia hasta que revisa el diagnóstico. Las líneas punteadas son respuestas.',
      figura(
        diagramaSecuencia(),
        'Toda lectura pasa por el registro de herramientas, tanto la recolección inicial como lo que pide el modelo. El proveedor de IA nunca llega a una fuente de QA.',
        1000,
      ),
    ),
    seccion(
      'Los mismos pasos en lista',
      'Para leerlos sin el dibujo.',
      el(
        'ol',
        { class: 'stack-pasos' },
        pasos.map((p) =>
          el('li', null, el('strong', null, p.de === p.a ? p.de : `${p.de} → ${p.a}`), ': ', p.texto, p.respuesta ? el('span', { class: 'suave' }, ' (respuesta)') : null),
        ),
      ),
    ),
  );
}

/* ------------------------------------------------------------------ Datos */

function panelDeDatos() {
  return el(
    'div',
    { class: 'pila pila--amplia' },
    seccion(
      'Diagrama entidad-relación',
      'La base propia del agente: seis tablas con prefijo agente_. Guarda lo ya depurado. El JSON se guarda como texto para que funcione igual en SQLite, PostgreSQL y Oracle.',
      figura(
        diagramaEntidadRelacion(),
        'Todas las tablas apuntan a agente_incidencias.id por incidencia_id. La base no declara llaves foráneas: es una referencia lógica que mantiene el almacén. PK llave primaria, IDX índice, UQ restricción única, FK referencia lógica.',
        1000,
      ),
    ),
    seccion(
      'Tablas y columnas',
      null,
      ...TABLAS.map((t) =>
        el(
          'div',
          { class: 'pila' },
          el('h3', { class: 'mono' }, t.nombre),
          el('p', { class: 'suave' }, t.nota),
          tabla(
            `Columnas de ${t.nombre}`,
            ['Columna', 'Tipo', 'Notas'],
            t.columnas.map((c) => [
              c.n,
              c.t,
              [c.f.includes('pk') && 'llave primaria', c.f.includes('idx') && 'índice', c.f.includes('uq') && 'única junto con la otra columna marcada', c.f.includes('ref') && 'referencia a agente_incidencias.id', c.f.includes('nulo') && 'admite NULL']
                .filter(Boolean)
                .join(', ') || '—',
            ]),
            { mono: [0, 1] },
          ),
        ),
      ),
    ),
    seccion(
      'Estructuras de la API',
      'Los modelos Pydantic de modelos.py. Los de entrada rechazan campos desconocidos.',
      ...MODELOS.map((m) =>
        el(
          'div',
          { class: 'pila' },
          el('h3', { class: 'mono' }, m.nombre),
          el('p', { class: 'suave' }, m.uso),
          tabla(`Campos de ${m.nombre}`, ['Campo', 'Tipo', 'Notas'], m.campos.map((c) => [c.n, c.t, c.d || '—']), { mono: [0] }),
        ),
      ),
    ),
    seccion(
      'Endpoints',
      'Todos menos /salud exigen la clave en el encabezado X-API-Key.',
      tabla('Endpoints de la API', ['Método', 'Ruta', 'Acceso', 'Para qué'], ENDPOINTS.map((e) => [e.metodo, e.ruta, e.acceso, e.uso]), { mono: [0, 1] }),
    ),
  );
}

/* ------------------------------------------------------------------ Flujo */

function panelDeFlujo() {
  return el(
    'div',
    { class: 'pila pila--amplia' },
    seccion(
      'Flujo de la aplicación',
      'Siete etapas, de la incidencia al resultado. Sin proveedor de IA el flujo termina tras la recolección inicial.',
      figura(diagramaEtapas(), 'Los números del dibujo siguen la tabla de abajo. El registro de herramientas es el único camino a las fuentes.', 1000),
    ),
    seccion(
      'Etapas',
      null,
      tabla('Etapas de un diagnóstico', ['Etapa', 'Qué pasa', 'Dónde está'], ETAPAS.map((e) => [`${e.n} · ${e.nombre}`, e.que, e.donde]), { mono: [2] }),
    ),
    seccion(
      'Estados de una incidencia',
      'Ocho estados. Los seis últimos son finales.',
      figura(diagramaEstados(), 'Cada estado final tiene una causa distinta; ninguno borra la evidencia ya recolectada.', 900),
    ),
    seccion(
      'Herramientas del agente',
      'Cinco de lectura y una de entrega, entregar_diagnostico, que solo recibe el diagnóstico del modelo. Ninguna escribe, ejecuta comandos ni recibe SQL libre.',
      tabla('Herramientas', ['Herramienta', 'Fuente', 'Argumentos'], HERRAMIENTAS.map((h) => [h.nombre, h.fuente, h.argumentos]), { mono: [0, 2] }),
    ),
  );
}

/* ------------------------------------------------------------------ Aplicaciones */

function panelDeApps(contexto) {
  const catalogo = contexto.catalogo;
  const apps = catalogo && Array.isArray(catalogo.apps) ? catalogo.apps.filter(Boolean) : [];

  const filas = apps.map((app) => [
    app.nombre,
    TIPOS_DE_APP[app.tipo] || app.tipo || '—',
    app.prefijo_api || '—',
    Array.isArray(app.relacionadas) && app.relacionadas.length ? app.relacionadas.join(', ') : '—',
    pastillasDeFuentes(app.fuentes),
  ]);
  const grafico = diagramaDeAplicaciones(apps);

  return el(
    'div',
    { class: 'pila pila--amplia' },
    seccion(
      'Aplicaciones registradas ahora',
      apps.length ? `${contar(apps.length, 'aplicación', 'aplicaciones')} en el catálogo del servicio en marcha.` : null,
      apps.length
        ? el(
            'div',
            { class: 'pila' },
            grafico ? figura(grafico, 'Una flecha de A a B indica que B entra en el ámbito de las incidencias de A. Es lo que el catálogo declara en «relacionadas».', 720) : null,
            tabla('Aplicaciones del catálogo', ['Aplicación', 'Tipo', 'Prefijo de API', 'Relacionadas', 'Fuentes'], filas, { mono: [0, 2] }),
          )
        : aviso('info', { texto: 'El servicio no devolvió aplicaciones. Cuando las haya, aquí aparecen con sus fuentes y sus relaciones.' }),
    ),
    seccion(
      'Cómo se identifica cada aplicación',
      'Del nombre en la incidencia a las fuentes que se consultan.',
      listaNumerada(IDENTIFICACION),
    ),
    seccion(
      'Cómo se da de alta una aplicación nueva',
      'El catálogo es un archivo YAML: una entrada por aplicación. Lo real vive fuera del repositorio.',
      listaNumerada(ALTA_DE_APP),
    ),
    seccion(
      'Campos del catálogo',
      'El esquema de catalogo.py. Declarar o no un campo enciende o apaga una fuente solo para esa aplicación.',
      tabla(
        'Campos de una aplicación del catálogo',
        ['Campo', 'Tipo', 'Obligatorio', 'Regla', 'Qué habilita'],
        CAMPOS_DEL_CATALOGO.map((c) => [c.campo, c.tipo, c.obligatorio ? 'sí' : 'no', c.regla || '—', c.habilita]),
        { mono: [0] },
      ),
    ),
    seccion(
      'Fuentes por aplicación',
      'Cada fuente existe solo si la aplicación declara su campo.',
      tabla('Fuentes por aplicación', ['Fuente', 'Se enciende con', 'Herramientas'], FUENTES_DEL_CATALOGO.map((f) => [f.fuente, f.requiere, f.herramientas]), { mono: [1, 2] }),
    ),
  );
}

/* ------------------------------------------------------------------ Vista */

function pestanaPedida(consulta) {
  const pedida = consulta && typeof consulta.get === 'function' ? consulta.get('pestana') : null;
  return IDS.includes(pedida) ? pedida : IDS[0];
}

export function montar(contenedor, parametros, contexto) {
  contenedor.classList.add('vista--ancha');
  const encabezado = encabezadoDeVista({
    titulo: 'Stack técnico',
    descripcion:
      'Cómo está armado el agente, en términos de ingeniería de sistemas: tecnología, despliegue, secuencia, modelo de datos, flujo y catálogo de aplicaciones. Todo es de solo lectura sobre QA.',
  });

  const proveedor = contexto.configuracion && contexto.configuracion.proveedor ? contexto.configuracion.proveedor.nombre : null;
  const resumen = el(
    'p',
    { class: 'stack-resumen suave' },
    proveedor ? `Servicio en marcha con el proveedor «${proveedor}». ` : '',
    'Lo que ves aquí describe el diseño y sale del código; no refleja secretos ni direcciones.',
  );

  const pestanas = crearPestanas({
    etiqueta: 'Secciones del stack técnico',
    definicion: PESTANAS,
    alCambiar: (id) => contexto.reemplazarHash(`#/stack?pestana=${id}`),
  });
  const construidos = new Set();
  const constructores = {
    stack: () => panelDeTecnologia(),
    despliegue: () => panelDeDespliegue(),
    secuencia: () => panelDeSecuencia(),
    datos: () => panelDeDatos(),
    flujo: () => panelDeFlujo(),
    apps: () => panelDeApps(contexto),
  };

  /** Los diagramas se arman la primera vez que se abre cada pestaña. */
  function mostrar(id) {
    pestanas.activar(id);
    if (!construidos.has(id)) {
      construidos.add(id);
      poner(pestanas.panel(id), constructores[id]());
    }
  }

  agregar(contenedor, encabezado, resumen, pestanas.lista, ...pestanas.paneles());
  mostrar(pestanaPedida(parametros && parametros.consulta));

  const alCambiarPestana = (id) => {
    if (!construidos.has(id)) mostrar(id);
  };
  pestanas.lista.addEventListener('click', () => alCambiarPestana(pestanas.activa()));
  pestanas.lista.addEventListener('keydown', () => queueMicrotask(() => alCambiarPestana(pestanas.activa())));

  function limpiar() {
    contenedor.classList.remove('vista--ancha');
  }
  limpiar.actualizar = (nuevos) => {
    mostrar(pestanaPedida(nuevos && nuevos.consulta));
  };
  return limpiar;
}
