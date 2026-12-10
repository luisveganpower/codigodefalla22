// Entrada de arquitectura.html: la vista 3D a pantalla completa, para presentar.
// Pide la configuración y el catálogo con la credencial de la pestaña (si existe) y monta la vista con lo que
// obtenga. No pide la credencial: si hace falta, invita a entrar primero a la aplicación.

import { montarArquitectura } from './vista.js';
import { estadoEnVivo } from './en_vivo.js';
import { icono, cambiarIcono, crear, vaciar } from './dom.js';

const CLAVE_CREDENCIAL = 'agente.credencial';
const CLAVE_TEMA = 'agente.tema';
const ESPERA_MS = 8000;
const BASE = new URL('../', document.baseURI); // la raíz del servicio, un nivel arriba de la interfaz

function leerDeLaPestana(clave) {
  try {
    return window.sessionStorage.getItem(clave);
  } catch (error) {
    return null; // almacenamiento bloqueado: se sigue sin él
  }
}

function guardarEnLaPestana(clave, valor) {
  try {
    window.sessionStorage.setItem(clave, valor);
  } catch (error) {
    // Sin almacenamiento el tema simplemente no se recuerda.
  }
}

// Tema: el que ya eligió la persona en la aplicación o, si no, el del sistema.
function temaInicial() {
  const actual = document.documentElement.dataset.tema;
  if (actual === 'claro' || actual === 'oscuro') return actual;
  const guardado = leerDeLaPestana(CLAVE_TEMA);
  if (guardado === 'claro' || guardado === 'oscuro') return guardado;
  return window.matchMedia('(prefers-color-scheme: light)').matches ? 'claro' : 'oscuro';
}

function prepararTema() {
  const botonTema = document.getElementById('arq-tema');
  let tema = temaInicial();
  let dibujo = null;
  let texto = null;
  const pintar = () => {
    document.documentElement.dataset.tema = tema;
    if (!botonTema) return;
    const destino = tema === 'oscuro' ? 'claro' : 'oscuro';
    cambiarIcono(dibujo, destino === 'claro' ? 'sol' : 'luna');
    texto.textContent = `Tema ${destino}`;
    botonTema.title = `Cambiar al tema ${destino}`;
  };
  if (botonTema) {
    vaciar(botonTema);
    dibujo = icono('sol');
    texto = crear('span', { clase: 'arq-boton-texto' });
    botonTema.append(dibujo, texto);
    botonTema.hidden = false;
    botonTema.addEventListener('click', () => {
      tema = tema === 'oscuro' ? 'claro' : 'oscuro';
      guardarEnLaPestana(CLAVE_TEMA, tema);
      pintar();
      document.dispatchEvent(new CustomEvent('tema-cambiado'));
    });
  }
  pintar();
}

// GET de una ruta de la API. Devuelve { estatus, datos }: datos es null si falló, tardó de más o no es JSON.
async function pedir(ruta, credencial) {
  const corte = new AbortController();
  const reloj = setTimeout(() => corte.abort(), ESPERA_MS);
  try {
    const encabezados = { Accept: 'application/json' };
    if (credencial) encabezados['X-API-Key'] = credencial;
    const respuesta = await fetch(new URL(ruta, BASE), { headers: encabezados, signal: corte.signal, cache: 'no-store' });
    if (!respuesta.ok) return { estatus: respuesta.status, datos: null };
    return { estatus: respuesta.status, datos: await respuesta.json() };
  } catch (error) {
    return { estatus: 0, datos: null };
  } finally {
    clearTimeout(reloj);
  }
}

async function iniciar() {
  prepararTema();
  const contenedor = document.getElementById('arq-vista');
  const modo = document.getElementById('arq-modo');
  const aviso = document.getElementById('arq-aviso');
  if (!contenedor) return;

  // La escena aparece de inmediato; los datos en vivo llegan después y se actualizan sin volver a montar.
  const vista = montarArquitectura(contenedor, { configuracion: null, catalogo: null, presentacion: true, cargando: true });
  window.addEventListener('pagehide', (evento) => {
    if (!evento.persisted) vista.desmontar();
  }, { once: true });

  const credencial = leerDeLaPestana(CLAVE_CREDENCIAL) || '';
  const [configuracion, catalogo] = await Promise.all([pedir('configuracion', credencial), pedir('catalogo', credencial)]);
  const contexto = { configuracion: configuracion.datos, catalogo: catalogo.datos, presentacion: true };
  const vivo = estadoEnVivo(contexto);
  vista.actualizar(contexto);

  const faltaCredencial = configuracion.estatus === 401 || catalogo.estatus === 401;
  if (aviso) aviso.hidden = !faltaCredencial;
  if (modo) {
    modo.textContent = vivo.notaModo || (vivo.hayDatos ? 'Datos en vivo' : 'Sin datos en vivo del servicio');
    modo.dataset.modo = vivo.modo;
  }
}

iniciar();
