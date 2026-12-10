/**
 * Diálogo de credencial.
 *
 * Se muestra cuando el servicio responde 401. La credencial se comprueba con GET catalogo y, si es válida,
 * se guarda solo en la pestaña (sessionStorage). No se puede cerrar sin una credencial válida: detrás no
 * hay nada que mostrar.
 */

import { guardarCredencial, probarCredencial } from '../api.js';
import { el, mostrar, poner } from '../dom.js';
import { aviso, campo, mensajeDe } from './comunes.js';

/**
 * Pide la credencial hasta que el servicio la acepte.
 * opciones: { rechazada: true si el servicio acaba de rechazar la que había }
 * Devuelve una promesa con el catálogo que respondió el servicio al comprobarla.
 */
export function pedirCredencial(opciones = {}) {
  return new Promise((resolver) => {
    let terminado = false;
    let comprobando = false;

    const entrada = el('input', {
      class: 'control control--mono',
      type: 'password',
      name: 'credencial',
      autocomplete: 'off',
      autocapitalize: 'none',
      spellcheck: 'false',
      required: true,
    });
    const campoCredencial = campo({
      etiqueta: 'Credencial de acceso',
      control: entrada,
      ayuda: 'Te la entrega quien administra el servicio. Solo se guarda en esta pestaña.',
    });
    const botonEntrar = el('button', { class: 'boton boton--primario', type: 'submit' }, 'Entrar');
    const falla = el('div', { hidden: true });
    const titulo = el('h2', { class: 'dialogo__titulo', id: 'titulo-credencial' }, 'Entra con tu credencial');

    const formulario = el(
      'form',
      { class: 'dialogo__cuerpo', novalidate: true },
      el(
        'p',
        { class: 'dialogo__marca' },
        el('img', { src: 'favicon.svg', width: '28', height: '28', alt: '' }),
        'Agente de diagnóstico de incidencias',
      ),
      titulo,
      opciones.rechazada
        ? aviso('alerta', { texto: 'El servicio rechazó la credencial. Escríbela de nuevo para continuar donde estabas.', discreto: true })
        : el('p', { class: 'suave' }, 'Este servicio pide una credencial para consultar y registrar incidencias.'),
      campoCredencial.nodo,
      falla,
      botonEntrar,
    );
    const dialogo = el('dialog', { class: 'dialogo', 'aria-labelledby': 'titulo-credencial' }, formulario);
    const esModal = typeof dialogo.showModal === 'function';

    function abrir() {
      if (esModal) {
        if (!dialogo.open) dialogo.showModal();
      } else {
        dialogo.setAttribute('open', '');
        dialogo.classList.add('dialogo--respaldo');
      }
      entrada.focus();
    }

    function ocupado(valor) {
      comprobando = valor;
      botonEntrar.disabled = valor;
      botonEntrar.textContent = valor ? 'Comprobando…' : 'Entrar';
    }

    async function comprobar(evento) {
      evento.preventDefault();
      if (comprobando || terminado) return;
      const valor = entrada.value.trim();
      mostrar(falla, false);
      if (!valor) {
        campoCredencial.error('Escribe la credencial.');
        entrada.focus();
        return;
      }
      campoCredencial.error(null);
      ocupado(true);
      try {
        const resultado = await probarCredencial(valor);
        if (!resultado.valida) {
          campoCredencial.error('La credencial no es válida');
          ocupado(false);
          entrada.focus();
          return;
        }
        guardarCredencial(valor);
        terminado = true;
        entrada.value = '';
        if (esModal && dialogo.open) dialogo.close();
        dialogo.remove();
        resolver(resultado.catalogo);
      } catch (error) {
        // El servicio no respondió o falló: se dice aquí mismo y lo escrito se conserva.
        poner(
          falla,
          aviso('error', {
            titulo: error && error.sinRespuesta ? 'No se pudo conectar con el servicio' : 'No se pudo comprobar la credencial',
            texto: error && error.sinRespuesta ? 'Revisa tu conexión e inténtalo de nuevo.' : mensajeDe(error),
            discreto: true,
            rol: 'alert',
          }),
        );
        mostrar(falla, true);
        ocupado(false);
        entrada.focus();
      }
    }

    formulario.addEventListener('submit', comprobar);
    entrada.addEventListener('input', () => {
      if (entrada.getAttribute('aria-invalid') === 'true') campoCredencial.error(null);
    });
    // Escape no cierra el diálogo; si el navegador lo cierra de todos modos, se vuelve a abrir.
    dialogo.addEventListener('cancel', (evento) => evento.preventDefault());
    dialogo.addEventListener('close', () => {
      if (!terminado) abrir();
    });

    document.body.appendChild(dialogo);
    abrir();
  });
}
