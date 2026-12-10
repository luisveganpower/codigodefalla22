// Gestos sobre el lienzo con eventos de puntero: funciona igual con ratón, panel táctil y pantalla táctil.
// Arrastrar gira, la rueda o el pellizco acercan, un toque sin arrastre «pulsa» y el doble clic restablece.

const UMBRAL_ARRASTRE = 5; // píxeles que hay que moverse para que cuente como arrastre y no como clic

// acciones = { arrastrar(dx, dy), acercar(factor), mover(x, y), salir(), pulsar(x, y), dobleClic(), tecla(evento) }
export function conectarGestos(lienzo, acciones, senal) {
  const opciones = { signal: senal };
  const punteros = new Map();
  let inicioX = 0;
  let inicioY = 0;
  let movido = false;
  let separacion = 0;

  function posicion(evento) {
    const caja = lienzo.getBoundingClientRect();
    return { x: evento.clientX - caja.left, y: evento.clientY - caja.top };
  }

  function distanciaEntrePunteros() {
    const [a, b] = Array.from(punteros.values());
    return Math.hypot(a.x - b.x, a.y - b.y);
  }

  lienzo.addEventListener('pointerdown', (evento) => {
    if (evento.pointerType === 'mouse' && evento.button !== 0) return;
    const p = posicion(evento);
    punteros.set(evento.pointerId, p);
    try {
      lienzo.setPointerCapture(evento.pointerId);
    } catch (error) {
      // Sin captura el arrastre sigue funcionando mientras el puntero no salga del lienzo.
    }
    if (punteros.size === 1) {
      inicioX = p.x;
      inicioY = p.y;
      movido = false;
    } else if (punteros.size === 2) {
      separacion = distanciaEntrePunteros();
      movido = true;
    }
  }, opciones);

  lienzo.addEventListener('pointermove', (evento) => {
    const p = posicion(evento);
    const previo = punteros.get(evento.pointerId);
    if (!previo) {
      if (evento.pointerType !== 'touch') acciones.mover(p.x, p.y);
      return;
    }
    const dx = p.x - previo.x;
    const dy = p.y - previo.y;
    previo.x = p.x;
    previo.y = p.y;
    if (punteros.size === 1) {
      if (!movido && Math.hypot(p.x - inicioX, p.y - inicioY) > UMBRAL_ARRASTRE) {
        movido = true;
        lienzo.classList.add('arq-arrastrando');
      }
      if (movido) acciones.arrastrar(dx, dy);
    } else if (punteros.size === 2) {
      const actual = distanciaEntrePunteros();
      if (separacion > 0 && actual > 0) acciones.acercar(separacion / actual);
      separacion = actual;
    }
  }, opciones);

  function soltar(evento) {
    if (!punteros.has(evento.pointerId)) return;
    punteros.delete(evento.pointerId);
    try {
      lienzo.releasePointerCapture(evento.pointerId);
    } catch (error) {
      // Ya estaba suelto.
    }
    if (punteros.size > 0) return;
    lienzo.classList.remove('arq-arrastrando');
    const p = posicion(evento);
    if (!movido && evento.type === 'pointerup') acciones.pulsar(p.x, p.y);
    else if (evento.pointerType !== 'touch') acciones.mover(p.x, p.y);
  }
  lienzo.addEventListener('pointerup', soltar, opciones);
  lienzo.addEventListener('pointercancel', soltar, opciones);

  lienzo.addEventListener('pointerleave', () => {
    if (punteros.size === 0) acciones.salir();
  }, opciones);

  lienzo.addEventListener('wheel', (evento) => {
    evento.preventDefault();
    let delta = evento.deltaY;
    if (evento.deltaMode === 1) delta *= 16;
    else if (evento.deltaMode === 2) delta *= 400;
    if (evento.ctrlKey) delta *= 4; // pellizco en panel táctil
    delta = Math.max(-150, Math.min(150, delta));
    acciones.acercar(Math.exp(delta * 0.0022));
  }, { signal: senal, passive: false });

  lienzo.addEventListener('dblclick', (evento) => {
    evento.preventDefault();
    acciones.dobleClic();
  }, opciones);

  lienzo.addEventListener('keydown', (evento) => {
    if (evento.altKey || evento.ctrlKey || evento.metaKey) return;
    if (acciones.tecla(evento)) evento.preventDefault();
  }, opciones);

  return { arrastrando: () => punteros.size > 0 && movido };
}
