# SPDX-License-Identifier: GPL-3.0-or-later
"""Cortante en vigas no pretensadas según ACI 318-19 (experimental).

Issue #23. Unidades: MPa y mm; cortantes en kN.

Método (ACI 318-19, se cita el artículo y no se transcriben tablas):

- ``φVn ≥ Vu`` con ``Vn = Vc + Vs`` (§22.5.1.1) y ``φ = 0.75`` (§21.2.1).
- ``√f'c ≤ 8.3 MPa`` en el cálculo de ``Vc`` (§22.5.3.1); ``fyt ≤ 420 MPa`` para
  armadura de cortante (§20.2.2.4).
- ``Vc`` con estribos ``Av ≥ Av,min``: expresión simplificada ``0.17 λ √f'c bw d``
  (§22.5.5.1, opción a). Sin estribos: ``0.66 λs λ rho_w^(1/3) √f'c bw d``
  (§22.5.5.1, opción c), con el factor de tamaño ``λs`` de §22.5.5.1.3 y el tope
  ``0.42 λ √f'c bw d`` de §22.5.5.1.1. Sin carga axial (``Nu = 0``).
- Límite de la sección: ``Vu ≤ φ (Vc + 0.66 √f'c bw d)`` (§22.5.1.2).
- Estribos verticales: ``Vs = Av fyt d / s`` (§22.5.8.5.3).
- ``Av,min/s`` (§9.6.3.4) donde ``Vu > φ 0.083 λ √f'c bw d`` (§9.6.3.1). No se
  aplican las excepciones de §9.6.3.1 para vigas bajas o losas.
- Separación máxima (§9.7.6.2.2): ``min(d/2, 600)``, o ``min(d/4, 300)`` si
  ``Vs > 0.33 √f'c bw d``.
- Sección crítica a ``d`` de la cara del apoyo (§9.4.3.2): ver
  :func:`nervi.design.aci318.disenar_viga`.

El cálculo va en Rust (``nervi_core::diseno::cortante``, con lo propio de la
norma en ``NormaHormigon``) desde la entrada 2026-12-10-02, con bit a bit los
mismos resultados que la versión anterior en Python. Aquí quedan la API, las
validaciones y los mensajes.
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass

from ... import _core
from .materiales import DIAMETROS_ESTRIBO, Materiales, avisar

#: Factor de reducción de cortante (§21.2.1).
PHI_CORTANTE = 0.75
#: Fluencia máxima de la armadura de cortante, MPa (§20.2.2.4).
FYT_MAX_CORTANTE = 420.0


def factor_tamano(d: float) -> float:
    """Factor de efecto de tamaño ``λs`` (§22.5.5.1.3), con ``d`` en mm."""
    return min(1.0, math.sqrt(2.0 / (1.0 + 0.004 * d)))


def separacion_maxima(Vs: float, b: float, d: float, mat: Materiales) -> float:
    """Separación máxima de estribos verticales, mm (§9.7.6.2.2). ``Vs`` en kN."""
    return _core.viga_separacion_maxima(
        _core.VERSION_CONTRATO_DISENO, Vs, b, d, mat.fc, norma=mat.NORMA
    )


def _verificar_fyt(mat: Materiales) -> None:
    fyt = mat.fyt_efectivo
    if fyt > FYT_MAX_CORTANTE:
        raise ValueError(
            f"fyt = {fyt} MPa; para cortante el límite es {FYT_MAX_CORTANTE:g} MPa (§20.2.2.4)"
        )


#: Tope de ``Vs`` de cada norma, como se escribe en los mensajes.
TOPE_VS = {"ACI 318-19": "0.66√f'c·bw·d", "CIRSOC 201-2005": "(2/3)√f'c·bw·d"}


def _error(
    e: ValueError,
    Vu: float,
    diametros: Sequence[int] | None = None,
    ramas: Sequence[int] | None = None,
    s_min: float | None = None,
    mat: Materiales | None = None,
) -> ValueError:
    """El error de Rust ``(tipo, a, b)`` con el mensaje de siempre."""
    tipo, a, b = e.args if len(e.args) == 3 else e.args[0]
    if tipo == "seccion":
        tope = TOPE_VS[Materiales.NORMA if mat is None else mat.NORMA]
        return ValueError(
            f"Vu = {a:g} kN supera φ(Vc + {tope}) = {b:.4g} kN "
            "(§22.5.1.2): hay que agrandar la sección"
        )
    return ValueError(
        f"ningún estribo de {diametros} mm con {ramas} ramas cumple con s ≥ {s_min:g} mm "
        f"para Vu = {abs(Vu):g} kN"
    )


@dataclass(frozen=True)
class ResultadoCortante:
    """Resultado de :func:`armadura_cortante`. Fuerzas en kN, ``Av/s`` en mm²/mm."""

    Vu: float
    phi: float
    Vc: float
    #: ``Vs`` necesario por resistencia (0 si alcanza el hormigón).
    Vs_req: float
    #: ``Av/s`` por resistencia, mínimo de §9.6.3.4 y de diseño (el mayor).
    Av_s_req: float
    Av_s_min: float
    Av_s: float
    #: Si hacen falta estribos (por resistencia o por mínimo).
    requiere_estribos: bool
    #: Separación máxima con el ``Vs`` requerido, mm.
    s_max: float
    #: ``φ (Vc + 0.66 √f'c bw d)``: tope de §22.5.1.2.
    Vu_max_seccion: float


def armadura_cortante(
    Vu: float,
    b: float,
    d: float,
    mat: Materiales,
    *,
    rho_w: float | None = None,
) -> ResultadoCortante:
    """Estribos verticales necesarios para el cortante último ``Vu`` (kN).

    ``b`` y ``d`` en mm. ``rho_w = As/(bw d)`` de la armadura traccionada permite
    verificar la sección sin estribos con §22.5.5.1c; si no se da, se ponen al menos
    estribos mínimos. Lanza ``ValueError`` si la sección no alcanza (§22.5.1.2).
    """
    avisar()
    _verificar_fyt(mat)
    try:
        r = _core.viga_armadura_cortante(
            _core.VERSION_CONTRATO_DISENO,
            Vu,
            b,
            d,
            mat.fc,
            mat.fyt_efectivo,
            mat.lam,
            rho_w,
            norma=mat.NORMA,
        )
    except ValueError as e:
        raise _error(e, Vu, mat=mat) from None
    return ResultadoCortante(Vu, *r[1:])


@dataclass(frozen=True)
class Estribos:
    """Estribos elegidos por :func:`elegir_estribos`."""

    diametro: int
    ramas: int
    #: Separación, mm.
    s: float
    #: Área de las ramas (mm²) y ``Av/s`` provisto (mm²/mm).
    Av: float
    Av_s: float
    #: ``Vs`` provisto y ``φVn``, kN.
    Vs: float
    phiVn: float
    requerido: ResultadoCortante

    @property
    def descripcion(self) -> str:
        """Por ejemplo ``"eØ8 c/150 mm (2 ramas)"``."""
        return f"eØ{self.diametro} c/{self.s:g} mm ({self.ramas} ramas)"


def elegir_estribos(
    Vu: float,
    b: float,
    d: float,
    mat: Materiales,
    *,
    rho_w: float | None = None,
    diametros: tuple[int, ...] = DIAMETROS_ESTRIBO,
    ramas: tuple[int, ...] = (2,),
    s_min: float = 75.0,
    paso: float = 25.0,
) -> Estribos | None:
    """Elige diámetro, ramas y separación de estribos para ``Vu`` (kN).

    La separación se redondea hacia abajo a múltiplos de ``paso`` y no baja de
    ``s_min``. Se elige la opción con menor acero por metro (``Av/s``) y, a igualdad,
    la de mayor separación. Devuelve ``None`` si no hacen falta estribos.
    """
    avisar()
    _verificar_fyt(mat)
    try:
        r = _core.viga_elegir_estribos(
            _core.VERSION_CONTRATO_DISENO,
            Vu,
            b,
            d,
            mat.fc,
            mat.fyt_efectivo,
            mat.lam,
            rho_w,
            [int(x) for x in diametros],
            [int(x) for x in ramas],
            s_min,
            paso,
            norma=mat.NORMA,
        )
    except ValueError as e:
        raise _error(e, Vu, diametros, ramas, s_min, mat) from None
    if r is None:
        return None
    diametro, n_ramas, sep, av, av_s, vs, phi_vn, req = r
    return Estribos(
        diametro, n_ramas, sep, av, av_s, vs, phi_vn, requerido=ResultadoCortante(Vu, *req[1:])
    )
