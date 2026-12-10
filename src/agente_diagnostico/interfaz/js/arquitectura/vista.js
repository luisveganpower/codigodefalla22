// Vista 3D de la arquitectura del agente. Punto de unión con la aplicación:
//
//   const vista = montarArquitectura(contenedor, { configuracion, catalogo });
//   …
//   vista.desmontar();
//
// El dibujo es una función pura del estado (dibujar). Un ciclo con requestAnimationFrame mueve lo continuo
// (giro lento, pulsos, transiciones); si el navegador lo pausa, o si la persona pidió reducir el movimiento,
// cada cambio se pinta de inmediato en un cuadro estático.

import { PIEZAS, RECORRIDO, SEPARACION, DESCRIPCION_LIENZO, indiceDePieza } from './datos.js';
import { PLANO_CERCANO, acercar, limitar, mezclar } from './mate.js';
import { crearGeometria } from './geometria.js';
import { crearEscena } from './escena.js';
import { crearRotulos } from './rotulos.js';
import { crearControlCamara } from './camara.js';
import { leerTema, crearPaleta } from './colores.js';
import { estadoEnVivo } from './en_vivo.js';
import { crearPanel } from './panel.js';
import { crearControles } from './controles.js';
import { crearRecorrido } from './recorrido.js';
import { conectarGestos } from './gestos.js';
import { crear, vaciar } from './dom.js';

const instancias = new WeakMap();
let ultima = null;
let serie = 0;

// La última vista montada (o null). Sirve para pruebas desde la consola.
export function instanciaActual() {
  return ultima;
}

// contenedor: un elemento vacío que ya tiene tamaño. contexto: { configuracion, catalogo } (cualquiera puede
// ser null) y, opcional, { presentacion: true }. Devuelve un objeto con desmontar().
export function montarArquitectura(contenedor, contexto) {
  if (!contenedor || contenedor.nodeType !== 1) {
    throw new TypeError('montarArquitectura necesita un elemento contenedor.');
  }
  const previa = instancias.get(contenedor);
  if (previa) previa.desmontar();
  vaciar(contenedor);
  serie += 1;

  const corte = new AbortController();
  const senal = corte.signal;
  const opciones = { signal: senal };
  const presentacion = Boolean(contexto && contexto.presentacion);
  const pideMenosMovimiento = window.matchMedia('(prefers-reduced-motion: reduce)');

  // Modelo
  const geo = crearGeometria();
  const nPiezas = geo.nPiezas;
  const nCon = geo.nConexiones;
  const elevacion = new Float32Array(nPiezas);
  const estado = {
    resalte: new Float32Array(nPiezas), tenue: new Float32Array(nPiezas), rotulo: new Float32Array(nPiezas).fill(1),
    activa: new Float32Array(nCon), tenueCon: new Float32Array(nCon),
    sentido: new Int8Array(nCon).fill(1), apagada: new Uint8Array(nCon),
    tiempo: 0, pulsos: true, grosor: 1, foco: -1,
  };
  const meta = {
    resalte: new Float32Array(nPiezas), tenue: new Float32Array(nPiezas), elevacion: new Float32Array(nPiezas),
    activa: new Float32Array(nCon), tenueCon: new Float32Array(nCon),
  };
  const enPaso = new Uint8Array(nPiezas);
  const flujoDelPaso = new Int8Array(nCon);
  const esVecina = new Uint8Array(nPiezas);
  const indicesDelPaso = RECORRIDO.map((paso) => paso.piezas.map(indiceDePieza));
  let separacion = SEPARACION.inicial;
  let separacionMeta = SEPARACION.inicial;
  geo.recalcular(separacion, elevacion);
  const escena = crearEscena(geo);
  const rotulos = crearRotulos(geo, escena);
  const camara = crearControlCamara(geo);

  // Estado de la interacción
  const cursor = { dentro: false, x: 0, y: 0 };
  const tamano = { ancho: 0, alto: 0, dpr: 1 };
  const tarjetaPuesta = { pieza: -1, x: 0, y: 0 };
  let sobre = -1; // pieza bajo el cursor
  let enLista = -1; // pieza resaltada desde el panel
  let fijada = -1;
  let pasoMostrado = -1;
  let zoomPrevio = 1;
  let giroActivo = !pideMenosMovimiento.matches;
  let panelVisible = true;
  let reencuadrePendiente = false;
  let vivo = estadoEnVivo(contexto);
  let tema = null;
  let paleta = null;
  let montada = true;
  let enPantalla = true;
  let idCuadro = 0;
  let marcaAnterior = 0;
  let ultimoCuadro = -1e9;
  let escalaTexto = 1;
  let api = null;

  // Árbol del documento
  const recorrido = crearRecorrido(alCambiarRecorrido);
  const controles = crearControles({
    recorrido: () => (recorrido.activo() ? recorrido.terminar() : recorrido.ir(0)),
    inicio: vistaInicial,
    giro: () => ponerGiro(!giroActivo),
    completa: alternarPantallaCompleta,
    panel: () => ponerPanel(!panelVisible),
    separar: (valor) => {
      separacionMeta = limitar(valor, SEPARACION.minima, SEPARACION.maxima);
      reencuadrePendiente = true;
      refrescar();
    },
    anterior: () => recorrido.anterior(),
    siguiente: () => recorrido.siguiente(),
    reproducir: () => recorrido.reproducir(!recorrido.reproduciendo()),
    terminar: () => recorrido.terminar(),
    irAPaso: (n) => recorrido.ir(n),
  }, senal);
  const panel = crearPanel({
    elegir: (i) => fijar(i),
    resaltar: (i) => {
      if (enLista === i) return;
      enLista = i;
      alCambiarFoco();
    },
    soltar: () => {
      fijar(-1);
      lienzo.focus({ preventScroll: true });
    },
  }, senal);

  const idDescripcion = `arq-descripcion-${serie}`;
  const idTarjeta = `arq-tarjeta-${serie}`;
  controles.tarjeta.id = idTarjeta;
  panel.botones.forEach((b) => b.setAttribute('aria-describedby', idTarjeta));
  const lienzo = crear('canvas', {
    clase: 'arq-lienzo', tabindex: '0', role: 'img',
    'aria-label': 'Vista en tres dimensiones de la arquitectura del agente',
    'aria-describedby': idDescripcion,
  });
  const descripcion = crear('p', { clase: 'arq-solo-lectores', id: idDescripcion },
    `${DESCRIPCION_LIENZO} Con el lienzo enfocado, las flechas giran la vista y las teclas más y menos la acercan o la alejan.`);
  const escenario = crear('div', { clase: 'arq-escenario' },
    controles.barra, lienzo, descripcion, controles.nota, controles.ayuda, controles.recorrido, controles.tarjeta);
  const raiz = crear('div', { clase: `arq-raiz${presentacion ? ' arq-presentacion' : ''}` }, escenario, panel.nodo);
  contenedor.appendChild(raiz);
  const ctx = lienzo.getContext('2d');

  // Colores y datos en vivo
  function aplicarVivo() {
    paleta = crearPaleta(tema, vivo);
    for (let c = 0; c < nCon; c += 1) {
      const de = PIEZAS[geo.de[c]].id;
      const a = PIEZAS[geo.a[c]].id;
      estado.apagada[c] = vivo.apagadas.includes(de) || vivo.apagadas.includes(a) ? 1 : 0;
    }
    panel.actualizarVivo(vivo);
    controles.ponerNota(presentacion && vivo.hayDatos ? '' : vivo.nota);
    if (ctx && tamano.ancho) rotulos.medir(ctx, paleta.fuente, escalaTexto, vivo);
  }

  function recargarTema() {
    if (!montada) return;
    tema = leerTema(raiz);
    aplicarVivo();
    refrescar(true);
  }

  // Resaltes: qué piezas y conexiones brillan y cuáles se atenúan según el modo (recorrido, pieza fijada, cursor).
  function calcularMetas() {
    const paso = recorrido.paso();
    const foco = sobre >= 0 ? sobre : enLista;
    estado.foco = foco;
    for (let i = 0; i < nPiezas; i += 1) {
      let resalte = 0;
      let tenue = 0;
      let rotulo = 1;
      let sube = 0;
      if (paso >= 0) {
        if (enPaso[i]) { resalte = 1; sube = 0.5; } else { tenue = 1; rotulo = 0; }
        if (i === fijada) { resalte = 1; tenue = 0; rotulo = 1; sube = 1; }
      } else if (fijada >= 0) {
        if (i === fijada) { resalte = 1; sube = 1; } else if (esVecina[i]) resalte = 0.3;
        else { tenue = 0.55; rotulo = 0.55; }
      }
      if (i === foco) { resalte = 1; tenue = 0; rotulo = 1; sube = 1; }
      meta.resalte[i] = resalte;
      meta.tenue[i] = tenue;
      meta.elevacion[i] = sube;
      estado.rotulo[i] = rotulo;
    }
    for (let c = 0; c < nCon; c += 1) {
      let activa = 0;
      let tenue = 0;
      let sentido = geo.doble[c] ? 2 : 1;
      if (paso >= 0) {
        if (flujoDelPaso[c]) { activa = 1; sentido = flujoDelPaso[c]; } else tenue = 1;
      } else if (fijada >= 0) {
        if (geo.de[c] === fijada || geo.a[c] === fijada) activa = 1;
        else tenue = 0.6;
      }
      if (foco >= 0 && (geo.de[c] === foco || geo.a[c] === foco)) { activa = 1; tenue = Math.min(tenue, 0.2); }
      meta.activa[c] = activa;
      meta.tenueCon[c] = tenue;
      estado.sentido[c] = sentido;
    }
  }

  function prepararPaso(paso) {
    enPaso.fill(0);
    flujoDelPaso.fill(0);
    if (paso < 0) return;
    indicesDelPaso[paso].forEach((i) => { enPaso[i] = 1; });
    RECORRIDO[paso].flujo.forEach(([origen, destino]) => {
      const de = indiceDePieza(origen);
      const a = indiceDePieza(destino);
      for (let c = 0; c < nCon; c += 1) {
        if (geo.de[c] === de && geo.a[c] === a) flujoDelPaso[c] = flujoDelPaso[c] === -1 ? 2 : flujoDelPaso[c] || 1;
        else if (geo.de[c] === a && geo.a[c] === de) flujoDelPaso[c] = flujoDelPaso[c] === 1 ? 2 : flujoDelPaso[c] || -1;
      }
    });
  }

  // Cámara
  const segundosDe = (s) => (pideMenosMovimiento.matches ? 0 : s);

  function poseDeFijada() {
    const grupo = [fijada].concat(geo.vecinas[fijada]);
    const pose = camara.poseDePiezas(grupo, camara.pose.guinada, camara.pose.cabeceo, 0.86, 0.5, 0.82, 0);
    const k = (geo.primeraPieza + fijada) * 6;
    const lim = geo.limites;
    pose.ox = mezclar(pose.ox, (lim[k] + lim[k + 3]) / 2, 0.55);
    pose.oy = mezclar(pose.oy, (lim[k + 1] + lim[k + 4]) / 2, 0.55);
    pose.oz = mezclar(pose.oz, (lim[k + 2] + lim[k + 5]) / 2, 0.55);
    return pose;
  }

  function poseDelPaso(paso) {
    const datos = RECORRIDO[paso];
    const reserva = Math.max(0, controles.recorrido.offsetHeight - 30);
    return camara.poseDePiezas(indicesDelPaso[paso], datos.camara.guinada, datos.camara.cabeceo, 0.8, 0.42, 1, reserva);
  }

  // Lleva la cámara a donde corresponde según el modo. Sirve al cambiar de modo, de tamaño o de separación.
  function reencuadrar(segundos) {
    if (recorrido.activo()) camara.irA(poseDelPaso(recorrido.paso()), segundos);
    else if (fijada >= 0) camara.irA(poseDeFijada(), segundos);
  }

  function vistaInicial() {
    if (recorrido.activo()) {
      camara.irA(poseDelPaso(recorrido.paso()), segundosDe(0.8));
    } else {
      zoomPrevio = 1;
      if (fijada >= 0) fijar(-1, true);
      camara.irA(camara.poseInicial(), segundosDe(0.8));
    }
    refrescar();
  }

  function fijar(i, sinCamara) {
    if (i === fijada) return;
    const antes = fijada;
    fijada = i;
    esVecina.fill(0);
    if (i >= 0) geo.vecinas[i].forEach((v) => { esVecina[v] = 1; });
    panel.mostrar(i);
    if (i >= 0 && !panelVisible) ponerPanel(true);
    if (!recorrido.activo() && !sinCamara) {
      if (i >= 0) {
        if (antes < 0) zoomPrevio = camara.pose.zoom;
        camara.irA(poseDeFijada(), segundosDe(0.75));
      } else {
        const pose = camara.poseInicial();
        pose.guinada = camara.pose.guinada;
        pose.cabeceo = camara.pose.cabeceo;
        pose.zoom = zoomPrevio;
        camara.irA(pose, segundosDe(0.7));
      }
    }
    calcularMetas();
    refrescar();
  }

  function estadoDelRecorrido() {
    const paso = recorrido.paso();
    const datos = paso >= 0 ? RECORRIDO[paso] : null;
    return {
      activo: paso >= 0, paso, reproduciendo: recorrido.reproduciendo(),
      aclaracion: datos && datos.aclaracionSinIa && vivo.modo === 'ninguno' ? datos.aclaracionSinIa : '',
    };
  }

  function alCambiarRecorrido() {
    if (!montada) return;
    const paso = recorrido.paso();
    controles.ponerRecorrido(estadoDelRecorrido());
    raiz.classList.toggle('arq-en-recorrido', paso >= 0);
    if (paso !== pasoMostrado) {
      const entra = pasoMostrado < 0;
      pasoMostrado = paso;
      if (fijada >= 0) {
        fijada = -1;
        esVecina.fill(0);
        panel.mostrar(-1);
      }
      prepararPaso(paso);
      if (paso >= 0) {
        if (entra) zoomPrevio = 1;
        camara.irA(poseDelPaso(paso), segundosDe(1.15));
      } else {
        camara.irA(camara.poseInicial(), segundosDe(0.9));
      }
    }
    controles.ponerAvance(recorrido.avance());
    calcularMetas();
    refrescar();
  }

  // Barra, panel, giro y pantalla completa
  function ponerBarra() {
    controles.ponerBarra({
      giro: giroActivo && !pideMenosMovimiento.matches,
      sinMovimiento: pideMenosMovimiento.matches,
      completa: document.fullscreenElement === raiz,
      puedeCompleta: Boolean(document.fullscreenEnabled && raiz.requestFullscreen),
      panel: panelVisible,
      separacion: separacionMeta,
    });
  }

  function ponerGiro(si) {
    giroActivo = si;
    camara.permitirGiro(si && !pideMenosMovimiento.matches, performance.now());
    ponerBarra();
    refrescar();
  }

  function ponerPanel(si) {
    panelVisible = si;
    raiz.classList.toggle('arq-sin-panel', !si);
    ponerBarra();
  }

  function alternarPantallaCompleta() {
    const salida = document.fullscreenElement === raiz
      ? document.exitFullscreen()
      : raiz.requestFullscreen && raiz.requestFullscreen();
    if (salida && typeof salida.catch === 'function') salida.catch(() => {});
  }

  // Cursor y tarjeta
  function alCambiarFoco() {
    lienzo.classList.toggle('arq-sobre-pieza', sobre >= 0);
    panel.marcar(sobre >= 0 ? sobre : -1);
    calcularMetas();
    refrescar();
  }

  function detectarSobre() {
    let i = -1;
    if (cursor.dentro && !gestos.arrastrando()) {
      i = rotulos.rotuloEn(cursor.x, cursor.y);
      if (i < 0) i = escena.piezaEn(cursor.x, cursor.y);
    }
    if (i !== sobre) {
      sobre = i;
      lienzo.classList.toggle('arq-sobre-pieza', sobre >= 0);
      panel.marcar(sobre);
      calcularMetas();
    }
  }

  function colocarTarjeta() {
    const foco = sobre >= 0 ? sobre : enLista;
    if (foco < 0 || gestos.arrastrando()) {
      controles.ocultarTarjeta();
      tarjetaPuesta.pieza = -1;
      return;
    }
    const x = sobre >= 0 ? cursor.x : escena.anclas[foco * 3] + 6;
    const y = sobre >= 0 ? cursor.y : escena.anclas[foco * 3 + 1] - 6;
    if (tarjetaPuesta.pieza === foco && Math.abs(tarjetaPuesta.x - x) < 0.5 && Math.abs(tarjetaPuesta.y - y) < 0.5) return;
    tarjetaPuesta.pieza = foco;
    tarjetaPuesta.x = x;
    tarjetaPuesta.y = y;
    controles.mostrarTarjeta(foco, x, y, tamano.ancho, tamano.alto, vivo);
  }

  // Animación
  // Lleva un valor hacia su meta; con segundos < 0 llega de golpe.
  function animar(actual, destino, segundos, rapidez, umbral) {
    if (segundos < 0 || Math.abs(destino - actual) < umbral) return destino;
    return acercar(actual, destino, segundos, rapidez);
  }

  function avanzar(segundos, ahora) {
    let geometria = false;
    for (let i = 0; i < nPiezas; i += 1) {
      estado.resalte[i] = animar(estado.resalte[i], meta.resalte[i], segundos, 13, 0.004);
      estado.tenue[i] = animar(estado.tenue[i], meta.tenue[i], segundos, 8, 0.004);
      const sube = animar(elevacion[i], meta.elevacion[i], segundos, 11, 0.004);
      if (sube !== elevacion[i]) {
        elevacion[i] = sube;
        geometria = true;
      }
    }
    for (let c = 0; c < nCon; c += 1) {
      estado.activa[c] = animar(estado.activa[c], meta.activa[c], segundos, 12, 0.004);
      estado.tenueCon[c] = animar(estado.tenueCon[c], meta.tenueCon[c], segundos, 8, 0.004);
    }
    const nueva = animar(separacion, separacionMeta, segundos, 9, 0.2);
    const cambioSeparacion = nueva !== separacion;
    if (cambioSeparacion) {
      separacion = nueva;
      geometria = true;
    }
    if (geometria) geo.recalcular(separacion, elevacion);
    if (cambioSeparacion) camara.recalcularBase();
    if (reencuadrePendiente && separacion === separacionMeta) {
      reencuadrePendiente = false;
      reencuadrar(segundos < 0 ? 0 : segundosDe(0.5));
    }
    if (sobre >= 0 || enLista >= 0 || gestos.arrastrando()) camara.tocar(ahora);
    const escalaGiro = recorrido.activo() || fijada >= 0 ? 0.4 : 1;
    camara.giro.escala = animar(camara.giro.escala, escalaGiro, segundos, 1.6, 0.002);
    if (segundos < 0) camara.terminar();
    else camara.avanzar(segundos, ahora);
    if (segundos > 0) estado.tiempo += segundos;
    if (recorrido.reproduciendo()) controles.ponerAvance(recorrido.avance());
  }

  // Pinta un cuadro con el estado tal como está. «alInstante» termina los desvanecidos de los rótulos.
  function dibujar(alInstante) {
    if (!montada || !ctx || tamano.ancho < 2 || tamano.alto < 2) return;
    ctx.setTransform(tamano.dpr, 0, 0, tamano.dpr, 0, 0);
    ctx.clearRect(0, 0, tamano.ancho, tamano.alto);
    escena.preparar(camara.cam);
    detectarSobre();
    rotulos.acomodar(estado, tamano.ancho, tamano.alto);
    if (alInstante) rotulos.avanzar(-1);
    escena.dibujar(ctx, paleta, estado);
    rotulos.dibujar(ctx, paleta, estado);
    colocarTarjeta();
  }

  const animable = () => montada && enPantalla && !pideMenosMovimiento.matches && document.visibilityState === 'visible';

  function cuadro(marca) {
    idCuadro = 0;
    if (!montada) return;
    const segundos = limitar((marca - marcaAnterior) / 1000, 0, 0.1);
    marcaAnterior = marca;
    ultimoCuadro = marca;
    avanzar(segundos, marca);
    rotulos.avanzar(segundos);
    dibujar(false);
    if (animable()) idCuadro = requestAnimationFrame(cuadro);
  }

  function arrancar() {
    if (idCuadro || !animable()) return;
    marcaAnterior = performance.now();
    idCuadro = requestAnimationFrame(cuadro);
  }

  function detener() {
    if (idCuadro) cancelAnimationFrame(idCuadro);
    idCuadro = 0;
  }

  // Después de cualquier cambio: si el ciclo está vivo, él lo pinta; si no, se pinta ya, sin transición.
  function refrescar(forzar) {
    if (!montada) return;
    const ahora = performance.now();
    const cicloVivo = idCuadro !== 0 && ahora - ultimoCuadro < 400;
    if (cicloVivo && !forzar) return;
    if (cicloVivo) {
      dibujar(false);
      return;
    }
    avanzar(-1, ahora);
    const antes = sobre;
    dibujar(true);
    if (sobre !== antes) {
      // Al pintar se descubrió otra pieza bajo el cursor: se repite para que su resalte ya se vea.
      avanzar(-1, ahora);
      dibujar(true);
    }
    arrancar();
  }

  // Tamaño
  function margenes() {
    const barra = controles.barra.offsetHeight || 44;
    return { arriba: barra + 30, abajo: 34, izquierda: 26, derecha: 26 };
  }

  function ajustarTamano() {
    if (!montada) return;
    raiz.classList.toggle('arq-angosta', raiz.clientWidth < 800);
    raiz.classList.toggle('arq-compacta', escenario.clientWidth < 720);
    const ancho = escenario.clientWidth;
    const alto = escenario.clientHeight;
    if (ancho < 2 || alto < 2 || !ctx) {
      tamano.ancho = 0;
      tamano.alto = 0;
      return;
    }
    const dpr = limitar(window.devicePixelRatio || 1, 1, 2);
    const pxAncho = Math.round(ancho * dpr);
    const pxAlto = Math.round(alto * dpr);
    if (lienzo.width !== pxAncho || lienzo.height !== pxAlto) {
      lienzo.width = pxAncho;
      lienzo.height = pxAlto;
    }
    tamano.ancho = ancho;
    tamano.alto = alto;
    tamano.dpr = dpr;
    escalaTexto = limitar(Math.min(ancho / 1000, alto / 600), 0.9, 1.5);
    estado.grosor = limitar(Math.min(ancho / 1150, alto / 680), 0.9, 1.7);
    rotulos.medir(ctx, paleta.fuente, escalaTexto, vivo);
    camara.fijarVista(ancho, alto, margenes());
    reencuadrar(0);
    refrescar(true);
  }

  // Teclado: flechas giran, + y - acercan, 0 o Inicio restablecen, Escape suelta, AvPág y RePág mueven el recorrido.
  function alTecla(evento) {
    const ahora = performance.now();
    switch (evento.key) {
      case 'ArrowLeft': camara.girar(-0.1, 0, ahora); break;
      case 'ArrowRight': camara.girar(0.1, 0, ahora); break;
      case 'ArrowUp': camara.girar(0, 0.06, ahora); break;
      case 'ArrowDown': camara.girar(0, -0.06, ahora); break;
      case '+': case '=': camara.acercarPor(0.88, ahora); break;
      case '-': case '_': camara.acercarPor(1.14, ahora); break;
      case '0': case 'Home': vistaInicial(); break;
      case 'Enter': case ' ':
        if (sobre >= 0) fijar(sobre);
        else if (recorrido.activo() && evento.key === ' ') recorrido.reproducir(!recorrido.reproduciendo());
        else return false;
        break;
      default: return alTeclaGeneral(evento);
    }
    refrescar();
    return true;
  }

  function alTeclaGeneral(evento) {
    if (evento.key === 'Escape') {
      if (fijada >= 0) fijar(-1);
      else if (recorrido.activo()) recorrido.terminar();
      else return false;
      return true;
    }
    if (evento.key === 'PageDown') {
      if (recorrido.activo()) recorrido.siguiente();
      else recorrido.ir(0);
      return true;
    }
    if (evento.key === 'PageUp' && recorrido.activo()) {
      recorrido.anterior();
      return true;
    }
    return false;
  }

  const gestos = conectarGestos(lienzo, {
    arrastrar: (dx, dy) => {
      camara.girar(-dx * 0.0065, dy * 0.0045, performance.now());
      refrescar();
    },
    acercar: (factor) => {
      camara.acercarPor(factor, performance.now());
      refrescar();
    },
    mover: (x, y) => {
      cursor.dentro = true;
      cursor.x = x;
      cursor.y = y;
      refrescar();
    },
    salir: () => {
      cursor.dentro = false;
      refrescar();
    },
    pulsar: (x, y) => {
      escena.preparar(camara.cam);
      let i = rotulos.rotuloEn(x, y);
      if (i < 0) i = escena.piezaEn(x, y);
      fijar(i);
    },
    dobleClic: vistaInicial,
    tecla: alTecla,
  }, senal);

  // Oyentes generales (todos se cortan con la misma señal al desmontar)
  (presentacion ? document : raiz).addEventListener('keydown', (evento) => {
    if (evento.defaultPrevented || evento.altKey || evento.ctrlKey || evento.metaKey) return;
    const destino = evento.target;
    const escribiendo = destino && destino.nodeType === 1 && /^(INPUT|TEXTAREA|SELECT)$/.test(destino.tagName) && destino.type !== 'range';
    if (escribiendo || destino === lienzo) return;
    if (alTeclaGeneral(evento)) evento.preventDefault();
  }, opciones);
  document.addEventListener('tema-cambiado', recargarTema, opciones);
  document.addEventListener('visibilitychange', () => {
    if (document.visibilityState === 'visible') {
      arrancar();
    } else {
      detener();
      if (recorrido.reproduciendo()) recorrido.reproducir(false);
    }
  }, opciones);
  document.addEventListener('fullscreenchange', ponerBarra, opciones);
  pideMenosMovimiento.addEventListener('change', () => {
    camara.permitirGiro(giroActivo && !pideMenosMovimiento.matches, performance.now());
    estado.pulsos = !pideMenosMovimiento.matches;
    ponerBarra();
    if (pideMenosMovimiento.matches) detener();
    refrescar(true);
  }, opciones);

  const observadorDeTamano = new ResizeObserver(ajustarTamano);
  observadorDeTamano.observe(raiz);
  observadorDeTamano.observe(escenario);
  observadorDeTamano.observe(controles.barra);
  // Por si el tema cambia sin el evento (alguien toca el atributo directamente).
  const observadorDeTema = new MutationObserver(recargarTema);
  observadorDeTema.observe(document.documentElement, { attributes: true, attributeFilter: ['data-tema', 'class'] });
  const observadorDeVista = typeof IntersectionObserver === 'function'
    ? new IntersectionObserver((entradas) => {
      enPantalla = entradas[entradas.length - 1].isIntersecting;
      if (enPantalla) arrancar();
      else detener();
    })
    : null;
  if (observadorDeVista) observadorDeVista.observe(raiz);

  function desmontar() {
    if (!montada) return;
    montada = false;
    detener();
    recorrido.destruir();
    corte.abort();
    observadorDeTamano.disconnect();
    observadorDeTema.disconnect();
    if (observadorDeVista) observadorDeVista.disconnect();
    if (document.fullscreenElement === raiz && document.exitFullscreen) {
      const salida = document.exitFullscreen();
      if (salida && typeof salida.catch === 'function') salida.catch(() => {});
    }
    vaciar(contenedor);
    if (instancias.get(contenedor) === api) instancias.delete(contenedor);
    if (ultima === api) ultima = null;
  }

  // Arranque
  estado.pulsos = !pideMenosMovimiento.matches;
  camara.permitirGiro(giroActivo, performance.now());
  tema = leerTema(raiz);
  aplicarVivo();
  calcularMetas();
  ponerBarra();
  controles.ponerRecorrido(estadoDelRecorrido());
  if (!ctx) {
    escenario.appendChild(crear('p', { clase: 'arq-aviso-lienzo' },
      'Este navegador no puede dibujar la vista 3D. La lista de piezas del panel tiene la misma información.'));
  }
  ajustarTamano();

  api = {
    desmontar,
    // Datos en vivo nuevos sin volver a montar (mismo formato que el contexto de montarArquitectura).
    actualizar(nuevo) {
      if (!montada) return;
      vivo = estadoEnVivo(nuevo);
      aplicarVivo();
      controles.ponerRecorrido(estadoDelRecorrido());
      calcularMetas();
      refrescar(true);
    },
    // Apoyo para pruebas
    piezas() {
      const hay = montada && tamano.ancho >= 2;
      if (hay) escena.preparar(camara.cam);
      return PIEZAS.map((pieza, i) => {
        const x = escena.centros[i * 3];
        const y = escena.centros[i * 3 + 1];
        return {
          id: pieza.id,
          nombre: pieza.nombre,
          x: Math.round(x * 10) / 10,
          y: Math.round(y * 10) / 10,
          visible: hay && escena.centros[i * 3 + 2] > PLANO_CERCANO && x >= 0 && x <= tamano.ancho && y >= 0 && y <= tamano.alto,
        };
      });
    },
    seleccionar(id) {
      if (!montada) return false;
      const i = id === null || id === undefined || id === '' ? -1 : indiceDePieza(String(id));
      if (i < 0 && id !== null && id !== undefined && id !== '') return false;
      fijar(i);
      return true;
    },
    // n de 1 a 8 abre ese paso; 0 (o nada) sale del recorrido. Devuelve el paso en que quedó.
    pasoRecorrido(n) {
      if (!montada) return 0;
      const numero = Number(n);
      if (Number.isFinite(numero) && numero >= 1) recorrido.ir(numero - 1);
      else recorrido.terminar();
      return recorrido.paso() + 1;
    },
    dibujar() {
      if (!montada) return;
      dibujar(true);
    },
    estado() {
      return {
        montada,
        fijada: fijada >= 0 ? PIEZAS[fijada].id : null,
        sobre: sobre >= 0 ? PIEZAS[sobre].id : null,
        paso: recorrido.paso() + 1,
        reproduciendo: recorrido.reproduciendo(),
        cicloActivo: idCuadro !== 0,
        ancho: tamano.ancho,
        alto: tamano.alto,
        escala: tamano.dpr,
        separacion: separacionMeta,
        giro: giroActivo && !pideMenosMovimiento.matches,
        panel: panelVisible,
        modo: vivo.modo,
        guinada: camara.cam.guinada,
        cabeceo: camara.cam.cabeceo,
        distancia: camara.cam.distancia,
      };
    },
  };
  instancias.set(contenedor, api);
  ultima = api;
  return api;
}
