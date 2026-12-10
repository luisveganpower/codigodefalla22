// Textos sobre el lienzo: el nombre de cada pieza (una placa sobre ella, siempre de frente), el nombre de cada
// capa en el borde de su plataforma y el letrero de la frontera. Cuando dos placas se enciman se oculta la
// menos importante, con un desvanecido para que no parpadee.

import { PIEZAS } from './datos.js';
import { acercar } from './mate.js';

const TEXTO_FRONTERA = 'Frontera del agente';

// Parte un nombre largo en dos renglones parejos.
function partir(texto, medir, anchoMaximo) {
  if (medir(texto) <= anchoMaximo) return [texto];
  const palabras = texto.split(' ');
  let mejor = [texto];
  let mejorAncho = Infinity;
  for (let corte = 1; corte < palabras.length; corte += 1) {
    const primera = palabras.slice(0, corte).join(' ');
    const segunda = palabras.slice(corte).join(' ');
    const ancho = Math.max(medir(primera), medir(segunda));
    if (ancho < mejorAncho) {
      mejorAncho = ancho;
      mejor = [primera, segunda];
    }
  }
  return mejor;
}

function trazarPlaca(ctx, x, y, ancho, alto, radio) {
  ctx.beginPath();
  ctx.moveTo(x + radio, y);
  ctx.lineTo(x + ancho - radio, y);
  ctx.quadraticCurveTo(x + ancho, y, x + ancho, y + radio);
  ctx.lineTo(x + ancho, y + alto - radio);
  ctx.quadraticCurveTo(x + ancho, y + alto, x + ancho - radio, y + alto);
  ctx.lineTo(x + radio, y + alto);
  ctx.quadraticCurveTo(x, y + alto, x, y + alto - radio);
  ctx.lineTo(x, y + radio);
  ctx.quadraticCurveTo(x, y, x + radio, y);
  ctx.closePath();
}

export function crearRotulos(geo, escena) {
  const n = geo.nPiezas;
  const renglones = PIEZAS.map((pieza) => [pieza.nombre]);
  const etiquetas = PIEZAS.map(() => '');
  const tonos = PIEZAS.map(() => '');
  const anchoPlaca = new Float32Array(n);
  const altoPlaca = new Float32Array(n);
  const cajas = new Float32Array(n * 4); // x, y, ancho y alto de cada placa en pantalla
  const alfa = new Float32Array(n);
  const objetivo = new Float32Array(n);
  const peso = new Float32Array(n);
  const turno = new Int16Array(n);
  const puesto = new Uint8Array(n);
  const capas = geo.capasPila.map((capa) => ({
    completo: `${capa.numero} · ${capa.nombre}`, corto: String(capa.numero), anchoCompleto: 0, anchoCorto: 0,
  }));
  let tamano = 12;
  let chico = 10;
  let renglon = 15;
  let margenX = 7;
  let margenY = 4;
  let fuenteNombre = '';
  let fuenteChica = '';
  let fuenteCapa = '';
  let anchoFrontera = 0;
  let medido = false;

  // Vuelve a medir los textos: al montar, al cambiar de tamaño o de tema y cuando cambian las etiquetas en vivo.
  function medir(ctx, familia, escala, vivo) {
    tamano = Math.round(Math.max(11, Math.min(17, 11.6 * escala)));
    chico = Math.max(9.5, Math.round(tamano * 0.84 * 2) / 2);
    renglon = Math.round(tamano * 1.22);
    margenX = Math.round(tamano * 0.62);
    margenY = Math.round(tamano * 0.36);
    fuenteNombre = `600 ${tamano}px ${familia}`;
    fuenteChica = `500 ${chico}px ${familia}`;
    fuenteCapa = `650 ${Math.round(tamano * 0.96)}px ${familia}`;
    ctx.font = fuenteNombre;
    const anchoDe = (texto) => ctx.measureText(texto).width;
    const anchos = [];
    for (let i = 0; i < n; i += 1) {
      renglones[i] = partir(PIEZAS[i].nombre, anchoDe, tamano * 10.5);
      anchos[i] = Math.max(...renglones[i].map(anchoDe));
    }
    ctx.font = fuenteChica;
    for (let i = 0; i < n; i += 1) {
      const estado = vivo && vivo.piezas[PIEZAS[i].id];
      etiquetas[i] = estado && estado.etiqueta ? estado.etiqueta : '';
      tonos[i] = estado && estado.tono ? estado.tono : '';
      const anchoEtiqueta = etiquetas[i] ? ctx.measureText(etiquetas[i]).width : 0;
      anchoPlaca[i] = Math.ceil(Math.max(anchos[i], anchoEtiqueta) + margenX * 2);
      altoPlaca[i] = Math.ceil(renglones[i].length * renglon + (etiquetas[i] ? chico * 1.3 : 0) + margenY * 2);
    }
    anchoFrontera = ctx.measureText(TEXTO_FRONTERA).width;
    ctx.font = fuenteCapa;
    capas.forEach((capa) => {
      capa.anchoCompleto = ctx.measureText(capa.completo).width;
      capa.anchoCorto = ctx.measureText(capa.corto).width;
    });
    medido = true;
  }

  // Decide dónde va cada placa y cuáles se ocultan por encimarse con una más importante.
  function acomodar(estado, ancho, alto) {
    if (!medido) return;
    const tallo = Math.round(tamano * 0.7);
    for (let i = 0; i < n; i += 1) {
      const x = escena.anclas[i * 3];
      const y = escena.anclas[i * 3 + 1];
      const k = i * 4;
      cajas[k] = Math.max(3, Math.min(ancho - anchoPlaca[i] - 3, x - anchoPlaca[i] / 2));
      cajas[k + 1] = y - tallo - altoPlaca[i];
      cajas[k + 2] = anchoPlaca[i];
      cajas[k + 3] = altoPlaca[i];
      const fuera = x < -20 || x > ancho + 20 || y < 0 || y > alto + 40 || escena.oculta[geo.primeraPieza + i];
      const visible = fuera ? 0 : estado.rotulo[i];
      peso[i] = visible <= 0 ? -1 : PIEZAS[i].prioridad + estado.resalte[i] * 100 + (i === estado.foco ? 500 : 0);
      objetivo[i] = visible;
      puesto[i] = 0;
      turno[i] = i;
    }
    // Orden por importancia (inserción: de un cuadro al siguiente casi no cambia).
    for (let p = 1; p < n; p += 1) {
      const actual = turno[p];
      let q = p - 1;
      while (q >= 0 && peso[turno[q]] < peso[actual]) {
        turno[q + 1] = turno[q];
        q -= 1;
      }
      turno[q + 1] = actual;
    }
    for (let p = 0; p < n; p += 1) {
      const i = turno[p];
      if (peso[i] < 0) continue;
      const k = i * 4;
      // Una placa que ya se ve aguanta un poco más antes de ocultarse: así no entra y sale en el límite.
      const holgura = alfa[i] > 0.5 ? -3 : 3;
      let libre = true;
      for (let q = 0; q < p && libre; q += 1) {
        const j = turno[q];
        if (!puesto[j]) continue;
        const m = j * 4;
        if (
          cajas[k] < cajas[m] + cajas[m + 2] + holgura && cajas[m] < cajas[k] + cajas[k + 2] + holgura &&
          cajas[k + 1] < cajas[m + 1] + cajas[m + 3] + holgura && cajas[m + 1] < cajas[k + 1] + cajas[k + 3] + holgura
        ) libre = false;
      }
      if (libre) puesto[i] = 1;
      else objetivo[i] = 0;
    }
  }

  // Avanza los desvanecidos. Con segundos < 0 los termina de golpe. Devuelve si algo sigue cambiando.
  function avanzar(segundos) {
    let cambia = false;
    for (let i = 0; i < n; i += 1) {
      if (segundos < 0 || Math.abs(objetivo[i] - alfa[i]) < 0.01) alfa[i] = objetivo[i];
      else {
        alfa[i] = acercar(alfa[i], objetivo[i], segundos, 11);
        cambia = true;
      }
    }
    return cambia;
  }

  function dibujarPiezas(ctx, paleta, estado) {
    const estilo = paleta.rotulo;
    const tallo = Math.round(tamano * 0.7);
    const radio = Math.round(tamano * 0.42);
    ctx.lineWidth = 1;
    for (let i = 0; i < n; i += 1) {
      if (alfa[i] < 0.02) continue;
      const k = i * 4;
      const activa = estado.resalte[i] > 0.5;
      ctx.globalAlpha = alfa[i] * 0.9;
      ctx.strokeStyle = estilo.tallo;
      ctx.beginPath();
      ctx.moveTo(escena.anclas[i * 3], escena.anclas[i * 3 + 1] - 1);
      ctx.lineTo(escena.anclas[i * 3], escena.anclas[i * 3 + 1] - tallo);
      ctx.stroke();
      ctx.globalAlpha = alfa[i];
      trazarPlaca(ctx, cajas[k], cajas[k + 1], cajas[k + 2], cajas[k + 3], radio);
      ctx.fillStyle = activa ? estilo.fondoActivo : estilo.fondo;
      ctx.fill();
      ctx.globalAlpha = alfa[i] * (activa ? 1 : 0.6);
      ctx.strokeStyle = paleta.piezas[i].marca;
      ctx.lineWidth = activa ? 1.8 : 1;
      ctx.stroke();
      ctx.lineWidth = 1;
    }
    ctx.textAlign = 'center';
    ctx.textBaseline = 'middle';
    ctx.font = fuenteNombre;
    ctx.fillStyle = estilo.texto;
    for (let i = 0; i < n; i += 1) {
      if (alfa[i] < 0.02) continue;
      const k = i * 4;
      const centro = cajas[k] + cajas[k + 2] / 2;
      ctx.globalAlpha = alfa[i];
      for (let r = 0; r < renglones[i].length; r += 1) {
        ctx.fillText(renglones[i][r], centro, cajas[k + 1] + margenY + renglon * (r + 0.5));
      }
    }
    ctx.font = fuenteChica;
    for (let i = 0; i < n; i += 1) {
      if (alfa[i] < 0.02 || !etiquetas[i]) continue;
      const k = i * 4;
      ctx.globalAlpha = alfa[i];
      ctx.fillStyle = tonos[i] === 'activo' || tonos[i] === 'real' ? paleta.piezas[i].marca : estilo.suave;
      ctx.fillText(etiquetas[i], cajas[k] + cajas[k + 2] / 2, cajas[k + 1] + cajas[k + 3] - margenY - chico * 0.55);
    }
  }

  // Dibuja un texto recostado sobre el borde que va de (x0, y0) a (x1, y1), con una placa detrás.
  function textoEnBorde(ctx, texto, anchoTexto, x0, y0, x1, y1, fondo, borde, color, haciaAbajo) {
    const dx = x1 - x0;
    const dy = y1 - y0;
    const altoPlacaCapa = Math.round(tamano * 1.5);
    ctx.save();
    ctx.translate(x0, y0);
    ctx.rotate(Math.atan2(dy, dx));
    const x = Math.round(tamano * 0.9);
    const y = haciaAbajo ? 1 : -altoPlacaCapa - 3;
    if (fondo) {
      trazarPlaca(ctx, x, y, anchoTexto + margenX * 2, altoPlacaCapa, 4);
      ctx.fillStyle = fondo;
      ctx.fill();
      ctx.strokeStyle = borde;
      ctx.lineWidth = 1;
      ctx.stroke();
    }
    ctx.fillStyle = color;
    ctx.fillText(texto, x + margenX, y + altoPlacaCapa / 2 + 0.5);
    ctx.restore();
  }

  // El nombre de cada capa va en el canto de su plataforma: en la cara lateral más larga que se vea.
  function dibujarCapas(ctx, paleta) {
    const e = escena.esquinas;
    ctx.textAlign = 'left';
    ctx.textBaseline = 'middle';
    ctx.font = fuenteCapa;
    ctx.globalAlpha = 1;
    for (let c = 0; c < capas.length; c += 1) {
      if (escena.oculta[c]) continue;
      const mascara = escena.visibles[c];
      const base = c * 24;
      let mejor = -1;
      let mejorLargo = 0;
      // Borde superior de cada cara lateral: (cara, esquina, esquina).
      for (let opcion = 0; opcion < 4; opcion += 1) {
        const bit = opcion === 0 ? 16 : opcion === 1 ? 32 : opcion === 2 ? 1 : 2;
        if (!(mascara & bit)) continue;
        const p = base + (opcion === 0 ? 6 : opcion === 1 ? 2 : opcion === 2 ? 3 : 2) * 3;
        const q = base + (opcion === 0 ? 7 : opcion === 1 ? 3 : opcion === 2 ? 7 : 6) * 3;
        const largo = Math.hypot(e[q] - e[p], e[q + 1] - e[p + 1]);
        if (largo > mejorLargo) { mejorLargo = largo; mejor = opcion; }
      }
      if (mejor < 0) continue;
      let p = base + (mejor === 0 ? 6 : mejor === 1 ? 2 : mejor === 2 ? 3 : 2) * 3;
      let q = base + (mejor === 0 ? 7 : mejor === 1 ? 3 : mejor === 2 ? 7 : 6) * 3;
      if (e[p] > e[q]) { const cambio = p; p = q; q = cambio; }
      const capa = capas[c];
      const disponible = mejorLargo - tamano * 2.4 - margenX * 2;
      const completo = capa.anchoCompleto <= disponible;
      if (!completo && capa.anchoCorto > disponible) continue;
      const estilo = paleta.capas[c];
      textoEnBorde(
        ctx, completo ? capa.completo : capa.corto, completo ? capa.anchoCompleto : capa.anchoCorto,
        e[p], e[p + 1], e[q], e[q + 1], estilo.rotuloFondo, estilo.rotuloBorde, estilo.rotuloTexto, true,
      );
    }
  }

  function dibujarFrontera(ctx, paleta) {
    const f = escena.frontera;
    // Borde superior del frente (o del fondo, si se mira desde atrás).
    let p = escena.caraFrontera[5] ? 2 * 3 : 6 * 3;
    let q = escena.caraFrontera[5] ? 3 * 3 : 7 * 3;
    if (f[p + 2] < 30 || f[q + 2] < 30) return;
    if (f[p] > f[q]) { const cambio = p; p = q; q = cambio; }
    if (Math.hypot(f[q] - f[p], f[q + 1] - f[p + 1]) < anchoFrontera + tamano * 3) return;
    ctx.textAlign = 'left';
    ctx.textBaseline = 'middle';
    ctx.font = fuenteChica;
    ctx.globalAlpha = 0.95;
    textoEnBorde(ctx, TEXTO_FRONTERA, anchoFrontera, f[p], f[p + 1], f[q], f[q + 1], null, null, paleta.fronteraTexto, false);
  }

  function dibujar(ctx, paleta, estado) {
    if (!medido) return;
    dibujarCapas(ctx, paleta);
    dibujarFrontera(ctx, paleta);
    dibujarPiezas(ctx, paleta, estado);
    ctx.globalAlpha = 1;
  }

  // Pieza cuya placa está bajo el punto, o -1.
  function rotuloEn(x, y) {
    for (let i = 0; i < n; i += 1) {
      if (alfa[i] < 0.5) continue;
      const k = i * 4;
      if (x >= cajas[k] && x <= cajas[k] + cajas[k + 2] && y >= cajas[k + 1] && y <= cajas[k + 1] + cajas[k + 3]) return i;
    }
    return -1;
  }

  return { medir, acomodar, avanzar, dibujar, rotuloEn };
}
