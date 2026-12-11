/**
 * Diagramas de la sección «Stack técnico», dibujados como SVG con nodos (sin HTML en texto).
 *
 * Todo sale de datos.js o del catálogo en vivo. Los colores y los trazos viven en css/stack.css (clases «dg-»).
 */

import { TIPOS_DE_APP, estadoDe } from '../../formato.js';
import { PARTICIPANTES, RELACIONES, SECUENCIA, TABLAS, TRANSICIONES } from './datos.js';
import { flecha, lienzo, nodo } from './svg.js';

/* ------------------------------------------------------------------ Piezas comunes */

/** Parte un texto en renglones de a lo más «maximo» caracteres, sin cortar palabras. */
export function envolver(cadena, maximo) {
  const palabras = String(cadena).split(/\s+/).filter(Boolean);
  const renglones = [];
  let actual = '';
  for (const palabra of palabras) {
    const candidato = actual ? `${actual} ${palabra}` : palabra;
    if (candidato.length > maximo && actual) {
      renglones.push(actual);
      actual = palabra;
    } else {
      actual = candidato;
    }
  }
  if (actual) renglones.push(actual);
  return renglones;
}

function truncar(cadena, maximo) {
  const texto = String(cadena);
  return texto.length > maximo ? `${texto.slice(0, maximo - 1)}…` : texto;
}

function renglon(x, y, cadena, clase, ancla = 'middle') {
  return nodo('text', { x, y, 'text-anchor': ancla, 'dominant-baseline': 'central', class: clase }, cadena);
}

/** Texto suelto sobre una línea o una flecha, con un halo del color del fondo para que se lea. */
function etiqueta(x, y, cadena, ancla = 'middle') {
  return renglon(x, y, cadena, 'dg-texto dg-texto--chico dg-halo', ancla);
}

/**
 * Caja con texto. opciones: { tono, titulo (texto o lista), lineas, mono, alinear: 'centro' | 'izquierda', radio }
 * tono: neutro | acento | acento2 | ok | alerta | error | curso | info
 */
function caja(x, y, ancho, alto, opciones = {}) {
  const { tono = 'neutro', titulo, lineas = [], mono = false, alinear = 'centro', radio = 8 } = opciones;
  const grupo = nodo('g', null, nodo('rect', { x, y, width: ancho, height: alto, rx: radio, class: `dg-caja dg-tono-${tono}` }));
  const filas = [];
  if (titulo) {
    for (const parte of Array.isArray(titulo) ? titulo : [titulo]) {
      filas.push({ t: parte, clase: ['dg-texto', 'dg-texto--titulo', mono && 'dg-texto--mono'].filter(Boolean).join(' ') });
    }
  }
  for (const linea of lineas) filas.push({ t: linea, clase: 'dg-texto dg-texto--suave dg-texto--chico' });
  const interlineado = 14.5;
  const centrado = alinear === 'centro';
  const xTexto = centrado ? x + ancho / 2 : x + 10;
  let yTexto = y + (alto - filas.length * interlineado) / 2 + interlineado / 2;
  for (const fila of filas) {
    grupo.appendChild(renglon(xTexto, yTexto, fila.t, fila.clase, centrado ? 'middle' : 'start'));
    yTexto += interlineado;
  }
  return grupo;
}

/** Recuadro de agrupación con su rótulo arriba a la izquierda. */
function marco(x, y, ancho, alto, rotulo, tono = 'neutro') {
  return nodo(
    'g',
    null,
    nodo('rect', { x, y, width: ancho, height: alto, rx: 12, class: `dg-marco dg-marco--${tono}` }),
    renglon(x + 14, y + 16, rotulo, 'dg-texto dg-texto--suave dg-texto--rotulo', 'start'),
  );
}

/* ------------------------------------------------------------------ Despliegue */

export function diagramaDespliegue() {
  return lienzo({
    ancho: 1200,
    alto: 760,
    titulo: 'Diagrama de despliegue del agente',
    descripcion:
      'Quien consume la API entra por un Service al pod del agente, en su propio namespace del clúster de QA. El pod lee ' +
      'la API de Kubernetes, que a su vez lee los namespaces de las aplicaciones con permisos de solo lectura. Fuera del clúster ' +
      'están Oracle, el servidor de bitácoras, la base propia y el proxy hacia el proveedor de IA.',
    hijos: (c) => [
      caja(20, 205, 160, 80, { tono: 'neutro', titulo: 'Quien consume la API', lineas: ['otro namespace', 'autorizado'] }),
      flecha('M180,245 H255', c),
      etiqueta(217, 232, 'HTTP'),

      marco(215, 20, 750, 726, 'Clúster de Kubernetes de QA'),
      marco(235, 52, 710, 428, 'Namespace agente-diagnostico', 'acento'),
      caja(255, 205, 120, 80, { tono: 'acento', titulo: 'Service', lineas: ['agente-diagnostico', 'puerto 80 → 8000'] }),
      flecha('M375,245 H415', c),

      marco(395, 84, 535, 382, 'Pod · 1 réplica · ServiceAccount agente-diagnostico', 'acento2'),
      caja(415, 118, 250, 178, {
        tono: 'acento',
        titulo: 'Contenedor «agente»',
        lineas: ['Uvicorn + FastAPI · puerto 8000', 'Usuario 10001 · sin privilegios', 'Sistema de archivos de solo lectura', 'Sin capacidades de Linux', 'CPU 100m a 1 · memoria 256Mi a 1Gi', 'Probes: GET /salud'],
      }),
      caja(685, 118, 230, 80, { tono: 'neutro', titulo: 'Configuración', lineas: ['ConfigMap agente-diagnostico-config', 'variables AGENTE_* no sensibles'] }),
      caja(685, 214, 230, 82, { tono: 'alerta', titulo: 'Secretos', lineas: ['Secret agente-diagnostico-secretos', 'cuentas y claves, fuera del repositorio'] }),
      renglon(415, 320, 'Volúmenes montados', 'dg-texto dg-texto--suave dg-texto--rotulo', 'start'),
      caja(415, 334, 114, 110, { tono: 'neutro', titulo: '/config', mono: true, lineas: ['ConfigMap', 'catálogo', 'solo lectura'] }),
      caja(542, 334, 114, 110, { tono: 'neutro', titulo: '/repos', mono: true, lineas: ['PVC', 'código de apps', 'solo lectura'] }),
      caja(669, 334, 114, 110, { tono: 'neutro', titulo: '/config-ssh', mono: true, lineas: ['ConfigMap', 'llave SSH pública', 'opcional'] }),
      caja(796, 334, 114, 110, { tono: 'neutro', titulo: '/tmp', mono: true, lineas: ['emptyDir', 'temporales'] }),

      marco(235, 500, 710, 232, 'Plano de control y aplicaciones'),
      caja(300, 548, 200, 92, { tono: 'acento2', titulo: 'API de Kubernetes', lineas: ['puerto 443', 'get, list y watch'] }),
      caja(565, 548, 360, 165, {
        tono: 'ok',
        titulo: 'Namespaces de las aplicaciones',
        lineas: ['Un Role y un RoleBinding de solo lectura por app', 'pods, pods/log y events: get, list y watch', 'ConfigMaps nombrados en el catálogo: get', 'Sin exec, sin secrets y sin escritura'],
      }),
      flecha('M440,466 V548', c),
      etiqueta(450, 508, 'lectura por :443', 'start'),
      flecha('M500,594 H565', c, { suave: true }),
      etiqueta(532, 582, 'RBAC'),

      renglon(1090, 40, 'Fuera del clúster', 'dg-texto dg-texto--suave dg-texto--rotulo'),
      caja(1000, 62, 180, 70, { tono: 'neutro', titulo: 'Oracle de QA', lineas: ['solo metadatos de tablas'] }),
      flecha('M930,97 H1000', c),
      etiqueta(972, 85, ':1521'),
      caja(1000, 167, 180, 70, { tono: 'neutro', titulo: 'Servidor de bitácoras', lineas: ['SFTP de solo lectura'] }),
      flecha('M930,202 H1000', c),
      etiqueta(972, 190, ':22'),
      caja(1000, 272, 180, 70, { tono: 'neutro', titulo: 'Base propia', lineas: ['PostgreSQL (SQLite en local)'] }),
      flecha('M930,307 H1000', c),
      etiqueta(972, 295, ':5432'),
      caja(1000, 377, 180, 70, { tono: 'neutro', titulo: 'Proxy institucional', lineas: ['única salida a internet'] }),
      flecha('M930,412 H1000', c),
      etiqueta(972, 400, ':3128'),
      caja(1000, 505, 180, 70, { tono: 'alerta', titulo: 'Proveedor de IA externo', lineas: ['solo fragmentos depurados'] }),
      flecha('M1090,447 V505', c),
      etiqueta(1100, 476, 'HTTPS', 'start'),
      caja(1000, 610, 180, 100, { tono: 'alerta', titulo: 'NetworkPolicy', lineas: ['Se niega todo y se abre', 'solo lo dibujado: entrada', ':8000 y DNS :53'] }),
    ],
  });
}

/* ------------------------------------------------------------------ Secuencia */

const TONO_DE_PARTICIPANTE = {
  persona: 'neutro',
  ui: 'acento2',
  api: 'acento2',
  motor: 'acento',
  registro: 'acento',
  conectores: 'ok',
  qa: 'neutro',
  ia: 'alerta',
  bd: 'acento2',
};

export function diagramaSecuencia() {
  const separacion = 150;
  const margen = 80;
  const arriba = 16;
  const altoCabecera = 62;
  const xs = {};
  PARTICIPANTES.forEach((p, i) => {
    xs[p.id] = margen + i * separacion;
  });
  const ancho = margen * 2 + (PARTICIPANTES.length - 1) * separacion;

  const lineasDe = (t) => (Array.isArray(t) ? t : [t]);
  const mensajes = [];
  const marcos = [];
  const abiertos = [];
  let y = arriba + altoCabecera + 12;
  let numero = 0;

  for (const paso of SECUENCIA) {
    if (paso.t === 'inicio') {
      abiertos.push({ ...paso, y0: y + 4, nivel: abiertos.length, sinos: [] });
      y += 30;
    } else if (paso.t === 'sino') {
      abiertos[abiertos.length - 1].sinos.push({ y: y + 6, condicion: paso.condicion });
      y += 30;
    } else if (paso.t === 'fin') {
      const abierto = abiertos.pop();
      marcos.push({ ...abierto, y1: y + 8 });
      y += 16;
    } else if (paso.t === 'a') {
      numero += 1;
      const lineas = lineasDe(paso.texto);
      const alto = 24 + 13 * lineas.length;
      mensajes.push({ ...paso, numero, lineas, cy: y + alto / 2 });
      y += alto;
    } else {
      numero += 1;
      const lineas = lineasDe(paso.texto);
      y += 22 + 13 * lineas.length;
      mensajes.push({ ...paso, numero, lineas, cy: y - 8 });
    }
  }
  const alto = y + 20;

  return lienzo({
    ancho,
    alto,
    titulo: 'Diagrama de secuencia de un diagnóstico',
    descripcion:
      'De la persona que registra una incidencia en la interfaz, pasando por la API y el motor, a la recolección de evidencias ' +
      'por el registro de herramientas y los conectores de solo lectura, el ciclo con el proveedor de IA, la verificación de ' +
      'la entrega y la revisión final. La lista numerada de abajo describe cada paso.',
    hijos: (c) => {
      const capas = [];
      for (const participante of PARTICIPANTES) {
        capas.push(nodo('line', { x1: xs[participante.id], y1: arriba + altoCabecera, x2: xs[participante.id], y2: alto - 10, class: 'dg-linea-vida' }));
      }
      for (const m of marcos) {
        const x0 = xs[m.desde] - 62 + m.nivel * 8;
        const x1 = xs[m.hasta] + 62 - m.nivel * 8;
        const anchoTab = 18 + m.etiqueta.length * 6.6;
        capas.push(nodo('rect', { x: x0, y: m.y0, width: x1 - x0, height: m.y1 - m.y0, rx: 6, class: 'dg-fragmento' }));
        capas.push(nodo('path', { d: `M${x0},${m.y0} h${anchoTab} v14 l-6,6 h${-(anchoTab - 6)} z`, class: 'dg-fragmento-tab' }));
        capas.push(renglon(x0 + 8, m.y0 + 10, `${m.tipo} · ${m.etiqueta}`, 'dg-texto dg-texto--chico dg-texto--titulo', 'start'));
        capas.push(renglon(x0 + anchoTab + 8, m.y0 + 10, `[${m.condicion}]`, 'dg-texto dg-texto--chico dg-texto--suave', 'start'));
        for (const sino of m.sinos) {
          capas.push(nodo('line', { x1: x0, y1: sino.y, x2: x1, y2: sino.y, class: 'dg-fragmento-division' }));
          capas.push(renglon(x0 + 10, sino.y + 12, `[${sino.condicion}]`, 'dg-texto dg-texto--chico dg-texto--suave', 'start'));
        }
      }
      for (const m of mensajes) {
        const marca = `${m.numero}. `;
        if (m.t === 'a') {
          const x = xs[m.en];
          capas.push(flecha(`M${x},${m.cy - 9} H${x + 34} V${m.cy + 9} H${x + 3}`, c));
          m.lineas.forEach((linea, i) => {
            capas.push(renglon(x + 42, m.cy + (i - (m.lineas.length - 1) / 2) * 13, i === 0 ? marca + linea : linea, 'dg-texto dg-texto--chico dg-halo', 'start'));
          });
          continue;
        }
        const desde = xs[m.de];
        const hacia = xs[m.a];
        capas.push(flecha(`M${desde},${m.cy} H${hacia}`, c, { punteada: m.t === 'r', suave: Boolean(m.asinc) }));
        m.lineas.forEach((linea, i) => {
          const desdeAbajo = m.lineas.length - 1 - i;
          capas.push(etiqueta((desde + hacia) / 2, m.cy - 7 - desdeAbajo * 13, i === 0 ? marca + linea : linea));
        });
      }
      for (const participante of PARTICIPANTES) {
        capas.push(
          caja(xs[participante.id] - 64, arriba, 128, altoCabecera, {
            tono: TONO_DE_PARTICIPANTE[participante.id] || 'neutro',
            titulo: envolver(participante.nombre, 16),
            lineas: envolver(participante.detalle, 22),
          }),
        );
      }
      return capas;
    },
  });
}

/** La misma secuencia como lista numerada, para quien lee sin ver el dibujo. */
export function pasosDeLaSecuencia() {
  const pasos = [];
  const nombre = Object.fromEntries(PARTICIPANTES.map((p) => [p.id, p.nombre]));
  for (const paso of SECUENCIA) {
    if (paso.t === 'm' || paso.t === 'r') {
      const texto = Array.isArray(paso.texto) ? paso.texto.join(' ') : paso.texto;
      pasos.push({ de: nombre[paso.de], a: nombre[paso.a], texto, respuesta: paso.t === 'r' });
    } else if (paso.t === 'a') {
      const texto = Array.isArray(paso.texto) ? paso.texto.join(' ') : paso.texto;
      pasos.push({ de: nombre[paso.en], a: nombre[paso.en], texto, respuesta: false });
    }
  }
  return pasos;
}

/* ------------------------------------------------------------------ Entidad-relación */

const MARCAS_DE_COLUMNA = { pk: 'PK', idx: 'IDX', uq: 'UQ', ref: 'FK', nulo: 'NULL' };
const ALTO_FILA = 19;
const ALTO_CABECERA = 28;
const ANCHO_TABLA = 320;

function altoDeTabla(tabla) {
  return ALTO_CABECERA + tabla.columnas.length * ALTO_FILA + 6;
}

function dibujarTabla(tabla, x, y, principal) {
  const alto = altoDeTabla(tabla);
  const grupo = nodo('g', null);
  grupo.appendChild(nodo('rect', { x, y, width: ANCHO_TABLA, height: alto, rx: 8, class: ['dg-er', principal && 'dg-er--principal'].filter(Boolean).join(' ') }));
  grupo.appendChild(nodo('path', { d: `M${x},${y + ALTO_CABECERA} V${y + 8} a8,8 0 0 1 8,-8 H${x + ANCHO_TABLA - 8} a8,8 0 0 1 8,8 V${y + ALTO_CABECERA} z`, class: 'dg-er-cabecera' }));
  grupo.appendChild(renglon(x + 12, y + ALTO_CABECERA / 2, tabla.nombre, 'dg-texto dg-texto--titulo dg-texto--mono', 'start'));
  tabla.columnas.forEach((columna, i) => {
    const arribaDeFila = y + ALTO_CABECERA + i * ALTO_FILA;
    const centro = arribaDeFila + ALTO_FILA / 2;
    if (columna.f.includes('ref') || columna.f.includes('pk')) {
      grupo.appendChild(nodo('rect', { x: x + 1, y: arribaDeFila, width: ANCHO_TABLA - 2, height: ALTO_FILA, class: columna.f.includes('pk') ? 'dg-er-fila dg-er-fila--pk' : 'dg-er-fila dg-er-fila--fk' }));
    }
    if (i > 0) grupo.appendChild(nodo('line', { x1: x, y1: arribaDeFila, x2: x + ANCHO_TABLA, y2: arribaDeFila, class: 'dg-er-linea' }));
    grupo.appendChild(renglon(x + 12, centro, columna.n, 'dg-texto dg-texto--mono dg-texto--columna', 'start'));
    grupo.appendChild(renglon(x + 178, centro, columna.t, 'dg-texto dg-texto--suave dg-texto--chico', 'start'));
    const marcas = columna.f.map((f) => MARCAS_DE_COLUMNA[f]).filter(Boolean);
    if (marcas.length) grupo.appendChild(renglon(x + ANCHO_TABLA - 10, centro, marcas.join(' '), 'dg-texto dg-texto--chico dg-texto--marca', 'end'));
  });
  return { grupo, alto };
}

function filaDe(tabla, y, predicado) {
  const indice = tabla.columnas.findIndex(predicado);
  return y + ALTO_CABECERA + Math.max(indice, 0) * ALTO_FILA + ALTO_FILA / 2;
}

export function diagramaEntidadRelacion() {
  const tabla = Object.fromEntries(TABLAS.map((t) => [t.nombre, t]));
  const posiciones = {
    agente_evidencias: { x: 20, y: 20 },
    agente_auditoria: { x: 20, y: 303 },
    agente_incidencias: { x: 420, y: 180 },
    agente_consumo: { x: 820, y: 20 },
    agente_diagnosticos: { x: 820, y: 284 },
    agente_retroalimentacion: { x: 820, y: 415 },
  };
  const ancho = 1160;
  const alto = 590;
  const central = tabla.agente_incidencias;
  const centro = posiciones.agente_incidencias;
  const yCentral = filaDe(central, centro.y, (c) => c.f.includes('pk'));

  return lienzo({
    ancho,
    alto,
    titulo: 'Diagrama entidad-relación de la base propia del agente',
    descripcion:
      'Seis tablas con prefijo agente_. La tabla de incidencias es el centro: evidencias, auditoría, consumo, diagnósticos ' +
      'y retroalimentación se relacionan con ella por el campo incidencia_id. Cada incidencia tiene muchas evidencias, ' +
      'muchas filas de auditoría y de consumo, un diagnóstico y muchas opiniones.',
    hijos: (c) => {
      const capas = [];
      const lado = (nombre) => (posiciones[nombre].x < centro.x ? 'izquierda' : 'derecha');
      const busIzquierda = centro.x - 40;
      const busDerecha = centro.x + ANCHO_TABLA + 40;
      const llegadas = { izquierda: [], derecha: [] };
      for (const relacion of RELACIONES) {
        const hija = tabla[relacion.hija];
        const posicion = posiciones[relacion.hija];
        const yHija = filaDe(hija, posicion.y, (col) => col.f.includes('ref'));
        const lateral = lado(relacion.hija);
        llegadas[lateral].push(yHija);
        const xBorde = lateral === 'izquierda' ? posicion.x + ANCHO_TABLA : posicion.x;
        const xBus = lateral === 'izquierda' ? busIzquierda : busDerecha;
        capas.push(flecha(`M${xBus},${yCentral} V${yHija} H${xBorde}`, c, { punteada: true, suave: true, sinPunta: true }));
        capas.push(etiqueta(lateral === 'izquierda' ? xBorde + 12 : xBorde - 12, yHija - 9, relacion.cardinalidad));
      }
      for (const lateral of ['izquierda', 'derecha']) {
        const xBorde = lateral === 'izquierda' ? centro.x : centro.x + ANCHO_TABLA;
        const xBus = lateral === 'izquierda' ? busIzquierda : busDerecha;
        capas.push(flecha(`M${xBorde},${yCentral} H${xBus}`, c, { punteada: true, suave: true, sinPunta: true }));
        capas.push(etiqueta(lateral === 'izquierda' ? xBorde - 12 : xBorde + 12, yCentral - 9, '1'));
      }
      for (const t of TABLAS) {
        const { x, y } = posiciones[t.nombre];
        capas.push(dibujarTabla(t, x, y, t.nombre === 'agente_incidencias').grupo);
      }
      return capas;
    },
  });
}

/* ------------------------------------------------------------------ Flujo: etapas */

export function diagramaEtapas() {
  const ancho = 1210;
  const alto = 392;
  const w = 170;
  const h = 84;
  const paso = 200;
  const x0 = 20;
  const y0 = 62;
  const etapas = [
    { titulo: '1 · Registro', lineas: ['POST /incidencias', 'valida la app (422)'], tono: 'acento2' },
    { titulo: '2 · Recolección inicial', lineas: ['hasta 5 consultas fijas', 'sin modelo'], tono: 'acento' },
    { titulo: '3 · Decisión de modo', lineas: ['¿hay proveedor de IA?', '¿queda presupuesto?'], tono: 'acento' },
    { titulo: '4 · Ciclo con el modelo', lineas: ['instrucciones fijas', 'y evidencias'], tono: 'alerta' },
    { titulo: '6 · Verificación', lineas: ['formato y evidencias', 'citadas que existen'], tono: 'acento' },
    { titulo: '7 · Resultado', lineas: ['estado final', 'consulta y opinión'], tono: 'ok' },
  ];
  const xDe = (i) => x0 + i * paso;
  const centroDe = (i) => xDe(i) + w / 2;

  return lienzo({
    ancho,
    alto,
    titulo: 'Flujo de un diagnóstico por etapas',
    descripcion:
      'Seis etapas en fila con el registro de herramientas debajo: registro, recolección inicial, decisión de modo, ciclo con el modelo, verificación y resultado. ' +
      'La recolección inicial y el ciclo con el modelo leen siempre a través del registro de herramientas, que consulta los ' +
      'conectores de solo lectura y guarda evidencias y auditoría. Sin proveedor de IA el flujo salta de la decisión de modo al resultado.',
    hijos: (c) => [
      ...etapas.map((e, i) => caja(xDe(i), y0, w, h, { tono: e.tono, titulo: e.titulo, lineas: e.lineas })),
      ...etapas.slice(0, -1).map((_, i) => flecha(`M${xDe(i) + w},${y0 + h / 2} H${xDe(i + 1)}`, c)),

      flecha(`M${centroDe(2)},${y0} V28 H${centroDe(5)} V${y0}`, c, { punteada: true }),
      etiqueta((centroDe(2) + centroDe(5)) / 2, 20, 'sin proveedor de IA: termina con estado evidencias_recolectadas'),

      caja(xDe(1), 204, 3 * paso - 30, 56, { tono: 'acento', titulo: '5 · Registro de herramientas', lineas: ['ámbito · argumentos · depuración · reducción · auditoría'] }),
      flecha(`M${centroDe(1)},${y0 + h} V204`, c),
      etiqueta(centroDe(1) + 10, 176, 'recolección inicial', 'start'),
      flecha(`M${centroDe(3)},${y0 + h} V204`, c, { inicio: true }),
      etiqueta(centroDe(3) - 10, 176, 'llamadas del modelo', 'end'),
      flecha(`M${centroDe(4)},${y0 + h} V152 H${centroDe(3) + 56} V${y0 + h}`, c, { punteada: true }),
      etiqueta((centroDe(4) + centroDe(3) + 56) / 2 + 6, 138 + 24, 'si falla, una oportunidad de corregir'),

      caja(xDe(1), 306, 270, 64, { tono: 'ok', titulo: 'Conectores de solo lectura', lineas: ['Kubernetes, Oracle, bitácoras y código'] }),
      flecha(`M${xDe(1) + 135},260 V306`, c),
      caja(xDe(1) + 300, 306, 270, 64, { tono: 'acento2', titulo: 'Base propia', lineas: ['evidencias EV-0001 y auditoría'] }),
      flecha(`M${xDe(1) + 435},260 V306`, c),
    ],
  });
}

/* ------------------------------------------------------------------ Flujo: estados */

export function diagramaEstados() {
  const ancho = 1160;
  const filaAlto = 82;
  const arriba = 40;
  const alto = arriba + TRANSICIONES.length * filaAlto + 16;
  const centrosY = TRANSICIONES.map((_, i) => arriba + filaAlto / 2 + i * filaAlto);
  const yOrigen = (centrosY[0] + centrosY[centrosY.length - 1]) / 2;
  const pastilla = (clave, x, cy, w) => {
    const datos = estadoDe(clave);
    return caja(x, cy - 23, w, 46, { tono: datos.tono, titulo: datos.texto, lineas: [clave] });
  };

  return lienzo({
    ancho,
    alto,
    titulo: 'Diagrama de estados de una incidencia',
    descripcion:
      'Una incidencia nace recibida y pasa a en proceso cuando empieza el diagnóstico. De ahí termina en uno de seis estados finales: ' +
      'evidencias recolectadas, diagnosticada, sin diagnóstico, límite alcanzado, rechazada o error.',
    hijos: (c) => {
      const capas = [
        pastilla('recibida', 20, yOrigen, 160),
        pastilla('en_proceso', 300, yOrigen, 160),
        flecha(`M180,${yOrigen} H300`, c),
        etiqueta(240, yOrigen - 20, 'diagnosticar(id)'),
        etiqueta(240, yOrigen + 20, 'en segundo plano'),
        nodo('path', { d: `M460,${yOrigen} H520 M520,${centrosY[0]} V${centrosY[centrosY.length - 1]}`, class: 'dg-flecha' }),
      ];
      TRANSICIONES.forEach((t, i) => {
        capas.push(flecha(`M520,${centrosY[i]} H580`, c));
        capas.push(pastilla(t.a, 580, centrosY[i], 260));
        t.cuando.forEach((linea, j) => {
          capas.push(renglon(860, centrosY[i] + (j - (t.cuando.length - 1) / 2) * 14, linea, 'dg-texto dg-texto--chico', 'start'));
        });
      });
      return capas;
    },
  });
}

/* ------------------------------------------------------------------ Aplicaciones del catálogo */

const COLUMNA_POR_TIPO = { frontend: 0, backend: 1, otro: 2 };
const TONO_POR_TIPO = { frontend: 'acento2', backend: 'acento', otro: 'neutro' };

/**
 * Las aplicaciones del catálogo y cuáles incluye cada una en su ámbito (campo «relacionadas»).
 * apps: la lista de GET /catalogo. Devuelve null si no hay nada que dibujar.
 */
export function diagramaDeAplicaciones(apps) {
  const lista = Array.isArray(apps) ? apps.filter((a) => a && typeof a.nombre === 'string') : [];
  if (!lista.length) return null;

  const anchoNodo = 230;
  const altoNodo = 56;
  const separacionX = 150;
  const separacionY = 28;
  const margen = 24;
  const tipoDe = (app) => (app.tipo in COLUMNA_POR_TIPO ? app.tipo : 'otro');
  const usadas = [...new Set(lista.map(tipoDe))].sort((a, b) => COLUMNA_POR_TIPO[a] - COLUMNA_POR_TIPO[b]);
  const posiciones = new Map();
  const contadores = Object.fromEntries(usadas.map((t) => [t, 0]));
  for (const app of lista) {
    const tipo = tipoDe(app);
    const columna = usadas.indexOf(tipo);
    posiciones.set(app.nombre, {
      app,
      tipo,
      columna,
      x: margen + columna * (anchoNodo + separacionX),
      y: margen + 22 + contadores[tipo] * (altoNodo + separacionY),
    });
    contadores[tipo] += 1;
  }
  const filas = Math.max(...Object.values(contadores));
  const ancho = margen * 2 + usadas.length * anchoNodo + (usadas.length - 1) * separacionX;
  const alto = margen + 22 + filas * (altoNodo + separacionY) - separacionY + margen;

  return lienzo({
    ancho,
    alto,
    titulo: 'Aplicaciones del catálogo y su ámbito',
    descripcion:
      'Cada recuadro es una aplicación del catálogo, agrupada por tipo. Una flecha de A a B significa que B está en el ámbito ' +
      'de las incidencias de A, porque A la declara como relacionada.',
    hijos: (c) => {
      const capas = [];
      usadas.forEach((tipo, i) => {
        capas.push(renglon(margen + i * (anchoNodo + separacionX) + anchoNodo / 2, margen - 2, TIPOS_DE_APP[tipo] || tipo, 'dg-texto dg-texto--suave dg-texto--rotulo'));
      });
      for (const origen of posiciones.values()) {
        for (const nombre of Array.isArray(origen.app.relacionadas) ? origen.app.relacionadas : []) {
          const destino = posiciones.get(nombre);
          if (!destino) continue;
          const yo = origen.y + altoNodo / 2;
          const yd = destino.y + altoNodo / 2;
          if (destino.columna === origen.columna) {
            const xr = origen.x + anchoNodo;
            capas.push(flecha(`M${xr},${yo} C${xr + 70},${yo} ${xr + 70},${yd} ${xr},${yd}`, c));
          } else if (destino.columna > origen.columna) {
            const xs = origen.x + anchoNodo;
            capas.push(flecha(`M${xs},${yo} C${xs + 70},${yo} ${destino.x - 70},${yd} ${destino.x},${yd}`, c));
          } else {
            capas.push(flecha(`M${origen.x},${yo} C${origen.x - 70},${yo} ${destino.x + anchoNodo + 70},${yd} ${destino.x + anchoNodo},${yd}`, c));
          }
        }
      }
      for (const lugar of posiciones.values()) {
        capas.push(caja(lugar.x, lugar.y, anchoNodo, altoNodo, { tono: TONO_POR_TIPO[lugar.tipo], titulo: truncar(lugar.app.nombre, 30), mono: true, lineas: [TIPOS_DE_APP[lugar.tipo] || lugar.tipo] }));
      }
      return capas;
    },
  });
}
