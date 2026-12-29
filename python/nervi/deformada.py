# SPDX-License-Identifier: GPL-3.0-or-later
"""Deformada del pórtico espacial muestreada a lo largo de las barras (Idea 13).

El cálculo va entero en Rust (``nervi_core::espacial::deformada``): cada barra se
divide en ``n_tramos`` tramos iguales de su parte flexible y en cada punto se evalúa
la elástica exacta del elemento (Hermite de los extremos más la flecha de sus cargas
en el tramo), con sus giros exactos, las variables que colorea la ventana de deformada,
sus extremos y la deriva de cada columna. Acá solo se arma el pedido y se envuelve la
respuesta.

>>> res = m.resolver(combinaciones={"1.2D+1.6L": {"D": 1.2, "L": 1.6}})  # doctest: +SKIP
>>> d = res.deformada("1.2D+1.6L")  # doctest: +SKIP
>>> d.extremo("U")  # punto y valor del mayor |U|  # doctest: +SKIP
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from . import _core

#: Variables de cada punto, en el orden de :attr:`Deformada3D.valores`: ``|U|``,
#: ``Ux``, ``Uy``, ``Uz`` (globales), giro ``θz`` alrededor del eje vertical y deriva
#: de la columna (``NaN`` en las barras que no son columnas).
VARIABLES: tuple[str, ...] = ("U", "Ux", "Uy", "Uz", "Rz", "D")

#: Variables con signo: su escala de color va de -máx a +máx con el cero al medio.
CON_SIGNO: frozenset[str] = frozenset({"Ux", "Uy", "Uz", "Rz"})


@dataclass(frozen=True)
class Deformada3D:
    """Deformada de todo el modelo: ``n_tramos + 1`` puntos por barra, en orden."""

    nombre: str
    n_tramos: int
    #: (P,) barra de cada punto y abscisa sobre su parte flexible, desde la cara i.
    barra: np.ndarray
    x: np.ndarray
    #: (P, 3) posición sin deformar, desplazamiento y giro, en globales.
    posicion: np.ndarray
    desplazamiento: np.ndarray
    giro: np.ndarray
    #: (P, 6) cada una de las :data:`VARIABLES` en cada punto.
    valores: np.ndarray
    #: (n_barras,) deriva de cada columna (``NaN`` si la barra no es columna).
    deriva: np.ndarray
    #: (6, 2) punto (``-1`` si no hay) y valor del mayor valor absoluto de cada
    #: variable.
    extremos: np.ndarray

    def valor(self, variable: str) -> np.ndarray:
        """(P,) valores de ``variable`` (una de :data:`VARIABLES`)."""
        return self.valores[:, _indice(variable)]

    def extremo(self, variable: str) -> tuple[int, float] | None:
        """Punto y valor (con signo) del mayor valor absoluto de ``variable``, o
        ``None`` si no tiene valores (la deriva de un modelo sin columnas)."""
        punto, valor = self.extremos[_indice(variable)]
        if punto < 0:
            return None
        return int(punto), float(valor)

    def deriva_maxima(self) -> tuple[int, float] | None:
        """Barra y valor de la mayor deriva de columna, o ``None`` sin columnas."""
        e = self.extremo("D")
        if e is None:
            return None
        return int(self.barra[e[0]]), e[1]

    def puntos(self, fase: float = 1.0, escala: float = 1.0) -> np.ndarray:
        """(P, 3) posiciones deformadas con los desplazamientos por ``escala ·
        fase`` (la emulación anima ``fase``)."""
        return self.posicion + (escala * fase) * self.desplazamiento


def _indice(variable: str) -> int:
    try:
        return VARIABLES.index(variable)
    except ValueError:
        raise ValueError(f"variable {variable!r} desconocida (una de {VARIABLES})") from None


def deformada(
    arreglos: dict[str, np.ndarray],
    desplazamientos: np.ndarray,
    factores: np.ndarray | None = None,
    *,
    axiles: np.ndarray | None = None,
    n_tramos: int = 12,
    nombre: str = "",
) -> Deformada3D:
    """Deformada del modelo ``arreglos`` (:meth:`nervi.Modelo3D.arreglos`) con los
    desplazamientos de nudos ``(n_nudos, 6)`` y las cargas en el tramo de los casos
    multiplicadas por ``factores`` (uno por caso; ``None`` o ceros para un modo).
    ``axiles`` (uno por barra) son los de la matriz geométrica de un análisis P-Δ.
    Lanza ``ValueError`` si los datos no corresponden al modelo."""
    f = np.zeros(0) if factores is None else np.ascontiguousarray(factores, dtype=np.float64)
    crudo = _core.deformada_3d(
        _core.VERSION_CONTRATO_3D,
        arreglos,
        np.ascontiguousarray(desplazamientos, dtype=np.float64),
        f,
        n_tramos=int(n_tramos),
        axiles=None if axiles is None else np.ascontiguousarray(axiles, dtype=np.float64),
    )
    return Deformada3D(
        nombre=nombre,
        n_tramos=int(crudo["n_tramos"]),
        barra=crudo["barra"],
        x=crudo["x"],
        posicion=crudo["posicion"],
        desplazamiento=crudo["desplazamiento"],
        giro=crudo["giro"],
        valores=crudo["valores"],
        deriva=crudo["deriva"],
        extremos=crudo["extremos"],
    )
