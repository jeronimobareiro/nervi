# SPDX-License-Identifier: GPL-3.0-or-later
"""Recetas para el agente de IA: los *prompts* que publica ``nervi-mcp``.

Una receta es un pedido armado de antemano que la persona elige en su app de IA (en
Claude Desktop, por ejemplo, en el menú de los servidores MCP) para una tarea de
siempre: revisar el proyecto antes de calcular, explicar un elemento, armar un
edificio a partir de una descripción o auditar el dimensionamiento. Cada una dice qué
herramientas usar y en qué orden, así también un modelo chico (una IA local en LM
Studio) sigue el camino correcto. No calculan nada: el texto le pide al agente que
consulte a Nervi.

Son funciones comunes de Python que devuelven el texto del pedido, para usarlas y
probarlas sin MCP; :func:`nervi.ia.servidor.crear_servidor` las publica con su
nombre, su documentación como descripción y sus argumentos.

>>> "revisar_modelo" in revisar_proyecto()
True
>>> sorted(RECETAS)
['armar_edificio', 'auditar_dimensionamiento', 'explicar_elemento', 'revisar_proyecto']
"""

from __future__ import annotations

from collections.abc import Callable

#: Lo que vale para todas las recetas: de dónde salen los números.
_REGLAS = (
    "Cada número que des sale de una herramienta de Nervi: decí de cuál y con qué caso "
    "o combinación. Si algo no se puede calcular, explicá el motivo que da la "
    "herramienta y no lo suplas. El dimensionamiento es experimental: repetí su aviso."
)


def revisar_proyecto() -> str:
    """Revisar el proyecto abierto antes de calcular: qué tiene, qué normas usa, qué
    avisos da la revisión del modelo y si se puede calcular."""
    return "\n".join(
        [
            "Revisá el proyecto de Nervi antes de calcularlo, sin cambiar nada:",
            "1. resumen_proyecto y opciones_proyecto: tipo de proyecto, unidades, normas "
            "activas, casos de carga y combinaciones.",
            "2. revisar_modelo: listá cada aviso con su nivel y qué habría que hacer.",
            "3. En un edificio, reparto_losas sin argumentos: mirá los avisos (losas que no "
            "se reparten, cargas que no llegan a ningún apoyo) y que el equilibrio cierre "
            "(losas más cargas en planta igual a lo que reciben vigas y muros).",
            "4. calcular: decí si la estructura es estable y, si no, qué se mueve.",
            "Terminá con una lista corta de lo que la persona debería corregir o "
            "confirmar, de lo más grave a lo menos grave.",
            _REGLAS,
        ]
    )


def explicar_elemento(elemento: str, resultado: str = "") -> str:
    """Explicar los esfuerzos y el dimensionamiento de un elemento: de dónde sale su
    carga, qué combinación manda y cómo se dimensionó. ``elemento`` es una viga,
    columna o muro del edificio (V2, C3, M1 o su nombre) o una barra (B2);
    ``resultado``, un caso o combinación (si no, la envolvente)."""
    pedido = f" en {resultado}" if resultado else " (envolvente de las combinaciones)"
    return "\n".join(
        [
            f"Explicale a la persona cómo trabaja {elemento}{pedido}, con los números de Nervi:",
            "1. resumen_proyecto para saber si es un edificio o una estructura de barras y "
            "en qué unidades está.",
            "2. En un edificio: si es una viga o un muro, reparto_losas con ese elemento "
            "(qué losas y cargas en planta le llegan y con qué ancho tributario); "
            "leer_elemento_edificio con su lista (vigas, columnas o muros) para los "
            "diagramas y esfuerzos_edificio para comparar con los demás de su lista; "
            "disenar_edificio (vigas) o disenar_columnas (columnas) para la armadura y "
            "cada verificación con su artículo.",
            "3. En una estructura de barras: leer_barra o envolvente_barra, y "
            "leer_verificaciones si el proyecto tiene datos de diseño.",
            "4. Contá qué combinación manda en cada esfuerzo, dónde está el máximo y, si "
            "no cumple, por qué. Si no cumple, proponer_soluciones dice qué secciones "
            "alcanzan; no apliques ninguna sin que la persona lo pida.",
            _REGLAS,
        ]
    )


def armar_edificio(descripcion: str) -> str:
    """Armar un edificio a partir de una descripción en palabras (pisos, ejes,
    secciones, materiales y cargas) y calcularlo."""
    return "\n".join(
        [
            "Armá en Nervi este edificio:",
            descripcion,
            "Pasos:",
            "1. opciones_proyecto y leer_datos con la parte fisico, para ver qué hay y qué "
            "normas, casos y valores acepta. Si falta un dato que cambia la estructura "
            "(alturas, luces, secciones, materiales, cargas de uso), preguntalo antes de "
            "suponerlo; si suponés algo, decilo.",
            "2. editar_edificio en lotes chicos y en orden: pisos, grilla de ejes, "
            "materiales y secciones; columnas; vigas (vigas_automaticas sirve cuando van "
            "de columna a columna sobre los ejes); losas (losas_automaticas); cargas por "
            "piso o en planta. Nombrá pisos, materiales y secciones por su nombre.",
            "3. revisar_modelo y calcular después de cada etapa grande; si algo no cierra, "
            "corregilo antes de seguir.",
            "4. Al final, resumí lo que armaste (cantidades por piso, secciones y cargas) y "
            "lo que la persona tiene que revisar. Con la ventana abierta los cambios son "
            "propuestas: no digas que están hechos hasta que listar_propuestas muestre "
            "que se aplicaron.",
            _REGLAS,
        ]
    )


def auditar_dimensionamiento() -> str:
    """Auditar el dimensionamiento del edificio: qué no cumple, por qué y con qué
    sección se resolvería, más derivas de piso y reacciones para las fundaciones."""
    return "\n".join(
        [
            "Auditá el dimensionamiento del edificio de Nervi, sin cambiar nada:",
            "1. opciones_proyecto: normas de cargas y de hormigón que se usan, y si el "
            "diseño de esa norma está implementado.",
            "2. disenar_edificio y disenar_columnas: armá una tabla con los elementos que "
            "no cumplen y la verificación que falla (relación, solicitación, resistencia "
            "y artículo), y otra con los que están cerca del límite (relación mayor que "
            "0,9).",
            "3. Por cada grupo de elementos que no cumplen con la misma sección, "
            "proponer_soluciones con el primero y los demás en juntos: decí qué sección "
            "recomienda Nervi y si algo deja de cumplir.",
            "4. derivas_edificio: la deriva máxima de cada piso y la combinación que la "
            "da; comparala con el límite que indique la persona o su norma, citándolo.",
            "5. reacciones_edificio: las reacciones máximas en la base para las fundaciones.",
            "No apliques soluciones: la persona decide. Si quiere una, aplicar_solucion "
            "con su b y h.",
            _REGLAS,
        ]
    )


#: Recetas publicadas, por nombre.
RECETAS: dict[str, Callable[..., str]] = {
    f.__name__: f
    for f in (revisar_proyecto, explicar_elemento, armar_edificio, auditar_dimensionamiento)
}
