// Traduce las respuestas de GET configuracion y GET catalogo en lo que la vista muestra «en vivo»:
// etiquetas sobre las piezas, piezas atenuadas o apagadas y datos para el panel de detalle.
// Lo que viene del servidor se trata siempre como texto: aquí solo se recorta y se le da formato.

const NUMERO = new Intl.NumberFormat('es-MX');
const DINERO = new Intl.NumberFormat('es-MX', { minimumFractionDigits: 2, maximumFractionDigits: 2 });

const LIMITES = [
  ['max_ciclos', 'Ciclos por diagnóstico', (v) => NUMERO.format(v)],
  ['max_llamadas_herramienta', 'Consultas por diagnóstico', (v) => NUMERO.format(v)],
  ['max_tokens_totales', 'Tokens por diagnóstico', (v) => NUMERO.format(v)],
  ['max_segundos', 'Tiempo por diagnóstico', (v) => (v >= 120 ? `${NUMERO.format(v)} s (${NUMERO.format(Math.round(v / 60))} min)` : `${NUMERO.format(v)} s`)],
  ['max_bytes_por_resultado', 'Tamaño de cada resultado', (v) => `${NUMERO.format(v)} bytes`],
  ['max_bytes_evidencia', 'Volumen de evidencia', (v) => `${NUMERO.format(v)} bytes`],
  ['max_usd_por_diagnostico', 'Gasto por diagnóstico', (v) => `${DINERO.format(v)} USD`],
  ['max_usd_mes', 'Gasto por mes', (v) => `${DINERO.format(v)} USD`],
];

const CONECTORES = [
  ['kubernetes', 'con_kubernetes', 'qa_kubernetes'],
  ['bitacoras', 'con_bitacoras', 'qa_bitacoras'],
  ['oracle', 'con_oracle', 'qa_oracle'],
];

function esObjeto(valor) {
  return valor !== null && typeof valor === 'object' && !Array.isArray(valor);
}

// Texto corto y de una sola línea a partir de algo que mandó el servidor.
function texto(valor, maximo) {
  if (typeof valor !== 'string' && typeof valor !== 'number') return '';
  const limpio = String(valor).replace(/\s+/g, ' ').trim();
  const tope = maximo || 60;
  return limpio.length > tope ? `${limpio.slice(0, tope - 1)}…` : limpio;
}

// contexto = { configuracion, catalogo, cargando? }. Cualquiera de los dos primeros puede ser null.
export function estadoEnVivo(contexto) {
  const configuracion = contexto && esObjeto(contexto.configuracion) ? contexto.configuracion : null;
  const catalogo = contexto && esObjeto(contexto.catalogo) ? contexto.catalogo : null;
  const vivo = {
    hayDatos: Boolean(configuracion || catalogo),
    cargando: Boolean(contexto && contexto.cargando),
    modo: 'desconocido', // ninguno | simulado | activo | desconocido
    notaModo: '',
    nota: 'Sin datos en vivo del servicio',
    piezas: {}, // id → { etiqueta, tono, atenuada }
    detalle: {}, // id → { frases: [], filas: [[nombre, valor]], fichas: [] }
    apagadas: [], // ids de las piezas que no se usan en este servicio
  };
  if (vivo.cargando) vivo.nota = 'Consultando el servicio…';
  const detalle = (id) => {
    if (!vivo.detalle[id]) vivo.detalle[id] = { frases: [], filas: [], fichas: [] };
    return vivo.detalle[id];
  };

  if (configuracion) {
    const version = texto(configuracion.version, 20);
    const ambiente = texto(configuracion.ambiente, 20);
    const partes = ['Datos en vivo'];
    if (version) partes.push(`versión ${version}`);
    if (ambiente) partes.push(`ambiente ${ambiente}`);
    vivo.nota = partes.join(' · ');
    if (version || ambiente) {
      detalle('api').frases.push(
        `Este servicio${version ? ` corre la versión ${version}` : ''}${version && ambiente ? ',' : ''}${ambiente ? ` en ambiente ${ambiente}` : ''}.`,
      );
    }

    const proveedor = esObjeto(configuracion.proveedor) ? configuracion.proveedor : null;
    const nombre = proveedor ? texto(proveedor.nombre, 30) : '';
    const modelo = proveedor ? texto(proveedor.modelo, 40) : '';
    if (nombre === 'ninguno') {
      vivo.modo = 'ninguno';
      vivo.notaModo = 'Modo sin IA';
      vivo.apagadas = ['proveedor', 'modelo'];
      const estado = { etiqueta: 'Apagado: modo sin IA', tono: 'apagado', atenuada: 1 };
      vivo.piezas.proveedor = estado;
      vivo.piezas.modelo = estado;
      detalle('proveedor').frases.push('En este servicio no hay proveedor configurado: trabaja en modo sin IA.');
      detalle('modelo').frases.push('En este servicio está apagado: el agente recolecta evidencias sin llamar a ningún modelo.');
    } else if (nombre === 'simulado') {
      vivo.modo = 'simulado';
      vivo.notaModo = 'Demostración · proveedor simulado';
      const estado = { etiqueta: 'Simulado: guion de demostración', tono: 'simulado', atenuada: 0 };
      vivo.piezas.proveedor = estado;
      vivo.piezas.modelo = estado;
      detalle('proveedor').frases.push('En este servicio está activo el adaptador simulado.');
      detalle('modelo').frases.push('En este servicio no hay ningún modelo real: el proveedor simulado sigue un guion de demostración.');
    } else if (nombre) {
      vivo.modo = 'activo';
      vivo.notaModo = modelo ? `IA activa · ${modelo}` : 'IA activa';
      const estado = { etiqueta: modelo ? `Activo: ${modelo}` : 'Activo', tono: 'activo', atenuada: 0 };
      vivo.piezas.proveedor = estado;
      vivo.piezas.modelo = estado;
      detalle('proveedor').frases.push(`Proveedor configurado en este servicio: ${nombre}.`);
      detalle('modelo').frases.push(modelo ? `Modelo configurado en este servicio: ${modelo}.` : 'Hay un modelo configurado en este servicio.');
    }

    const conectores = esObjeto(configuracion.conectores) ? configuracion.conectores : {};
    CONECTORES.forEach(([clave, conector, externo]) => {
      const modo = texto(conectores[clave], 12);
      if (modo !== 'simulado' && modo !== 'real') return;
      const estado = { etiqueta: modo, tono: modo, atenuada: modo === 'simulado' ? 0.5 : 0 };
      vivo.piezas[conector] = estado;
      vivo.piezas[externo] = estado;
      detalle(conector).frases.push(
        modo === 'simulado' ? 'En este servicio el conector es simulado: no toca QA.' : 'En este servicio el conector es real.',
      );
      detalle(externo).frases.push(
        modo === 'simulado' ? 'En este servicio lo sustituye un conector simulado.' : 'En este servicio se consulta con el conector real.',
      );
    });

    const limites = esObjeto(configuracion.limites) ? configuracion.limites : null;
    if (limites) {
      const filas = detalle('presupuesto').filas;
      LIMITES.forEach(([clave, nombreLimite, formato]) => {
        const valor = limites[clave];
        if (typeof valor === 'number' && Number.isFinite(valor)) filas.push([nombreLimite, formato(valor)]);
      });
    }

    if (Array.isArray(configuracion.herramientas)) {
      const nombres = configuracion.herramientas
        .map((h) => (esObjeto(h) ? texto(h.nombre, 48) : ''))
        .filter(Boolean)
        .slice(0, 12);
      if (nombres.length) {
        const d = detalle('herramientas');
        d.frases.push(nombres.length === 1 ? 'Herramienta registrada en este servicio:' : `Herramientas registradas en este servicio (${nombres.length}):`);
        d.fichas = nombres;
      }
    }
  }

  if (catalogo && Array.isArray(catalogo.apps)) {
    const nombres = catalogo.apps.map((app) => (esObjeto(app) ? texto(app.nombre, 48) : '')).filter(Boolean);
    const d = detalle('catalogo');
    const total = catalogo.apps.length;
    d.frases.push(total === 1 ? 'Hay 1 aplicación en el catálogo de este servicio:' : `Hay ${NUMERO.format(total)} aplicaciones en el catálogo de este servicio${total ? ':' : '.'}`);
    d.fichas = nombres.slice(0, 6);
    if (nombres.length > 6) d.resto = `y ${NUMERO.format(nombres.length - 6)} más`;
    if (!configuracion) vivo.nota = 'Datos en vivo del servicio';
  } else if (configuracion && typeof configuracion.apps === 'number' && Number.isFinite(configuracion.apps)) {
    const total = configuracion.apps;
    detalle('catalogo').frases.push(total === 1 ? 'Hay 1 aplicación en el catálogo de este servicio.' : `Hay ${NUMERO.format(total)} aplicaciones en el catálogo de este servicio.`);
  }

  return vivo;
}
