// Geometría de la vista 3D: cámara orbital, proyección en perspectiva, punto en polígono y orden de pintado.
// Son funciones puras, sin DOM, para poder probarlas con Node.

export const DOS_PI = Math.PI * 2;

// Lo que queda más cerca de la cámara que esto no se dibuja (evita divisiones entre cero).
export const PLANO_CERCANO = 24;

const TOLERANCIA = 0.01;

export function limitar(valor, minimo, maximo) {
  return valor < minimo ? minimo : valor > maximo ? maximo : valor;
}

export function mezclar(a, b, t) {
  return a + (b - a) * t;
}

// Curva de entrada y salida suaves (cúbica) para transiciones de cámara.
export function suavizar(t) {
  const u = limitar(t, 0, 1);
  return u < 0.5 ? 4 * u * u * u : 1 - Math.pow(-2 * u + 2, 3) / 2;
}

// Se acerca al objetivo con la misma rapidez sin importar cuántos cuadros por segundo haya.
export function acercar(actual, objetivo, segundos, rapidez) {
  return objetivo + (actual - objetivo) * Math.exp(-rapidez * segundos);
}

// Diferencia más corta entre dos ángulos, entre -π y π.
export function diferenciaAngular(desde, hasta) {
  let d = (hasta - desde) % DOS_PI;
  if (d > Math.PI) d -= DOS_PI;
  if (d < -Math.PI) d += DOS_PI;
  return d;
}

// Cámara orbital: mira a un objetivo desde cierta distancia, con guiñada (giro alrededor del eje vertical)
// y cabeceo (altura sobre el horizonte). Ejes del mundo: x a la derecha, y hacia arriba, z hacia quien mira.
export function crearCamara() {
  return {
    ox: 0, oy: 0, oz: 0,
    guinada: 0, cabeceo: 0.4, distancia: 1000,
    focal: 1000, cx: 0, cy: 0,
    // Derivados (los llena actualizarCamara): posición, y ejes derecha (d), arriba (a) y frente (f).
    px: 0, py: 0, pz: 0,
    dx: 1, dy: 0, dz: 0,
    ax: 0, ay: 1, az: 0,
    fx: 0, fy: 0, fz: -1,
  };
}

export function actualizarCamara(c) {
  const sg = Math.sin(c.guinada);
  const cg = Math.cos(c.guinada);
  const sc = Math.sin(c.cabeceo);
  const cc = Math.cos(c.cabeceo);
  c.fx = -sg * cc; c.fy = -sc; c.fz = -cg * cc;
  c.dx = cg; c.dy = 0; c.dz = -sg;
  c.ax = -sg * sc; c.ay = cc; c.az = -cg * sc;
  c.px = c.ox - c.fx * c.distancia;
  c.py = c.oy - c.fy * c.distancia;
  c.pz = c.oz - c.fz * c.distancia;
  return c;
}

// Proyecta un punto del mundo a la pantalla. Escribe x, y y profundidad en salida[i..i+2] y devuelve la
// profundidad (distancia a lo largo de la línea de vista; menor que PLANO_CERCANO = detrás de la cámara).
export function proyectar(c, x, y, z, salida, i) {
  const vx = x - c.px;
  const vy = y - c.py;
  const vz = z - c.pz;
  const profundidad = vx * c.fx + vy * c.fy + vz * c.fz;
  const k = c.focal / (profundidad > PLANO_CERCANO ? profundidad : PLANO_CERCANO);
  salida[i] = c.cx + (vx * c.dx + vy * c.dy + vz * c.dz) * k;
  salida[i + 1] = c.cy - (vx * c.ax + vy * c.ay + vz * c.az) * k;
  salida[i + 2] = profundidad;
  return profundidad;
}

// ¿El punto (px, py) cae dentro del polígono? puntos = [x0, y0, x1, y1, …], a partir de «desde», con n vértices
// separados «paso» posiciones (2 si solo hay x e y; 3 si además llevan profundidad). Regla par-impar.
export function puntoEnPoligono(px, py, puntos, desde, n, paso) {
  const salto = paso || 2;
  let dentro = false;
  let j = desde + (n - 1) * salto;
  for (let k = 0; k < n; k += 1) {
    const i = desde + k * salto;
    const xi = puntos[i];
    const yi = puntos[i + 1];
    const xj = puntos[j];
    const yj = puntos[j + 1];
    if ((yi > py) !== (yj > py) && px < ((xj - xi) * (py - yi)) / (yj - yi) + xi) dentro = !dentro;
    j = i;
  }
  return dentro;
}

// Cajas alineadas a los ejes: limites = [minX, minY, minZ, maxX, maxY, maxZ] por caja.
// La caja a queda «delante» de la b si está completa del lado de fuera de una cara de b que mira al ojo:
// entonces b no puede taparla y a debe pintarse después.
export function cajaDelante(limites, a, b, ojoX, ojoY, ojoZ) {
  const A = a * 6;
  const B = b * 6;
  return (
    (limites[A] >= limites[B + 3] - TOLERANCIA && ojoX > limites[B + 3]) ||
    (limites[A + 3] <= limites[B] + TOLERANCIA && ojoX < limites[B]) ||
    (limites[A + 1] >= limites[B + 4] - TOLERANCIA && ojoY > limites[B + 4]) ||
    (limites[A + 4] <= limites[B + 1] + TOLERANCIA && ojoY < limites[B + 1]) ||
    (limites[A + 2] >= limites[B + 5] - TOLERANCIA && ojoZ > limites[B + 5]) ||
    (limites[A + 5] <= limites[B + 2] + TOLERANCIA && ojoZ < limites[B + 2])
  );
}

// Lo mismo para un punto suelto (el centro de un tramo de conexión).
export function puntoDelante(limites, b, x, y, z, ojoX, ojoY, ojoZ) {
  const B = b * 6;
  return (
    (x >= limites[B + 3] && ojoX > limites[B + 3]) ||
    (x <= limites[B] && ojoX < limites[B]) ||
    (y >= limites[B + 4] && ojoY > limites[B + 4]) ||
    (y <= limites[B + 1] && ojoY < limites[B + 1]) ||
    (z >= limites[B + 5] && ojoZ > limites[B + 5]) ||
    (z <= limites[B + 2] && ojoZ < limites[B + 2])
  );
}

export function crearTrabajoDeOrden(n) {
  return { antes: new Uint8Array(n * n), faltan: new Int16Array(n), hecho: new Uint8Array(n) };
}

// Orden de pintado (algoritmo del pintor) de lejos a cerca. Para cada par de cajas que se enciman en pantalla
// decide cuál puede tapar a cuál y hace un orden topológico; los empates se resuelven por profundidad.
// pantalla = [minX, minY, maxX, maxY] por caja; una caja con minX > maxX no se compara (está oculta).
// Escribe los índices en orden[] y no reserva memoria: usa el «trabajo» de crearTrabajoDeOrden.
export function ordenarCajas(n, limites, pantalla, profundidad, ojoX, ojoY, ojoZ, orden, trabajo) {
  const antes = trabajo.antes;
  const faltan = trabajo.faltan;
  const hecho = trabajo.hecho;
  antes.fill(0, 0, n * n);
  faltan.fill(0, 0, n);
  hecho.fill(0, 0, n);
  for (let i = 0; i < n; i += 1) {
    const I = i * 4;
    if (pantalla[I] > pantalla[I + 2]) continue;
    for (let j = i + 1; j < n; j += 1) {
      const J = j * 4;
      if (
        pantalla[J] > pantalla[J + 2] ||
        pantalla[I] > pantalla[J + 2] || pantalla[J] > pantalla[I + 2] ||
        pantalla[I + 1] > pantalla[J + 3] || pantalla[J + 1] > pantalla[I + 3]
      ) continue;
      const iDelante = cajaDelante(limites, i, j, ojoX, ojoY, ojoZ);
      const jDelante = cajaDelante(limites, j, i, ojoX, ojoY, ojoZ);
      if (iDelante === jDelante) continue;
      if (iDelante) {
        antes[j * n + i] = 1;
        faltan[i] += 1;
      } else {
        antes[i * n + j] = 1;
        faltan[j] += 1;
      }
    }
  }
  for (let k = 0; k < n; k += 1) {
    let mejor = -1;
    let mejorLibre = false;
    let mejorProfundidad = 0;
    for (let i = 0; i < n; i += 1) {
      if (hecho[i]) continue;
      const libre = faltan[i] <= 0;
      if (mejor < 0 || (libre && !mejorLibre) || (libre === mejorLibre && profundidad[i] > mejorProfundidad)) {
        mejor = i;
        mejorLibre = libre;
        mejorProfundidad = profundidad[i];
      }
    }
    hecho[mejor] = 1;
    orden[k] = mejor;
    const fila = mejor * n;
    for (let j = 0; j < n; j += 1) {
      if (antes[fila + j]) faltan[j] -= 1;
    }
  }
  return orden;
}

// Distancia mínima de la cámara para que todos los puntos (x, y, z seguidos) queden dentro de un rectángulo
// de medioAncho × medioAlto píxeles centrado en el eje óptico. Usa los ángulos y el objetivo de la cámara.
export function distanciaParaEncuadrar(c, puntos, n, medioAncho, medioAlto) {
  const ancho = medioAncho > 1 ? medioAncho : 1;
  const alto = medioAlto > 1 ? medioAlto : 1;
  let distancia = 0;
  for (let i = 0; i < n; i += 1) {
    const qx = puntos[i * 3] - c.ox;
    const qy = puntos[i * 3 + 1] - c.oy;
    const qz = puntos[i * 3 + 2] - c.oz;
    const lado = Math.abs(qx * c.dx + qy * c.dy + qz * c.dz);
    const altura = Math.abs(qx * c.ax + qy * c.ay + qz * c.az);
    const fondo = qx * c.fx + qy * c.fy + qz * c.fz;
    const porAncho = (lado * c.focal) / ancho - fondo;
    const porAlto = (altura * c.focal) / alto - fondo;
    if (porAncho > distancia) distancia = porAncho;
    if (porAlto > distancia) distancia = porAlto;
  }
  return distancia;
}

// Punto de una curva de Bézier cúbica (una coordenada).
export function bezier(p0, p1, p2, p3, t) {
  const u = 1 - t;
  return u * u * u * p0 + 3 * u * u * t * p1 + 3 * u * t * t * p2 + t * t * t * p3;
}
