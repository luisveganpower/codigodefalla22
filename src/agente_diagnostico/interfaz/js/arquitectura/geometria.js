// Convierte los datos (piezas, capas, conexiones) en geometría del mundo: cajas alineadas a los ejes y curvas.
// No toca el DOM ni la cámara. Todo vive en arreglos fijos que se recalculan sin reservar memoria.

import { PIEZAS, CONEXIONES, CAPAS, PILA, FRONTERA } from './datos.js';
import { bezier, limitar } from './mate.js';

export const SEGMENTOS = 18; // tramos rectos con los que se dibuja cada curva
export const PUNTOS_POR_CURVA = SEGMENTOS + 1;
export const ELEVACION = 12; // cuánto sube una pieza resaltada

export const TIPO_PLATAFORMA = 0; // una capa de la pila
export const TIPO_BASE = 1; // plataforma pequeña de lo que va a un lado
export const TIPO_PIEZA = 2;
export const TIPO_MEMBRANA = 3; // el piso de la frontera del agente, entre los conectores y QA

const GROSOR_BASE = 10;
const MARGEN_BASE = 14;
const CARAS = { 'x+': 0, 'x-': 1, 'y+': 2, 'y-': 3, 'z+': 4, 'z-': 5 };
const NORMAL_X = [1, -1, 0, 0, 0, 0];
const NORMAL_Y = [0, 0, 1, -1, 0, 0];
const NORMAL_Z = [0, 0, 0, 0, 1, -1];

function indiceDe(id) {
  for (let i = 0; i < PIEZAS.length; i += 1) if (PIEZAS[i].id === id) return i;
  throw new Error(`La conexión nombra una pieza que no existe: ${id}`);
}

// Agrupa las piezas que van a un lado según su «base»: cada grupo comparte una plataforma pequeña.
function armarBases() {
  const bases = [];
  PIEZAS.forEach((pieza) => {
    if (!pieza.base) return;
    let base = bases.find((b) => b.id === pieza.base);
    if (!base) {
      base = { id: pieza.base, nivel: pieza.nivel, minX: Infinity, maxX: -Infinity, minZ: Infinity, maxZ: -Infinity };
      bases.push(base);
    }
    base.minX = Math.min(base.minX, pieza.x - pieza.ancho / 2 - MARGEN_BASE);
    base.maxX = Math.max(base.maxX, pieza.x + pieza.ancho / 2 + MARGEN_BASE);
    base.minZ = Math.min(base.minZ, pieza.z - pieza.fondo / 2 - MARGEN_BASE);
    base.maxZ = Math.max(base.maxZ, pieza.z + pieza.fondo / 2 + MARGEN_BASE);
  });
  return bases;
}

// Por qué cara sale la línea de una pieza hacia otra, cuando los datos no lo dicen.
function carasAutomaticas(origen, destino) {
  const baja = destino.nivel - origen.nivel;
  if (Math.abs(baja) >= 0.5) return baja > 0 ? [CARAS['y-'], CARAS['y+']] : [CARAS['y+'], CARAS['y-']];
  const huecoX = Math.abs(destino.x - origen.x) - (origen.ancho + destino.ancho) / 2;
  const huecoZ = Math.abs(destino.z - origen.z) - (origen.fondo + destino.fondo) / 2;
  if (huecoX >= huecoZ) return destino.x > origen.x ? [CARAS['x+'], CARAS['x-']] : [CARAS['x-'], CARAS['x+']];
  return destino.z > origen.z ? [CARAS['z+'], CARAS['z-']] : [CARAS['z-'], CARAS['z+']];
}

export function crearGeometria() {
  const capasPila = CAPAS.filter((capa) => capa.numero > 0);
  const bases = armarBases();
  const nPiezas = PIEZAS.length;
  const nCapas = capasPila.length;
  const nBases = bases.length;
  const cajaMembrana = nCapas + nBases;
  const primeraPieza = cajaMembrana + 1;
  const nCajas = primeraPieza + nPiezas;

  const tipo = new Uint8Array(nCajas);
  const ref = new Int16Array(nCajas); // índice de la capa, la base o la pieza a la que pertenece la caja
  const limites = new Float32Array(nCajas * 6);
  const apoyo = new Float32Array(nPiezas); // altura de la superficie donde se apoya cada pieza

  for (let c = 0; c < nCapas; c += 1) { tipo[c] = TIPO_PLATAFORMA; ref[c] = c; }
  for (let b = 0; b < nBases; b += 1) { tipo[nCapas + b] = TIPO_BASE; ref[nCapas + b] = b; }
  tipo[cajaMembrana] = TIPO_MEMBRANA;
  for (let i = 0; i < nPiezas; i += 1) { tipo[primeraPieza + i] = TIPO_PIEZA; ref[primeraPieza + i] = i; }

  const nConexiones = CONEXIONES.length;
  const de = new Int16Array(nConexiones);
  const a = new Int16Array(nConexiones);
  const caraDe = new Uint8Array(nConexiones);
  const caraA = new Uint8Array(nConexiones);
  const doble = new Uint8Array(nConexiones);
  const enFrontera = new Uint8Array(nConexiones);
  const curvas = new Float32Array(nConexiones * PUNTOS_POR_CURVA * 3);
  const largos = new Float32Array(nConexiones);
  const vecinas = PIEZAS.map(() => []);
  const conexionesDe = PIEZAS.map(() => []);

  CONEXIONES.forEach((conexion, c) => {
    de[c] = indiceDe(conexion.de);
    a[c] = indiceDe(conexion.a);
    const caras = carasAutomaticas(PIEZAS[de[c]], PIEZAS[a[c]]);
    caraDe[c] = conexion.salida ? CARAS[conexion.salida] : caras[0];
    caraA[c] = conexion.llegada ? CARAS[conexion.llegada] : caras[1];
    doble[c] = conexion.doble ? 1 : 0;
    enFrontera[c] = conexion.frontera ? 1 : 0;
    vecinas[de[c]].push(a[c]);
    vecinas[a[c]].push(de[c]);
    conexionesDe[de[c]].push(c);
    conexionesDe[a[c]].push(c);
  });

  const frontera = {
    minX: -FRONTERA.medioAncho, maxX: FRONTERA.medioAncho,
    minZ: -FRONTERA.medioFondo, maxZ: FRONTERA.medioFondo,
    minY: 0, maxY: 0,
  };
  let separacionActual = 0;

  function ponerCaja(caja, minX, minY, minZ, maxX, maxY, maxZ) {
    const k = caja * 6;
    limites[k] = minX; limites[k + 1] = minY; limites[k + 2] = minZ;
    limites[k + 3] = maxX; limites[k + 4] = maxY; limites[k + 5] = maxZ;
  }

  const ancla = new Float32Array(6); // punto de salida (0..2) y de llegada (3..5) de la curva en curso

  // Punto de una cara de la caja, corrido hacia el punto (hx, hz) con el que se conecta.
  function ponerAncla(caja, cara, haciaX, haciaZ, desde) {
    const k = caja * 6;
    const medioX = (limites[k + 3] - limites[k]) / 2;
    const medioZ = (limites[k + 5] - limites[k + 2]) / 2;
    const centroX = limites[k] + medioX;
    const centroZ = limites[k + 2] + medioZ;
    const libreX = medioX - Math.min(medioX * 0.3, 26);
    const libreZ = medioZ - Math.min(medioZ * 0.3, 26);
    let x = limitar(haciaX, centroX - libreX, centroX + libreX);
    let y = limites[k + 1] + (limites[k + 4] - limites[k + 1]) * 0.55;
    let z = limitar(haciaZ, centroZ - libreZ, centroZ + libreZ);
    if (cara === 0) x = limites[k + 3];
    else if (cara === 1) x = limites[k];
    else if (cara === 2) y = limites[k + 4];
    else if (cara === 3) y = limites[k + 1];
    else if (cara === 4) z = limites[k + 5];
    else z = limites[k + 2];
    ancla[desde] = x; ancla[desde + 1] = y; ancla[desde + 2] = z;
  }

  function calcularCurva(c) {
    const origen = PIEZAS[de[c]];
    const destino = PIEZAS[a[c]];
    const salida = caraDe[c];
    const llegada = caraA[c];
    ponerAncla(primeraPieza + de[c], salida, destino.x, destino.z, 0);
    ponerAncla(primeraPieza + a[c], llegada, origen.x, origen.z, 3);
    const distancia = Math.hypot(ancla[3] - ancla[0], ancla[4] - ancla[1], ancla[5] - ancla[2]);
    const tiro = limitar(distancia * 0.4, 16, 150);
    // Entre caras laterales la línea hace un arco suave hacia arriba para no ir pegada al piso.
    const arco = NORMAL_Y[salida] === 0 && NORMAL_Y[llegada] === 0 ? Math.min(48, distancia * 0.16) : 0;
    const x1 = ancla[0] + NORMAL_X[salida] * tiro;
    const y1 = ancla[1] + NORMAL_Y[salida] * tiro + arco;
    const z1 = ancla[2] + NORMAL_Z[salida] * tiro;
    const x2 = ancla[3] + NORMAL_X[llegada] * tiro;
    const y2 = ancla[4] + NORMAL_Y[llegada] * tiro + arco;
    const z2 = ancla[5] + NORMAL_Z[llegada] * tiro;
    const base = c * PUNTOS_POR_CURVA * 3;
    let largo = 0;
    for (let s = 0; s <= SEGMENTOS; s += 1) {
      const t = s / SEGMENTOS;
      const k = base + s * 3;
      curvas[k] = bezier(ancla[0], x1, x2, ancla[3], t);
      curvas[k + 1] = bezier(ancla[1], y1, y2, ancla[4], t);
      curvas[k + 2] = bezier(ancla[2], z1, z2, ancla[5], t);
      if (s > 0) largo += Math.hypot(curvas[k] - curvas[k - 3], curvas[k + 1] - curvas[k - 2], curvas[k + 2] - curvas[k - 1]);
    }
    largos[c] = largo;
  }

  function alturaDeNivel(nivel) {
    return (3 - nivel) * separacionActual;
  }

  // Recalcula cajas y curvas. «elevacion» lleva, por pieza, cuánto está levantada (0 a 1); puede faltar.
  function recalcular(separacion, elevacion) {
    separacionActual = separacion;
    for (let c = 0; c < nCapas; c += 1) {
      const y = alturaDeNivel(capasPila[c].numero);
      ponerCaja(c, -PILA.medioAncho, y - PILA.grosor, -PILA.medioFondo, PILA.medioAncho, y, PILA.medioFondo);
    }
    for (let b = 0; b < nBases; b += 1) {
      const base = bases[b];
      const y = alturaDeNivel(base.nivel);
      ponerCaja(nCapas + b, base.minX, y - GROSOR_BASE, base.minZ, base.maxX, y, base.maxZ);
    }
    frontera.maxY = alturaDeNivel(FRONTERA.nivelSuperior) + 96;
    frontera.minY = alturaDeNivel(FRONTERA.nivelInferior + 1) + separacion * 0.5 + 4;
    ponerCaja(cajaMembrana, frontera.minX, frontera.minY, frontera.minZ, frontera.maxX, frontera.minY, frontera.maxZ);
    for (let i = 0; i < nPiezas; i += 1) {
      const pieza = PIEZAS[i];
      const piso = alturaDeNivel(pieza.nivel);
      const y = piso + (elevacion ? elevacion[i] * ELEVACION : 0);
      apoyo[i] = piso;
      ponerCaja(
        primeraPieza + i,
        pieza.x - pieza.ancho / 2, y, pieza.z - pieza.fondo / 2,
        pieza.x + pieza.ancho / 2, y + pieza.alto, pieza.z + pieza.fondo / 2,
      );
    }
    for (let c = 0; c < nConexiones; c += 1) calcularCurva(c);
  }

  function esquinasDeCaja(caja, salida, desde) {
    const k = caja * 6;
    let j = desde;
    for (let e = 0; e < 8; e += 1) {
      salida[j] = e & 1 ? limites[k + 3] : limites[k];
      salida[j + 1] = e & 2 ? limites[k + 4] : limites[k + 1];
      salida[j + 2] = e & 4 ? limites[k + 5] : limites[k + 2];
      j += 3;
    }
    return j;
  }

  const maximoDePuntos = (nCajas + 1) * 8;

  // Puntos (x, y, z seguidos) que deben caber en pantalla: los de las piezas dadas (por índice) o, sin lista,
  // los de toda la escena con la frontera. Devuelve cuántos puntos escribió.
  function puntosParaEncuadrar(piezas, salida) {
    let j = 0;
    if (piezas) {
      for (let p = 0; p < piezas.length; p += 1) j = esquinasDeCaja(primeraPieza + piezas[p], salida, j);
      return j / 3;
    }
    for (let caja = 0; caja < nCajas; caja += 1) {
      if (caja !== cajaMembrana) j = esquinasDeCaja(caja, salida, j);
    }
    for (let e = 0; e < 8; e += 1) {
      salida[j] = e & 1 ? frontera.maxX : frontera.minX;
      salida[j + 1] = e & 2 ? frontera.maxY : frontera.minY;
      salida[j + 2] = e & 4 ? frontera.maxZ : frontera.minZ;
      j += 3;
    }
    return j / 3;
  }

  return {
    nCajas, nPiezas, nCapas, nBases, nConexiones, primeraPieza, cajaMembrana, maximoDePuntos,
    tipo, ref, limites, apoyo, capasPila, bases,
    de, a, doble, enFrontera, curvas, largos, vecinas, conexionesDe,
    frontera, recalcular, puntosParaEncuadrar, alturaDeNivel,
  };
}
