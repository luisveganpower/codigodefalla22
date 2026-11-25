"""verificar_columna y consultar_configuracion (sección 4, incisos e y f)."""

from __future__ import annotations

import difflib

from pydantic import Field

from agente_diagnostico.herramientas.base import (
    ArgumentosBase,
    ContextoEjecucion,
    ErrorHerramienta,
    Herramienta,
    ResultadoEjecucion,
)
from agente_diagnostico.modelos import EvidenciaCruda, TipoEvidencia

IDENTIFICADOR_ORACLE = r"^[A-Za-z][A-Za-z0-9_$#]{0,127}$"
MAX_COLUMNAS_LISTADAS = 80


class ArgumentosColumna(ArgumentosBase):
    tabla: str = Field(pattern=IDENTIFICADOR_ORACLE, description="Tabla o vista, sin esquema")
    columna: str = Field(pattern=IDENTIFICADOR_ORACLE, description="Columna a verificar")
    esquema: str | None = Field(
        default=None,
        pattern=IDENTIFICADOR_ORACLE,
        description="Esquema Oracle. Si se omite, se usa el primero permitido para la aplicación",
    )


class VerificarColumna(Herramienta):
    nombre = "verificar_columna"
    descripcion = (
        "Consulta los metadatos de Oracle (solo lectura) para saber si una columna existe en una tabla o "
        "vista de un esquema permitido. Devuelve el tipo de dato y, si no existe, las columnas de nombre "
        "parecido. Úsala ante ORA-00904 o cuando el SQL del código y la base no coinciden. "
        "No ejecuta consultas sobre los datos."
    )
    Argumentos = ArgumentosColumna

    def ejecutar(self, args: ArgumentosColumna, ctx: ContextoEjecucion) -> ResultadoEjecucion:
        app = ctx.apps_permitidas[args.app]
        oracle = ctx.conectores.oracle
        if oracle is None:
            raise ErrorHerramienta("El conector de Oracle no está configurado")
        permitidos = [e.upper() for e in app.esquemas_oracle]
        if not permitidos:
            raise ErrorHerramienta(f"La aplicación {app.nombre} no tiene esquemas Oracle en el catálogo")
        esquema = (args.esquema or permitidos[0]).upper()
        if esquema not in permitidos:
            raise ErrorHerramienta(
                f"El esquema {esquema} no está permitido para {app.nombre}. Permitidos: {', '.join(permitidos)}."
            )
        tabla, columna = args.tabla.upper(), args.columna.upper()
        columnas = oracle.columnas(esquema, tabla)
        origen = f"oracle/{esquema}.{tabla}"

        if columnas is None:
            texto = f"Metadatos de {esquema}.{tabla}\nRESULTADO: la tabla o vista no existe en ese esquema (o la cuenta no la ve)."
            return ResultadoEjecucion(
                evidencias=[
                    EvidenciaCruda(tipo=TipoEvidencia.ORACLE, app=app.nombre, origen=origen, contenido=texto)
                ],
                senales=["tabla_no_existe"],
            )
        if not columnas:  # existe (por ejemplo, un sinónimo), pero la cuenta no ve sus columnas
            texto = (
                f"Metadatos de {esquema}.{tabla}\nRESULTADO: el objeto existe, pero la cuenta de metadatos "
                f"no ve sus columnas. No se puede verificar {columna}: esto no significa que falte."
            )
            return ResultadoEjecucion(
                evidencias=[
                    EvidenciaCruda(tipo=TipoEvidencia.ORACLE, app=app.nombre, origen=origen, contenido=texto)
                ],
                senales=["columnas_no_visibles"],
            )

        por_nombre = {c.nombre.upper(): c for c in columnas}
        lineas = [f"Metadatos de {esquema}.{tabla} ({len(columnas)} columnas)"]
        senales: list[str] = []
        if columna in por_nombre:
            encontrada = por_nombre[columna]
            nulo = "admite nulos" if encontrada.nulo else "no admite nulos"
            lineas.append(f"RESULTADO: la columna {columna} existe ({encontrada.tipo}, {nulo}).")
            senales.append("columna_existe")
        else:
            lineas.append(f"RESULTADO: la columna {columna} NO existe en {esquema}.{tabla}.")
            parecidas = difflib.get_close_matches(columna, list(por_nombre), n=5, cutoff=0.6)
            if parecidas:
                lineas.append("Columnas de nombre parecido: " + ", ".join(parecidas))
            senales.append("columna_no_existe")
        listado = ", ".join(f"{c.nombre} ({c.tipo})" for c in columnas[:MAX_COLUMNAS_LISTADAS])
        lineas.append("Columnas: " + listado + (" …" if len(columnas) > MAX_COLUMNAS_LISTADAS else ""))
        return ResultadoEjecucion(
            evidencias=[
                EvidenciaCruda(
                    tipo=TipoEvidencia.ORACLE, app=app.nombre, origen=origen, contenido="\n".join(lineas)
                )
            ],
            senales=senales,
        )


class ArgumentosConfiguracion(ArgumentosBase):
    nombre: str = Field(min_length=1, max_length=200, description="Nombre de la configuración permitida")
    clave: str | None = Field(
        default=None, max_length=200, description="Una clave en particular, por ejemplo nginx.conf"
    )


class ConsultarConfiguracion(Herramienta):
    nombre = "consultar_configuracion"
    descripcion = (
        "Lee una configuración permitida de la aplicación (por ejemplo la de Nginx), en solo lectura y con "
        "los secretos eliminados. Solo funcionan los nombres listados en el ámbito de la incidencia."
    )
    Argumentos = ArgumentosConfiguracion

    def ejecutar(self, args: ArgumentosConfiguracion, ctx: ContextoEjecucion) -> ResultadoEjecucion:
        app = ctx.apps_permitidas[args.app]
        permitida = next((c for c in app.configuraciones if c.nombre == args.nombre), None)
        if permitida is None:
            nombres = ", ".join(c.nombre for c in app.configuraciones) or "ninguna"
            raise ErrorHerramienta(
                f"La configuración '{args.nombre}' no está permitida para {app.nombre}. Permitidas: {nombres}."
            )
        k8s = ctx.conectores.kubernetes
        if k8s is None:
            raise ErrorHerramienta("El conector de Kubernetes no está configurado")
        if not app.namespace:
            raise ErrorHerramienta(f"La aplicación {app.nombre} no tiene namespace en el catálogo")
        if args.clave and permitida.claves and args.clave not in permitida.claves:
            raise ErrorHerramienta(
                f"La clave '{args.clave}' no está permitida. Permitidas: {', '.join(permitida.claves)}."
            )

        datos = k8s.leer_configmap(app.namespace, permitida.nombre)
        claves = [k for k in sorted(datos) if not permitida.claves or k in permitida.claves]
        if args.clave:
            claves = [k for k in claves if k == args.clave]
        if not claves:
            return ResultadoEjecucion(
                senales=["configuracion_sin_claves"],
                nota=f"La configuración {permitida.nombre} no tiene claves visibles.",
            )
        evidencias = [
            EvidenciaCruda(
                tipo=TipoEvidencia.CONFIGURACION,
                app=app.nombre,
                origen=f"configmap/{permitida.nombre}:{clave}",
                contenido=datos[clave],
            )
            for clave in claves
        ]
        return ResultadoEjecucion(evidencias=evidencias)
