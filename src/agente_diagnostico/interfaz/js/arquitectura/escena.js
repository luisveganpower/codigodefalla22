// La escena: proyecta la geometría con la cámara, decide el orden de pintado y la dibuja en un lienzo 2D.
// dibujar() es una función pura del estado que recibe. En cada cuadro no se reserva memoria: todo va en
// arreglos creados una sola vez.

import { proyectar, ordenarCajas, crearTrabajoDeOrden, puntoDelante, puntoEnPoligono, PLANO_CERCANO } from './mate.js';
import {
  SEGMENTOS, PUNTOS_POR_CURVA, ELEVACION, TIPO_PLATAFORMA, TIPO_BASE, TIPO_PIEZA, TIPO_MEMBRANA,
} from './geometria.js';
import { PILA } from './datos.js';

// Esquinas de cada cara (x+, x-, y+, y-, z+, z-). La esquina e tiene x máxima si e&1, y máxima si e&2, z si e&4.
const CARAS = [1, 3, 7, 5, 0, 4, 6, 2, 2, 3, 7, 6, 0, 1, 5, 4, 4, 5, 7, 6, 0, 2, 3, 1];
// Aristas de una caja: esquina, esquina y las dos caras que la comparten.
const ARISTAS = [
  0, 1, 3, 5, 2, 3, 2, 5, 4, 5, 3, 4, 6, 7, 2, 4,
  0, 2, 1, 5, 1, 3, 0, 5, 4, 6, 1, 4, 5, 7, 0, 4,
  0, 4, 1, 3, 1, 5, 0, 3, 2, 6, 1, 2, 3, 7, 0, 2,
];
const SOLIDO = [];
const GUIONES = [7, 6];
const GUIONES_FRONTERA = [3, 7];
const PASO_REJILLA = 72;
const VELOCIDAD = 72; // unidades por segundo de un pulso
const VELOCIDAD_ACTIVA = 118;

export function crearEscena(geo) {
  const nCajas = geo.nCajas;
  const nPiezas = geo.nPiezas;
  const nCon = geo.nConexiones;
  const limites = geo.limites;

  const esquinas = new Float32Array(nCajas * 24); // x, y y profundidad de las 8 esquinas de cada caja
  const pantalla = new Float32Array(nCajas * 4);
  const profundidad = new Float32Array(nCajas);
  const visibles = new Uint8Array(nCajas); // máscara de caras que miran a la cámara
  const oculta = new Uint8Array(nCajas); // 1 = demasiado cerca o detrás de la cámara
  const orden = new Int16Array(nCajas);
  const posicion = new Int16Array(nCajas);
  const trabajo = crearTrabajoDeOrden(nCajas);

  const sombras = new Float32Array(nPiezas * 16); // dos cuadros por pieza en el piso: ajustado y amplio
  const anclas = new Float32Array(nPiezas * 3); // centro de la cara de arriba (para el rótulo)
  const centros = new Float32Array(nPiezas * 3);

  const curvas = new Float32Array(nCon * PUNTOS_POR_CURVA * 3);
  const acumulado = new Float32Array(nCon * PUNTOS_POR_CURVA); // largo en pantalla desde el inicio de la curva
  const curvaOculta = new Uint8Array(nCon);
  const ranura = new Int16Array(nCon * SEGMENTOS); // después de qué caja se pinta cada tramo (-1 = antes de todas)
  const maxTramos = nCon * SEGMENTOS;
  const tramoCon = new Int16Array(maxTramos);
  const tramoDesde = new Int16Array(maxTramos);
  const tramoHasta = new Int16Array(maxTramos);
  const tramoRanura = new Int16Array(maxTramos);
  const tramosOrdenados = new Int16Array(maxTramos);
  const inicioDeRanura = new Int16Array(nCajas + 2);
  const cursorDeRanura = new Int16Array(nCajas + 2);

  const frontera = new Float32Array(24);
  const caraFrontera = new Uint8Array(6);
  const temporal = new Float32Array(12);
  const cuadro = new Float32Array(8);
  let camara = null;

  function proyectarCajas(cam) {
    for (let b = 0; b < nCajas; b += 1) {
      const k = b * 6;
      const base = b * 24;
      let minX = Infinity; let minY = Infinity; let maxX = -Infinity; let maxY = -Infinity;
      let cerca = false;
      for (let e = 0; e < 8; e += 1) {
        const p = proyectar(
          cam, e & 1 ? limites[k + 3] : limites[k], e & 2 ? limites[k + 4] : limites[k + 1],
          e & 4 ? limites[k + 5] : limites[k + 2], esquinas, base + e * 3,
        );
        if (p < PLANO_CERCANO) cerca = true;
        const x = esquinas[base + e * 3];
        const y = esquinas[base + e * 3 + 1];
        if (x < minX) minX = x;
        if (x > maxX) maxX = x;
        if (y < minY) minY = y;
        if (y > maxY) maxY = y;
      }
      oculta[b] = cerca ? 1 : 0;
      const r = b * 4;
      if (cerca) {
        pantalla[r] = 1; pantalla[r + 1] = 1; pantalla[r + 2] = 0; pantalla[r + 3] = 0;
      } else {
        pantalla[r] = minX; pantalla[r + 1] = minY; pantalla[r + 2] = maxX; pantalla[r + 3] = maxY;
      }
      profundidad[b] = proyectar(
        cam, (limites[k] + limites[k + 3]) / 2, (limites[k + 1] + limites[k + 4]) / 2,
        (limites[k + 2] + limites[k + 5]) / 2, temporal, 0,
      );
      visibles[b] =
        (cam.px > limites[k + 3] ? 1 : 0) | (cam.px < limites[k] ? 2 : 0) |
        (cam.py > limites[k + 4] ? 4 : 0) | (cam.py < limites[k + 1] ? 8 : 0) |
        (cam.pz > limites[k + 5] ? 16 : 0) | (cam.pz < limites[k + 2] ? 32 : 0);
    }
  }

  function proyectarPiezas(cam) {
    for (let i = 0; i < nPiezas; i += 1) {
      const k = (geo.primeraPieza + i) * 6;
      const cx = (limites[k] + limites[k + 3]) / 2;
      const cz = (limites[k + 2] + limites[k + 5]) / 2;
      proyectar(cam, cx, limites[k + 4], cz, anclas, i * 3);
      proyectar(cam, cx, (limites[k + 1] + limites[k + 4]) / 2, cz, centros, i * 3);
      const piso = geo.apoyo[i] + 0.6;
      const sube = (limites[k + 1] - geo.apoyo[i]) / ELEVACION;
      for (let q = 0; q < 2; q += 1) {
        const extra = q === 0 ? 3 + sube * 5 : 15;
        const s = i * 16 + q * 8;
        proyectar(cam, limites[k] - extra, piso, limites[k + 2] - extra, temporal, 0);
        sombras[s] = temporal[0]; sombras[s + 1] = temporal[1];
        proyectar(cam, limites[k + 3] + extra, piso, limites[k + 2] - extra, temporal, 0);
        sombras[s + 2] = temporal[0]; sombras[s + 3] = temporal[1];
        proyectar(cam, limites[k + 3] + extra, piso, limites[k + 5] + extra, temporal, 0);
        sombras[s + 4] = temporal[0]; sombras[s + 5] = temporal[1];
        proyectar(cam, limites[k] - extra, piso, limites[k + 5] + extra, temporal, 0);
        sombras[s + 6] = temporal[0]; sombras[s + 7] = temporal[1];
      }
    }
  }

  function proyectarFrontera(cam) {
    const f = geo.frontera;
    for (let e = 0; e < 8; e += 1) {
      proyectar(cam, e & 1 ? f.maxX : f.minX, e & 2 ? f.maxY : f.minY, e & 4 ? f.maxZ : f.minZ, frontera, e * 3);
    }
    caraFrontera[0] = cam.px > f.maxX ? 1 : 0;
    caraFrontera[1] = cam.px < f.minX ? 1 : 0;
    caraFrontera[2] = cam.py > f.maxY ? 1 : 0;
    caraFrontera[3] = cam.py < f.minY ? 1 : 0;
    caraFrontera[4] = cam.pz > f.maxZ ? 1 : 0;
    caraFrontera[5] = cam.pz < f.minZ ? 1 : 0;
  }

  // Proyecta las curvas y decide, tramo por tramo, después de qué caja hay que pintarlo.
  function proyectarCurvas(cam) {
    const mundo = geo.curvas;
    let nTramos = 0;
    inicioDeRanura.fill(0);
    for (let c = 0; c < nCon; c += 1) {
      const base = c * PUNTOS_POR_CURVA;
      let cerca = false;
      for (let s = 0; s <= SEGMENTOS; s += 1) {
        const k = (base + s) * 3;
        if (proyectar(cam, mundo[k], mundo[k + 1], mundo[k + 2], curvas, k) < PLANO_CERCANO) cerca = true;
        acumulado[base + s] = s === 0
          ? 0
          : acumulado[base + s - 1] + Math.hypot(curvas[k] - curvas[k - 3], curvas[k + 1] - curvas[k - 2]);
      }
      curvaOculta[c] = cerca ? 1 : 0;
      if (cerca) continue;
      let inicio = 0;
      for (let s = 0; s < SEGMENTOS; s += 1) {
        const k = (base + s) * 3;
        const mx = (mundo[k] + mundo[k + 3]) / 2;
        const my = (mundo[k + 1] + mundo[k + 4]) / 2;
        const mz = (mundo[k + 2] + mundo[k + 5]) / 2;
        const sx = (curvas[k] + curvas[k + 3]) / 2;
        const sy = (curvas[k + 1] + curvas[k + 4]) / 2;
        let lugar = -1;
        for (let b = 0; b < nCajas; b += 1) {
          if (posicion[b] <= lugar || oculta[b]) continue;
          const r = b * 4;
          if (sx < pantalla[r] - 2 || sx > pantalla[r + 2] + 2 || sy < pantalla[r + 1] - 2 || sy > pantalla[r + 3] + 2) continue;
          if (puntoDelante(limites, b, mx, my, mz, cam.px, cam.py, cam.pz)) lugar = posicion[b];
        }
        ranura[c * SEGMENTOS + s] = lugar;
        if (s > 0 && lugar !== ranura[c * SEGMENTOS + inicio]) {
          tramoCon[nTramos] = c; tramoDesde[nTramos] = inicio; tramoHasta[nTramos] = s;
          tramoRanura[nTramos] = ranura[c * SEGMENTOS + inicio];
          inicioDeRanura[tramoRanura[nTramos] + 2] += 1;
          nTramos += 1;
          inicio = s;
        }
      }
      tramoCon[nTramos] = c; tramoDesde[nTramos] = inicio; tramoHasta[nTramos] = SEGMENTOS;
      tramoRanura[nTramos] = ranura[c * SEGMENTOS + inicio];
      inicioDeRanura[tramoRanura[nTramos] + 2] += 1;
      nTramos += 1;
    }
    // Orden por conteo: inicioDeRanura[r + 1] = primer tramo de la ranura r (la -1 es la 0).
    for (let r = 1; r < nCajas + 2; r += 1) inicioDeRanura[r] += inicioDeRanura[r - 1];
    cursorDeRanura.set(inicioDeRanura);
    for (let t = 0; t < nTramos; t += 1) {
      const r = tramoRanura[t] + 1;
      tramosOrdenados[cursorDeRanura[r]] = t;
      cursorDeRanura[r] += 1;
    }
  }

  // Deja todo listo para dibujar o para preguntar posiciones con la cámara dada.
  function preparar(cam) {
    camara = cam;
    proyectarCajas(cam);
    ordenarCajas(nCajas, limites, pantalla, profundidad, cam.px, cam.py, cam.pz, orden, trabajo);
    for (let k = 0; k < nCajas; k += 1) posicion[orden[k]] = k;
    proyectarPiezas(cam);
    proyectarFrontera(cam);
    proyectarCurvas(cam);
  }

  function trazarCara(ctx, b, cara) {
    const base = b * 24;
    const k = cara * 4;
    let e = base + CARAS[k] * 3;
    ctx.moveTo(esquinas[e], esquinas[e + 1]);
    e = base + CARAS[k + 1] * 3;
    ctx.lineTo(esquinas[e], esquinas[e + 1]);
    e = base + CARAS[k + 2] * 3;
    ctx.lineTo(esquinas[e], esquinas[e + 1]);
    e = base + CARAS[k + 3] * 3;
    ctx.lineTo(esquinas[e], esquinas[e + 1]);
    ctx.closePath();
  }

  function trazarVisibles(ctx, b) {
    const mascara = visibles[b];
    ctx.beginPath();
    for (let cara = 0; cara < 6; cara += 1) {
      if (mascara & (1 << cara)) trazarCara(ctx, b, cara);
    }
  }

  function trazarCuadro(ctx, puntos, desde) {
    ctx.beginPath();
    ctx.moveTo(puntos[desde], puntos[desde + 1]);
    ctx.lineTo(puntos[desde + 2], puntos[desde + 3]);
    ctx.lineTo(puntos[desde + 4], puntos[desde + 5]);
    ctx.lineTo(puntos[desde + 6], puntos[desde + 7]);
    ctx.closePath();
  }

  function dibujarRejilla(ctx, b, color) {
    const k = b * 6;
    const y = limites[k + 4];
    ctx.beginPath();
    for (let x = -PASO_REJILLA * 3; x <= PASO_REJILLA * 3; x += PASO_REJILLA) {
      proyectar(camara, x, y, limites[k + 2], temporal, 0);
      proyectar(camara, x, y, limites[k + 5], temporal, 3);
      ctx.moveTo(temporal[0], temporal[1]);
      ctx.lineTo(temporal[3], temporal[4]);
    }
    for (let z = -PASO_REJILLA; z <= PASO_REJILLA; z += PASO_REJILLA) {
      proyectar(camara, limites[k], y, z, temporal, 0);
      proyectar(camara, limites[k + 3], y, z, temporal, 3);
      ctx.moveTo(temporal[0], temporal[1]);
      ctx.lineTo(temporal[3], temporal[4]);
    }
    ctx.strokeStyle = color;
    ctx.lineWidth = 1;
    ctx.stroke();
  }

  // Plataformas de la pila y bases laterales: losas translúcidas con el borde marcado.
  function dibujarLosa(ctx, b, estilo, conRejilla, grosor) {
    const mascara = visibles[b];
    ctx.globalAlpha = 1;
    if (mascara & 1) { ctx.beginPath(); trazarCara(ctx, b, 0); ctx.fillStyle = estilo.lados[0]; ctx.fill(); }
    if (mascara & 2) { ctx.beginPath(); trazarCara(ctx, b, 1); ctx.fillStyle = estilo.lados[1]; ctx.fill(); }
    if (mascara & 16) { ctx.beginPath(); trazarCara(ctx, b, 4); ctx.fillStyle = estilo.lados[2]; ctx.fill(); }
    if (mascara & 32) { ctx.beginPath(); trazarCara(ctx, b, 5); ctx.fillStyle = estilo.lados[3]; ctx.fill(); }
    if (mascara & 12) {
      ctx.beginPath();
      trazarCara(ctx, b, mascara & 4 ? 2 : 3);
      ctx.fillStyle = estilo.arriba;
      ctx.fill();
      if (conRejilla && mascara & 4) dibujarRejilla(ctx, b, estilo.rejilla);
    }
    trazarVisibles(ctx, b);
    ctx.strokeStyle = estilo.borde;
    ctx.lineWidth = grosor;
    ctx.stroke();
  }

  function dibujarMembrana(ctx, b, paleta) {
    ctx.globalAlpha = 1;
    ctx.beginPath();
    trazarCara(ctx, b, 2);
    ctx.fillStyle = paleta.membrana;
    ctx.fill();
  }

  function dibujarPieza(ctx, b, i, paleta, estado) {
    const estilo = paleta.piezas[i];
    const resalte = estado.resalte[i];
    const presencia = 1 - estado.tenue[i] * 0.74;
    const mascara = visibles[b];
    // Sombra de contacto en el piso y, si la pieza está resaltada, un resplandor de su color.
    ctx.globalAlpha = presencia;
    trazarCuadro(ctx, sombras, i * 16);
    ctx.fillStyle = paleta.sombra;
    ctx.fill();
    if (resalte > 0.02) {
      ctx.globalAlpha = resalte * presencia;
      trazarCuadro(ctx, sombras, i * 16 + 8);
      ctx.fillStyle = estilo.aura;
      ctx.fill();
    }
    ctx.globalAlpha = presencia * estilo.alfa;
    for (let cara = 0; cara < 6; cara += 1) {
      if (mascara & (1 << cara)) {
        ctx.beginPath();
        trazarCara(ctx, b, cara);
        ctx.fillStyle = estilo.caras[cara];
        ctx.fill();
      }
    }
    trazarVisibles(ctx, b);
    if (resalte > 0.02) {
      ctx.globalAlpha = resalte * presencia;
      ctx.fillStyle = paleta.brillo;
      ctx.fill();
      ctx.globalAlpha = presencia;
    }
    ctx.strokeStyle = resalte > 0.5 ? estilo.bordeActivo : estilo.borde;
    ctx.lineWidth = estado.grosor * (1 + resalte * 1.1);
    ctx.stroke();
  }

  function dibujarFlecha(ctx, c, punta, cola, tamano) {
    const k = c * PUNTOS_POR_CURVA * 3;
    const x = curvas[k + punta * 3];
    const y = curvas[k + punta * 3 + 1];
    let dx = x - curvas[k + cola * 3];
    let dy = y - curvas[k + cola * 3 + 1];
    const largo = Math.hypot(dx, dy);
    if (largo < 0.5) return;
    dx /= largo; dy /= largo;
    ctx.beginPath();
    ctx.moveTo(x, y);
    ctx.lineTo(x - dx * tamano - dy * tamano * 0.5, y - dy * tamano + dx * tamano * 0.5);
    ctx.lineTo(x - dx * tamano + dy * tamano * 0.5, y - dy * tamano - dx * tamano * 0.5);
    ctx.closePath();
    ctx.fill();
  }

  // Un pulso de luz en la posición u (0 a 1) de la curva, si cae dentro del tramo [desde, hasta).
  function dibujarPulso(ctx, c, u, desde, hasta, radio, estilo, alfa) {
    const f = u * SEGMENTOS;
    let s = Math.floor(f);
    if (s >= SEGMENTOS) s = SEGMENTOS - 1;
    if (s < desde || s >= hasta) return;
    const t = f - s;
    const k = (c * PUNTOS_POR_CURVA + s) * 3;
    const x = curvas[k] + (curvas[k + 3] - curvas[k]) * t;
    const y = curvas[k + 1] + (curvas[k + 4] - curvas[k + 1]) * t;
    const orilla = Math.min(1, u * 7, (1 - u) * 7);
    ctx.globalAlpha = alfa * orilla;
    ctx.fillStyle = estilo.halo;
    ctx.beginPath();
    ctx.arc(x, y, radio * 2.7, 0, 6.2832);
    ctx.fill();
    ctx.fillStyle = estilo.pulso;
    ctx.beginPath();
    ctx.arc(x, y, radio, 0, 6.2832);
    ctx.fill();
  }

  function dibujarTramos(ctx, lugar, paleta, estado) {
    const fin = inicioDeRanura[lugar + 1];
    for (let n = inicioDeRanura[lugar]; n < fin; n += 1) {
      const t = tramosOrdenados[n];
      const c = tramoCon[t];
      const desde = tramoDesde[t];
      const hasta = tramoHasta[t];
      const estilo = paleta.lineas[c];
      const activa = estado.activa[c];
      const presencia = (1 - estado.tenueCon[c] * 0.9) * (estado.apagada[c] ? 0.4 : 1);
      const alfa = (0.56 + 0.44 * activa) * presencia;
      if (alfa < 0.02) continue;
      const color = activa > 0.5 ? estilo.activa : estilo.normal;
      const k = c * PUNTOS_POR_CURVA * 3;
      ctx.globalAlpha = alfa;
      ctx.strokeStyle = color;
      ctx.lineWidth = estado.grosor * (1.3 + 1.15 * activa);
      if (geo.enFrontera[c]) {
        ctx.setLineDash(GUIONES);
        ctx.lineDashOffset = acumulado[c * PUNTOS_POR_CURVA + desde];
      } else {
        ctx.setLineDash(SOLIDO);
      }
      ctx.beginPath();
      ctx.moveTo(curvas[k + desde * 3], curvas[k + desde * 3 + 1]);
      for (let s = desde + 1; s <= hasta; s += 1) ctx.lineTo(curvas[k + s * 3], curvas[k + s * 3 + 1]);
      ctx.stroke();
      ctx.setLineDash(SOLIDO);

      const sentido = estado.sentido[c];
      const flecha = estado.grosor * (5.2 + 2.2 * activa);
      ctx.fillStyle = color;
      if (hasta === SEGMENTOS && sentido !== -1) dibujarFlecha(ctx, c, SEGMENTOS, SEGMENTOS - 1, flecha);
      if (desde === 0 && sentido !== 1) dibujarFlecha(ctx, c, 0, 1, flecha);

      if (!estado.pulsos || estado.apagada[c] || presencia < 0.3) continue;
      const largo = geo.largos[c];
      const ciclo = Math.max(largo, activa > 0.5 ? 150 : 270);
      const velocidad = activa > 0.5 ? VELOCIDAD_ACTIVA : VELOCIDAD;
      const cuantos = activa > 0.5 ? 2 : 1;
      const radio = estado.grosor * (1.7 + 1.1 * activa);
      for (let j = 0; j < cuantos; j += 1) {
        const fase = (estado.tiempo * velocidad) / ciclo + c * 0.618 + j / cuantos;
        const u = ((fase - Math.floor(fase)) * ciclo) / largo;
        if (u < 1 && sentido !== -1) dibujarPulso(ctx, c, u, desde, hasta, radio, estilo, presencia);
        if (sentido !== 1) {
          const otra = fase + 0.5;
          const v = ((otra - Math.floor(otra)) * ciclo) / largo;
          if (v < 1) dibujarPulso(ctx, c, 1 - v, desde, hasta, radio, estilo, presencia);
        }
      }
    }
  }

  // La frontera del agente: una jaula de líneas punteadas. Las aristas del fondo se pintan antes que la
  // escena y las de las caras que miran a la cámara, después.
  function dibujarFrontera(ctx, paleta, delanteras, grosor) {
    ctx.globalAlpha = delanteras ? 0.8 : 0.5;
    ctx.strokeStyle = paleta.frontera;
    ctx.lineWidth = grosor;
    ctx.setLineDash(GUIONES_FRONTERA);
    ctx.lineDashOffset = 0;
    ctx.beginPath();
    for (let n = 0; n < 12; n += 1) {
      const k = n * 4;
      const alFrente = caraFrontera[ARISTAS[k + 2]] || caraFrontera[ARISTAS[k + 3]];
      if ((alFrente ? 1 : 0) !== (delanteras ? 1 : 0)) continue;
      const p = ARISTAS[k] * 3;
      const q = ARISTAS[k + 1] * 3;
      if (frontera[p + 2] < PLANO_CERCANO || frontera[q + 2] < PLANO_CERCANO) continue;
      ctx.moveTo(frontera[p], frontera[p + 1]);
      ctx.lineTo(frontera[q], frontera[q + 1]);
    }
    ctx.stroke();
    ctx.setLineDash(SOLIDO);
  }

  // Pinta la escena ya preparada. «estado» lleva resaltes, atenuaciones, sentido de los flujos y el reloj.
  function dibujar(ctx, paleta, estado) {
    ctx.lineJoin = 'round';
    ctx.lineCap = 'butt';
    dibujarFrontera(ctx, paleta, false, estado.grosor);
    dibujarTramos(ctx, 0, paleta, estado);
    for (let k = 0; k < nCajas; k += 1) {
      const b = orden[k];
      if (!oculta[b]) {
        const tipo = geo.tipo[b];
        if (tipo === TIPO_PIEZA) dibujarPieza(ctx, b, geo.ref[b], paleta, estado);
        else if (tipo === TIPO_PLATAFORMA) dibujarLosa(ctx, b, paleta.capas[geo.ref[b]], true, estado.grosor * 1.15);
        else if (tipo === TIPO_BASE) dibujarLosa(ctx, b, paleta.base, false, estado.grosor);
        else if (tipo === TIPO_MEMBRANA) dibujarMembrana(ctx, b, paleta);
      }
      dibujarTramos(ctx, k + 1, paleta, estado);
    }
    dibujarFrontera(ctx, paleta, true, estado.grosor);
    ctx.globalAlpha = 1;
  }

  // Índice de la pieza que está bajo el punto (x, y), probando de la más cercana a la más lejana; -1 si no hay.
  function piezaEn(x, y) {
    for (let k = nCajas - 1; k >= 0; k -= 1) {
      const b = orden[k];
      if (geo.tipo[b] !== TIPO_PIEZA || oculta[b]) continue;
      const r = b * 4;
      if (x < pantalla[r] || x > pantalla[r + 2] || y < pantalla[r + 1] || y > pantalla[r + 3]) continue;
      const mascara = visibles[b];
      for (let cara = 0; cara < 6; cara += 1) {
        if (!(mascara & (1 << cara))) continue;
        for (let v = 0; v < 4; v += 1) {
          const e = b * 24 + CARAS[cara * 4 + v] * 3;
          cuadro[v * 2] = esquinas[e];
          cuadro[v * 2 + 1] = esquinas[e + 1];
        }
        if (puntoEnPoligono(x, y, cuadro, 0, 4, 2)) return geo.ref[b];
      }
    }
    return -1;
  }

  return {
    preparar, dibujar, piezaEn,
    esquinas, visibles, oculta, anclas, centros, frontera, caraFrontera,
    medioAnchoPila: PILA.medioAncho,
  };
}
