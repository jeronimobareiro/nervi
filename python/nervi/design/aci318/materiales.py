# SPDX-License-Identifier: GPL-3.0-or-later
"""Materiales, sección rectangular y constantes de ACI 318-19 (experimental).

Unidades: MPa y mm. Los momentos se dan en kN·m y los cortantes en kN, que es lo
que devuelve un modelo armado en kN y m (ver ``docs/convenciones.md``).

Fuentes, todas de ACI 318-19 (se implementa el método y se cita el artículo):

- ``Es = 200 000 MPa`` (§20.2.2.2) y ``εty = fy/Es`` (§21.2.2.1).
- Deformación máxima del hormigón ``εcu = 0.003`` (§22.2.2.1).
- ``f'c`` mínimo de 17 MPa para hormigón estructural (§19.2.1.1).
- Límites de ``fy`` según el uso de la armadura (§20.2.2.4): 550 MPa a flexión y
  420 MPa para estribos de cortante.
"""

from __future__ import annotations

import warnings
from dataclasses import dataclass
from typing import ClassVar, overload

import numpy as np

from ..combinaciones import ModuloExperimentalWarning

#: Módulo de elasticidad de la armadura, MPa (§20.2.2.2).
ES = 200_000.0
#: Deformación última del hormigón a compresión (§22.2.2.1).
EPS_CU = 0.003
#: Diámetros comerciales de barras longitudinales, mm (especificación §5.1).
DIAMETROS_COMERCIALES: tuple[int, ...] = (8, 10, 12, 16, 20, 25, 32)
#: Diámetros comerciales de estribos, mm.
DIAMETROS_ESTRIBO: tuple[int, ...] = (6, 8, 10, 12)


def avisar() -> None:
    warnings.warn(
        "nervi.design.aci318 es experimental y no fue revisado por un ingeniero estructural",
        ModuloExperimentalWarning,
        stacklevel=3,
    )


@overload
def area_barra(diametro: float) -> float: ...
@overload
def area_barra(diametro: np.ndarray) -> np.ndarray: ...
def area_barra(diametro: float | np.ndarray) -> float | np.ndarray:
    """Área nominal de una barra de diámetro ``diametro`` (mm²); con un arreglo de
    diámetros, el área de cada uno."""
    return 3.141592653589793 * diametro**2 / 4.0


@dataclass(frozen=True)
class Materiales:
    """Hormigón y acero. ``fc``, ``fy`` y ``fyt`` en MPa.

    ``fyt`` es la fluencia de los estribos (por defecto, ``fy``). ``lam`` es el
    factor de hormigón liviano λ (1.0 para hormigón de peso normal, §19.2.4).
    """

    fc: float
    fy: float = 420.0
    fyt: float | None = None
    lam: float = 1.0

    #: Norma de hormigón con que se calcula (identificador de :mod:`nervi.normas` y
    #: del motor). Las funciones de este paquete se la pasan al motor en Rust, así
    #: que con :class:`nervi.design.cirsoc201.Materiales` calculan con CIRSOC 201-2005.
    NORMA: ClassVar[str] = "ACI 318-19"
    #: ``φ`` de compresión controlada con zuncho en espiral (§21.2.2).
    PHI_ZUNCHO: ClassVar[float] = 0.75

    def __post_init__(self) -> None:
        if self.fc < 17.0:
            raise ValueError(f"f'c = {self.fc} MPa; ACI 318-19 §19.2.1.1 pide al menos 17 MPa")
        if not 0.0 < self.fy <= 550.0:
            raise ValueError(f"fy = {self.fy} MPa; a flexión el límite es 550 MPa (§20.2.2.4)")
        if self.fyt is not None and not 0.0 < self.fyt:
            raise ValueError("fyt tiene que ser positivo")
        if not 0.0 < self.lam <= 1.0:
            raise ValueError("λ tiene que estar entre 0 y 1 (§19.2.4)")

    @property
    def fyt_efectivo(self) -> float:
        return self.fy if self.fyt is None else self.fyt

    @property
    def eps_ty(self) -> float:
        """Deformación de fluencia de la armadura longitudinal (§21.2.2.1)."""
        return self.fy / ES

    @property
    def beta1(self) -> float:
        """Factor ``β1`` del bloque rectangular equivalente (§22.2.2.4.3)."""
        if self.fc <= 28.0:
            return 0.85
        if self.fc >= 55.0:
            return 0.65
        return 0.85 - 0.05 * (self.fc - 28.0) / 7.0

    @property
    def eps_t_traccion(self) -> float:
        """Deformación ``εt`` desde la que la sección está controlada por tracción
        (``φ = 0.90``): ``εty + 0.003`` (§21.2.2)."""
        return self.fy / ES + 0.003


@dataclass(frozen=True)
class SeccionRectangular:
    """Sección rectangular de viga, en mm.

    ``recubrimiento`` es el recubrimiento libre hasta el estribo; ``d_estribo``, el
    diámetro del estribo; ``d_agregado``, el tamaño máximo nominal del agregado.
    """

    b: float
    h: float
    recubrimiento: float = 40.0
    d_estribo: float = 10.0
    d_agregado: float = 19.0

    def __post_init__(self) -> None:
        if self.b <= 0 or self.h <= 0:
            raise ValueError("b y h tienen que ser positivos (mm)")
        if self.recubrimiento < 0 or self.d_estribo < 0 or self.d_agregado < 0:
            raise ValueError("recubrimiento, d_estribo y d_agregado no pueden ser negativos")
        if 2 * (self.recubrimiento + self.d_estribo) >= min(self.b, self.h):
            raise ValueError("el recubrimiento y el estribo no dejan lugar para la armadura")
