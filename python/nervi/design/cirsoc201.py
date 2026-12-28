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

Vigas y columnas con la misma API que :mod:`nervi.design.aci318`: sus funciones
(:func:`elegir_barras`, :func:`elegir_estribos`, :func:`disenar_viga`,
:func:`verificar_columna`, :func:`diagrama_interaccion`,
:func:`elegir_armadura_columna`, :func:`disenar_columna`…) reciben los
:class:`Materiales` de este módulo y calculan con este reglamento en el motor. Lo
que cambia en columnas: ``φ`` de §9.3.2.2 (0.70 con zunchos), ``φPn,max`` de §10.3.6,
cuantía de §10.9.1 y esbeltez de §10.10 a §10.13, que sigue el mismo método de
magnificación de momentos que ACI 318-19 §6.6.4. Los avisos de esas funciones citan
los artículos de ACI 318-19; el diseño de los elementos del proyecto
(:mod:`nervi.design.proyecto` y :mod:`nervi.design.edificio`) los cita en este
reglamento con :data:`EQUIVALENCIAS_ACI318_19`.

>>> from nervi.design import cirsoc201
>>> mat = cirsoc201.Materiales(fc=25.0)
>>> sec = cirsoc201.SeccionRectangular(b=200, h=500)
>>> cirsoc201.elegir_barras(120, sec, mat).descripcion
'2Ø25'
"""

from __future__ import annotations

import math
import warnings
from dataclasses import dataclass
from typing import ClassVar

from .. import _core
from .aci318 import materiales as _aci
from .aci318.columna import (
    DemandaColumna,
    DisenoColumna,
    SeccionColumna,
    diagrama_interaccion,
    disenar_columna,
    elegir_armadura_columna,
    resistencia_axial,
    solicitaciones_columna,
    verificar_columna,
)
from .aci318.cortante import Estribos, ResultadoCortante
from .aci318.flexion import DisposicionBarras, ResistenciaFlexion, ResultadoFlexion, elegir_barras
from .aci318.materiales import DIAMETROS_ESTRIBO, SeccionRectangular
from .aci318.viga import DisenoViga, disenar_viga
from .combinaciones import ModuloExperimentalWarning

__all__ = [
    "EQUIVALENCIAS_ACI318_19",
    "NORMA",
    "DemandaColumna",
    "DisenoColumna",
    "DisenoViga",
    "DisposicionBarras",
    "Estribos",
    "Materiales",
    "ResistenciaFlexion",
    "ResultadoCortante",
    "ResultadoFlexion",
    "SeccionColumna",
    "SeccionRectangular",
    "armadura_cortante",
    "armadura_flexion",
    "armadura_minima",
    "diagrama_interaccion",
    "disenar_columna",
    "disenar_viga",
    "elegir_armadura_columna",
    "elegir_barras",
    "elegir_estribos",
    "resistencia_axial",
    "resistencia_flexion",
    "separacion_maxima",
    "solicitaciones_columna",
    "verificar_columna",
]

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
class Materiales(_aci.Materiales):
    """Hormigón y acero. ``fc``, ``fy`` y ``fyt`` en MPa (por defecto ADN 420).

    ``fyt`` es la fluencia de los estribos (por defecto, ``fy``) y ``lam`` el factor
    del hormigón liviano (1.0 para hormigón de peso normal).

    Es un :class:`nervi.design.aci318.Materiales` que calcula con CIRSOC 201-2005:
    las funciones de :mod:`nervi.design.aci318` (vigas, columnas, esbeltez) le
    pasan :attr:`NORMA` al motor, así que con estos materiales dan los resultados de
    este reglamento con la misma API.
    """

    NORMA: ClassVar[str] = NORMA
    #: ``φ`` de compresión controlada con zunchos en espiral (§9.3.2.2).
    PHI_ZUNCHO: ClassVar[float] = 0.70

    def __post_init__(self) -> None:
        if not (self.fc > 0.0 and self.fy > 0.0):
            raise ValueError("f'c y fy tienen que ser positivos (MPa)")
        if self.fyt is not None and not self.fyt > 0.0:
            raise ValueError("fyt tiene que ser positivo")
        if not 0.0 < self.lam <= 1.0:
            raise ValueError("λ tiene que estar entre 0 y 1")

    @property
    def beta1(self) -> float:
        """``β1`` del bloque rectangular equivalente (§10.2.7.3)."""
        if self.fc <= 30.0:
            return 0.85
        return max(0.85 - 0.05 * (self.fc - 30.0) / 7.0, 0.65)

    @property
    def eps_t_traccion(self) -> float:
        """Deformación de tracción controlada, ``φ = 0.90`` (§10.3.4)."""
        return EPS_TRACCION_CONTROLADA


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


# --- Artículos equivalentes ------------------------------------------------------------
#
# El diseño de los elementos (vigas continuas, columnas con esbeltez) usa el mismo
# método para las dos normas: CIRSOC 201-2005 sigue a ACI 318-05 y lo que cambia en
# los números (β1, φ, cortante, separaciones) ya lo decide el motor. Lo que cambia en
# los textos es dónde está cada cosa: los mensajes y las verificaciones se escriben
# una vez con los artículos de ACI 318-19 y :func:`nervi.design.hormigon.citar` los
# pasa a los de CIRSOC 201-2005 con esta tabla (la prueba ``test_cirsoc_edificio``
# exige que cada artículo citado en el diseño tenga su equivalente).

#: Artículo de CIRSOC 201-2005 que corresponde a cada artículo de ACI 318-19 citado
#: por el diseño de elementos. Un valor que no empieza con un número se escribe tal
#: cual (lo que CIRSOC no tiene y Nervi aplica igual como criterio adicional).
EQUIVALENCIAS_ACI318_19: dict[str, str] = {
    # Esbeltez y estabilidad (capítulo 10, §10.10 a §10.13).
    "6.2.5.1": "10.12.2, §10.13.2",  # límites de esbeltez sin y con desplazamiento
    "6.2.5.2": "10.11.2",  # radio de giro
    "6.2.5.3": "criterio adicional de ACI 318-19 §6.2.5.3",  # M2 ≤ 1.4 M1
    "6.6.3.1.1": "10.11.1",  # inercias para el análisis con cargas mayoradas
    "6.6.4": "10.12, §10.13",
    "6.6.4.3": "10.11.4",  # pórtico desplazable si Q > 0.05
    "6.6.4.4.1": "10.11.4.2",  # índice de estabilidad Q
    "6.6.4.4.2": "10.12.3",  # carga crítica Pc
    "6.6.4.4.4": "10.12.3",  # (EI)eff
    "6.6.4.5": "10.12.3",  # magnificación sin desplazamiento
    "6.6.4.5.2": "10.12.3",
    "6.6.4.5.3": "10.12.3.1",  # Cm
    "6.6.4.5.4": "10.12.3.2",  # M2,min
    "6.6.4.6": "10.13.4",  # magnificación con desplazamiento
    "6.6.4.6.1": "10.13.3",  # M1 y M2 con δs Ms
    "6.6.4.6.2": "10.13.4.2",  # δs = 1/(1 - Q) ≤ 1.5
    "6.6.4.6.3": "10.13.7",  # vigas con los momentos magnificados de las columnas
    "6.6.4.6.4": "10.13.5",
    # Vigas: flexión, mínimos y cortante (capítulos 9, 10 y 11).
    "9": "10, §11",
    "9.3.3.1": "10.3.5",  # εt ≥ 0.004
    "9.4.3.2": "11.1.3.1",  # sección crítica a d
    "9.5.1.1": "9.1.1",  # resistencia requerida
    "9.6.1.2": "10.5.1",
    "9.6.1.3": "10.5.3",
    "9.6.3.1": "11.5.6.1",
    "9.6.3.4": "11.5.6.3",
    "9.7.6.2.2": "11.5.5",
    # Columnas.
    "10": "10",
    "10.5.1.1": "9.1.1",
    "10.6.1.1": "10.9.1",  # cuantía entre 1 % y 8 %
    "10.7.3.1": "10.9.2",  # cantidad mínima de barras
    # Materiales, φ, hipótesis y resistencias de sección.
    "19.2.2.1": "8.5.1",  # Ec
    "20.2.2.1": "10.2.4",  # acero elastoplástico
    "20.2.2.4": "11.5.2",  # fyt de cortante
    "21.2.1": "9.3.2",
    "21.2.2": "9.3.2.2",
    "22": "10, §11",
    "22.2": "10.2",
    "22.2.2.1": "10.2.3",
    "22.2.2.4": "10.2.7",
    "22.2.2.4.1": "10.2.7.1",
    "22.2.2.4.3": "10.2.7.3",
    "22.4": "10.3",
    "22.4.1": "10.3",
    "22.4.2": "10.3.6",
    "22.4.2.1": "10.3.6",
    "22.4.2.2": "10.3.6",
    "22.4.3": "10.2",
    "22.4.3.1": "9.3.2.1, §10.2",
    "22.5": "11.1",
    "22.5.1.1": "11.1.1",
    "22.5.1.2": "11.5.7.9",
    "22.5.3.1": "11.1.2",
    "22.5.5.1": "11.3.1.1",
    "22.5.5.1.1": "11.3.1.1",
    "22.5.5.1.3": "11.3.1.1",
    "22.5.8.5.3": "11.5.7.2",
    # Separación de barras.
    "25.2.1": "7.6.1",
    "25.2.2": "7.6.2",
    "25.2.3": "7.6.3",
}
