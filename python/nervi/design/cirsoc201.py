# SPDX-License-Identifier: GPL-3.0-or-later
"""Secciones de hormigón armado según CIRSOC 201-2005 (experimental).

Unidades: MPa y mm; momentos en kN·m y cortantes en kN, como en
:mod:`nervi.design.aci318`, con los mismos tipos de resultado.

El cálculo corre en Rust con la norma ``Cirsoc201_2005`` de ``nervi-core``
(``crates/nervi-core/src/diseno/norma.rs``); este módulo valida los datos, elige
la norma y arma los resultados. Lo que cambia respecto de ACI 318-19 (se implementa
el método y se cita el artículo; no se transcribe el reglamento):

- ``β1`` = 0.85 hasta 30 MPa y 0.05 menos cada 7 MPa, con 0.65 de mínimo
  (§10.2.7.3).
- ``φ`` (§9.3.2): 0.90 con tracción controlada (``εt ≥ 0.005``, §10.3.4), 0.65 con
  compresión controlada (``εt ≤ fy/Es``, §10.3.3) o 0.70 con zunchos, y lineal en
  la transición. En vigas ``εt ≥ 0.004`` (§10.3.5).
- Armadura mínima de vigas ``max(√f'c/(4 fy), 1.4/fy) bw d`` (§10.5.1) y su
  excepción de 4/3 de la requerida (§10.5.3).
- Cortante: ``Vc = (1/6) √f'c bw d`` (§11.3.1.1, con ``√f'c ≤ 8.3 MPa`` de
  §11.1.2), ``Vs ≤ (2/3) √f'c bw d`` (§11.5.7.9), estribos mínimos donde
  ``Vu > φ Vc / 2`` (§11.5.6.1) con ``Av,min = max(√f'c/16, 1/3) bw s / fyt``
  (§11.5.6.3) y separación ``d/2 ≤ 400 mm``, o ``d/4 ≤ 200 mm`` si
  ``Vs > (1/3) √f'c bw d`` (§11.5.5). ``φ = 0.75`` (§9.3.2.3).

Las columnas (flexocompresión esviada) se calculan con las mismas funciones del
motor pasando ``norma="CIRSOC 201-2005"``; el diseño de los elementos del proyecto
con este reglamento todavía no está (en la interfaz figura *en preparación*).
"""

from __future__ import annotations

import math
import warnings
from dataclasses import dataclass

from .. import _core
from .aci318.cortante import Estribos, ResultadoCortante
from .aci318.flexion import ResistenciaFlexion, ResultadoFlexion
from .aci318.materiales import DIAMETROS_ESTRIBO
from .combinaciones import ModuloExperimentalWarning

#: Identificador de la norma en :mod:`nervi.normas` y en el motor.
NORMA = "CIRSOC 201-2005"
#: Deformación de tracción controlada (§10.3.4).
EPS_TRACCION_CONTROLADA = 0.005
#: Deformación mínima de la armadura traccionada en vigas (§10.3.5).
EPS_T_MIN_VIGAS = 0.004
#: Fluencia máxima de la armadura de cortante de barras, MPa (§11.5.2).
FYT_MAX_CORTANTE = 420.0


def avisar() -> None:
    warnings.warn(
        "nervi.design.cirsoc201 es experimental y no fue revisado por un ingeniero estructural",
        ModuloExperimentalWarning,
        stacklevel=3,
    )


@dataclass(frozen=True)
class Materiales:
    """Hormigón y acero. ``fc``, ``fy`` y ``fyt`` en MPa (por defecto ADN 420).

    ``fyt`` es la fluencia de los estribos (por defecto, ``fy``) y ``lam`` el factor
    del hormigón liviano (1.0 para hormigón de peso normal).
    """

    fc: float
    fy: float = 420.0
    fyt: float | None = None
    lam: float = 1.0

    def __post_init__(self) -> None:
        if not (self.fc > 0.0 and self.fy > 0.0):
            raise ValueError("f'c y fy tienen que ser positivos (MPa)")
        if self.fyt is not None and not self.fyt > 0.0:
            raise ValueError("fyt tiene que ser positivo")
        if not 0.0 < self.lam <= 1.0:
            raise ValueError("λ tiene que estar entre 0 y 1")

    @property
    def fyt_efectivo(self) -> float:
        return self.fy if self.fyt is None else self.fyt


def armadura_minima(b: float, d: float, mat: Materiales) -> float:
    """``As,min`` de vigas, mm² (§10.5.1)."""
    return max(0.25 * math.sqrt(mat.fc) / mat.fy, 1.4 / mat.fy) * b * d


def resistencia_flexion(
    b: float,
    d: float,
    As: float,
    mat: Materiales,
    *,
    As_comp: float = 0.0,
    d_comp: float = 0.0,
    dt: float | None = None,
) -> ResistenciaFlexion:
    """Resistencia a flexión de una sección rectangular (mm, mm², MPa → kN·m), por
    compatibilidad de deformaciones (§10.2) con el ``φ`` de §9.3.2."""
    avisar()
    if b <= 0 or d <= 0 or As < 0 or As_comp < 0:
        raise ValueError("b y d tienen que ser positivos y las áreas no negativas")
    if As_comp > 0 and not 0 < d_comp < d:
        raise ValueError("d_comp tiene que estar entre 0 y d")
    return ResistenciaFlexion(
        *_core.viga_resistencia(
            _core.VERSION_CONTRATO_DISENO,
            b,
            d,
            As,
            mat.fc,
            mat.fy,
            As_comp,
            d_comp,
            d if dt is None else dt,
            norma=NORMA,
        )
    )


def armadura_flexion(
    Mu: float,
    b: float,
    d: float,
    mat: Materiales,
    *,
    dt: float | None = None,
    eps_t_min: float = EPS_TRACCION_CONTROLADA,
) -> ResultadoFlexion:
    """Armadura simple de una sección rectangular para ``Mu`` (kN·m, se usa el valor
    absoluto). Por defecto la sección queda controlada por tracción (``εt ≥ 0.005``,
    ``φ = 0.90``); ``eps_t_min`` puede bajar hasta 0.004 (§10.3.5). La armadura de
    diseño es ``max(As_req, min(As_min, 4/3·As_req))`` (§10.5.1 y §10.5.3).

    Si la armadura simple no alcanza, lanza ``ValueError`` (la doble armadura con
    este reglamento todavía no está).
    """
    avisar()
    dt = d if dt is None else dt
    if b <= 0 or d <= 0 or dt < d:
        raise ValueError("b y d tienen que ser positivos y dt no puede ser menor que d")
    if eps_t_min < EPS_T_MIN_VIGAS:
        raise ValueError(f"eps_t_min = {eps_t_min}; en vigas el mínimo es 0.004 (§10.3.5)")
    mu = abs(Mu)
    _, _, t_lim, simple = _core.viga_armadura_simple(
        _core.VERSION_CONTRATO_DISENO, mu, b, d, dt, mat.fc, mat.fy, eps_t_min, norma=NORMA
    )
    if simple is None:
        raise ValueError(
            f"Mu = {mu:g} kN·m supera φMn = {t_lim[2]:.4g} kN·m con armadura simple y "
            f"εt ≥ {eps_t_min:g}: hace falta una sección mayor"
        )
    as_req, as_dis, t = simple
    return ResultadoFlexion(
        Mu,
        as_req,
        armadura_minima(b, d, mat),
        as_dis,
        0.0,
        False,
        ResistenciaFlexion(*t),
        eps_t_min,
    )


def _verificar_fyt(mat: Materiales) -> None:
    if mat.fyt_efectivo > FYT_MAX_CORTANTE:
        raise ValueError(
            f"fyt = {mat.fyt_efectivo} MPa; para estribos de barras el límite es "
            f"{FYT_MAX_CORTANTE:g} MPa (§11.5.2)"
        )


def _error(e: ValueError, Vu: float) -> ValueError:
    """El error de Rust ``(tipo, a, b)`` con el mensaje y el artículo de CIRSOC."""
    tipo, a, b = e.args if len(e.args) == 3 else e.args[0]
    if tipo == "seccion":
        return ValueError(
            f"Vu = {a:g} kN supera φ(Vc + (2/3)√f'c·bw·d) = {b:.4g} kN "
            "(§11.5.7.9): hay que agrandar la sección"
        )
    return ValueError(f"ningún estribo cumple con la separación mínima para Vu = {abs(Vu):g} kN")


def separacion_maxima(Vs: float, b: float, d: float, mat: Materiales) -> float:
    """Separación máxima de estribos verticales, mm (§11.5.5). ``Vs`` en kN."""
    return _core.viga_separacion_maxima(
        _core.VERSION_CONTRATO_DISENO, Vs, b, d, mat.fc, norma=NORMA
    )


def armadura_cortante(Vu: float, b: float, d: float, mat: Materiales) -> ResultadoCortante:
    """Estribos verticales necesarios para el cortante último ``Vu`` (kN) en una
    sección de ``b`` por ``d`` (mm). Lanza ``ValueError`` si la sección no alcanza."""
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
            None,
            norma=NORMA,
        )
    except ValueError as e:
        raise _error(e, Vu) from None
    return ResultadoCortante(Vu, *r[1:])


def elegir_estribos(
    Vu: float,
    b: float,
    d: float,
    mat: Materiales,
    *,
    diametros: tuple[int, ...] = DIAMETROS_ESTRIBO,
    ramas: tuple[int, ...] = (2,),
    s_min: float = 75.0,
    paso: float = 25.0,
) -> Estribos | None:
    """Diámetro, ramas y separación de estribos para ``Vu`` (kN), con el mismo
    criterio que :func:`nervi.design.aci318.elegir_estribos` (menor ``Av/s`` y, a
    igualdad, mayor separación). ``None`` si no hacen falta estribos."""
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
            None,
            [int(x) for x in diametros],
            [int(x) for x in ramas],
            s_min,
            paso,
            norma=NORMA,
        )
    except ValueError as e:
        raise _error(e, Vu) from None
    if r is None:
        return None
    diametro, n_ramas, s, av, av_s, vs, phi_vn, req = r
    return Estribos(
        diametro, n_ramas, s, av, av_s, vs, phi_vn, requerido=ResultadoCortante(Vu, *req[1:])
    )
