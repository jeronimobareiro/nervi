# SPDX-License-Identifier: GPL-3.0-or-later
"""Barras de acero de sección I según ANSI/AISC 360-22 (experimental, #84).

Verifica barras de perfiles I de doble simetría, laminados o soldados: tracción
(D2), compresión con pandeo flexional y torsional (E3, E4) y elementos esbeltos
(E7), flexión alrededor del eje fuerte con pandeo lateral-torsional y pandeo local
(F2 a F5), flexión alrededor del eje débil (F6), corte (G2.1 y G6) e interacción de
axil y flexión (H1.1 y H1.2). Con LRFD (``φ Rn``) o ASD (``Rn/Ω``).

El cálculo corre en Rust (``nervi_core::diseno::acero``); este módulo arma los
datos y los resultados. Se implementa el método de cada artículo y se cita; no se
transcribe la norma. Verificado contra los ejemplos de diseño de AISC (D.1, E.1C,
E.1D, F.1-1B, F.1-2B, F.1-3B, F.3B, F.5, G.1B y H.1B) con menos de 0.5 % de
diferencia (``crates/nervi-core/tests/acero_aisc360.rs``).

Unidades coherentes cualesquiera; en Nervi, N, mm y MPa (momentos en N·mm).
Convención: ``N`` positivo en tracción; ``Mx`` y ``Vx`` del eje fuerte (corte
paralelo al alma), ``My`` y ``Vy`` del eje débil (corte paralelo a las alas).

>>> import warnings
>>> warnings.simplefilter("ignore")
>>> from nervi.design import aisc360
>>> perfil = aisc360.PerfilI.desde_dimensiones(d=300, bf=150, tf=10, tw=6, soldado=True)
>>> acero = aisc360.MaterialAcero(fy=345, fu=450)
>>> barra = aisc360.DatosBarra(lcx=4000, lcy=4000, lb=4000)
>>> r = aisc360.resistencias(perfil, acero, barra)
>>> r.flexion_x.estado, r.flexion_x.articulo
('pandeo lateral-torsional', 'AISC 360-22 F2.2')
>>> v = aisc360.verificar(perfil, acero, barra, [(-150e3, 60e6, 0, 50e3, 0)])
>>> v.cumple, v.articulo
(True, 'AISC 360-22 H1.1 (H1-1a)')
"""

from __future__ import annotations

import warnings
from collections.abc import Sequence
from dataclasses import astuple, dataclass
from typing import Literal

import numpy as np
import numpy.typing as npt

from .. import _core
from .combinaciones import ModuloExperimentalWarning

#: Identificador de la norma en :mod:`nervi.normas`.
NORMA = "AISC 360-22"
#: Módulo de elasticidad del acero por defecto, MPa.
E_ACERO = 200_000.0
#: Módulo de corte del acero por defecto, MPa.
G_ACERO = 77_200.0

Metodo = Literal["LRFD", "ASD"]

#: Verificación que gobierna, por el código que devuelve el motor.
_GOBIERNA = ("H1-1a", "H1-1b", "corte del alma", "corte de las alas")


def _avisar() -> None:
    warnings.warn(
        "nervi.design.aisc360 es experimental y no fue revisado por un ingeniero estructural",
        ModuloExperimentalWarning,
        stacklevel=3,
    )


@dataclass(frozen=True)
class PerfilI:
    """Perfil I de doble simetría con las propiedades que usa la verificación.

    ``h`` es la altura del alma para la esbeltez y el corte: entre alas menos los
    acuerdos en laminados (``d - 2k``), entre alas en soldados. ``ho = d - tf``.
    Se pueden cargar las de un catálogo o calcular con :meth:`desde_dimensiones`.
    """

    d: float
    bf: float
    tf: float
    tw: float
    h: float
    ho: float
    a: float
    ix: float
    iy: float
    sx: float
    sy: float
    zx: float
    zy: float
    rx: float
    ry: float
    j: float
    cw: float
    rts: float
    soldado: bool = False

    @classmethod
    def desde_dimensiones(
        cls, d: float, bf: float, tf: float, tw: float, r: float = 0.0, *, soldado: bool = False
    ) -> PerfilI:
        """Propiedades a partir de las dimensiones, con fórmulas cerradas.

        ``r`` es el radio del acuerdo entre alma y alas de un laminado (0 en
        soldados). ``J`` sale de la fórmula de AISC Design Guide 9 y ``Cw = Iy ho²/4``.
        """
        dims = np.array([d, bf, tf, tw, r], dtype=np.float64)
        v = _core.acero_perfil_i(_core.VERSION_CONTRATO_DISENO, dims, soldado)
        x = [float(e) for e in v]
        return cls(
            d=x[0],
            bf=x[1],
            tf=x[2],
            tw=x[3],
            h=x[4],
            ho=x[5],
            a=x[6],
            ix=x[7],
            iy=x[8],
            sx=x[9],
            sy=x[10],
            zx=x[11],
            zy=x[12],
            rx=x[13],
            ry=x[14],
            j=x[15],
            cw=x[16],
            rts=x[17],
            soldado=soldado,
        )

    def vector(self) -> npt.NDArray[np.float64]:
        """Las 18 propiedades en el orden del contrato de datos."""
        return np.array(astuple(self)[:-1], dtype=np.float64)


@dataclass(frozen=True)
class MaterialAcero:
    """Acero: ``fy`` y ``fu`` mínimos especificados; ``e`` y ``g`` en las mismas unidades."""

    fy: float
    fu: float
    e: float = E_ACERO
    g: float = G_ACERO

    def vector(self) -> npt.NDArray[np.float64]:
        return np.array([self.fy, self.fu, self.e, self.g], dtype=np.float64)


@dataclass(frozen=True)
class DatosBarra:
    """Longitudes y factores de una barra.

    ``lcx`` y ``lcy`` son las longitudes efectivas de pandeo (``K L``) alrededor de
    los ejes fuerte y débil; ``lcz`` la de pandeo torsional (por defecto ``lcy``);
    ``lb`` la longitud sin arriostrar del ala comprimida (por defecto ``lcy``); ``cb``
    el factor de momento uniforme equivalente (F1); ``an`` el área neta (por defecto
    la bruta) y ``u`` el factor de retraso de corte (tabla D3.1).
    """

    lcx: float
    lcy: float
    lcz: float | None = None
    lb: float | None = None
    cb: float = 1.0
    an: float | None = None
    u: float = 1.0

    def vector(self, perfil: PerfilI) -> npt.NDArray[np.float64]:
        lcz = self.lcy if self.lcz is None else self.lcz
        lb = self.lcy if self.lb is None else self.lb
        an = perfil.a if self.an is None else self.an
        return np.array([self.lcx, self.lcy, lcz, lb, self.cb, an, self.u], dtype=np.float64)


@dataclass(frozen=True)
class Resistencia:
    """Una resistencia: nominal, disponible (``φ Rn`` o ``Rn/Ω``), estado límite y artículo."""

    nominal: float
    disponible: float
    estado: str
    articulo: str


@dataclass(frozen=True)
class Elemento:
    """Esbeltez de un elemento de la sección (B4.1): ``λ``, ``λp``, ``λr`` y su clase."""

    esbeltez: float
    limite_compacto: float
    limite_esbelto: float
    clase: str


@dataclass(frozen=True)
class Resistencias:
    """Resistencias disponibles de una barra y los datos intermedios del cálculo."""

    metodo: str
    traccion: Resistencia
    compresion: Resistencia
    flexion_x: Resistencia
    flexion_y: Resistencia
    corte_alma: Resistencia
    corte_alas: Resistencia
    #: Tensión crítica elástica menor (E3-4 o E4-2).
    fe: float
    #: Tensión de pandeo (E3-2 o E3-3).
    fn: float
    #: Área efectiva (E7).
    ae: float
    #: Longitudes límite del pandeo lateral-torsional.
    lp: float
    lr: float
    cv1: float
    ala_compresion: Elemento
    alma_compresion: Elemento
    ala_flexion: Elemento
    alma_flexion: Elemento
    kc: float


@dataclass(frozen=True)
class Verificacion:
    """La sección más exigida de una barra."""

    #: Mayor relación demanda / capacidad (≤ 1 cumple).
    razon: float
    #: Fila de las solicitaciones que gobierna (``-1`` si no había).
    fila: int
    #: ``"H1-1a"``, ``"H1-1b"``, ``"corte del alma"`` o ``"corte de las alas"``.
    gobierna: str
    #: Artículo de la verificación que gobierna.
    articulo: str
    razon_h1: float
    razon_corte_alma: float
    razon_corte_alas: float
    traccion: bool

    @property
    def cumple(self) -> bool:
        return self.razon <= 1.0


def _metodo(metodo: str) -> str:
    if metodo not in ("LRFD", "ASD"):
        raise ValueError(f"método {metodo!r} desconocido; válidos: 'LRFD' y 'ASD'")
    return metodo


def _resistencia(d: dict) -> Resistencia:
    return Resistencia(
        float(d["nominal"]), float(d["disponible"]), str(d["estado"]), str(d["articulo"])
    )


def _elemento(t: tuple) -> Elemento:
    return Elemento(float(t[0]), float(t[1]), float(t[2]), str(t[3]))


def resistencias(
    perfil: PerfilI, material: MaterialAcero, datos: DatosBarra, metodo: Metodo = "LRFD"
) -> Resistencias:
    """Resistencias disponibles de la barra con su estado límite y artículo."""
    _avisar()
    d = _core.acero_resistencias(
        _core.VERSION_CONTRATO_DISENO,
        perfil.vector(),
        perfil.soldado,
        material.vector(),
        datos.vector(perfil),
        _metodo(metodo),
    )
    c = d["clasificacion"]
    return Resistencias(
        metodo=metodo,
        traccion=_resistencia(d["traccion"]),
        compresion=_resistencia(d["compresion"]),
        flexion_x=_resistencia(d["flexion_x"]),
        flexion_y=_resistencia(d["flexion_y"]),
        corte_alma=_resistencia(d["corte_alma"]),
        corte_alas=_resistencia(d["corte_alas"]),
        fe=float(d["fe"]),
        fn=float(d["fn"]),
        ae=float(d["ae"]),
        lp=float(d["lp"]),
        lr=float(d["lr"]),
        cv1=float(d["cv1"]),
        ala_compresion=_elemento(c["ala_compresion"]),
        alma_compresion=_elemento(c["alma_compresion"]),
        ala_flexion=_elemento(c["ala_flexion"]),
        alma_flexion=_elemento(c["alma_flexion"]),
        kc=float(c["kc"]),
    )


def _filas(s: npt.ArrayLike) -> npt.NDArray[np.float64]:
    a = np.asarray(s, dtype=np.float64)
    if a.ndim == 1 and a.size == 5:
        a = a.reshape(1, 5)
    if a.ndim != 2 or a.shape[1] != 5:
        raise ValueError(
            f"las solicitaciones tienen que ser filas (N, Mx, My, Vx, Vy); forma {a.shape}"
        )
    return a


def verificar_barras(
    barras: Sequence[tuple[PerfilI, MaterialAcero, DatosBarra]],
    solicitaciones: Sequence[npt.ArrayLike],
    metodo: Metodo = "LRFD",
) -> list[Verificacion]:
    """Verifica muchas barras de una vez (el cálculo recorre todo en Rust).

    ``solicitaciones[i]`` son las filas ``(N, Mx, My, Vx, Vy)`` de la barra ``i``
    (por ejemplo, todas las estaciones de todas las combinaciones). Devuelve, por
    barra, la fila más exigida.
    """
    _avisar()
    if len(barras) != len(solicitaciones):
        raise ValueError(
            f"hay {len(barras)} barras y {len(solicitaciones)} grupos de solicitaciones"
        )
    n = len(barras)
    grupos = [_filas(s) for s in solicitaciones]
    inicio = np.zeros(n + 1, dtype=np.int64)
    inicio[1:] = np.cumsum([g.shape[0] for g in grupos])
    filas = np.concatenate(grupos) if grupos else np.zeros((0, 5))
    perfiles = np.array([p.vector() for p, _, _ in barras]).reshape(n, 18)
    d = _core.acero_verificar_barras(
        _core.VERSION_CONTRATO_DISENO,
        perfiles,
        np.array([p.soldado for p, _, _ in barras], dtype=bool),
        np.array([m.vector() for _, m, _ in barras]).reshape(n, 4),
        np.array([b.vector(p) for p, _, b in barras]).reshape(n, 7),
        np.ascontiguousarray(filas),
        inicio,
        _metodo(metodo),
    )
    salida = []
    for i in range(n):
        g = int(d["gobierna"][i])
        traccion = bool(d["traccion"][i])
        if g < 0:
            gobierna, articulo = "", ""
        else:
            gobierna = _GOBIERNA[g]
            if g < 2:
                art = "H1.2" if traccion else "H1.1"
                articulo = f"{NORMA} {art} ({gobierna})"
            else:
                articulo = f"{NORMA} {'G2.1' if g == 2 else 'G6'}"
        salida.append(
            Verificacion(
                razon=float(d["razon"][i]),
                fila=int(d["fila"][i]),
                gobierna=gobierna,
                articulo=articulo,
                razon_h1=float(d["razon_h1"][i]),
                razon_corte_alma=float(d["razon_corte_alma"][i]),
                razon_corte_alas=float(d["razon_corte_alas"][i]),
                traccion=traccion,
            )
        )
    return salida


def verificar(
    perfil: PerfilI,
    material: MaterialAcero,
    datos: DatosBarra,
    solicitaciones: npt.ArrayLike,
    metodo: Metodo = "LRFD",
) -> Verificacion:
    """Verifica una barra con sus filas ``(N, Mx, My, Vx, Vy)``; devuelve la más exigida."""
    return verificar_barras([(perfil, material, datos)], [solicitaciones], metodo)[0]


__all__ = [
    "E_ACERO",
    "G_ACERO",
    "NORMA",
    "DatosBarra",
    "Elemento",
    "MaterialAcero",
    "PerfilI",
    "Resistencia",
    "Resistencias",
    "Verificacion",
    "resistencias",
    "verificar",
    "verificar_barras",
]
