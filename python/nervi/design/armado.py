# SPDX-License-Identifier: GPL-3.0-or-later
"""Armado de vigas barra por barra: proponer, verificar y optimizar (Idea 12,
experimental).

El dimensionamiento del edificio (:func:`nervi.design.edificio.disenar_vigas`) elige
una disposición de barras por sección de diseño. El **editor de armados** trabaja con
el armado completo de una viga: cada barra con su cara, cantidad, diámetro, de dónde
a dónde va, capa y extremos (recto o gancho), y los estribos por zonas, en el formato
de :mod:`nervi.formato.armados`. Este módulo:

- arma los datos de una viga física para editarla (:func:`viga_armable`): su
  envolvente de momentos y cortantes sobre el eje, sus apoyos y sus caras;
- **propone** un armado a partir del diseño automático (:func:`proponer_armado`);
- **verifica** un armado contra la envolvente, estación por estación
  (:func:`verificar_armado`), con la capacidad a lo largo de la viga: flexión por
  compatibilidad de deformaciones con todas las capas, cortante, armadura mínima,
  separaciones, fisuración y anclaje de cada barra desde sus extremos;
- busca el armado de **menos acero** que sigue cumpliendo (:func:`optimizar_armado`).

El cálculo que recorre estaciones va en Rust (``nervi_core::diseno::armado``). Aquí
quedan los datos, los largos de anclaje de cada diámetro (``aci318.detalle``, uno por
diámetro) y la presentación.

Abscisas en m sobre el eje de la viga desde ``p1``; secciones y diámetros en mm;
momentos en kN·m y cortantes en kN.
"""

from __future__ import annotations

import copy
import math
from collections.abc import Sequence
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any

import numpy as np

from .. import _core
from ..formato import armados as _formato_armados
from ..formato import diseno as _formato_diseno
from ..reparto import A_METROS
from .aci318 import detalle
from .aci318.materiales import DIAMETROS_COMERCIALES, Materiales, area_barra, avisar
from .estabilidad import DemandasVigas
from .proyecto import Verificacion, norma_hormigon

if TYPE_CHECKING:
    from ..fisico import ModeloFisico
    from ..idealizacion import ModeloCalculo
    from ..modelo3d import Resultados3D
    from .edificio import DisenoVigaFisica

#: `εt` mínimo de las secciones de una viga (ACI 318-19 §9.3.3.1).
EPS_T_MIN = 0.004
#: Paso con que se acortan las barras al optimizar, m.
PASO_LARGO = 0.05
#: Diámetro de las barras de montaje que propone :func:`proponer_armado`, mm.
DIAMETRO_MONTAJE = 10
#: Cara de cada tipo de barra y la cantidad mínima que admite la optimización.
CARA = {t: (0 if t in _formato_armados.INFERIORES else 1) for t in _formato_armados.TIPOS}
CANTIDAD_MINIMA = {
    "positiva": 2,
    "negativa": 2,
    "montaje": 2,
    "refuerzo_inferior": 1,
    "refuerzo_superior": 1,
}
#: Tipos de barra que la optimización puede acortar (por un extremo recto): las
#: positivas entran a los apoyos (§9.7.3.8) y el montaje sostiene los estribos.
ACORTABLES = ("negativa", "refuerzo_inferior", "refuerzo_superior")
#: Nombre de cada tipo en la interfaz.
NOMBRES_TIPO = {
    "positiva": "Positiva",
    "negativa": "Negativa",
    "montaje": "Montaje",
    "refuerzo_inferior": "Refuerzo +",
    "refuerzo_superior": "Refuerzo −",  # noqa: RUF001 (signo menos tipográfico)
}


@dataclass(frozen=True)
class Apoyo:
    """Un nudo de la viga: su abscisa (m), la mitad del ancho del apoyo a cada lado
    (m; 0 si no es columna ni muro) y su nombre."""

    s: float
    brazo_antes: float
    brazo_despues: float
    nombre: str


@dataclass
class VigaArmable:
    """Lo que hace falta para editar el armado de una viga física."""

    id: int
    nombre: str
    piso: str
    #: Sección (mm), hormigón y acero (MPa).
    b: float
    h: float
    fc: float
    fy: float
    fyt: float
    recubrimiento: float
    d_estribo: float
    d_agregado: float
    seccion_critica_a_d: bool
    #: Largo del eje, m, y nudos en orden (extremos, columnas, muros, vigas).
    largo: float
    apoyos: list[Apoyo]
    #: Envolvente en las estaciones (m sobre el eje, ordenadas) y la combinación que
    #: da cada valor.
    s: np.ndarray
    Mz_max: np.ndarray
    Mz_min: np.ndarray
    Vy_max: np.ndarray
    Vy_min: np.ndarray
    comb_Mz_max: np.ndarray
    comb_Mz_min: np.ndarray
    comb_Vy: np.ndarray
    norma: str = "ACI 318-19"

    @property
    def caras(self) -> list[tuple[float, bool]]:
        """Caras de columnas y muros: abscisa y si el tramo sigue hacia ``+s``."""
        salida: list[tuple[float, bool]] = []
        for a in self.apoyos:
            if a.brazo_antes > 0:
                salida.append((a.s - a.brazo_antes, False))
            if a.brazo_despues > 0:
                salida.append((a.s + a.brazo_despues, True))
        return salida

    @property
    def materiales(self) -> Materiales:
        return Materiales(fc=self.fc, fy=self.fy, fyt=self.fyt)

    @property
    def vu(self) -> np.ndarray:
        return np.maximum(np.abs(self.Vy_max), np.abs(self.Vy_min))


def viga_armable(
    mc: ModeloCalculo,
    resultados: Resultados3D,
    mf: ModeloFisico,
    id: int,
    diseno: dict | None = None,
    demandas: DemandasVigas | None = None,
) -> VigaArmable:
    """Datos de la viga física ``id`` para editar su armado. ``resultados`` tiene que
    tener la envolvente (``mc.resolver(..., envolvente=True)``). ``demandas`` es la
    del diseño (con ``δs`` en los pisos desplazables); sin ella se calcula. Lanza ``ValueError``
    si la viga no se puede armar (no es de hormigón rectangular o apoya en un muro en
    todo su largo)."""
    diseno = diseno if diseno is not None else _formato_diseno.nuevo()
    norma = norma_hormigon(diseno)
    if norma.id != "ACI 318-19":
        # Los anclajes (§25.4) y su verificación son los de ACI 318-19; los de
        # CIRSOC 201-2005 §12 todavía no están.
        raise ValueError(f"el armado barra por barra todavía no está con {norma.id}")
    if not resultados.tiene_envolvente:
        raise ValueError("falta la envolvente de las combinaciones: dimensioná primero")
    v = mf.elemento("vigas", id)
    sec = mf.elemento("secciones", v["seccion"])
    mat = mf.elemento("materiales", v["material"])
    if sec["forma"] != "rectangular" or mat["tipo"] != "hormigon":
        raise ValueError("solo se arman vigas rectangulares de hormigón armado")
    barras = mc.barras_de("vigas", id)
    if not barras:
        raise ValueError("la viga apoya sobre un muro en todo su largo: no se arma como viga")
    fl = A_METROS[mf.longitud]
    if demandas is None:
        demandas = DemandasVigas(mc, resultados)
    env = demandas.envolvente_barras(barras)
    b_est = env["barra"]
    origen = [mc.origenes[k] for k in barras]
    inicio = {k: (o.s0 + o.brazo_i) for k, o in zip(barras, origen, strict=True)}
    s = (env["x"] + np.array([inicio[int(k)] for k in b_est])) * fl
    # Ordenadas por abscisa (las barras vienen en el orden del eje: ya lo están).
    vmax, vmin = np.asarray(env["Vy_max"], float), np.asarray(env["Vy_min"], float)
    comb_v = np.where(np.abs(vmax) >= np.abs(vmin), env["Vy_max_comb"], env["Vy_min_comb"])
    nombres = _nombres_apoyos(mf, v, [o.s0 for o in origen] + [origen[-1].s1])
    apoyos = []
    for k in range(len(origen) + 1):
        antes = origen[k - 1].brazo_j * fl if k > 0 else 0.0
        despues = origen[k].brazo_i * fl if k < len(origen) else 0.0
        sk = (origen[k].s0 if k < len(origen) else origen[-1].s1) * fl
        apoyos.append(Apoyo(sk, antes, despues, nombres[k]))
    c = diseno["criterios"]
    acero = diseno["acero"]
    pisos = {p["id"]: p["nombre"] for p in mf.lista("pisos")}
    return VigaArmable(
        id=id,
        nombre=v.get("nombre") or f"V{id}",
        piso=pisos.get(v["piso"], ""),
        b=float(sec["b"]),
        h=float(sec["h"]),
        fc=float(mat["fc"]),
        fy=float(acero["fy"]),
        fyt=float(acero.get("fyt") or acero["fy"]),
        recubrimiento=float(c["recubrimiento"]),
        d_estribo=float(c["d_estribo"]),
        d_agregado=float(c["d_agregado"]),
        seccion_critica_a_d=bool(c["seccion_critica_a_d"]),
        largo=mf.largo_viga(id) * fl,
        apoyos=apoyos,
        s=s,
        Mz_max=np.asarray(env["Mz_max"], float) * fl,
        Mz_min=np.asarray(env["Mz_min"], float) * fl,
        Vy_max=vmax,
        Vy_min=vmin,
        comb_Mz_max=np.asarray(env["Mz_max_comb"]),
        comb_Mz_min=np.asarray(env["Mz_min_comb"]),
        comb_Vy=np.asarray(comb_v),
        norma=norma.id,
    )


def _nombres_apoyos(mf: ModeloFisico, viga: dict, abscisas: list[float]) -> list[str]:
    """Nombre del elemento que hay en cada nudo de la viga: la columna o el muro que
    llega al piso de la viga en ese punto, u otra viga; si no hay, un número."""
    p1, p2 = np.asarray(viga["p1"], float), np.asarray(viga["p2"], float)
    largo = float(np.hypot(*(p2 - p1)))
    u = (p2 - p1) / largo if largo > 0 else np.zeros(2)
    tol = 1e-6 * max(largo, 1.0)
    nombres = []
    for k, sk in enumerate(abscisas):
        p = p1 + u * sk
        nombre = ""
        for c in mf.lista("columnas"):
            if c["hasta"] == viga["piso"] and float(np.hypot(*(np.asarray(c["punto"]) - p))) < tol:
                nombre = c.get("nombre") or f"C{c['id']}"
                break
        if not nombre:
            for m in mf.lista("muros"):
                if m["hasta"] != viga["piso"]:
                    continue
                a, b = np.asarray(m["p1"], float), np.asarray(m["p2"], float)
                ab = b - a
                t = float(np.clip(np.dot(p - a, ab) / max(float(np.dot(ab, ab)), 1e-30), 0, 1))
                if float(np.hypot(*(a + t * ab - p))) < tol:
                    nombre = m.get("nombre") or f"M{m['id']}"
                    break
        nombres.append(nombre or f"N{k + 1}")
    return nombres


# --- Anclajes -----------------------------------------------------------------------


def anclajes(viga: VigaArmable, diametros: Sequence[float]) -> np.ndarray:
    """Largos de anclaje (m) de cada diámetro: recto de una barra inferior, recto de
    una superior y con gancho normal de 90°. Recto con la expresión simplificada de
    ACI 318-19 §25.4.2.3 en las condiciones favorables (separación libre y
    recubrimiento de al menos ``db`` y estribos mínimos, que el armado verifica aparte
    con §25.2.1 y §9.6.3); ``ψt = 1.3`` en las superiores si quedan más de 300 mm de
    hormigón debajo (§25.4.2.5). Gancho según §25.4.3.1, sin confinamiento (lado
    seguro)."""
    mat = viga.materiales
    filas = []
    for db in sorted({float(d) for d in diametros}):
        inf = detalle.longitud_desarrollo_simplificada(db, mat, condiciones_favorables=True)
        sup = detalle.longitud_desarrollo_simplificada(
            db,
            mat,
            condiciones_favorables=True,
            superior=viga.h - viga.recubrimiento - viga.d_estribo - db > 300.0,
        )
        gancho = detalle.gancho_normal(db, mat, angulo=90)
        filas.append([db, inf.ld / 1e3, sup.ld / 1e3, gancho.ldh / 1e3])
    return np.array(filas, dtype=float).reshape(-1, 4)


def extra_gancho(barra: dict) -> float:
    """Largo de más de una barra por sus ganchos de 90°, m: la prolongación de
    ``12 db`` de cada uno (§25.3.1)."""
    return sum(12.0 * barra["diametro"] / 1e3 for e in barra["extremos"] if e == "gancho")


# --- Verificación -------------------------------------------------------------------


@dataclass
class ResultadoArmado:
    """El armado verificado: capacidad en cada estación y verificaciones."""

    #: Capacidad en cada estación de :attr:`VigaArmable.s`: ``φMn`` positivo y
    #: negativo (kN·m, el negativo como valor absoluto), ``φVn`` (kN), áreas
    #: traccionadas (mm²), alturas útiles (mm), ejes neutros (mm), ``εt``.
    phi_mn_pos: np.ndarray
    phi_mn_neg: np.ndarray
    phi_vn: np.ndarray
    as_inf: np.ndarray
    as_sup: np.ndarray
    d_inf: np.ndarray
    d_sup: np.ndarray
    c_pos: np.ndarray
    c_neg: np.ndarray
    eps_t_pos: np.ndarray
    eps_t_neg: np.ndarray
    verificaciones: list[Verificacion]
    #: Dónde está cada verificación (m sobre el eje), con el mismo orden.
    abscisas: list[float]
    peso_barras: float
    peso_estribos: float
    volumen: float = 0.0
    mensajes: list[str] = field(default_factory=list)

    @property
    def peso(self) -> float:
        return self.peso_barras + self.peso_estribos

    @property
    def cumple(self) -> bool:
        return all(v.cumple for v in self.verificaciones)

    @property
    def relacion(self) -> float | None:
        return max((v.relacion for v in self.verificaciones), default=None)

    @property
    def estado(self) -> str:
        return "cumple" if self.cumple else "no cumple"


#: Nombre, unidad y artículo de cada verificación que da el motor.
_VERIFICACIONES: tuple[tuple[str, str, str, str], ...] = (
    ("flexion_negativa", "Flexión negativa", "kN·m", "ACI 318-19 §9.5.1.1, §22.2"),
    ("flexion_positiva", "Flexión positiva", "kN·m", "ACI 318-19 §9.5.1.1, §22.2"),
    ("cortante", "Cortante", "kN", "ACI 318-19 §9.5.1.1, §22.5"),
    ("seccion_cortante", "Límite de la sección a cortante", "kN", "ACI 318-19 §22.5.1.2"),
    ("estribos_minimos", "Estribos mínimos", "mm²/mm", "ACI 318-19 §9.6.3.1, §9.6.3.4"),
    ("separacion_estribos", "Separación de estribos", "mm", "ACI 318-19 §9.7.6.2.2"),
    ("eps_t_negativa", "εt ≥ 0,004 negativa", "", "ACI 318-19 §9.3.3.1"),
    ("eps_t_positiva", "εt ≥ 0,004 positiva", "", "ACI 318-19 §9.3.3.1"),
    ("minima_negativa", "Armadura mínima negativa", "mm²", "ACI 318-19 §9.6.1.2, §9.6.1.3"),
    ("minima_positiva", "Armadura mínima positiva", "mm²", "ACI 318-19 §9.6.1.2, §9.6.1.3"),
    ("separacion_libre", "Separación libre entre barras", "mm", "ACI 318-19 §25.2.1"),
    ("fisuracion", "Fisuración (separación de barras)", "mm", "ACI 318-19 §24.3.2"),
    ("anclaje", "Anclaje de las barras", "kN·m", "ACI 318-19 §9.7.1.1, §25.4"),
)


def _arreglos(armado: dict) -> tuple[np.ndarray, np.ndarray, list[float], np.ndarray, list[int]]:
    barras = armado["barras"]
    enteros = np.array(
        [
            [
                CARA[b["tipo"]],
                b["cantidad"],
                b["capa"],
                int(b["extremos"][0] == "gancho"),
                int(b["extremos"][1] == "gancho"),
                min(CANTIDAD_MINIMA[b["tipo"]], b["cantidad"]),
                int(b["tipo"] in ACORTABLES and b["extremos"][0] == "recto"),
                int(b["tipo"] in ACORTABLES and b["extremos"][1] == "recto"),
            ]
            for b in barras
        ],
        dtype=np.int64,
    ).reshape(-1, 8)
    reales = np.array(
        [[float(b["diametro"]), float(b["desde"]), float(b["hasta"])] for b in barras],
        dtype=float,
    ).reshape(-1, 3)
    extra = [extra_gancho(b) for b in barras]
    zonas = armado["estribos"]
    est = np.array(
        [
            [float(z["desde"]), float(z["hasta"]), float(z["diametro"]), float(z["s"])]
            for z in zonas
        ],
        dtype=float,
    ).reshape(-1, 4)
    ramas = [int(z["ramas"]) for z in zonas]
    return enteros, reales, extra, est, ramas


def _datos(viga: VigaArmable) -> list[float]:
    return [
        viga.b,
        viga.h,
        viga.recubrimiento,
        viga.d_estribo,
        viga.d_agregado,
        viga.fc,
        viga.fy,
        viga.fyt,
        1.0,
        EPS_T_MIN,
    ]


def _diametros(armado: dict, extra: Sequence[float] = ()) -> list[float]:
    return sorted({float(b["diametro"]) for b in armado["barras"]} | {float(d) for d in extra})


def _envolvente(viga: VigaArmable) -> tuple[np.ndarray, ...]:
    return tuple(
        np.ascontiguousarray(a, dtype=float)
        for a in (viga.s, viga.Mz_max, viga.Mz_min, viga.Vy_max, viga.Vy_min)
    )


def verificar_armado(viga: VigaArmable, armado: dict) -> ResultadoArmado:
    """Verifica el ``armado`` (``{"barras": [...], "estribos": [...]}``, formato de
    :mod:`nervi.formato.armados`) contra la envolvente de la viga en todas sus
    estaciones. Lanza ``FormatoError`` si el armado no es válido."""
    avisar()
    _formato_armados.validar_viga({"viga": viga.id, **armado})
    enteros, reales, extra, est, ramas = _arreglos(armado)
    r: dict[str, Any] = _core.armado_verificar(
        _core.VERSION_CONTRATO_DISENO,
        _datos(viga),
        anclajes(viga, _diametros(armado)),
        viga.caras,
        viga.seccion_critica_a_d,
        enteros,
        reales,
        extra,
        est,
        ramas,
        _envolvente(viga),
    )
    verificaciones: list[Verificacion] = []
    abscisas: list[float] = []
    for clave, nombre, unidad, articulo in _VERIFICACIONES:
        c = r["verificaciones"][clave]
        if c is None:
            continue
        rel, k, sol, res = c
        if clave.startswith("eps_t"):
            # Se informa εt,min ≤ εt como solicitación y resistencia.
            verificaciones.append(Verificacion(nombre, sol, res, unidad, articulo))
        elif clave.startswith("minima") and res > 0 and rel < sol / res:
            # Cumple por §9.6.1.3 (4/3 de la requerida): se informa la relación.
            verificaciones.append(Verificacion(nombre, rel * res, res, unidad, articulo))
        else:
            verificaciones.append(Verificacion(nombre, sol, res, unidad, articulo))
        abscisas.append(float(viga.s[k]))
    largo_neto = viga.largo - sum(a.brazo_antes + a.brazo_despues for a in viga.apoyos)
    volumen = viga.b * viga.h / 1e6 * max(largo_neto, 0.0)
    return ResultadoArmado(
        phi_mn_pos=r["phi_mn_pos"],
        phi_mn_neg=r["phi_mn_neg"],
        phi_vn=r["phi_vn"],
        as_inf=r["as_pos"],
        as_sup=r["as_neg"],
        d_inf=r["d_pos"],
        d_sup=r["d_neg"],
        c_pos=r["c_pos"],
        c_neg=r["c_neg"],
        eps_t_pos=r["eps_t_pos"],
        eps_t_neg=r["eps_t_neg"],
        verificaciones=verificaciones,
        abscisas=abscisas,
        peso_barras=float(r["peso_barras"]),
        peso_estribos=float(r["peso_estribos"]),
        volumen=volumen,
    )


def optimizar_armado(
    viga: VigaArmable, armado: dict, diametros: Sequence[int] = DIAMETROS_COMERCIALES
) -> dict:
    """Armado con menos acero que sigue cumpliendo, sin mover las barras de lugar:
    baja cantidades y diámetros y acorta los extremos de a :data:`PASO_LARGO`
    (búsqueda en Rust, ``nervi_core::diseno::armado::optimizar``). Los estribos no
    cambian. Si el armado no cumple, lo devuelve igual: primero hay que hacerlo
    cumplir."""
    avisar()
    _formato_armados.validar_viga({"viga": viga.id, **armado})
    enteros, reales, extra, est, ramas = _arreglos(armado)
    ent, rea, _, _ = _core.armado_optimizar(
        _core.VERSION_CONTRATO_DISENO,
        _datos(viga),
        anclajes(viga, _diametros(armado, diametros)),
        viga.caras,
        viga.seccion_critica_a_d,
        enteros,
        reales,
        extra,
        est,
        ramas,
        _envolvente(viga),
        [float(d) for d in sorted(diametros)],
        PASO_LARGO,
    )
    nuevo = copy.deepcopy(armado)
    for b, e, r in zip(nuevo["barras"], ent, rea, strict=True):
        b["cantidad"] = int(e[1])
        d = float(r[0])
        b["diametro"] = int(d) if d.is_integer() else d
        b["desde"], b["hasta"] = _redondear(float(r[1])), _redondear(float(r[2]))
    _cerrar_montaje(nuevo)
    return nuevo


def _cerrar_montaje(armado: dict) -> None:
    """Estira el montaje hasta las negativas que se acortaron, para que no queden
    tramos sin barras de esquina arriba (sostienen los estribos, §25.7.1). Solo
    agrega acero."""
    negativas = [b for b in armado["barras"] if b["tipo"] in ("negativa", "refuerzo_superior")]
    for m in (b for b in armado["barras"] if b["tipo"] == "montaje"):
        antes = [
            n["hasta"]
            for n in negativas
            if n["desde"] < m["desde"] and n["hasta"] < m["desde"] + 1e-6
        ]
        despues = [
            n["desde"]
            for n in negativas
            if n["hasta"] > m["hasta"] and n["desde"] > m["hasta"] - 1e-6
        ]
        if antes:
            m["desde"] = min(m["desde"], max(antes))
        if despues:
            m["hasta"] = max(m["hasta"], min(despues))


def _redondear(x: float) -> float:
    """Abscisa redondeada a 0,1 mm (quita el ruido de sumar pasos)."""
    return round(x, 4)


# --- Proponer un armado desde el diseño automático ------------------------------------


def _extremos_viga(viga: VigaArmable) -> tuple[float, float]:
    """Donde terminan las barras en los extremos de la viga: dentro del apoyo, a un
    recubrimiento de su cara exterior (m)."""
    a0, an = viga.apoyos[0], viga.apoyos[-1]
    r = viga.recubrimiento / 1e3
    ini = a0.s - max(a0.brazo_despues - r, 0.0) if a0.brazo_despues > 0 else a0.s
    fin = an.s + max(an.brazo_antes - r, 0.0) if an.brazo_antes > 0 else an.s
    return ini, fin


def proponer_armado(viga: VigaArmable, diseno: DisenoVigaFisica) -> dict:
    """Armado completo a partir del diseño automático de la viga (``diseno``, de
    :func:`nervi.design.edificio.disenar_vigas`):

    - **Positivas**: las barras de cada tramo, de nudo a nudo (en los extremos de la
      viga, hasta un recubrimiento de la cara exterior del apoyo, con gancho).
    - **Negativas**: las de cada apoyo, hasta donde el momento negativo deja de
      aparecer más ``max(d, 12 db)`` (§9.7.3.3) y al menos el largo de anclaje desde
      la cara (§9.7.1.1); en los extremos de la viga, con gancho.
    - **Montaje**: 2 Ø10 arriba donde no hay negativas.
    - **Estribos**: los de cada tramo, de cara a cara de los apoyos.

    Las barras de cada tramo y apoyo salen de la disposición elegida por el diseño;
    se agrupan por capa y diámetro."""
    ini, fin = _extremos_viga(viga)
    n_tramos = len(viga.apoyos) - 1
    nudos = [a.s for a in viga.apoyos]
    anc = {
        float(f[0]): (float(f[1]), float(f[2]), float(f[3]))
        for f in anclajes(viga, DIAMETROS_COMERCIALES)
    }
    barras: list[dict] = []
    contador = {"P": 0, "N": 0, "M": 0}

    def agregar(
        tipo: str,
        letra: str,
        capas: Sequence[Sequence[float]],
        desde: float,
        hasta: float,
        extremos: tuple[str, str],
    ) -> None:
        for capa_n, capa in enumerate(capas, start=1):
            for db in sorted(set(capa), reverse=True):
                contador[letra] += 1
                barras.append(
                    {
                        "marca": f"{letra}{contador[letra]}",
                        "tipo": tipo,
                        "cantidad": int(sum(1 for x in capa if x == db)),
                        "diametro": int(db),
                        "desde": _redondear(desde),
                        "hasta": _redondear(hasta),
                        "capa": min(capa_n, 2),
                        "extremos": list(extremos),
                    }
                )

    # Positivas por tramo.
    for k, sf in enumerate(diseno.tramos[:n_tramos]):
        if sf.disposicion is None:
            continue
        desde = ini if k == 0 else nudos[k]
        hasta = fin if k == n_tramos - 1 else nudos[k + 1]
        ext = ("gancho" if k == 0 else "recto", "gancho" if k == n_tramos - 1 else "recto")
        agregar("positiva", "P", sf.disposicion.capas, desde, hasta, ext)

    # Negativas por apoyo.
    tol = 1e-9 * max(float(np.max(np.abs(viga.Mz_min), initial=0.0)), 1.0)
    cubierto: list[tuple[float, float]] = []
    for k, sf in enumerate(diseno.apoyos[: n_tramos + 1]):
        if sf.disposicion is None:
            continue
        disp = sf.disposicion
        db_max = max(max(c) for c in disp.capas)
        prolong = max(disp.d / 1e3, 12.0 * db_max / 1e3)
        ld = anc.get(float(db_max), (0.0, 0.0, 0.0))[1]
        a = viga.apoyos[k]
        if k == 0:
            desde = ini
        else:
            corte = _ultimo_negativo(viga, nudos[k], nudos[k - 1], tol)
            desde = max(min(corte - prolong, a.s - a.brazo_antes - ld), nudos[k - 1])
        if k == n_tramos:
            hasta = fin
        else:
            corte = _ultimo_negativo(viga, nudos[k], nudos[k + 1], tol)
            hasta = min(max(corte + prolong, a.s + a.brazo_despues + ld), nudos[k + 1])
        ext = ("gancho" if k == 0 else "recto", "gancho" if k == n_tramos else "recto")
        agregar("negativa", "N", disp.capas, desde, hasta, ext)
        cubierto.append((desde, hasta))

    # Montaje donde no hay negativas.
    cubierto.sort()
    huecos: list[tuple[float, float]] = []
    x = ini
    for c0, c1 in cubierto:
        if c0 > x + 1e-6:
            huecos.append((x, c0))
        x = max(x, c1)
    if fin > x + 1e-6:
        huecos.append((x, fin))
    for h0, h1 in huecos:
        ext = (
            "gancho" if abs(h0 - ini) < 1e-9 else "recto",
            "gancho" if abs(h1 - fin) < 1e-9 else "recto",
        )
        agregar("montaje", "M", [[DIAMETRO_MONTAJE, DIAMETRO_MONTAJE]], h0, h1, ext)

    # Estribos por tramo, de cara a cara.
    estribos: list[dict] = []
    for k, ct in enumerate(diseno.cortante[:n_tramos]):
        desde = nudos[k] + viga.apoyos[k].brazo_despues
        hasta = nudos[k + 1] - viga.apoyos[k + 1].brazo_antes
        if hasta <= desde:
            continue
        if ct.estribos is not None:
            e = ct.estribos
            diam, ramas, s = e.diametro, e.ramas, e.s
        else:
            diam, ramas = int(viga.d_estribo), 2
            s = max(75.0, math.floor(min(ct.d / 2.0, 600.0) / 25.0) * 25.0)  # §9.7.6.2.2
        estribos.append(
            {
                "desde": _redondear(desde),
                "hasta": _redondear(hasta),
                "diametro": int(diam),
                "ramas": int(ramas),
                "s": float(s),
            }
        )
    return {"barras": barras, "estribos": estribos}


def _ultimo_negativo(viga: VigaArmable, s_nudo: float, s_otro: float, tol: float) -> float:
    """Abscisa más lejana del nudo, hacia ``s_otro``, hasta donde el momento negativo
    sigue apareciendo sin cortarse (la cara del nudo si no aparece)."""
    hacia_mas = s_otro > s_nudo
    lo, hi = (s_nudo, s_otro) if hacia_mas else (s_otro, s_nudo)
    sel = np.flatnonzero((viga.s >= lo - 1e-9) & (viga.s <= hi + 1e-9))
    if sel.size == 0:
        return s_nudo
    orden = sel if hacia_mas else sel[::-1]
    ultimo = s_nudo
    for k in orden:
        if viga.Mz_min[k] < -tol:
            ultimo = float(viga.s[k])
        elif abs(float(viga.s[k]) - s_nudo) > 1e-6:
            break
    return ultimo


# --- Sección en un corte ------------------------------------------------------------


@dataclass(frozen=True)
class BarraEnSeccion:
    """Una barra en el corte: posición (mm desde el borde izquierdo y desde abajo),
    diámetro (mm), tipo y parte de su área que cuenta por el anclaje."""

    x: float
    y: float
    diametro: float
    tipo: str
    marca: str
    desarrollo: float


def barras_en(viga: VigaArmable, armado: dict, s: float) -> list[BarraEnSeccion]:
    """Las barras que corta la sección en ``s`` (m), ubicadas como las ubica el
    motor: cada capa desde el estribo, la segunda sobre la primera a 25 mm
    (§25.2.2), repartidas en el ancho. Solo para dibujar."""
    anc = {float(f[0]): f for f in anclajes(viga, _diametros(armado))}
    salida: list[BarraEnSeccion] = []
    base = viga.recubrimiento + viga.d_estribo
    for cara in (0, 1):
        activas = [
            b
            for b in armado["barras"]
            if CARA[b["tipo"]] == cara and b["desde"] - 1e-9 <= s <= b["hasta"] + 1e-9
        ]
        dmax1 = max((b["diametro"] for b in activas if b["capa"] == 1), default=0)
        for capa in (1, 2):
            enc = [b for b in activas if b["capa"] == capa]
            if not enc:
                continue
            y0 = base if capa == 1 or dmax1 == 0 else base + dmax1 + 25.0
            # Las de mayor diámetro a las esquinas.
            lista = sorted(
                (b for b in enc for _ in range(b["cantidad"])),
                key=lambda b: -b["diametro"],
            )
            n = len(lista)
            ancho = viga.b - 2 * base
            for i, b in enumerate(_esquinas_primero(lista)):
                db = float(b["diametro"])
                xx = base + db / 2 + (ancho - db) * (i / (n - 1) if n > 1 else 0.5)
                yy = y0 + db / 2
                f = anc[float(db)]
                la = (
                    f[1 if cara == 0 else 2] if b["extremos"][0] == "recto" else f[3],
                    f[1 if cara == 0 else 2] if b["extremos"][1] == "recto" else f[3],
                )
                des = min(
                    1.0,
                    (s - b["desde"]) / la[0] if la[0] > 0 else 1.0,
                    (b["hasta"] - s) / la[1] if la[1] > 0 else 1.0,
                )
                salida.append(
                    BarraEnSeccion(
                        xx,
                        yy if cara == 0 else viga.h - yy,
                        db,
                        b["tipo"],
                        b["marca"],
                        max(des, 0.0),
                    )
                )
    return salida


def _esquinas_primero(barras: list[dict]) -> list[dict]:
    """Ordena para dibujar de izquierda a derecha con las dos mayores en las
    esquinas."""
    if len(barras) <= 2:
        return barras
    return [barras[0], *barras[2:], barras[1]]


def peso_lineal(diametro: float) -> float:
    """Peso de una barra, kg/m."""
    return area_barra(diametro) * 1e-6 * 7850.0


def largo_estribo(viga: VigaArmable, zona: dict) -> float:
    """Largo de un estribo cerrado de la zona, m (el mismo que usa el motor para el
    peso: perímetro por el eje y dos ganchos de 135° de ``max(6 db, 75 mm)``,
    §25.3.2)."""
    db = float(zona["diametro"])
    ancho = viga.b - 2 * viga.recubrimiento - db
    alto = viga.h - 2 * viga.recubrimiento - db
    return (2 * (ancho + alto) + max(zona["ramas"] - 2, 0) * alto + 2 * max(6 * db, 75.0)) / 1e3


def cantidad_estribos(zona: dict) -> int:
    """Estribos de una zona (como los cuenta el motor)."""
    return math.floor((zona["hasta"] - zona["desde"]) * 1000.0 / zona["s"] + 1e-9) + 1


def igual_a(origen: VigaArmable, armado: dict, destino: VigaArmable) -> dict:
    """El armado de ``origen`` llevado a ``destino``: cada abscisa se pasa tramo por
    tramo en proporción a su tramo. Lanza ``ValueError`` si no tienen la misma
    cantidad de tramos."""
    if len(origen.apoyos) != len(destino.apoyos):
        raise ValueError(
            f"{origen.nombre} tiene {len(origen.apoyos) - 1} tramos y {destino.nombre} "
            f"{len(destino.apoyos) - 1}: no se puede copiar el armado"
        )
    xo = np.array([a.s for a in origen.apoyos])
    xd = np.array([a.s for a in destino.apoyos])
    io, fo = _extremos_viga(origen)
    id_, fd = _extremos_viga(destino)

    def llevar(x: float) -> float:
        if x <= xo[0]:
            return float(
                xd[0] + (x - xo[0]) * ((xd[0] - id_) / (xo[0] - io) if xo[0] > io else 1.0)
            )
        if x >= xo[-1]:
            return float(
                xd[-1] + (x - xo[-1]) * ((fd - xd[-1]) / (fo - xo[-1]) if fo > xo[-1] else 1.0)
            )
        return float(np.interp(x, xo, xd))

    nuevo = copy.deepcopy(armado)
    for b in [*nuevo["barras"], *nuevo["estribos"]]:
        b["desde"], b["hasta"] = _redondear(llevar(b["desde"])), _redondear(llevar(b["hasta"]))
    return nuevo
