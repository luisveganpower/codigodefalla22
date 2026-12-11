/**
 * Arranque de la aplicación: tema, credencial, encabezado, navegación y enrutador por fragmento (#/…).
 *
 * Cada vista es un módulo de js/vistas/ que exporta montar(contenedor, parametros, contexto) y devuelve una
 * función de limpieza. Al cambiar de ruta se limpia la vista anterior, se monta la nueva, el foco pasa a su
 * título y se actualiza el título de la pestaña del navegador.
 */

import { EVENTO_CREDENCIAL_RECHAZADA, api, borrarCredencial, leerCredencial, probarCredencial, sondearAcceso } from './api.js';
import { el, icono, mostrar, poner } from './dom.js';
import { esIdIncidencia, modoDelProveedor } from './formato.js';
import * as vistaArquitectura from './vistas/arquitectura.js';
import * as vistaStack from './vistas/stack.js';
import { cargando, estadoVacio, panelDeError } from './vistas/comunes.js';
import * as vistaConsumo from './vistas/consumo.js';
import { pedirCredencial } from './vistas/credencial.js';
import * as vistaDetalle from './vistas/detalle.js';
import * as vistaEstado from './vistas/estado.js';
import * as vistaIncidencias from './vistas/incidencias.js';
import * as vistaNoEncontrada from './vistas/no-encontrada.js';
import * as vistaNueva from './vistas/nueva.js';

const NOMBRE = 'Agente de diagnóstico de incidencias';
const CLAVE_TEMA = 'agente.tema';
const EVENTO_TEMA = 'tema-cambiado';

const principal = document.getElementById('contenido');
const cabecera = document.getElementById('cabecera');
const zonaDeInsignias = document.getElementById('insignias');
const franjaDeDemostracion = document.getElementById('franja-demostracion');
const botonTema = document.getElementById('boton-tema');
const botonSalir = document.getElementById('boton-salir');
const zonaDeAnuncios = document.getElementById('anuncios');

/** Lo que se sabe del servicio: la configuración y el catálogo más recientes. */
const servicio = { configuracion: null, catalogo: null };

let listo = false; // ya se comprobó el acceso y se puede enrutar
let pidiendoCredencial = false;
let vistaActual = null; // { clave, limpiar }
let primeraVista = true;
let ejemplosEnMemoria = null;

/* -------------------------------------------------------------------- Tema */

function temaGuardado() {
  try {
    const valor = window.sessionStorage.getItem(CLAVE_TEMA);
    return valor === 'claro' || valor === 'oscuro' ? valor : null;
  } catch {
    return null;
  }
}

const preferenciaClara = typeof window.matchMedia === 'function' ? window.matchMedia('(prefers-color-scheme: light)') : null;

function temaDelSistema() {
  return preferenciaClara && preferenciaClara.matches ? 'claro' : 'oscuro';
}

function aplicarTema(tema) {
  document.documentElement.dataset.tema = tema;
  const destino = tema === 'oscuro' ? 'claro' : 'oscuro';
  const rotulo = `Cambiar a tema ${destino}`;
  if (botonTema) {
    poner(botonTema, icono(destino === 'claro' ? 'sol' : 'luna'));
    botonTema.setAttribute('aria-label', rotulo);
    botonTema.setAttribute('title', rotulo);
  }
  document.dispatchEvent(new CustomEvent(EVENTO_TEMA));
}

function prepararTema() {
  aplicarTema(temaGuardado() || temaDelSistema());
  if (botonTema) {
    botonTema.addEventListener('click', () => {
      const nuevo = document.documentElement.dataset.tema === 'oscuro' ? 'claro' : 'oscuro';
      try {
        window.sessionStorage.setItem(CLAVE_TEMA, nuevo);
      } catch {
        // Sin almacenamiento, el tema elegido dura lo que dure la página.
      }
      aplicarTema(nuevo);
      anunciar(`Tema ${nuevo} activado.`);
    });
  }
  // Mientras la persona no elija un tema, la página sigue al sistema.
  if (preferenciaClara && typeof preferenciaClara.addEventListener === 'function') {
    preferenciaClara.addEventListener('change', () => {
      if (!temaGuardado()) aplicarTema(temaDelSistema());
    });
  }
}

/* -------------------------------------------------------------------- Marco: cabecera, navegación y avisos */

/** La cabecera fija puede ocupar más de un renglón: su alto real se publica para los desplazamientos. */
function medirCabecera() {
  if (!cabecera) return;
  const publicar = () => {
    const fija = window.getComputedStyle(cabecera).position === 'sticky';
    const alto = fija ? Math.ceil(cabecera.getBoundingClientRect().height) : 0;
    document.documentElement.style.setProperty('--alto-cabecera', `${alto}px`);
  };
  publicar();
  if (typeof ResizeObserver === 'function') new ResizeObserver(publicar).observe(cabecera);
  window.addEventListener('resize', publicar);
}

function prepararNavegacion() {
  for (const enlace of document.querySelectorAll('.navegacion__enlace[data-icono]')) {
    enlace.insertBefore(icono(enlace.dataset.icono), enlace.firstChild);
  }
  const salto = document.getElementById('salto-contenido');
  if (salto && principal) {
    salto.addEventListener('click', (evento) => {
      evento.preventDefault();
      principal.focus();
      principal.scrollIntoView();
    });
  }
  if (franjaDeDemostracion) franjaDeDemostracion.insertBefore(icono('info'), franjaDeDemostracion.firstChild);
  if (botonSalir) {
    botonSalir.insertBefore(icono('salir'), botonSalir.firstChild);
    botonSalir.addEventListener('click', salir);
  }
}

function marcarSeccion(seccion) {
  for (const enlace of document.querySelectorAll('.navegacion__enlace')) {
    if (enlace.dataset.seccion === seccion) {
      enlace.setAttribute('aria-current', 'page');
      // En la barra horizontal de pantallas angostas, la sección activa queda a la vista.
      if (typeof enlace.scrollIntoView === 'function') enlace.scrollIntoView({ block: 'nearest', inline: 'nearest' });
    } else {
      enlace.removeAttribute('aria-current');
    }
  }
}

/** Dice un mensaje a los lectores de pantalla sin mover el foco. */
function anunciar(texto) {
  if (!zonaDeAnuncios) return;
  zonaDeAnuncios.textContent = '';
  // Un instante vacío hace que el mismo mensaje se vuelva a leer si se repite.
  window.setTimeout(() => {
    zonaDeAnuncios.textContent = texto;
  }, 60);
}

function ponerTitulo(texto) {
  document.title = texto ? `${texto} · ${NOMBRE}` : NOMBRE;
}

/** Insignias de ambiente y modo, y la franja permanente de demostración. */
function pintarServicio() {
  const configuracion = servicio.configuracion;
  if (!zonaDeInsignias) return;
  if (!configuracion) {
    poner(zonaDeInsignias);
    if (franjaDeDemostracion) mostrar(franjaDeDemostracion, false);
    return;
  }
  const ambientes = {
    local: { texto: 'Local', ayuda: 'Ambiente local: para desarrollo y demostraciones.' },
    qa: { texto: 'QA', ayuda: 'Ambiente QA: el agente consulta el ambiente de pruebas en solo lectura.' },
  };
  const ambiente = ambientes[configuracion.ambiente] || { texto: String(configuracion.ambiente ?? 'Ambiente desconocido'), ayuda: 'Ambiente del servicio.' };
  const modo = modoDelProveedor(configuracion.proveedor);
  poner(
    zonaDeInsignias,
    el('span', { class: 'insignia insignia--ambiente', title: ambiente.ayuda }, el('span', { class: 'oculto-visual' }, 'Ambiente: '), ambiente.texto),
    el('span', { class: ['insignia', `insignia--${modo.clave}`], title: modo.explicacion }, modo.insignia),
  );
  if (franjaDeDemostracion) mostrar(franjaDeDemostracion, modo.clave === 'simulado');
}

/* -------------------------------------------------------------------- Lo que reciben las vistas */

function navegar(destino) {
  if (typeof destino !== 'string' || !destino.startsWith('#')) return;
  if (window.location.hash === destino) enrutar({ forzar: true });
  else window.location.hash = destino;
}

/** Cambia la dirección sin crear una entrada en el historial ni volver a montar la vista. */
function reemplazarHash(destino) {
  if (typeof destino !== 'string' || !destino.startsWith('#') || destino === window.location.hash) return;
  window.history.replaceState(window.history.state, '', destino);
}

function aplicarServicio(nuevos = {}) {
  if (nuevos.configuracion && typeof nuevos.configuracion === 'object') {
    const antes = servicio.configuracion ? servicio.configuracion.ejemplos : undefined;
    servicio.configuracion = nuevos.configuracion;
    if (antes !== nuevos.configuracion.ejemplos) ejemplosEnMemoria = null;
  }
  if (nuevos.catalogo && typeof nuevos.catalogo === 'object') servicio.catalogo = nuevos.catalogo;
  pintarServicio();
}

async function recargarServicio(opciones = {}) {
  const [configuracion, catalogo] = await Promise.all([api.configuracion(opciones), api.catalogo(opciones)]);
  aplicarServicio({ configuracion, catalogo });
  return servicio;
}

/** Los ejemplos ficticios del servicio (solo existen en demostración). Se piden una vez. */
async function ejemplos(opciones = {}) {
  if (ejemplosEnMemoria) return ejemplosEnMemoria;
  if (servicio.configuracion && servicio.configuracion.ejemplos === 0) return [];
  const lista = await api.ejemplos(opciones);
  ejemplosEnMemoria = Array.isArray(lista) ? lista : [];
  return ejemplosEnMemoria;
}

const contexto = Object.freeze({
  api,
  get configuracion() {
    return servicio.configuracion;
  },
  get catalogo() {
    return servicio.catalogo;
  },
  navegar,
  reemplazarHash,
  anunciar,
  titulo: ponerTitulo,
  ejemplos,
  aplicarServicio,
  recargarServicio,
});

/* -------------------------------------------------------------------- Enrutador */

const RUTAS = [
  { patron: /^\/$/, clave: 'incidencias', seccion: 'incidencias', titulo: 'Incidencias', vista: vistaIncidencias },
  { patron: /^\/nueva$/, clave: 'nueva', seccion: 'nueva', titulo: 'Nueva incidencia', vista: vistaNueva },
  { patron: /^\/incidencias\/([^/]+)$/, clave: 'detalle', seccion: 'incidencias', titulo: 'Incidencia', vista: vistaDetalle, conIdentificador: true },
  { patron: /^\/arquitectura$/, clave: 'arquitectura', seccion: 'arquitectura', titulo: 'Arquitectura', vista: vistaArquitectura },
  { patron: /^\/stack$/, clave: 'stack', seccion: 'stack', titulo: 'Stack técnico', vista: vistaStack },
  { patron: /^\/consumo$/, clave: 'consumo', seccion: 'consumo', titulo: 'Consumo', vista: vistaConsumo },
  { patron: /^\/estado$/, clave: 'estado', seccion: 'estado', titulo: 'Estado', vista: vistaEstado },
];

function rutaNoEncontrada(consulta, motivo) {
  return { clave: 'no-encontrada', seccion: null, titulo: 'No encontramos esa página', vista: vistaNoEncontrada, parametros: { consulta, motivo } };
}

/** Separa el fragmento en ruta y consulta: «#/incidencias/INC-1?pestana=reporte». */
function leerDireccion() {
  const crudo = window.location.hash.replace(/^#/, '');
  const corte = crudo.indexOf('?');
  let ruta = corte === -1 ? crudo : crudo.slice(0, corte);
  const consulta = new URLSearchParams(corte === -1 ? '' : crudo.slice(corte + 1));
  if (!ruta.startsWith('/')) ruta = `/${ruta}`;
  if (ruta.length > 1) ruta = ruta.replace(/\/+$/, '') || '/';
  if (ruta === '/incidencias') ruta = '/';
  return { ruta, consulta };
}

function resolver({ ruta, consulta }) {
  for (const candidata of RUTAS) {
    const partes = candidata.patron.exec(ruta);
    if (!partes) continue;
    if (!candidata.conIdentificador) return { ...candidata, parametros: { consulta } };
    let id = '';
    try {
      id = decodeURIComponent(partes[1]);
    } catch {
      id = '';
    }
    // El identificador se valida antes de pedir nada al servicio.
    if (!esIdIncidencia(id)) return rutaNoEncontrada(consulta, 'identificador');
    return { ...candidata, clave: `detalle:${id}`, parametros: { id, consulta } };
  }
  return rutaNoEncontrada(consulta, 'ruta');
}

function desmontarVista() {
  if (!vistaActual) return;
  const anterior = vistaActual;
  vistaActual = null;
  try {
    anterior.limpiar();
  } catch {
    // Una vista que falla al limpiarse no debe impedir que se monte la siguiente.
  }
}

function enrutar(opciones = {}) {
  if (!listo || pidiendoCredencial || !principal) return;
  const destino = resolver(leerDireccion());

  // Misma vista con otros parámetros (por ejemplo, otra pestaña del detalle): no hace falta volver a montarla.
  if (!opciones.forzar && vistaActual && vistaActual.clave === destino.clave && typeof vistaActual.limpiar.actualizar === 'function') {
    vistaActual.limpiar.actualizar(destino.parametros);
    return;
  }

  desmontarVista();
  const contenedor = el('div', { class: 'vista' });
  poner(principal, contenedor);
  marcarSeccion(destino.seccion);
  ponerTitulo(destino.titulo);

  let limpiar = null;
  try {
    limpiar = destino.vista.montar(contenedor, destino.parametros, contexto);
  } catch (error) {
    // Un fallo inesperado al armar una vista sí se registra: es un defecto de la interfaz, no un dato del servicio.
    console.error('No se pudo mostrar la sección', error);
    poner(
      contenedor,
      el('header', { class: 'vista__encabezado' }, el('div', { class: 'vista__titulos' }, el('h1', { tabindex: '-1' }, destino.titulo))),
      estadoVacio({
        icono: 'alerta',
        titulo: 'Esta sección no se pudo mostrar',
        texto: 'Ocurrió un problema inesperado en la interfaz. Vuelve a cargar la página; si sigue igual, avisa a quien administra el servicio.',
        acciones: [el('button', { type: 'button', class: 'boton', onclick: () => window.location.reload() }, icono('actualizar'), 'Volver a cargar')],
      }),
    );
  }
  vistaActual = { clave: destino.clave, limpiar: typeof limpiar === 'function' ? limpiar : () => {} };

  window.scrollTo(0, 0);
  // En la primera carga el foco se queda donde lo deja el navegador; después pasa al título de la vista.
  if (!primeraVista) {
    const titulo = contenedor.querySelector('h1');
    if (titulo) titulo.focus({ preventScroll: true });
  }
  primeraVista = false;
}

/* -------------------------------------------------------------------- Credencial y conexión */

function salir() {
  borrarCredencial();
  desmontarVista();
  // Al volver a cargar, la aplicación pide la credencial de nuevo y abre en la lista.
  window.history.replaceState(null, '', '#/');
  window.location.reload();
}

/** El servicio rechazó la credencial a media sesión: se borra, se pide otra y se vuelve a la misma ruta. */
async function alRechazarCredencial() {
  if (!listo || pidiendoCredencial) return;
  pidiendoCredencial = true;
  borrarCredencial();
  desmontarVista();
  if (botonSalir) mostrar(botonSalir, true);
  poner(principal, el('div', { class: 'vista' }, cargando('Esperando la credencial…', 1)));
  try {
    const catalogo = await pedirCredencial({ rechazada: true });
    servicio.catalogo = catalogo || servicio.catalogo;
    try {
      aplicarServicio({ configuracion: await api.configuracion() });
    } catch {
      // Se conserva la configuración anterior; cada vista muestra sus propios errores.
    }
  } finally {
    pidiendoCredencial = false;
  }
  anunciar('Credencial aceptada.');
  enrutar({ forzar: true });
}

function pantallaDeFallo(error) {
  const titulo = el('h1', { tabindex: '-1' }, 'No se pudo abrir la interfaz');
  poner(
    principal,
    el(
      'div',
      { class: 'vista vista--angosta' },
      el('header', { class: 'vista__encabezado' }, el('div', { class: 'vista__titulos' }, titulo)),
      panelDeError(error, { titulo: 'El servicio no respondió como se esperaba', alReintentar: conectar }),
    ),
  );
  ponerTitulo('Sin conexión');
}

/** Comprueba el acceso (con credencial si hace falta), carga la configuración y abre la ruta actual. */
async function conectar() {
  listo = false;
  desmontarVista();
  poner(principal, el('div', { class: 'vista' }, cargando('Conectando con el servicio…', 2)));
  try {
    const acceso = await sondearAcceso();
    let catalogo = acceso.catalogo;
    if (acceso.requerida) {
      if (botonSalir) mostrar(botonSalir, true);
      const guardada = leerCredencial();
      if (guardada) {
        const comprobada = await probarCredencial(guardada);
        if (comprobada.valida) catalogo = comprobada.catalogo;
        else borrarCredencial();
      }
      if (!catalogo) catalogo = await pedirCredencial({ rechazada: Boolean(guardada) });
    } else if (botonSalir) {
      mostrar(botonSalir, false);
    }
    const configuracion = await api.configuracion();
    aplicarServicio({ configuracion, catalogo });
  } catch (error) {
    pantallaDeFallo(error);
    return;
  }
  listo = true;
  enrutar({ forzar: true });
}

/* -------------------------------------------------------------------- Arranque */

function arrancar() {
  prepararTema();
  prepararNavegacion();
  medirCabecera();
  document.addEventListener(EVENTO_CREDENCIAL_RECHAZADA, alRechazarCredencial);
  window.addEventListener('hashchange', () => enrutar());
  if (!principal) return;
  conectar();
}

arrancar();
