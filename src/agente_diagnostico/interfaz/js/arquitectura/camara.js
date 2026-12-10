// Control de la cámara orbital: la pose (guiñada, cabeceo, acercamiento y objetivo), las transiciones suaves
// entre poses, el encuadre automático y el giro lento cuando nadie interactúa.
//
// El acercamiento es un factor sobre la «distancia base» (la que deja toda la escena dentro de la zona útil del
// lienzo): así, al cambiar el tamaño de la ventana, la vista conserva su encuadre.

import {
  DOS_PI, crearCamara, actualizarCamara, distanciaParaEncuadrar, limitar, mezclar, suavizar, acercar,
  diferenciaAngular,
} from './mate.js';
import { VISTA_INICIAL } from './datos.js';

const CAMPO_VISUAL = (32 * Math.PI) / 180;
const CABECEO_MINIMO = 0.1; // nunca se mira la escena desde abajo
const CABECEO_MAXIMO = 1.2;
const ZOOM_MINIMO = 0.36;
const ZOOM_MAXIMO = 2.3;
const AMPLITUD_GIRO = 0.25; // el giro automático es un vaivén de unos 14° a cada lado
const PERIODO_GIRO = 42; // segundos por vaivén completo
const ESPERA_GIRO = 3500; // milisegundos sin interacción antes de reanudar el giro

export function crearControlCamara(geo) {
  const cam = crearCamara();
  const prueba = crearCamara();
  const puntos = new Float32Array(geo.maximoDePuntos * 3);
  const pose = { guinada: VISTA_INICIAL.guinada, cabeceo: VISTA_INICIAL.cabeceo, zoom: 1, ox: 0, oy: 0, oz: 0 };
  const desde = { guinada: 0, cabeceo: 0, zoom: 1, ox: 0, oy: 0, oz: 0 };
  const hasta = { guinada: 0, cabeceo: 0, zoom: 1, ox: 0, oy: 0, oz: 0 };
  const centro = { x: 0, y: 0, z: 0 };
  const vista = { ancho: 0, alto: 0, medioAncho: 1, medioAlto: 1 };
  const giro = { permitido: true, fase: 0, envolvente: 0, reanudar: 0, escala: 1 };
  let distanciaBase = 1000;
  let transcurrido = 0;
  let duracion = 0;
  let enTransicion = false;

  function desvio() {
    return AMPLITUD_GIRO * giro.escala * Math.sin(giro.fase) * giro.envolvente;
  }

  function aplicar() {
    cam.ox = pose.ox; cam.oy = pose.oy; cam.oz = pose.oz;
    cam.guinada = pose.guinada + desvio();
    cam.cabeceo = pose.cabeceo;
    cam.distancia = Math.max(60, distanciaBase * pose.zoom);
    actualizarCamara(cam);
  }

  // Distancia con la que toda la escena cabe en la zona útil, aun en los extremos del giro automático.
  function recalcularBase() {
    const n = geo.puntosParaEncuadrar(null, puntos);
    let minX = Infinity; let minY = Infinity; let minZ = Infinity;
    let maxX = -Infinity; let maxY = -Infinity; let maxZ = -Infinity;
    for (let i = 0; i < n; i += 1) {
      const x = puntos[i * 3]; const y = puntos[i * 3 + 1]; const z = puntos[i * 3 + 2];
      if (x < minX) minX = x;
      if (x > maxX) maxX = x;
      if (y < minY) minY = y;
      if (y > maxY) maxY = y;
      if (z < minZ) minZ = z;
      if (z > maxZ) maxZ = z;
    }
    centro.x = (minX + maxX) / 2; centro.y = (minY + maxY) / 2; centro.z = (minZ + maxZ) / 2;
    prueba.focal = cam.focal;
    prueba.ox = centro.x; prueba.oy = centro.y; prueba.oz = centro.z;
    prueba.cabeceo = VISTA_INICIAL.cabeceo;
    let distancia = 0;
    for (let paso = -1; paso <= 1; paso += 1) {
      prueba.guinada = VISTA_INICIAL.guinada + paso * AMPLITUD_GIRO;
      actualizarCamara(prueba);
      distancia = Math.max(distancia, distanciaParaEncuadrar(prueba, puntos, n, vista.medioAncho, vista.medioAlto));
    }
    distanciaBase = Math.max(200, distancia);
  }

  // Tamaño del lienzo (píxeles CSS) y márgenes que ocupan los controles: la escena se centra en lo que queda.
  function fijarVista(ancho, alto, margenes) {
    vista.ancho = ancho;
    vista.alto = alto;
    const util = Math.max(40, ancho - margenes.izquierda - margenes.derecha);
    const utilAlto = Math.max(40, alto - margenes.arriba - margenes.abajo);
    vista.medioAncho = util / 2;
    vista.medioAlto = utilAlto / 2;
    cam.focal = Math.max(80, alto / 2 / Math.tan(CAMPO_VISUAL / 2));
    cam.cx = margenes.izquierda + util / 2;
    cam.cy = margenes.arriba + utilAlto / 2;
    recalcularBase();
    aplicar();
  }

  function poseInicial() {
    return {
      guinada: VISTA_INICIAL.guinada, cabeceo: VISTA_INICIAL.cabeceo, zoom: 1,
      ox: centro.x, oy: centro.y, oz: centro.z,
    };
  }

  // Pose que encuadra un grupo de piezas. «ocupa» = fracción de la zona útil que deben llenar (0 a 1).
  // «reservaAbajo» = píxeles de la parte baja que tapa otra cosa (el texto del recorrido): el grupo se
  // encuadra en lo que queda arriba, sin mover el centro óptico (así la escena no da saltos).
  function poseDePiezas(indices, guinada, cabeceo, ocupa, zoomMinimo, zoomMaximo, reservaAbajo) {
    const n = geo.puntosParaEncuadrar(indices, puntos);
    let minX = Infinity; let minY = Infinity; let minZ = Infinity;
    let maxX = -Infinity; let maxY = -Infinity; let maxZ = -Infinity;
    for (let i = 0; i < n; i += 1) {
      const x = puntos[i * 3]; const y = puntos[i * 3 + 1]; const z = puntos[i * 3 + 2];
      if (x < minX) minX = x;
      if (x > maxX) maxX = x;
      if (y < minY) minY = y;
      if (y > maxY) maxY = y;
      if (z < minZ) minZ = z;
      if (z > maxZ) maxZ = z;
    }
    prueba.focal = cam.focal;
    prueba.ox = (minX + maxX) / 2; prueba.oy = (minY + maxY) / 2; prueba.oz = (minZ + maxZ) / 2;
    prueba.guinada = guinada;
    prueba.cabeceo = cabeceo;
    actualizarCamara(prueba);
    const reserva = Math.max(0, Math.min(reservaAbajo || 0, vista.medioAlto * 1.2));
    const medioAlto = Math.max(20, vista.medioAlto - reserva / 2);
    const distancia = distanciaParaEncuadrar(prueba, puntos, n, vista.medioAncho * ocupa, medioAlto * ocupa);
    const zoom = limitar(distancia / distanciaBase, zoomMinimo, zoomMaximo);
    // Para que el grupo quede más arriba en pantalla, la cámara apunta un poco más abajo.
    const corrimiento = ((reserva / 2) * distanciaBase * zoom) / prueba.focal;
    return {
      guinada, cabeceo, zoom,
      ox: prueba.ox - prueba.ax * corrimiento,
      oy: prueba.oy - prueba.ay * corrimiento,
      oz: prueba.oz - prueba.az * corrimiento,
    };
  }

  function copiar(origen, destino) {
    destino.guinada = origen.guinada; destino.cabeceo = origen.cabeceo; destino.zoom = origen.zoom;
    destino.ox = origen.ox; destino.oy = origen.oy; destino.oz = origen.oz;
  }

  // Lleva la cámara a una pose. Con segundos = 0 llega de inmediato.
  function irA(destino, segundos) {
    absorberGiro();
    copiar(pose, desde);
    copiar(destino, hasta);
    hasta.cabeceo = limitar(hasta.cabeceo, CABECEO_MINIMO, CABECEO_MAXIMO);
    hasta.zoom = limitar(hasta.zoom, ZOOM_MINIMO, ZOOM_MAXIMO);
    hasta.guinada = desde.guinada + diferenciaAngular(desde.guinada, hasta.guinada);
    if (segundos > 0) {
      transcurrido = 0;
      duracion = segundos;
      enTransicion = true;
    } else {
      copiar(hasta, pose);
      enTransicion = false;
      aplicar();
    }
  }

  function terminar() {
    if (enTransicion) {
      copiar(hasta, pose);
      enTransicion = false;
    }
    aplicar();
  }

  // Suma el desvío del giro automático a la pose y lo deja en cero: la vista no se mueve, pero desde aquí la
  // pose es exactamente lo que se ve. El vaivén volverá a empezar despacio desde este punto.
  function absorberGiro() {
    if (giro.envolvente !== 0 || giro.fase !== 0) {
      pose.guinada += desvio();
      giro.envolvente = 0;
      giro.fase = 0;
    }
  }

  // La persona tomó el control: el giro automático se pausa sin dar un salto.
  function tocar(ahora) {
    absorberGiro();
    giro.reanudar = ahora + ESPERA_GIRO;
  }

  function girar(deltaGuinada, deltaCabeceo, ahora) {
    if (enTransicion) {
      enTransicion = false;
    }
    tocar(ahora);
    pose.guinada += deltaGuinada;
    pose.cabeceo = limitar(pose.cabeceo + deltaCabeceo, CABECEO_MINIMO, CABECEO_MAXIMO);
    aplicar();
  }

  function acercarPor(factor, ahora) {
    tocar(ahora);
    if (enTransicion) hasta.zoom = limitar(hasta.zoom * factor, ZOOM_MINIMO, ZOOM_MAXIMO);
    pose.zoom = limitar(pose.zoom * factor, ZOOM_MINIMO, ZOOM_MAXIMO);
    aplicar();
  }

  function permitirGiro(si, ahora) {
    if (!si) tocar(ahora);
    giro.permitido = si;
    if (si) giro.reanudar = ahora;
  }

  // Avanza transiciones y giro. Devuelve true si la cámara se movió.
  function avanzar(segundos, ahora) {
    let movio = false;
    if (enTransicion) {
      transcurrido += segundos;
      const k = suavizar(duracion > 0 ? transcurrido / duracion : 1);
      pose.guinada = mezclar(desde.guinada, hasta.guinada, k);
      pose.cabeceo = mezclar(desde.cabeceo, hasta.cabeceo, k);
      pose.zoom = mezclar(desde.zoom, hasta.zoom, k);
      pose.ox = mezclar(desde.ox, hasta.ox, k);
      pose.oy = mezclar(desde.oy, hasta.oy, k);
      pose.oz = mezclar(desde.oz, hasta.oz, k);
      if (transcurrido >= duracion) {
        copiar(hasta, pose);
        enTransicion = false;
      }
      movio = true;
    }
    if (giro.permitido && !enTransicion && ahora >= giro.reanudar && segundos > 0) {
      giro.fase = (giro.fase + (segundos * DOS_PI) / PERIODO_GIRO) % DOS_PI;
      giro.envolvente = acercar(giro.envolvente, 1, segundos, 0.8);
      movio = true;
    }
    aplicar();
    return movio;
  }

  return {
    cam, pose, vista, giro,
    fijarVista, recalcularBase, poseInicial, poseDePiezas, irA, terminar, tocar, girar, acercarPor, permitirGiro,
    avanzar, aplicar,
    enTransicion: () => enTransicion,
  };
}
