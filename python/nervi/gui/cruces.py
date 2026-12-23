# SPDX-License-Identifier: GPL-3.0-or-later
"""Puntos de la planta nombrados por el cruce de ejes («A-1»), como en un plano."""

from __future__ import annotations

import math
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field

Punto = tuple[float, float]


@dataclass(frozen=True)
class _Eje:
    nombre: str
    x: float
    y: float
    #: Versor de la dirección del eje.
    ux: float
    uy: float

    def distancia(self, p: Punto) -> float:
        return abs((p[0] - self.x) * self.uy - (p[1] - self.y) * self.ux)

    def cruza(self, otro: _Eje) -> bool:
        return abs(self.ux * otro.uy - self.uy * otro.ux) > 1e-9


@dataclass
class CrucesDeEjes:
    """Los ejes de un modelo físico (``mf.lista("ejes")``), como rectas sin fin.

    ``tolerancia`` es la distancia al eje, en la unidad de longitud del modelo, hasta la
    que un punto se nombra por él. Un punto corrido no se nombra: el rótulo no puede decir
    que está en un cruce en el que no está."""

    ejes: Iterable[Mapping]
    tolerancia: float
    _ejes: list[_Eje] = field(init=False)

    def __post_init__(self) -> None:
        self._ejes = []
        for e in self.ejes:
            (x1, y1), (x2, y2) = e["p1"], e["p2"]
            largo = math.hypot(x2 - x1, y2 - y1)
            if largo > 0:
                self._ejes.append(_Eje(e["nombre"], x1, y1, (x2 - x1) / largo, (y2 - y1) / largo))

    @staticmethod
    def _unir(a: _Eje, b: _Eje) -> str:
        """El de letra primero: «A-1» aunque el eje 1 se haya dibujado antes."""
        if a.nombre[:1].isdigit() and not b.nombre[:1].isdigit():
            a, b = b, a
        return f"{a.nombre}-{b.nombre}"

    def nombre(self, p: Punto) -> str:
        """«A-1» si ``p`` está en el cruce de dos ejes; si no, vacío."""
        pasan = [e for e in self._ejes if e.distancia(p) <= self.tolerancia]
        for k, a in enumerate(pasan):
            for b in pasan[k + 1 :]:
                if a.cruza(b):
                    return self._unir(a, b)
        return ""

    def punto(self, nombre: str) -> Punto | None:
        """El punto del cruce ``nombre`` («A-1» o «1-A»), o ``None`` si no existe."""
        buscado = nombre.strip().casefold()
        for k, a in enumerate(self._ejes):
            for b in self._ejes[k + 1 :]:
                nombres = (f"{a.nombre}-{b.nombre}", f"{b.nombre}-{a.nombre}")
                if a.cruza(b) and buscado in (n.casefold() for n in nombres):
                    det = a.ux * b.uy - a.uy * b.ux
                    s = ((b.x - a.x) * b.uy - (b.y - a.y) * b.ux) / det
                    # 9 decimales: saca el ruido de la cuenta, muy por debajo de la tolerancia.
                    return (round(a.x + s * a.ux, 9), round(a.y + s * a.uy, 9))
        return None
