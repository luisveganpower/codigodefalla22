// Estado del recorrido guiado: en qué paso va y la reproducción automática (unos 6 segundos por paso).
// No dibuja nada: avisa con alCambiar() para que la vista mueva la cámara y actualice los textos.

import { RECORRIDO } from './datos.js';

export const SEGUNDOS_POR_PASO = 6;

export function crearRecorrido(alCambiar) {
  let paso = -1; // -1 = fuera del recorrido
  let reproduciendo = false;
  let temporizador = 0;
  let inicioDelPaso = 0;

  function cancelarTemporizador() {
    if (temporizador) clearTimeout(temporizador);
    temporizador = 0;
  }

  function programar() {
    cancelarTemporizador();
    inicioDelPaso = performance.now();
    if (!reproduciendo || paso < 0) return;
    temporizador = setTimeout(() => {
      temporizador = 0;
      if (paso >= RECORRIDO.length - 1) {
        reproduciendo = false; // llegó al final: se queda en el último paso
        alCambiar();
      } else {
        ir(paso + 1);
      }
    }, SEGUNDOS_POR_PASO * 1000);
  }

  function ir(n) {
    const destino = Math.max(0, Math.min(RECORRIDO.length - 1, Math.round(n)));
    paso = destino;
    programar();
    alCambiar();
  }

  function terminar() {
    if (paso < 0) return;
    paso = -1;
    reproduciendo = false;
    cancelarTemporizador();
    alCambiar();
  }

  function reproducir(si) {
    if (paso < 0) return;
    reproduciendo = si;
    // Reproducir desde el último paso vuelve a empezar.
    if (si && paso >= RECORRIDO.length - 1) paso = 0;
    programar();
    alCambiar();
  }

  return {
    paso: () => paso,
    activo: () => paso >= 0,
    reproduciendo: () => reproduciendo,
    // Fracción del paso que ya pasó (0 a 1) mientras se reproduce; 0 en pausa.
    avance: () => (reproduciendo && paso >= 0 ? Math.min(1, (performance.now() - inicioDelPaso) / (SEGUNDOS_POR_PASO * 1000)) : 0),
    ir,
    siguiente: () => { if (paso < RECORRIDO.length - 1) ir(paso + 1); },
    anterior: () => { if (paso > 0) ir(paso - 1); },
    terminar,
    reproducir,
    // Al desmontar: sin temporizadores vivos.
    destruir: () => { cancelarTemporizador(); paso = -1; reproduciendo = false; },
  };
}
