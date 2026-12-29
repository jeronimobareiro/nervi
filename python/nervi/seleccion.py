# SPDX-License-Identifier: GPL-3.0-or-later
"""Elegir varios elementos de una planta a la vez (Idea 5, *Modelo esencial*: M1).

:func:`en_rectangulo` da los elementos del piso que elige un rectángulo arrastrado en
la planta: **ventana** (de izquierda a derecha, los que quedan enteros dentro) o
**cruce** (de derecha a izquierda, los que lo tocan). Las columnas cuentan con su
contorno en planta, las vigas y los muros con su eje y las losas con su contorno. En la
etapa Cargas también se eligen las cargas en planta (U19): la puntual con su punto, la
lineal con su segmento y la zona con su contorno.

La cuenta va en Rust (``nervi_core::planta::en_rectangulo``); acá se arman las formas.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from . import _core

if TYPE_CHECKING:
    from .fisico import ModeloFisico

Elemento = tuple[str, int]
#: Orden de las listas en la elección (el de la planta: columnas arriba).
LISTAS = ("cargas", "columnas", "vigas", "muros", "losas", "huecos")
_MM = {"mm": 1.0, "cm": 10.0, "m": 1000.0}


def lado_columna(seccion: dict, longitud: str) -> float:
    """Medio lado del cuadrado con que se dibuja una columna, en la unidad del modelo."""
    mm = max(seccion.get("b", 0.0), seccion.get("h", 0.0), seccion.get("d", 0.0))
    return mm / _MM[longitud] / 2


def formas_planta(mf: ModeloFisico, piso: int) -> tuple[list[Elemento], list[list], list[bool]]:
    """Elementos del piso ``piso`` con su forma en planta y si es cerrada."""
    en = mf.en_piso(piso)
    secciones = {s["id"]: s for s in mf.lista("secciones")}
    elementos: list[Elemento] = []
    formas: list[list] = []
    cerradas: list[bool] = []
    for c in en["columnas"]:
        # El eje del tramo que llega a la planta: el punto fijo más su excentricidad (#144).
        x, y = mf.centro_columna(c["id"], piso)
        m = lado_columna(secciones[mf.seccion_columna(c["id"], piso)], mf.longitud)
        elementos.append(("columnas", c["id"]))
        formas.append([(x - m, y - m), (x + m, y - m), (x + m, y + m), (x - m, y + m)])
        cerradas.append(True)
    for lista in ("vigas", "muros"):
        for e in en[lista]:
            elementos.append((lista, e["id"]))
            formas.append([tuple(e["p1"]), tuple(e["p2"])])
            cerradas.append(False)
    for lista in ("losas", "huecos"):
        for el in en[lista]:
            elementos.append((lista, el["id"]))
            formas.append([tuple(q) for q in el["contorno"]])
            cerradas.append(True)
    return elementos, formas, cerradas


def formas_cargas(mf: ModeloFisico, piso: int) -> tuple[list[Elemento], list[list], list[bool]]:
    """Cargas en planta del piso ``piso`` (U19) con su forma y si es cerrada."""
    elementos: list[Elemento] = []
    formas: list[list] = []
    cerradas: list[bool] = []
    for c in mf.en_piso(piso)["cargas"]:
        elementos.append(("cargas", c["id"]))
        if c.get("contorno") is not None:
            formas.append([tuple(q) for q in c["contorno"]])
            cerradas.append(True)
        elif c.get("punto") is not None:
            formas.append([tuple(c["punto"]), tuple(c["punto"])])
            cerradas.append(False)
        else:
            formas.append([tuple(c["p1"]), tuple(c["p2"])])
            cerradas.append(False)
    return elementos, formas, cerradas


def en_rectangulo(
    mf: ModeloFisico,
    piso: int,
    esquina1: tuple[float, float],
    esquina2: tuple[float, float],
    cruce: bool,
    cargas: bool = False,
) -> list[Elemento]:
    """Los elementos del piso ``piso`` que elige el rectángulo de esquinas ``esquina1`` y
    ``esquina2`` (coordenadas del modelo): enteros dentro, o con ``cruce``, los que lo
    tocan. En el orden de :data:`LISTAS`. Con ``cargas`` (etapa Cargas), solo las
    cargas en planta: la geometría no se elige donde no se edita."""
    elementos, formas, cerradas = (formas_cargas if cargas else formas_planta)(mf, piso)
    if not elementos:
        return []
    rect = (
        float(esquina1[0]),
        float(esquina1[1]),
        float(esquina2[0]),
        float(esquina2[1]),
    )
    elegidos = [elementos[k] for k in _core.en_rectangulo(formas, cerradas, rect, bool(cruce))]
    return sorted(elegidos, key=lambda e: LISTAS.index(e[0]))


def combinar(actual: list[Elemento], nuevos: list[Elemento], modo: str) -> list[Elemento]:
    """La elección que queda: ``"reemplazar"`` (los nuevos), ``"sumar"`` (Shift) o
    ``"quitar"`` (Ctrl). Sin repetidos, en orden de llegada."""
    if modo == "reemplazar":
        base: list[Elemento] = []
    elif modo in ("sumar", "quitar"):
        base = list(actual)
    else:
        raise ValueError(f"modo {modo!r}; válidos: reemplazar, sumar, quitar")
    if modo == "quitar":
        fuera = set(nuevos)
        return [e for e in base if e not in fuera]
    vistos = set(base)
    for e in nuevos:
        if e not in vistos:
            base.append(e)
            vistos.add(e)
    return base


#: Listas que se eligen por filtro (M2) y la clave de su piso en la planta.
PISO_DE = {"columnas": "hasta", "vigas": "piso", "losas": "piso", "muros": "hasta"}


def filtrar(
    mf: ModeloFisico,
    lista: str,
    piso: int | None = None,
    seccion: int | None = None,
    material: int | None = None,
) -> list[Elemento]:
    """Los elementos de ``lista`` (columnas, vigas, losas o muros) que cumplen todo lo
    dado (Idea 5, M2): en la planta ``piso`` (``None``: en todos), con la sección
    ``seccion`` (solo columnas y vigas) y con el material ``material``."""
    if lista not in PISO_DE:
        raise ValueError(f"lista {lista!r}; válidas {tuple(PISO_DE)}")
    if seccion is not None and lista not in ("columnas", "vigas"):
        raise ValueError(f"las {lista} no tienen sección")
    clave = PISO_DE[lista]
    return [
        (lista, e["id"])
        for e in mf.lista(lista)
        if (piso is None or e[clave] == piso)
        and (seccion is None or e["seccion"] == seccion)
        and (material is None or e["material"] == material)
    ]
