# SPDX-License-Identifier: GPL-3.0-or-later
"""Enganche de puntos para dibujar en planta con el mouse.

El cálculo va en Rust (``nervi_core::enganche``: método, fuentes y orden de
prioridad en su documentación, adaptado del ``Snapper`` de FreeCAD Draft). Este
módulo arma la geometría de una planta y traduce el resultado.

>>> idx = IndiceEnganche([(0.0, 0.0)], [((0.0, 0.0), (6.0, 0.0))])
>>> e = idx.enganchar(3.05, 0.1, radio=0.3)
>>> e.tipo, e.punto
('medio', (3.0, 0.0))
"""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field
from typing import TYPE_CHECKING

import numpy as np

from . import _core

if TYPE_CHECKING:
    from .fisico import ModeloFisico

__all__ = [
    "TIPOS",
    "Enganche",
    "GeometriaPlanta",
    "IndiceEnganche",
    "cruces",
    "geometria_planta",
    "pano_en",
    "panos",
    "panos_libres",
    "partir",
    "vigas_entre_columnas",
]

#: Tipos de enganche, de mayor a menor prioridad, con su nombre para la interfaz.
TIPOS = {
    "punto": "Punto",
    "extremo": "Extremo",
    "cruce": "Cruce",
    "medio": "Medio",
    "perpendicular": "Perpendicular",
    "cerca": "Sobre",
    "cruce_guias": "Cruce de guías",
    "polar": "Polar",
    "prolongacion": "Prolongación",
    "grilla": "Grilla",
    "libre": "",
}

Punto = tuple[float, float]
#: Segmento ``(p1, p2)`` con los extremos como cualquier par de números.
SegmentoDado = tuple[Sequence[float], Sequence[float]]
#: Polígono como lista de puntos.
PoligonoDado = Sequence[Sequence[float]]


@dataclass(frozen=True)
class Enganche:
    """Resultado de :meth:`IndiceEnganche.enganchar`."""

    punto: Punto
    tipo: str
    #: Índice del punto (tipo ``"punto"``) o del segmento enganchado.
    elemento: int | None = None
    #: Segundo segmento de un cruce.
    otro: int | None = None
    #: Guía a dibujar: de dónde sale la línea polar o la prolongación hasta el punto.
    guia: tuple[Punto, Punto] | None = None


class IndiceEnganche:
    """Índice espacial de puntos sueltos y segmentos en planta."""

    def __init__(
        self, puntos: Iterable[Sequence[float]], segmentos: Iterable[Sequence[Sequence[float]]]
    ) -> None:
        p = np.asarray(list(puntos), dtype=float).reshape(-1, 2)
        s = np.asarray([(a[0], a[1], b[0], b[1]) for a, b in segmentos], dtype=float).reshape(-1, 4)
        self._indice = _core.IndiceEnganche(p, s)

    @classmethod
    def desde_arreglos(cls, puntos: np.ndarray, segmentos: np.ndarray) -> IndiceEnganche:
        """Lo mismo, con los puntos (``n x 2``) y los segmentos (``m x 4``: x1, y1, x2,
        y2) ya en arreglos, sin recorrerlos en Python (calcos de miles de líneas)."""
        indice = cls.__new__(cls)
        indice._indice = _core.IndiceEnganche(
            np.ascontiguousarray(puntos, dtype=float).reshape(-1, 2),
            np.ascontiguousarray(segmentos, dtype=float).reshape(-1, 4),
        )
        return indice

    @property
    def cantidad(self) -> tuple[int, int]:
        """Cantidad de puntos y de segmentos."""
        return self._indice.cantidad

    def enganchar(
        self,
        x: float,
        y: float,
        radio: float,
        *,
        anterior: Punto | None = None,
        puntos: bool = True,
        extremos: bool = True,
        medios: bool = True,
        cruces: bool = True,
        perpendicular: bool = True,
        cerca: bool = True,
        paso_polar: float = 90.0,
        orto: bool = False,
        recientes: Sequence[int] = (),
        paso_grilla: float = 0.0,
        recorrer_todo: bool = False,
    ) -> Enganche:
        """Engancha el cursor ``(x, y)`` (unidades del modelo).

        ``radio`` es la tolerancia de captura en unidades del modelo (los píxeles de
        tolerancia divididos por la escala de la vista). ``anterior`` es el punto
        anterior del trazo, para las líneas polares cada ``paso_polar`` grados, la
        perpendicular y ``orto``. ``recientes`` son segmentos cuya prolongación sirve
        de guía. ``paso_grilla`` 0 apaga la grilla. ``recorrer_todo`` no usa el
        índice (para comprobarlo).
        """
        d = self._indice.enganchar(
            float(x),
            float(y),
            float(radio),
            anterior=None if anterior is None else (float(anterior[0]), float(anterior[1])),
            puntos=puntos,
            extremos=extremos,
            medios=medios,
            cruces=cruces,
            perpendicular=perpendicular,
            cerca=cerca,
            paso_polar=float(paso_polar),
            orto=orto,
            recientes=[int(k) for k in recientes],
            paso_grilla=float(paso_grilla),
            recorrer_todo=recorrer_todo,
        )
        return Enganche(d["punto"], d["tipo"], d["elemento"], d["otro"], d["guia"])


@dataclass
class GeometriaPlanta:
    """Lo enganchable de una planta y de qué elemento sale cada punto y segmento."""

    indice: IndiceEnganche
    #: ``(lista, id)`` de cada punto del índice.
    origen_puntos: list[tuple[str, int]] = field(default_factory=list)
    #: ``(lista, id)`` de cada segmento del índice.
    origen_segmentos: list[tuple[str, int]] = field(default_factory=list)
    #: Capas de calco enganchables. Sus segmentos van al final del índice, después de
    #: los de :attr:`origen_segmentos`, y su origen es ``("calco", k)``, con ``k`` la
    #: capa en esta lista.
    capas_calco: list[str] = field(default_factory=list)
    #: Primer segmento del índice de cada capa de :attr:`capas_calco`.
    inicio_calco: list[int] = field(default_factory=list)

    def origen(self, e: Enganche) -> tuple[str, int] | None:
        """El elemento del modelo al que se enganchó, o ``None``."""
        if e.elemento is None:
            return None
        if e.tipo == "punto":
            return self.origen_puntos[e.elemento]
        if e.tipo in ("polar", "grilla", "libre"):
            return None
        if e.elemento < len(self.origen_segmentos):
            return self.origen_segmentos[e.elemento]
        k = int(np.searchsorted(self.inicio_calco, e.elemento, side="right")) - 1
        return ("calco", k)


def geometria_planta(
    mf: ModeloFisico,
    piso: int | None,
    ejes: bool = True,
    calco: Sequence[tuple[str, np.ndarray]] = (),
) -> GeometriaPlanta:
    """Geometría enganchable de la planta ``piso`` de ``mf`` (un
    :class:`nervi.fisico.ModeloFisico`): columnas como puntos; vigas, muros y bordes de
    losas como segmentos por su eje; los ejes de replanteo si ``ejes``; y las capas de
    ``calco`` (nombre y segmentos ``m x 4``) que se ven en la planta (Idea 5, M30)."""
    puntos: list[Punto] = []
    segmentos: list[tuple[Punto, Punto]] = []
    o_p: list[tuple[str, int]] = []
    o_s: list[tuple[str, int]] = []
    if ejes:
        for e in mf.lista("ejes"):
            segmentos.append((tuple(e["p1"]), tuple(e["p2"])))
            o_s.append(("ejes", e["id"]))
    if piso is not None:
        en = mf.en_piso(piso)
        for c in en["columnas"]:
            puntos.append(tuple(c["punto"]))
            o_p.append(("columnas", c["id"]))
        for lista in ("vigas", "muros"):
            for el in en[lista]:
                segmentos.append((tuple(el["p1"]), tuple(el["p2"])))
                o_s.append((lista, el["id"]))
        for lista in ("losas", "huecos"):
            for el in en[lista]:
                contorno = [tuple(q) for q in el["contorno"]]
                for k in range(len(contorno)):
                    segmentos.append((contorno[k], contorno[(k + 1) % len(contorno)]))
                    o_s.append((lista, el["id"]))
    if not calco:
        return GeometriaPlanta(IndiceEnganche(puntos, segmentos), o_p, o_s)
    propios = np.asarray([(a[0], a[1], b[0], b[1]) for a, b in segmentos], dtype=float)
    arreglos = [propios.reshape(-1, 4)]
    nombres, inicios = [], []
    n = len(segmentos)
    for nombre, segs in calco:
        nombres.append(nombre)
        inicios.append(n)
        arreglos.append(np.asarray(segs, dtype=float).reshape(-1, 4))
        n += len(arreglos[-1])
    indice = IndiceEnganche.desde_arreglos(
        np.asarray(puntos, dtype=float).reshape(-1, 2), np.concatenate(arreglos)
    )
    return GeometriaPlanta(indice, o_p, o_s, nombres, inicios)


def _segmentos(segmentos: Iterable[SegmentoDado]) -> np.ndarray:
    return np.asarray([(a[0], a[1], b[0], b[1]) for a, b in segmentos], dtype=float).reshape(-1, 4)


def pano_en(
    segmentos: Iterable[SegmentoDado], punto: Sequence[float], tol: float = 1e-6
) -> list[Punto] | None:
    """El paño cerrado por ``segmentos`` (vigas y muros) que contiene ``punto``, como
    polígono antihorario sin vértices alineados, o ``None`` (``nervi_core::planta``).

    >>> pano_en([((0, 0), (4, 0)), ((4, 0), (4, 3)), ((4, 3), (0, 3)), ((0, 3), (0, 0))], (1, 1))
    [(0.0, 0.0), (4.0, 0.0), (4.0, 3.0), (0.0, 3.0)]
    """
    return _core.pano_en(_segmentos(segmentos), float(punto[0]), float(punto[1]), float(tol))


def cruces(segmentos: Iterable[SegmentoDado], tol: float = 1e-6) -> list[Punto]:
    """Cruces entre ``segmentos`` (por ejemplo, los ejes), sin repetir."""
    return _core.cruces(_segmentos(segmentos), float(tol))


def partir(
    segmento: tuple[Punto, Punto], puntos: Iterable[Sequence[float]], tol: float = 1e-6
) -> list[float]:
    """Parámetros (entre 0 y 1, sin los extremos) donde ``segmento`` pasa por ``puntos``."""
    (a, b), (c, d) = segmento
    p = np.asarray(list(puntos), dtype=float).reshape(-1, 2)
    return _core.partir((float(a), float(b), float(c), float(d)), p, float(tol))


def panos(segmentos: Iterable[SegmentoDado], tol: float = 1e-6) -> list[list[Punto]]:
    """Todos los paños cerrados por ``segmentos``, cada uno como lo da :func:`pano_en`
    con un punto de adentro, de abajo hacia arriba (``nervi_core::planta``).

    >>> p = panos([((0, 0), (8, 0)), ((8, 0), (8, 3)), ((8, 3), (0, 3)), ((0, 3), (0, 0)),
    ...            ((4, 0), (4, 3))])
    >>> p[1]
    [(4.0, 0.0), (8.0, 0.0), (8.0, 3.0), (4.0, 3.0)]
    """
    return _core.panos(_segmentos(segmentos), float(tol))


def panos_libres(
    segmentos: Iterable[SegmentoDado],
    ocupados: Iterable[PoligonoDado],
    tol: float = 1e-6,
    huecos: Iterable[PoligonoDado] = (),
) -> list[list[Punto]]:
    """Los paños de :func:`panos` que no caen dentro de ninguno de los polígonos
    ``ocupados`` (las losas que ya hay) ni quedan tapados por los ``huecos`` del piso
    (#148: los que tienen toda su área dentro de los huecos)."""
    oc = [[(float(q[0]), float(q[1])) for q in pol] for pol in ocupados]
    hu = [[(float(q[0]), float(q[1])) for q in pol] for pol in huecos]
    return _core.panos_libres(_segmentos(segmentos), oc, float(tol), hu)


def vigas_entre_columnas(
    ejes: Iterable[SegmentoDado],
    columnas: Iterable[Sequence[float]],
    existentes: Iterable[SegmentoDado] = (),
    tol: float = 1e-6,
) -> list[tuple[Punto, Punto]]:
    """Tramos ``(p1, p2)`` de viga sobre cada eje entre columnas consecutivas, salvo
    donde ya hay una viga de ``existentes`` sobre el eje (``nervi_core::planta``)."""
    c = np.asarray([(float(p[0]), float(p[1])) for p in columnas], dtype=float).reshape(-1, 2)
    r = _core.vigas_entre_columnas(_segmentos(ejes), c, _segmentos(existentes), float(tol))
    return [((x1, y1), (x2, y2)) for x1, y1, x2, y2 in r]
