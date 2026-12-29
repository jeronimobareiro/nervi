# SPDX-License-Identifier: GPL-3.0-or-later
"""Servidor MCP ``nervi-mcp``: el agente de IA de la persona usa Nervi.

Lo lanza la app de IA (Claude Desktop, Claude Code, Gemini CLI u otro cliente MCP)
y le habla por ``stdio``. Tiene tres modos:

* ``nervi-mcp`` sin argumentos: se conecta con la **ventana de Nervi abierta**
  cuando la persona toca "Conectar con mi IA" (:mod:`nervi.ia.canal`). Consulta,
  calcula y diseña sobre una copia de lo que la persona tiene abierto, lee su
  selección y deja propuestas de cambio (del edificio, de las barras, del
  diseño…) que ella aplica o descarta en la ventana.
* ``nervi-mcp --editar [proyecto.nrv]``: el agente trabaja en **su propio
  proyecto**, nuevo o abierto desde un archivo: lo crea, lo edita directamente
  (con deshacer e historial), lo calcula, lo diseña y lo guarda (la versión
  anterior del archivo queda como ``.bak``).
* ``nervi-mcp proyecto.nrv``: consulta un archivo guardado, solo lectura.

Cómo conectarlo: ``docs/agentes-ia.md``. Necesita ``pip install nervi[ia]`` (SDK
oficial de MCP, licencia MIT).
"""

from __future__ import annotations

import argparse
import functools
import inspect
import json
import sys
from collections.abc import Callable

from . import canal
from .herramientas import (
    ESCRIBEN,
    ErrorConsulta,
    Fuente,
    FuenteArchivo,
    FuenteTrabajo,
    Herramientas,
    descripcion,
    nombres_de,
)
from .recetas import RECETAS

try:  # SDK de MCP 2.x
    from mcp.server.mcpserver import MCPServer as _Servidor
    from mcp.server.mcpserver.exceptions import ToolError
except ImportError:  # SDK de MCP 1.x
    # mypy ve las dos ramas: los nombres se repiten a propósito y, según el SDK
    # instalado, uno de los dos módulos no existe.
    from mcp.server.fastmcp import (  # type: ignore[no-redef, attr-defined, unused-ignore]
        FastMCP as _Servidor,
    )
    from mcp.server.fastmcp.exceptions import (  # type: ignore[no-redef, unused-ignore]
        ToolError,
    )
from mcp.types import ToolAnnotations

INSTRUCCIONES = """\
Nervi es un programa de cálculo y dimensionamiento estructural. Un proyecto es un \
edificio (pisos, ejes, materiales, secciones, columnas, vigas, losas y muros, del \
que Nervi genera el modelo de cálculo 3D) o una estructura de barras (pórtico \
plano). Estas herramientas consultan, arman, calculan y diseñan proyectos de Nervi \
con su motor.

Reglas:
- Nunca inventes ni estimes un número de resultado. Toda cifra que des tiene que \
salir de una herramienta; decí de cuál, y con qué caso o combinación.
- Los nudos se nombran N1, N2, … y las barras B1, B2, …, como en la interfaz.
- Las unidades son las del modelo (campo "unidades"); no las conviertas sin avisar.
- Los números vienen sin redondear. Al contestar redondeá con criterio, pero no \
cambies el valor.
- El diseño de hormigón es experimental: repetí su aviso cuando lo uses.
- Si algo no se puede calcular, explicá el motivo que da la herramienta; no lo suplas.
- Para editar: editar_edificio o editar_barras (lotes de operaciones que entran \
todas o ninguna) y reemplazar_datos (diseño, combinaciones, dinámica). Leé antes \
con resumen_proyecto y leer_datos, y cambiá solo lo pedido.
- Con la ventana abierta tus cambios son propuestas (también proponer_dxf, para \
sumar un dibujo DXF): la persona las revisa y decide si las aplica. No digas que \
un cambio está hecho hasta que listar_propuestas muestre que ya no está pendiente \
y leer_datos lo refleje.
- En tu propio proyecto (nervi-mcp --editar) los cambios se aplican y se pueden \
deshacer, pero el archivo solo cambia con guardar_proyecto. No sobrescribas un \
archivo que la persona no te pidió.
- Antes de cambiar normas, combinaciones o datos de diseño, opciones_proyecto dice \
qué normas, casos y valores acepta el proyecto: no inventes claves ni nombres.
- Después de editar, calcular y revisar_modelo dicen si el modelo es estable; los \
resultados del edificio se leen con esfuerzos_edificio, leer_elemento_edificio, \
reacciones_edificio, derivas_edificio, modos_edificio, disenar_edificio (vigas) y \
disenar_columnas; reparto_losas dice de dónde sale la carga de cada viga o muro.
- Si algo no cumple, proponer_soluciones prueba secciones más grandes; aplicar_solucion \
pone una solo si la persona lo pide.
- La responsabilidad del cálculo es de la persona profesional que firma.
"""


def _anotaciones(solo_lectura: bool, destructiva: bool = False) -> ToolAnnotations:
    return ToolAnnotations.model_validate(
        {
            "readOnlyHint": solo_lectura,
            "destructiveHint": destructiva,
            "idempotentHint": solo_lectura,
            "openWorldHint": False,
        }
    )


def _publicar(nombre: str, ejecutar: Callable[[str, dict], object]) -> Callable[..., object]:
    """Función con la firma de ``Herramientas.<nombre>`` que pasa la llamada a
    ``ejecutar`` y convierte los errores de consulta en errores de herramienta."""
    original = getattr(Herramientas, nombre)
    firma = inspect.signature(original)
    firma = firma.replace(parameters=list(firma.parameters.values())[1:])  # sin self

    @functools.wraps(original)
    def herramienta(*args: object, **kwargs: object) -> object:
        argumentos = firma.bind(*args, **kwargs)
        try:
            return ejecutar(nombre, dict(argumentos.arguments))
        except ErrorConsulta as e:
            raise ToolError(str(e)) from None

    del herramienta.__wrapped__
    # El SDK de MCP arma el esquema de la herramienta con la firma pública.
    herramienta.__signature__ = firma  # type: ignore[attr-defined]
    return herramienta


def crear_servidor(
    fuente: Fuente | None = None,
    ejecutar: Callable[[str, dict], object] | None = None,
    nombres: tuple[str, ...] | None = None,
) -> _Servidor:
    """Servidor MCP sobre ``fuente`` o, sin fuente, sobre la ventana abierta (cada
    llamada pasa por :func:`nervi.ia.canal.consultar`). ``ejecutar`` y ``nombres``
    sirven para pruebas."""
    h = None if fuente is None else Herramientas(fuente)
    if ejecutar is None:
        ejecutar = canal.consultar if h is None else h.ejecutar
    nombres = nombres or nombres_de(fuente)
    servidor = _Servidor(name="nervi", instructions=INSTRUCCIONES)
    for nombre in nombres:
        servidor.add_tool(
            _publicar(nombre, ejecutar),
            name=nombre,
            description=descripcion(nombre),
            annotations=_anotaciones(nombre not in ESCRIBEN, nombre == "guardar_proyecto"),
        )

    # Recetas (prompts de MCP): pedidos armados para las tareas de siempre.
    for nombre, receta in RECETAS.items():
        servidor.prompt(name=nombre, description=" ".join((receta.__doc__ or "").split()))(receta)

    def leer(nombre: str) -> str:
        try:
            return json.dumps(ejecutar(nombre, {}), ensure_ascii=False)
        except ErrorConsulta as e:
            raise ToolError(str(e)) from None

    @servidor.resource(
        "nervi://modelo",
        name="modelo",
        description="modelo.json del proyecto (nudos, barras, apoyos, cargas, casos).",
        mime_type="application/json",
    )
    def modelo() -> str:
        return leer("leer_modelo")

    if h is not None:  # por el canal serían varios MB en cada pedido
        recurso = h

        @servidor.resource(
            "nervi://resultados",
            name="resultados",
            description="Todos los resultados sin redondear (formato nervi-resultados v1).",
            mime_type="application/json",
        )
        def resultados() -> str:
            try:
                return json.dumps(recurso.resultados_completos(), ensure_ascii=False)
            except ErrorConsulta as e:
                raise ToolError(str(e)) from None

    return servidor


def main(argv: list[str] | None = None) -> int:
    """Punto de entrada de ``nervi-mcp``."""
    parser = argparse.ArgumentParser(
        prog="nervi-mcp",
        description=(
            "Servidor MCP para que un agente de IA use Nervi. Sin argumentos se "
            "conecta con la ventana abierta («Conectar con mi IA») y deja propuestas; "
            "con --editar trabaja en su propio proyecto (nuevo o desde un .nrv); con un "
            ".nrv solo, consulta ese archivo, solo lectura."
        ),
    )
    parser.add_argument("proyecto", nargs="?", help="archivo .nrv")
    parser.add_argument(
        "--editar",
        action="store_true",
        help="el agente crea, edita, calcula, diseña y guarda su propio proyecto",
    )
    args = parser.parse_args(argv)
    fuente: Fuente
    try:
        if args.editar:
            fuente = FuenteTrabajo(args.proyecto)
        elif args.proyecto is None:
            crear_servidor().run("stdio")
            return 0
        else:
            fuente = FuenteArchivo(args.proyecto)
            fuente.proyecto()
    except ErrorConsulta as e:
        print(f"nervi-mcp: {e}", file=sys.stderr)
        return 2
    crear_servidor(fuente).run("stdio")
    return 0


if __name__ == "__main__":
    sys.exit(main())
