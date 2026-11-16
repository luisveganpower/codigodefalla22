"""Evaluación con incidencias de causa conocida (sección 9 del documento).

Mide lo que pide el documento: acierto de la causa, referencias trazables, tiempo y costo por caso.
Metas iniciales: al menos 80 % de acierto y 100 % de referencias trazables.

Uso::

    agente-evaluar evaluacion/casos                        # proveedor simulado (guion de cada caso)
    agente-evaluar evaluacion/casos --proveedor anthropic  # modelo real; requiere autorización y credenciales

Cada caso es un YAML con la incidencia, los datos simulados de QA, lo esperado y, para el proveedor
simulado, el guion. Los casos con datos reales de la institución van en ``evaluacion/casos-reales/``,
que no se sube al repositorio.
"""

from __future__ import annotations

import argparse
import json
import sys
import unicodedata
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

import yaml

from agente_diagnostico.almacenamiento import Almacen
from agente_diagnostico.config import Ajustes
from agente_diagnostico.fabrica import construir, crear_proveedor
from agente_diagnostico.modelos import EstadoIncidencia, SolicitudIncidencia
from agente_diagnostico.proveedores.simulado import ProveedorSimulado

META_ACIERTO = 0.80
META_TRAZABILIDAD = 1.0


@dataclass
class ResultadoCaso:
    id: str
    estado: str
    acierto: bool
    trazable: bool
    senales_ok: bool
    duracion_s: float
    costo_usd: float
    tokens: int
    ciclos: int
    consultas: int
    detalle: str = ""


def _normalizar(texto: str) -> str:
    sin_acentos = "".join(c for c in unicodedata.normalize("NFKD", texto) if not unicodedata.combining(c))
    return sin_acentos.lower()


def cargar_casos(carpeta: Path) -> list[tuple[Path, dict[str, Any]]]:
    casos = []
    for ruta in sorted(Path(carpeta).glob("*.y*ml")):
        casos.append((ruta, yaml.safe_load(ruta.read_text(encoding="utf-8"))))
    return casos


def ejecutar_caso(ruta: Path, caso: dict[str, Any], *, proveedor: str = "simulado") -> ResultadoCaso:
    base = ruta.parent
    ajustes = Ajustes(
        catalogo_apps=(base / caso["catalogo"]).resolve(),
        datos_simulados=(base / caso["datos_simulados"]).resolve() if caso.get("datos_simulados") else None,
        proveedor=proveedor,  # type: ignore[arg-type]
        conector_kubernetes="simulado",
        conector_oracle="simulado",
        **caso.get("ajustes", {}),
    )
    modelo = ProveedorSimulado(caso.get("guion", [])) if proveedor == "simulado" else crear_proveedor(ajustes)
    deps = construir(ajustes, proveedor=modelo, almacen=Almacen("sqlite://"))
    incidencia_id = deps.motor.registrar(SolicitudIncidencia.model_validate(caso["incidencia"]))
    resultado = deps.motor.diagnosticar(incidencia_id)

    esperado = caso.get("esperado", {})
    detalle: list[str] = []
    acierto = resultado.estado is EstadoIncidencia.DIAGNOSTICADA and resultado.diagnostico is not None
    if acierto and resultado.diagnostico is not None:
        texto = _normalizar(
            resultado.diagnostico.causa_probable + " " + resultado.diagnostico.accion_correctiva
        )
        faltantes = [t for t in esperado.get("causa_contiene", []) if _normalizar(t) not in texto]
        if faltantes:
            acierto = False
            detalle.append(f"la causa no menciona: {faltantes}")
        app_esperada = esperado.get("componente_app")
        if app_esperada and resultado.diagnostico.componente.app != app_esperada:
            acierto = False
            detalle.append(f"componente {resultado.diagnostico.componente.app} ≠ {app_esperada}")
    else:
        detalle.append(resultado.mensaje or resultado.estado.value)

    senales_faltantes = [s for s in esperado.get("senales", []) if s not in resultado.observaciones]
    if senales_faltantes:
        detalle.append(f"faltan señales: {senales_faltantes}")

    return ResultadoCaso(
        id=caso.get("id", ruta.stem),
        estado=resultado.estado.value,
        acierto=acierto,
        trazable=resultado.verificado and not resultado.referencias_invalidas,
        senales_ok=not senales_faltantes,
        duracion_s=resultado.duracion_s,
        costo_usd=round(resultado.consumo.costo_usd, 4),
        tokens=resultado.consumo.tokens_totales,
        ciclos=resultado.ciclos,
        consultas=resultado.llamadas_herramienta,
        detalle="; ".join(detalle),
    )


def resumir(resultados: list[ResultadoCaso]) -> dict[str, Any]:
    total = len(resultados) or 1
    acierto = sum(r.acierto for r in resultados) / total
    trazabilidad = sum(r.trazable for r in resultados) / total
    return {
        "casos": len(resultados),
        "acierto": round(acierto, 3),
        "trazabilidad": round(trazabilidad, 3),
        "costo_promedio_usd": round(sum(r.costo_usd for r in resultados) / total, 4),
        "tiempo_promedio_s": round(sum(r.duracion_s for r in resultados) / total, 3),
        "cumple_metas": bool(resultados) and acierto >= META_ACIERTO and trazabilidad >= META_TRAZABILIDAD,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Evalúa el agente con incidencias de causa conocida")
    parser.add_argument("carpeta", type=Path, help="Carpeta con los casos (*.yaml)")
    parser.add_argument("--proveedor", default="simulado", choices=["simulado", "anthropic"])
    parser.add_argument("--json", action="store_true", help="Imprimir el resultado en JSON")
    args = parser.parse_args(argv)

    casos = cargar_casos(args.carpeta)
    if not casos:
        print(f"No hay casos en {args.carpeta}", file=sys.stderr)
        return 2
    resultados = [ejecutar_caso(ruta, caso, proveedor=args.proveedor) for ruta, caso in casos]
    resumen = resumir(resultados)

    if args.json:
        print(
            json.dumps(
                {"resumen": resumen, "casos": [asdict(r) for r in resultados]}, ensure_ascii=False, indent=2
            )
        )
    else:
        print(f"{'caso':<38} {'estado':<16} {'acierto':<8} {'trazable':<9} {'ciclos':<7} {'USD':<8} detalle")
        for r in resultados:
            print(
                f"{r.id:<38} {r.estado:<16} {'sí' if r.acierto else 'no':<8} {'sí' if r.trazable else 'no':<9} "
                f"{r.ciclos:<7} {r.costo_usd:<8} {r.detalle}"
            )
        print(
            f"\nAcierto {resumen['acierto']:.0%} (meta {META_ACIERTO:.0%}) · "
            f"trazabilidad {resumen['trazabilidad']:.0%} (meta {META_TRAZABILIDAD:.0%}) · "
            f"costo promedio USD {resumen['costo_promedio_usd']} · "
            f"{'CUMPLE' if resumen['cumple_metas'] else 'NO CUMPLE'} las metas"
        )
    return 0 if resumen["cumple_metas"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
