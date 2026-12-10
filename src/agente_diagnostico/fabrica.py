"""Arma el agente con sus dependencias según los ajustes."""

from __future__ import annotations

import logging
from collections.abc import Sequence
from dataclasses import dataclass, field

from agente_diagnostico.almacenamiento import Almacen
from agente_diagnostico.catalogo import Catalogo
from agente_diagnostico.conectores.base import ConectorBitacoras, ConectorKubernetes, ConectorOracle
from agente_diagnostico.conectores.simulados import cargar_simulados
from agente_diagnostico.config import Ajustes, obtener_ajustes
from agente_diagnostico.demostracion import CasoDemostracion, cargar_casos_demostracion
from agente_diagnostico.herramientas import Conectores, RegistroHerramientas, registro_estandar
from agente_diagnostico.motor.agente import MotorDiagnostico
from agente_diagnostico.proveedores.base import ProveedorIA
from agente_diagnostico.seguridad import Depurador

log = logging.getLogger(__name__)

_SIN_DEFINIR = object()


@dataclass
class Dependencias:
    ajustes: Ajustes
    catalogo: Catalogo
    almacen: Almacen
    depurador: Depurador
    conectores: Conectores
    registro: RegistroHerramientas
    proveedor: ProveedorIA | None
    motor: MotorDiagnostico
    casos_demostracion: list[CasoDemostracion] = field(default_factory=list)


def crear_depurador(ajustes: Ajustes) -> Depurador:
    return Depurador(
        dominios_internos=ajustes.dominios_internos,
        encabezados_sensibles=ajustes.encabezados_sensibles,
        enmascarar_ips=ajustes.enmascarar_ips,
    )


def crear_proveedor(ajustes: Ajustes, casos: Sequence[CasoDemostracion] = ()) -> ProveedorIA | None:
    if ajustes.proveedor == "ninguno":
        return None
    if ajustes.proveedor == "simulado":
        from agente_diagnostico.proveedores.simulado import GuionCondicional, ProveedorSimulado

        # Cada caso de demostración aporta su guion; una incidencia que no coincide con ninguno queda sin
        # diagnóstico, que es lo honesto: aquí no hay ningún modelo.
        return ProveedorSimulado(
            condicionales=[
                GuionCondicional(caso.incidencia.app, caso.pistas(), caso.guion)
                for caso in casos
                if caso.guion
            ]
        )
    if ajustes.proveedor == "anthropic":
        from agente_diagnostico.proveedores.adaptador_anthropic import ProveedorAnthropic

        return ProveedorAnthropic(
            modelo=ajustes.modelo,
            esfuerzo=ajustes.esfuerzo,
            max_tokens=ajustes.max_tokens_respuesta,
            plataforma=ajustes.plataforma_anthropic,
            usar_fallbacks=ajustes.fallbacks_anthropic,
            tiempo_espera_s=ajustes.tiempo_espera_modelo_s,
            region=ajustes.region_nube,
            proyecto=ajustes.proyecto_nube,
            recurso=ajustes.recurso_foundry,
        )
    raise ValueError(f"Proveedor no soportado: {ajustes.proveedor}")


def crear_conectores(ajustes: Ajustes) -> Conectores:
    k8s_simulado, oracle_simulado, bitacoras_simulado = cargar_simulados(ajustes.datos_simulados)
    kubernetes: ConectorKubernetes = k8s_simulado
    oracle: ConectorOracle = oracle_simulado
    bitacoras: ConectorBitacoras = bitacoras_simulado
    if ajustes.conector_kubernetes == "real":
        from agente_diagnostico.conectores.kubernetes_real import KubernetesReal

        kubernetes = KubernetesReal(en_cluster=ajustes.kubernetes_en_cluster, kubeconfig=ajustes.kubeconfig)
    if ajustes.conector_oracle == "real":
        from agente_diagnostico.conectores.oracle_real import OracleReal

        if not (ajustes.oracle_usuario and ajustes.oracle_clave and ajustes.oracle_dsn):
            raise ValueError("El conector real de Oracle requiere AGENTE_ORACLE_USUARIO, _CLAVE y _DSN")
        oracle = OracleReal(
            usuario=ajustes.oracle_usuario, clave=ajustes.oracle_clave, dsn=ajustes.oracle_dsn
        )
    if ajustes.conector_bitacoras == "real":
        from agente_diagnostico.conectores.bitacoras_sftp import BitacorasSftp

        if not (ajustes.bitacoras_servidor and ajustes.bitacoras_usuario and ajustes.bitacoras_clave):
            raise ValueError(
                "El conector real de bitácoras requiere AGENTE_BITACORAS_SERVIDOR, _USUARIO y _CLAVE"
            )
        bitacoras = BitacorasSftp(
            servidor=ajustes.bitacoras_servidor,
            puerto=ajustes.bitacoras_puerto,
            usuario=ajustes.bitacoras_usuario,
            clave=ajustes.bitacoras_clave,
            hosts_conocidos=ajustes.bitacoras_hosts_conocidos,
        )
    if ajustes.ambiente == "qa":
        modos = {
            "kubernetes": ajustes.conector_kubernetes,
            "oracle": ajustes.conector_oracle,
            "bitacoras": ajustes.conector_bitacoras,
        }
        simulados = [nombre for nombre, modo in modos.items() if modo == "simulado"]
        if simulados:
            # Un conector simulado responde «no hay nada» sin haber mirado: en QA eso se confunde con un hecho.
            log.warning(
                "Ambiente qa con conectores simulados (%s): esas lecturas no vienen de QA.",
                ", ".join(simulados),
            )
    return Conectores(kubernetes=kubernetes, oracle=oracle, bitacoras=bitacoras)


def construir(
    ajustes: Ajustes | None = None,
    *,
    proveedor: ProveedorIA | None | object = _SIN_DEFINIR,
    conectores: Conectores | None = None,
    catalogo: Catalogo | None = None,
    almacen: Almacen | None = None,
) -> Dependencias:
    """Construye el agente. Los parámetros opcionales permiten inyectar dobles en pruebas y evaluación."""
    ajustes = ajustes or obtener_ajustes()
    catalogo = catalogo or Catalogo.cargar(ajustes.catalogo_apps)
    almacen = almacen or Almacen(ajustes.bd_url)
    depurador = crear_depurador(ajustes)
    conectores = conectores or crear_conectores(ajustes)
    registro = registro_estandar(almacen, depurador)
    casos = cargar_casos_demostracion(ajustes.casos_demostracion, catalogo)
    proveedor_final: ProveedorIA | None = (
        crear_proveedor(ajustes, casos) if proveedor is _SIN_DEFINIR else proveedor  # type: ignore[assignment]
    )
    motor = MotorDiagnostico(
        ajustes=ajustes,
        catalogo=catalogo,
        almacen=almacen,
        registro=registro,
        conectores=conectores,
        depurador=depurador,
        proveedor=proveedor_final,
    )
    return Dependencias(
        ajustes, catalogo, almacen, depurador, conectores, registro, proveedor_final, motor, casos
    )
