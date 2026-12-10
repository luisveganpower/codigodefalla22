// Colores de la escena: se leen de las variables CSS del contrato (con respaldo) y de ahí sale una paleta de
// cadenas ya listas para el lienzo, para no calcular colores en cada cuadro.

import { PIEZAS, CONEXIONES, CAPAS, CATEGORIAS, indiceDePieza } from './datos.js';

const RESPALDO_OSCURO = {
  fondo: [11, 18, 32], superficie: [17, 26, 46], superficie2: [22, 34, 59], borde: [36, 50, 79],
  texto: [230, 236, 247], textoSuave: [154, 169, 196], acento: [79, 209, 197],
};
const RESPALDO_CATEGORIA = {
  entrada: [122, 162, 255], motor: [79, 209, 197], control: [251, 191, 36], conector: [74, 222, 128],
  datos: [183, 156, 255], ia: [242, 143, 184], entorno: [154, 169, 196],
};
const BLANCO = [255, 255, 255];
const NEGRO = [6, 10, 20];

let lienzoDePrueba = null;

// Convierte cualquier color CSS que el navegador entienda en [r, g, b]. Para lo que no es hexadecimal pinta
// un píxel en un lienzo aparte y lo lee: así no hace falta interpretar a mano cada formato.
export function resolverColor(texto, respaldo) {
  const valor = String(texto || '').trim();
  if (!valor) return respaldo;
  const hex = /^#([0-9a-f]{6})$/i.exec(valor);
  if (hex) {
    const n = parseInt(hex[1], 16);
    return [(n >> 16) & 255, (n >> 8) & 255, n & 255];
  }
  try {
    if (!lienzoDePrueba) {
      const lienzo = document.createElement('canvas');
      lienzo.width = 1;
      lienzo.height = 1;
      lienzoDePrueba = lienzo.getContext('2d', { willReadFrequently: true });
    }
    const ctx = lienzoDePrueba;
    if (!ctx) return respaldo;
    ctx.fillStyle = '#010203';
    ctx.fillStyle = valor;
    if (ctx.fillStyle === '#010203') return respaldo; // el navegador no lo aceptó como color
    ctx.clearRect(0, 0, 1, 1);
    ctx.fillRect(0, 0, 1, 1);
    const px = ctx.getImageData(0, 0, 1, 1).data;
    return px[3] === 0 ? respaldo : [px[0], px[1], px[2]];
  } catch (error) {
    return respaldo;
  }
}

export function mezclarColor(a, b, t) {
  return [a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t, a[2] + (b[2] - a[2]) * t];
}

export function aCss(color, alfa) {
  const r = Math.round(color[0]);
  const g = Math.round(color[1]);
  const b = Math.round(color[2]);
  return alfa === undefined || alfa >= 1 ? `rgb(${r}, ${g}, ${b})` : `rgba(${r}, ${g}, ${b}, ${alfa})`;
}

function luminancia(color) {
  return (0.2126 * color[0] + 0.7152 * color[1] + 0.0722 * color[2]) / 255;
}

// Lee el tema vigente del elemento raíz de la vista (ahí están las variables --arq-… con su respaldo).
export function leerTema(raiz) {
  const estilo = getComputedStyle(raiz);
  const leer = (variable, respaldo) => resolverColor(estilo.getPropertyValue(variable), respaldo);
  const tema = {
    fondo: leer('--arq-fondo', RESPALDO_OSCURO.fondo),
    superficie: leer('--arq-superficie', RESPALDO_OSCURO.superficie),
    superficie2: leer('--arq-superficie-2', RESPALDO_OSCURO.superficie2),
    borde: leer('--arq-borde', RESPALDO_OSCURO.borde),
    texto: leer('--arq-texto', RESPALDO_OSCURO.texto),
    textoSuave: leer('--arq-texto-suave', RESPALDO_OSCURO.textoSuave),
    acento: leer('--arq-acento', RESPALDO_OSCURO.acento),
    categorias: {},
    fuente: estilo.getPropertyValue('--arq-fuente').trim() || 'system-ui, sans-serif',
  };
  Object.keys(CATEGORIAS).forEach((id) => {
    tema.categorias[id] = leer(CATEGORIAS[id].variable, RESPALDO_CATEGORIA[id]);
  });
  tema.claro = luminancia(tema.fondo) > 0.5;
  return tema;
}

// Qué tanto se oscurece cada cara según hacia dónde mira: x+, x-, y+ (arriba), y- (abajo), z+ (frente), z-.
const SOMBRA_OSCURO = [0.44, 0.56, 0.1, 0.7, 0.3, 0.62];
const SOMBRA_CLARO = [0.24, 0.34, 0, 0.5, 0.12, 0.4];

function carasDe(color, tema) {
  const hacia = tema.claro ? NEGRO : tema.fondo;
  const sombras = tema.claro ? SOMBRA_CLARO : SOMBRA_OSCURO;
  return sombras.map((s) => aCss(mezclarColor(color, hacia, s)));
}

// Arma la paleta. «vivo» es el estado en vivo (en_vivo.js): dice qué piezas van atenuadas o apagadas.
export function crearPaleta(tema, vivo) {
  const claro = tema.claro;
  const gris = mezclarColor(tema.textoSuave, tema.superficie2, 0.45);

  const piezas = PIEZAS.map((pieza) => {
    const propio = tema.categorias[pieza.categoria];
    const estado = vivo && vivo.piezas[pieza.id];
    const atenuada = estado ? estado.atenuada : 0; // 0 normal, 0.5 simulada, 1 apagada
    const color = mezclarColor(propio, gris, atenuada >= 1 ? 0.82 : atenuada * 0.9);
    return {
      caras: carasDe(color, tema),
      borde: aCss(mezclarColor(color, claro ? NEGRO : BLANCO, claro ? 0.38 : 0.42), atenuada >= 1 ? 0.6 : 0.95),
      bordeActivo: aCss(mezclarColor(propio, claro ? NEGRO : BLANCO, claro ? 0.25 : 0.6)),
      aura: aCss(propio, claro ? 0.3 : 0.34),
      marca: aCss(propio),
      alfa: atenuada >= 1 ? 0.62 : 1,
    };
  });

  const capas = CAPAS.filter((capa) => capa.numero > 0).map((capa) => {
    const propio = tema.categorias[capa.categoria];
    const lado = mezclarColor(tema.superficie2, propio, claro ? 0.36 : 0.3);
    return {
      arriba: aCss(mezclarColor(claro ? tema.superficie : tema.superficie2, propio, claro ? 0.1 : 0.09), claro ? 0.74 : 0.66),
      lados: [
        aCss(mezclarColor(lado, claro ? NEGRO : tema.fondo, 0.16), 0.94),
        aCss(mezclarColor(lado, claro ? NEGRO : tema.fondo, 0.3), 0.94),
        aCss(lado, 0.94),
        aCss(mezclarColor(lado, claro ? NEGRO : tema.fondo, 0.36), 0.94),
      ],
      borde: aCss(mezclarColor(propio, claro ? NEGRO : BLANCO, 0.1), claro ? 0.7 : 0.62),
      rejilla: aCss(propio, claro ? 0.16 : 0.1),
      rotuloTexto: aCss(claro ? BLANCO : mezclarColor(propio, BLANCO, 0.35)),
      rotuloFondo: aCss(claro ? mezclarColor(propio, NEGRO, 0.12) : mezclarColor(tema.fondo, propio, 0.2), 0.94),
      rotuloBorde: aCss(propio, claro ? 0.9 : 0.6),
    };
  });

  const neutro = mezclarColor(tema.superficie2, tema.textoSuave, 0.18);
  const lineas = CONEXIONES.map((conexion) => {
    const origen = PIEZAS[indiceDePieza(conexion.de)];
    const propio = tema.categorias[origen.categoria];
    const base = mezclarColor(propio, tema.texto, claro ? 0.3 : 0.12);
    return {
      normal: aCss(base),
      activa: aCss(mezclarColor(propio, claro ? NEGRO : BLANCO, claro ? 0.22 : 0.4)),
      pulso: aCss(mezclarColor(propio, claro ? NEGRO : BLANCO, claro ? 0.1 : 0.62)),
      halo: aCss(propio, claro ? 0.26 : 0.3),
    };
  });

  return {
    claro,
    fuente: tema.fuente,
    piezas,
    capas,
    lineas,
    base: {
      arriba: aCss(neutro, claro ? 0.6 : 0.52),
      lados: [
        aCss(mezclarColor(neutro, claro ? NEGRO : tema.fondo, 0.2), 0.9),
        aCss(mezclarColor(neutro, claro ? NEGRO : tema.fondo, 0.34), 0.9),
        aCss(mezclarColor(neutro, claro ? NEGRO : tema.fondo, 0.08), 0.9),
        aCss(mezclarColor(neutro, claro ? NEGRO : tema.fondo, 0.4), 0.9),
      ],
      borde: aCss(tema.textoSuave, claro ? 0.6 : 0.42),
    },
    membrana: aCss(tema.acento, claro ? 0.05 : 0.035),
    frontera: aCss(tema.acento, claro ? 0.7 : 0.5),
    fronteraTexto: aCss(mezclarColor(tema.acento, tema.texto, 0.25)),
    sombra: claro ? 'rgba(22, 32, 51, 0.16)' : 'rgba(0, 0, 0, 0.34)',
    brillo: claro ? 'rgba(255, 255, 255, 0.3)' : 'rgba(255, 255, 255, 0.2)',
    rotulo: {
      fondo: aCss(claro ? BLANCO : tema.superficie, 0.9),
      fondoActivo: aCss(claro ? BLANCO : mezclarColor(tema.superficie2, BLANCO, 0.06), 0.98),
      texto: aCss(tema.texto),
      suave: aCss(tema.textoSuave),
      halo: aCss(tema.fondo, 0.85),
      tallo: aCss(tema.textoSuave, 0.55),
    },
  };
}
