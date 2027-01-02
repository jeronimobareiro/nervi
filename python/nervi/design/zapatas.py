# SPDX-License-Identifier: GPL-3.0-or-later
"""Zapatas aisladas: suelo y hormigón armado según la norma de los materiales.

**Experimental**: falta la revisión de un ingeniero estructural.

El cálculo está en el motor (``nervi_core::diseno::fundacion``); este módulo da la
API pública y los datos. Con :class:`nervi.design.aci318.Materiales` se calcula con
ACI 318-19 (capítulo 13) y con :class:`nervi.design.cirsoc201.Materiales` con
CIRSOC 201-2005 (capítulo 15), con el mismo método:

- **Suelo** con las combinaciones de servicio: base rígida sobre un suelo que no
  toma tracciones, con la excentricidad en las dos direcciones y el despegue,
  contra la tensión admisible, sumando el peso de la base y del relleno.
- **Hormigón** con las mayoradas y la presión neta: flexión en las caras de la
  columna con la armadura mínima y la separación máxima de la norma (y la banda
  central del lado corto), cortante en una dirección a ``d`` de las caras,
  punzonado con transferencia de momento y anclaje recto o con gancho.

Las cargas son las **reacciones del análisis** en el pie de la columna, en ejes
globales con Z hacia arriba: filas ``(Rx, Ry, Rz, Mx, My)`` en kN y kN·m, la
fuerza que el apoyo ejerce sobre la estructura (``docs/convenciones.md``).

>>> from nervi.design import aci318, zapatas
>>> suelo = zapatas.Suelo(q_adm=200.0)
>>> r = zapatas.dimensionar(0.4, 0.4, aci318.Materiales(fc=25.0), suelo,
...                         servicio=[(0, 0, 1000.0, 0, 0)], mayoradas=[(0, 0, 1400.0, 0, 0)])
>>> r.cumple, r.zapata.bx, r.zapata.h
(True, 2.35, 0.55)
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any, Literal

import numpy as np

from .. import _core
from .aci318.materiales import Materiales, avisar

Direccion = Literal["x", "y"]
TipoAnclaje = Literal["recto", "gancho", "insuficiente"]

#: Diámetros de barra que se prueban por defecto, mm.
DIAMETROS: tuple[float, ...] = (10.0, 12.0, 16.0, 20.0, 25.0)


@dataclass(frozen=True)
class Suelo:
    """Datos del suelo y del armado.

    ``q_adm`` es la tensión admisible con las combinaciones de servicio (kPa).
    ``gamma_hormigon`` (kN/m³) y ``q_sobre`` (kPa, relleno y contrapiso sobre la
    base) suman el peso permanente en servicio. ``recubrimiento`` es el libre de
    las barras inferiores y en los bordes (mm). ``separacion_practica`` (mm) es la
    separación entre barras que se prefiere en obra: solo si ningún diámetro la
    respeta se baja a la mínima de la norma. ``sin_tamano`` desprecia el efecto de
    tamaño en el cortante de la base donde la norma lo permite (ACI 318-19
    §13.2.6.2; CIRSOC 201-2005 no lo tiene).
    """

    q_adm: float
    gamma_hormigon: float = 24.0
    q_sobre: float = 0.0
    recubrimiento: float = 50.0
    d_agregado: float = 19.0
    separacion_practica: float = 100.0
    sin_tamano: bool = False

    def _tupla(self) -> tuple[float, float, float, float, float, float, bool]:
        return (
            self.q_adm,
            self.gamma_hormigon,
            self.q_sobre,
            self.recubrimiento,
            self.d_agregado,
            self.separacion_practica,
            self.sin_tamano,
        )


@dataclass(frozen=True)
class Zapata:
    """Zapata aislada rectangular, m: lados ``bx`` (sobre X) y ``by``, altura ``h``,
    columna ``cx`` x ``cy`` con su centro en ``(x_col, y_col)`` desde el centro de
    la base."""

    bx: float
    by: float
    h: float
    cx: float
    cy: float
    x_col: float = 0.0
    y_col: float = 0.0


@dataclass(frozen=True)
class Anclaje:
    """Anclaje desde la cara de la columna, mm."""

    tipo: TipoAnclaje
    disponible: float
    ld: float
    ldh: float


@dataclass(frozen=True)
class Banda:
    """Banda central de la armadura del lado corto: ``gamma_s = 2/(beta + 1)``, ancho y
    separaciones en mm."""

    gamma_s: float
    ancho: float
    n_banda: int
    s_banda: float
    s_fuera: float


@dataclass(frozen=True)
class Armadura:
    """Armadura de flexión de una dirección: ``n`` barras de ``diametro`` (mm) a
    ``separacion`` (mm), áreas en mm², ``d`` en mm y momentos en kN·m."""

    direccion: Direccion
    inferior: bool
    diametro: float
    n: int
    separacion: float
    area: float
    as_req: float
    as_min: float
    d: float
    mu: float
    phi_mn: float
    anclaje: Anclaje
    banda: Banda | None


@dataclass(frozen=True)
class VerificacionSuelo:
    """Tensiones de contacto de una combinación de servicio: ``n`` en kN,
    excentricidades en m, tensiones en kPa y fracción de la base que apoya."""

    combinacion: int
    n: float
    ex: float
    ey: float
    q_max: float
    q_min: float
    fraccion: float


@dataclass(frozen=True)
class Cortante:
    """Cortante en una dirección a ``d`` de las caras, kN."""

    vu: float
    phi_vc: float
    combinacion: int


@dataclass(frozen=True)
class Punzonado:
    """Punzonado: ``vu`` en kN, tensiones en MPa, ``b0`` y ``d`` en mm."""

    vu: float
    vu_max: float
    phi_vc: float
    b0: float
    d: float
    alfa_s: float
    combinacion: int


@dataclass(frozen=True)
class Falla:
    """Lo que no cumple: ``tipo`` (``suelo``, ``contacto_servicio``,
    ``contacto_mayorada``, ``altura_util``, ``punzonado``, ``cortante``,
    ``flexion`` o ``anclaje``), el detalle (la dirección o el motivo) y la
    combinación cuando corresponde."""

    tipo: str
    detalle: str
    combinacion: int


@dataclass(frozen=True)
class DisenoZapata:
    """Resultado del diseño de una zapata aislada."""

    norma: str
    zapata: Zapata
    suelo: tuple[VerificacionSuelo, ...]
    razon_suelo: float
    armadura_x: Armadura | None
    armadura_y: Armadura | None
    cortante_x: Cortante | None
    cortante_y: Cortante | None
    punzonado: Punzonado | None
    fallas: tuple[Falla, ...] = field(default=())

    @property
    def cumple(self) -> bool:
        """Si la zapata cumple todas las verificaciones."""
        return not self.fallas


def _reacciones(nombre: str, filas: Sequence[Sequence[float]] | np.ndarray) -> np.ndarray:
    a = np.ascontiguousarray(np.asarray(filas, dtype=float).reshape(-1, 5))
    if not np.all(np.isfinite(a)):
        raise ValueError(f"las reacciones {nombre} tienen valores no finitos")
    return a


def _armadura(d: Mapping[str, Any] | None) -> Armadura | None:
    """Armadura del diccionario del motor (contrato del diseño)."""
    if d is None:
        return None
    tipo, disponible, ld, ldh = d["anclaje"]
    banda = d["banda"]
    return Armadura(
        direccion="x" if d["direccion"] == "x" else "y",
        inferior=bool(d["inferior"]),
        diametro=float(d["diametro"]),
        n=int(d["n"]),
        separacion=float(d["separacion"]),
        area=float(d["area"]),
        as_req=float(d["as_req"]),
        as_min=float(d["as_min"]),
        d=float(d["d"]),
        mu=float(d["mu"]),
        phi_mn=float(d["phi_mn"]),
        anclaje=Anclaje(tipo, float(disponible), float(ld), float(ldh)),
        banda=None if banda is None else Banda(*banda),
    )


def _resultado(norma: str, r: Mapping[str, Any]) -> DisenoZapata:
    """Resultado del diccionario del motor (contrato del diseño)."""
    cx = r["cortante_x"]
    cy = r["cortante_y"]
    p = r["punzonado"]
    return DisenoZapata(
        norma=norma,
        zapata=Zapata(*r["zapata"]),
        suelo=tuple(VerificacionSuelo(*s) for s in r["suelo"]),
        razon_suelo=float(r["razon_suelo"]),
        armadura_x=_armadura(r["armadura_x"]),
        armadura_y=_armadura(r["armadura_y"]),
        cortante_x=None if cx is None else Cortante(*cx),
        cortante_y=None if cy is None else Cortante(*cy),
        punzonado=None if p is None else Punzonado(*p),
        fallas=tuple(Falla(*f) for f in r["fallas"]),
    )


def disenar(
    zapata: Zapata,
    materiales: Materiales,
    suelo: Suelo,
    servicio: Sequence[Sequence[float]] | np.ndarray,
    mayoradas: Sequence[Sequence[float]] | np.ndarray,
    *,
    diametros: Sequence[float] = DIAMETROS,
) -> DisenoZapata:
    """Verifica el suelo y arma la zapata ``zapata`` con las reacciones de servicio
    y mayoradas, filas ``(Rx, Ry, Rz, Mx, My)``."""
    avisar()
    z = zapata
    r = _core.zapata_disenar(
        _core.VERSION_CONTRATO_DISENO,
        (z.bx, z.by, z.h, z.cx, z.cy, z.x_col, z.y_col),
        materiales.fc,
        materiales.fy,
        materiales.lam,
        suelo._tupla(),
        [float(d) for d in diametros],
        _reacciones("de servicio", servicio),
        _reacciones("mayoradas", mayoradas),
        norma=materiales.NORMA,
    )
    return _resultado(materiales.NORMA, r)


def dimensionar(
    cx: float,
    cy: float,
    materiales: Materiales,
    suelo: Suelo,
    servicio: Sequence[Sequence[float]] | np.ndarray,
    mayoradas: Sequence[Sequence[float]] | np.ndarray,
    *,
    relacion: float = 1.0,
    paso: float = 0.05,
    h_min: float = 0.30,
    diametros: Sequence[float] = DIAMETROS,
) -> DisenoZapata:
    """Zapata centrada bajo una columna ``cx`` x ``cy`` (m): la menor base con
    ``by/bx = relacion`` y medidas múltiplo de ``paso`` (m) que verifica el suelo y,
    con ella, la menor altura desde ``h_min`` que cumple el hormigón. Si las
    barras no anclan ni con gancho, se agranda la base."""
    avisar()
    r = _core.zapata_dimensionar(
        _core.VERSION_CONTRATO_DISENO,
        cx,
        cy,
        materiales.fc,
        materiales.fy,
        materiales.lam,
        suelo._tupla(),
        [float(d) for d in diametros],
        relacion,
        paso,
        h_min,
        _reacciones("de servicio", servicio),
        _reacciones("mayoradas", mayoradas),
        norma=materiales.NORMA,
    )
    return _resultado(materiales.NORMA, r)
