# SPDX-License-Identifier: GPL-3.0-or-later
"""Destinos (uso de los locales, C8) en la ventana: colores de la planta, biblioteca de
valores y lo que muestran las tablas.

La herramienta *Asignar destino* de la etapa Cargas (U11, muestra aprobada el
28/12/2026 en ``gui/predimensionado/``) raya cada losa con el color de su destino. El
valor de cada destino lo da quien proyecta; la **biblioteca** lo guarda entre proyectos
(en las preferencias de esta computadora) para no cargarlo dos veces.
"""

from __future__ import annotations

import json

from .. import usos
from ..fisico import ModeloFisico
from . import ajustes

#: Texto de la lista desplegable para «sin destino».
SIN_DESTINO = "—"
SI, NO = "Sí", "No"
#: Clave de las preferencias donde va la biblioteca (JSON ``clave → kN/m²``).
CLAVE_BIBLIOTECA = "destinos/biblioteca"
#: Colores de los destinos en la planta, en el orden de la lista: un color por uso, como
#: en los planos de usos, iguales en los dos temas. Se repiten pasado el último.
COLORES = ("#3B82F6", "#D97706", "#16A34A", "#9333EA", "#DB2777", "#0D9488", "#64748B")


def color(mf: ModeloFisico, destino: int) -> str:
    """Color del destino ``destino`` (por su lugar en la lista de destinos)."""
    ids = [d["id"] for d in mf.lista("destinos")]
    k = ids.index(destino) if destino in ids else 0
    return COLORES[k % len(COLORES)]


def efectivo(mf: ModeloFisico, losa: dict) -> int | None:
    """El destino que de verdad usa la losa: el suyo si tiene valor; si no, el de su
    piso (la regla de :func:`nervi.reparto.cargas_losa`); ``None`` si ninguno."""
    destinos = {d["id"]: d for d in mf.lista("destinos")}
    propio = losa.get("destino")
    if propio is not None and "valor" in destinos.get(propio, {}):
        return propio
    piso = mf.elemento("pisos", losa["piso"]).get("destino")
    if piso is not None:
        return piso
    return propio


def cita(destino: dict, norma_cargas: str) -> str:
    """Dónde da la norma de cargas la sobrecarga mínima del destino («ASCE 7-16 Tabla
    4.3-1»); vacío si el destino no es del catálogo de esa norma."""
    clave = destino.get("clave")
    if not clave:
        return ""
    try:
        return usos.del_catalogo(norma_cargas, clave).cita
    except KeyError:
        return ""


def biblioteca() -> dict[str, float]:
    """Valores que quien proyecta ya cargó, por clave del catálogo."""
    texto = str(ajustes.configuracion().value(CLAVE_BIBLIOTECA, "{}"))
    try:
        datos = json.loads(texto)
    except json.JSONDecodeError:
        return {}
    if not isinstance(datos, dict):
        return {}
    return {
        str(k): float(v)
        for k, v in datos.items()
        if isinstance(v, int | float) and not isinstance(v, bool) and v >= 0
    }


def guardar_en_biblioteca(clave: str, valor: float) -> None:
    """Recuerda ``valor`` (kN/m²) para el destino ``clave`` en los próximos proyectos."""
    datos = biblioteca()
    datos[clave] = float(valor)
    ajustes.configuracion().setValue(CLAVE_BIBLIOTECA, json.dumps(datos, sort_keys=True))


def agregar_del_catalogo(mf: ModeloFisico, clave: str, norma_cargas: str) -> int:
    """Suma al proyecto el destino ``clave`` del catálogo de la norma, con el valor de la
    biblioteca si lo tiene (si no, queda sin valor y se avisa)."""
    return usos.agregar_destino(mf, clave, norma_cargas, biblioteca=biblioteca())


def texto_valor(destino: dict) -> str:
    """«2,50» o «cargar» si todavía no tiene valor."""
    if "valor" not in destino:
        return "cargar"
    return f"{destino['valor']:.2f}".replace(".", ",")
