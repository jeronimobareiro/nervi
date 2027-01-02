# SPDX-License-Identifier: GPL-3.0-or-later
"""Dimensionamiento del edificio (C5): vigas continuas por elemento físico y columnas
biaxiales por tramo (experimental).

Vigas, tanda 2b de C5 (issues #22 y #23). Cada viga física del modelo
(:class:`nervi.fisico.ModeloFisico`) se diseña como viga continua sobre la
envolvente 3D de las combinaciones (:meth:`nervi.idealizacion.ModeloCalculo.envolvente`):

- **Apoyos**, uno por nudo de la viga (extremos, columnas, muros y otras vigas
  que la cortan o la sostienen): armadura superior para el momento ``Mz`` más
  negativo en las caras que llegan al nudo. Las estaciones de las barras
  empiezan en la cara de la columna (los brazos rígidos no tienen estaciones),
  así que el momento ya es el de la cara.
- **Tramos**, uno por barra entre dos nudos: armadura inferior para el ``Mz``
  positivo más grande y estribos para el ``Vy`` de diseño en las secciones
  críticas a ``d`` de la cara de columnas y muros (ACI 318-19 §9.4.3.2). En un
  nudo sin columna (una viga que apoya en otra) la sección crítica es el nudo.

Todo el cálculo de secciones va en Rust en un solo lote
(``nervi_core::diseno::viga_continua``), con los mismos núcleos de flexión y
cortante que :func:`nervi.design.aci318.elegir_barras` y
:func:`~nervi.design.aci318.elegir_estribos`. Aquí se arman los datos y se
presentan los resultados.

Columnas, tanda 3 de C5 (issues #22 y #24): :func:`disenar_columnas` diseña cada
tramo entre pisos de cada columna física a flexocompresión biaxial con los
esfuerzos simultáneos de todas las combinaciones y la esbeltez en las dos
direcciones, con la elección y la verificación de la armadura en Rust en un solo
lote (``nervi_core::diseno::columna::disenar_tramos``).

Unidades: secciones en mm y MPa, momentos en kN·m, cortantes en kN y abscisas en
la unidad de longitud del modelo. La norma de hormigón es la del proyecto
(``diseno.json``): ACI 318-19 o CIRSOC 201-2005. El método es el mismo; los números
que dependen de la norma los calcula el motor con ella y los artículos citados en
los mensajes y las verificaciones se pasan a los de esa norma
(:func:`nervi.design.hormigon.citar`).
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any

import numpy as np

from .. import _core
from ..formato import diseno as _formato_diseno
from ..reparto import A_METROS
from . import aci318, hormigon
from .aci318 import columna as _columna
from .aci318.cortante import TOPE_VS, Estribos, ResultadoCortante
from .aci318.flexion import (
    DIAMETROS_COMERCIALES,
    DisposicionBarras,
    ResistenciaFlexion,
    armadura_minima,
)
from .aci318.materiales import avisar
from .estabilidad import DemandasVigas, EstabilidadEdificio
from .proyecto import Verificacion, diametros_columna, norma_hormigon

if TYPE_CHECKING:
    from ..fisico import ModeloFisico
    from ..idealizacion import ModeloCalculo
    from ..modelo3d import ResultadoCaso3D, Resultados3D

#: Separación mínima y paso de los estribos, mm (los de ``elegir_estribos``).
S_MIN_ESTRIBOS = 75.0
PASO_ESTRIBOS = 25.0


@dataclass(frozen=True)
class SeccionFlexion:
    """Una sección de diseño a flexión de la viga."""

    #: ``"superior"`` (apoyo) o ``"inferior"`` (tramo).
    cara: str
    #: Momento de diseño con su signo, kN·m, su abscisa sobre el eje de la viga
    #: (unidad del modelo, desde ``p1``) y la combinación que lo da.
    Mu: float
    s: float
    combinacion: str
    #: Las barras elegidas; ``None`` si el momento no aparece o si no hay
    #: disposición que cumpla (``requerida`` lo distingue).
    requerida: bool
    disposicion: DisposicionBarras | None


@dataclass(frozen=True)
class CortanteTramo:
    """Cortante de un tramo."""

    #: Cortante de diseño (valor absoluto), kN, su abscisa sobre el eje de la
    #: viga y la combinación que lo da.
    Vu: float
    s: float
    combinacion: str
    #: Altura útil (mm) y cuantía usadas.
    d: float
    rho_w: float | None
    #: Estribos elegidos (``None`` si no hacen falta o no hay solución).
    estribos: Estribos | None
    #: Verificación sin estribos, cuando no hacen falta.
    sin_estribos: ResultadoCortante | None
    #: Por qué no se puede armar (vacío si se pudo).
    falla: str = ""


@dataclass
class DisenoVigaFisica:
    """Resultado de una viga física."""

    id: int
    nombre: str
    b: float
    h: float
    fc: float
    #: ``"cumple"``, ``"no cumple"`` o ``"pendiente"``.
    estado: str
    #: Un apoyo por nudo (barras + 1) y un tramo por barra, en el orden del eje.
    apoyos: list[SeccionFlexion] = field(default_factory=list)
    tramos: list[SeccionFlexion] = field(default_factory=list)
    cortante: list[CortanteTramo] = field(default_factory=list)
    verificaciones: list[Verificacion] = field(default_factory=list)
    mensajes: list[str] = field(default_factory=list)

    @property
    def relacion(self) -> float | None:
        """La mayor relación solicitación/resistencia (``None`` si no hay)."""
        return max((v.relacion for v in self.verificaciones), default=None)


def _disposicion(t: tuple, diametros: Sequence[int]) -> DisposicionBarras:
    indices, area, d, dt, b_nec, s_libre, as_req, r = t
    return DisposicionBarras(
        capas=tuple(tuple(diametros[i] for i in capa) for capa in indices),
        As=area,
        d=d,
        dt=dt,
        b_nec=b_nec,
        s_libre=s_libre,
        As_req=as_req,
        exceso=area / as_req - 1.0 if as_req > 0 else math.inf,
        resistencia=ResistenciaFlexion(*r),
    )


def disenar_vigas(
    mc: ModeloCalculo,
    resultados: Resultados3D,
    mf: ModeloFisico,
    diseno: dict | None = None,
    ids: list[int] | None = None,
    *,
    diametros: tuple[int, ...] = DIAMETROS_COMERCIALES,
    demandas: DemandasVigas | None = None,
) -> list[DisenoVigaFisica]:
    """Diseña como vigas continuas las vigas físicas ``ids`` (por omisión, todas).

    ``mc`` es el :class:`nervi.idealizacion.ModeloCalculo` de ``mf`` y
    ``resultados`` viene de ``mc.resolver(combinaciones, envolvente=True)``.
    ``diseno`` son los datos de ``diseno.json`` (acero, criterios y norma; por
    omisión los de :func:`nervi.formato.diseno.nuevo`); el hormigón de cada viga
    es el de su material en el modelo físico.

    En un piso desplazable (``Q > 0.05``) los esfuerzos de viento, empuje y sismo van con
    ``δs`` (§6.6.4.6.3): ``demandas`` es esa envolvente si ya se calculó.
    """
    avisar()
    diseno = diseno if diseno is not None else _formato_diseno.nuevo()
    norma = norma_hormigon(diseno)
    if norma.id not in hormigon.MATERIALES:
        raise ValueError(f"la norma {norma.id} todavía no tiene diseño de vigas en Nervi")
    if not resultados.tiene_envolvente:
        raise ValueError(
            "el diseño usa la envolvente de las combinaciones: resolvé con "
            "ModeloCalculo.resolver(..., envolvente=True)"
        )
    c = diseno["criterios"]
    acero = diseno["acero"]
    fy = float(acero["fy"])
    fyt = float(acero.get("fyt") or fy)
    fl = A_METROS[mf.longitud]
    salida: list[DisenoVigaFisica] = []
    lote: list[DisenoVigaFisica] = []
    barras_lote: list[list[int]] = []
    for v in mf.lista("vigas") if ids is None else [mf.elemento("vigas", i) for i in ids]:
        sec = mf.elemento("secciones", v["seccion"])
        mat = mf.elemento("materiales", v["material"])
        r = DisenoVigaFisica(v["id"], v.get("nombre") or f"V{v['id']}", 0.0, 0.0, 0.0, "pendiente")
        salida.append(r)
        barras = mc.barras_de("vigas", v["id"])
        if not barras:
            r.mensajes.append("Apoya sobre un muro en toda su longitud: no se diseña como viga.")
            continue
        if sec["forma"] != "rectangular" or mat["tipo"] != "hormigon":
            r.mensajes.append("Solo se diseñan vigas rectangulares de hormigón armado.")
            continue
        r.b, r.h, r.fc = float(sec["b"]), float(sec["h"]), float(mat["fc"])
        try:
            hormigon.materiales(norma.id, fc=r.fc, fy=fy, fyt=fyt)
        except ValueError as e:
            r.mensajes.append(hormigon.citar(str(e)[0].upper() + str(e)[1:] + ".", norma.id))
            continue
        lote.append(r)
        barras_lote.append(barras)
    if not lote:
        return salida

    todas = [k for bs in barras_lote for k in bs]
    if demandas is None:
        demandas = DemandasVigas(mc, resultados)
    env = demandas.envolvente_barras(todas)
    b_est = env["barra"]
    cambios = np.flatnonzero(b_est[1:] != b_est[:-1]) + 1
    est_de_barra = np.concatenate([[0], cambios, [b_est.size]]).astype(np.int64)
    barras_de_viga = np.cumsum([0] + [len(bs) for bs in barras_lote], dtype=np.int64)
    origen = [mc.origenes[k] for k in todas]
    inicio = np.array([o.s0 + o.brazo_i for o in origen])
    eje_s = env["x"] + np.repeat(inicio, np.diff(est_de_barra))
    # Controlada por tracción: εty + 0.003 (ACI 318-19 §21.2.2, §9.3.3.1) o 0.005
    # (CIRSOC 201-2005, artículo 10.3.4); no depende de f'c.
    lim = hormigon.materiales(norma.id, fc=lote[0].fc, fy=fy).eps_t_traccion
    crudo = _core.vigas_continuas(
        _core.VERSION_CONTRATO_DISENO,
        np.array([r.b for r in lote]),
        np.array([r.h for r in lote]),
        np.array([r.fc for r in lote]),
        barras_de_viga,
        est_de_barra,
        np.array([o.brazo_i > 0 for o in origen]),
        np.array([o.brazo_j > 0 for o in origen]),
        env["x"] * fl,
        env["Mz_max"] * fl,
        env["Mz_min"] * fl,
        np.asarray(env["Vy_max"], dtype=float),
        np.asarray(env["Vy_min"], dtype=float),
        float(c["recubrimiento"]),
        float(c["d_estribo"]),
        float(c["d_agregado"]),
        fy,
        fyt,
        1.0,
        lim,
        np.asarray(diametros, dtype=np.float64),
        2,
        12,
        [int(c["d_estribo"])],
        [2],
        S_MIN_ESTRIBOS,
        PASO_ESTRIBOS,
        bool(c["seccion_critica_a_d"]),
        norma=norma.id,
    )
    # Torsión y axil, para avisar: máximo por viga sobre sus estaciones.
    primeras = est_de_barra[barras_de_viga[:-1]]
    t_max = np.maximum.reduceat(np.maximum(np.abs(env["T_max"]), np.abs(env["T_min"])), primeras)
    n_max = np.maximum.reduceat(np.maximum(np.abs(env["N_max"]), np.abs(env["N_min"])), primeras)
    for j, (r, (apoyos, inferior, cortante)) in enumerate(zip(lote, crudo, strict=True)):
        _armar(r, apoyos, inferior, cortante, env, eje_s, diametros, c, fl, fy, norma.id)
        _estabilidad_viga(r, barras_lote[j], demandas)
        if t_max[j] * fl > 1e-6:
            r.mensajes.append(
                f"La torsión (|T| hasta {t_max[j] * fl:.3g} kN·m) todavía no se verifica."
            )
        if n_max[j] * 1e3 > 0.1 * r.fc * r.b * r.h:
            r.mensajes.append(
                f"|Nu| = {n_max[j]:.4g} kN > 0.1·f'c·Ag: no se comporta como viga (§9.3.3.1) "
                "y el diseño a flexión simple no aplica."
            )
    for r in salida:
        _citar(r, norma.id)
    return salida


def _citar(r: DisenoVigaFisica | TramoColumnaDiseno | DisenoColumnaFisica, norma: str) -> None:
    """Pasa los artículos de los mensajes y las verificaciones de ``r`` a ``norma``
    (:func:`nervi.design.hormigon.citar`; con ACI 318-19 quedan igual)."""
    r.mensajes = [hormigon.citar(m, norma) for m in r.mensajes]
    if isinstance(r, DisenoColumnaFisica):
        for t in r.tramos:
            _citar(t, norma)
        return
    r.verificaciones = [
        Verificacion(
            v.nombre, v.solicitacion, v.resistencia, v.unidad, hormigon.citar(v.articulo, norma)
        )
        for v in r.verificaciones
    ]


def _estabilidad_viga(r: DisenoVigaFisica, barras: list[int], demandas: DemandasVigas) -> None:
    """Aviso y límite de ``δs`` (§6.6.4.6.2) de una viga en un piso desplazable."""
    q = max((demandas.q_max.get(k, 0.0) for k in barras), default=0.0)
    if q <= 0.0:
        return
    if q > _columna.Q_MAXIMO:
        art = "ACI 318-19 §6.6.4.6.2"
        r.verificaciones.append(
            Verificacion("Estabilidad del piso, Q", q, _columna.Q_MAXIMO, "", art)
        )
        r.mensajes.append(
            f"El piso es demasiado flexible: Q = {q:.3f} da δs mayor que "
            f"{_columna.LIMITE_DELTA_S:g} (§6.6.4.6.2). Agrandá columnas o vigas, o agregá muros."
        )
        r.estado = "no cumple"
        return
    ds = max(demandas.delta_s[k] for k in barras if k in demandas.delta_s)
    r.mensajes.append(
        f"Piso desplazable (Q = {q:.3f} > 0.05): los esfuerzos de viento, empuje y sismo van con "
        f"δs = {ds:.3f} (§6.6.4.6.3)."
    )


def _armar(
    r: DisenoVigaFisica,
    apoyos: list,
    inferior: list,
    cortante: list,
    env: dict[str, np.ndarray],
    eje_s: np.ndarray,
    diametros: Sequence[int],
    c: dict[str, Any],
    fl: float,
    fy: float,
    norma: str,
) -> None:
    flex = "ACI 318-19 §9.5.1.1, §22.2"
    mat = hormigon.materiales(norma, fc=r.fc, fy=float(fy))

    def seccion(cara: str, t: tuple, comb_clave: str) -> SeccionFlexion:
        mu, k, requerida, disp = t
        d = _disposicion(disp, diametros) if disp is not None else None
        return SeccionFlexion(cara, mu, float(eje_s[k]), str(env[comb_clave][k]), requerida, d)

    r.apoyos = [seccion("superior", t, "Mz_min_comb") for t in apoyos]
    r.tramos = [seccion("inferior", t, "Mz_max_comb") for t in inferior]
    for nombre, lista in (("apoyo", r.apoyos), ("tramo", r.tramos)):
        for n, sf in enumerate(lista, start=1):
            if not sf.requerida:
                continue
            if sf.disposicion is None:
                r.mensajes.append(
                    f"No hay barras con armadura simple para Mu = {abs(sf.Mu):.4g} kN·m en el "
                    f"{nombre} {n}: agrandá la sección."
                )
                r.verificaciones.append(
                    Verificacion(f"Flexión {sf.cara} {nombre} {n}", abs(sf.Mu), 0.0, "kN·m", flex)
                )
                continue
            disp = sf.disposicion
            r.verificaciones.append(
                Verificacion(
                    f"Flexión {sf.cara} {nombre} {n}",
                    abs(sf.Mu),
                    disp.resistencia.phiMn,
                    "kN·m",
                    flex,
                )
            )
            as_min = armadura_minima(r.b, disp.d, mat)
            exigida = max(disp.As_req, min(as_min, 4.0 / 3.0 * disp.As_req))
            r.verificaciones.append(
                Verificacion(
                    f"Armadura mínima {sf.cara} {nombre} {n}",
                    exigida,
                    disp.As,
                    "mm²",
                    "ACI 318-19 §9.6.1.2, §9.6.1.3",
                )
            )
    for n, (vu, x, k, de_max, d, rho, (tipo, e, extra)) in enumerate(cortante, start=1):
        clave = "Vy_max_comb" if de_max else "Vy_min_comb"
        # La abscisa de la sección crítica, del inicio de la barra más x (en m).
        s = float(eje_s[k] - env["x"][k] + x / fl)
        estribos = None
        sin = None
        falla = ""
        if tipo == "estribos":
            diametro, ramas, sep, av, av_s, vs, phi_vn, req = e
            estribos = Estribos(
                diametro, ramas, sep, av, av_s, vs, phi_vn, requerido=ResultadoCortante(*req)
            )
            r.verificaciones.append(
                Verificacion(f"Cortante tramo {n}", vu, estribos.phiVn, "kN", "ACI 318-19 §22.5")
            )
            r.verificaciones.append(
                Verificacion(
                    f"Límite de la sección tramo {n}",
                    vu,
                    estribos.requerido.Vu_max_seccion,
                    "kN",
                    "ACI 318-19 §22.5.1.2",
                )
            )
        elif tipo == "ninguno":
            sin = ResultadoCortante(*extra)
            r.verificaciones.append(
                Verificacion(
                    f"Cortante tramo {n}", vu, sin.phi * sin.Vc, "kN", "ACI 318-19 §22.5.5.1"
                )
            )
        elif tipo == "seccion":
            falla = (
                f"Vu = {vu:.4g} kN supera φ(Vc + {TOPE_VS[norma]}) = {extra[2]:.4g} kN "
                "(§22.5.1.2): hay que agrandar la sección"
            )
            r.verificaciones.append(
                Verificacion(
                    f"Límite de la sección tramo {n}", vu, extra[2], "kN", "ACI 318-19 §22.5.1.2"
                )
            )
        else:
            falla = f"ningún estribo Ø{int(c['d_estribo'])} de 2 ramas cumple con s ≥ 75 mm"
            r.verificaciones.append(
                Verificacion(f"Cortante tramo {n}", vu, 0.0, "kN", "ACI 318-19 §22.5")
            )
        if falla:
            r.mensajes.append(f"Tramo {n}: {falla}.")
        r.cortante.append(CortanteTramo(vu, s, str(env[clave][k]), d, rho, estribos, sin, falla))
    r.estado = "cumple" if all(v.cumple for v in r.verificaciones) else "no cumple"


# --- Columnas biaxiales por tramo (tanda 3) -------------------------------------------


class _Diagramas:
    """Diagramas ``x, N, Mz, My`` de un resultado cortados por barra con rangos (las
    estaciones vienen agrupadas por barra) y pasados a kN y m, con la misma
    interfaz que :meth:`nervi.modelo3d.ResultadoCaso3D.diagrama`."""

    def __init__(self, caso: ResultadoCaso3D, n_barras: int, fl: float) -> None:
        d = caso.diagramas
        self._lim = np.searchsorted(d["barra"], np.arange(n_barras + 1))
        self._d = {k: d[k] for k in ("x", "N", "Mz", "My")}
        self._fl = fl

    def diagrama(self, barra: int) -> dict[str, np.ndarray]:
        a, b = int(self._lim[barra]), int(self._lim[barra + 1])
        d = {k: v[a:b] for k, v in self._d.items()}
        if self._fl != 1.0:
            for k in ("x", "Mz", "My"):
                d[k] = d[k] * self._fl
        return d


class _VistaResultados:
    """Lo que :func:`aci318.columna.solicitaciones_columna` lee de los
    resultados, sin filtrar todas las estaciones por cada barra."""

    ejes = None  # pórtico espacial

    def __init__(self, res: Resultados3D, casos: Sequence[str], n_barras: int, fl: float) -> None:
        self.combinaciones = list(res.combinaciones)
        self._factores = {n: res.factores(n) for n in self.combinaciones}
        # El sismo (valores absolutos) es el «caso» de su factor en cada combinación,
        # con sus diagramas en las mismas estaciones: sirve para ``Ms`` (§6.6.4.6.1).
        sismo = dict([res.sismo]) if res.sismo is not None else {}
        self._d = {
            n: _Diagramas(sismo[n] if n in sismo else res[n], n_barras, fl)
            for n in [*self.combinaciones, *casos]
        }

    def factores(self, nombre: str) -> dict[str, float]:
        return dict(self._factores[nombre])

    def __getitem__(self, nombre: str) -> _Diagramas:
        return self._d[nombre]


@dataclass
class TramoColumnaDiseno:
    """Un tramo de columna entre dos pisos (una barra del modelo de cálculo)."""

    barra: int
    #: Pisos de abajo y de arriba del tramo.
    desde: int
    hasta: int
    #: Sección del modelo físico y sus medidas (mm): ``b`` y ``h`` en la
    #: rectangular (``h`` sobre el eje ``y`` local, el de ``Mz``) o ``d`` en la
    #: circular.
    seccion: int
    dimensiones: dict[str, float]
    #: ``"cumple"``, ``"no cumple"`` o ``"error"``.
    estado: str
    #: El diseño completo, igual al de :func:`aci318.disenar_columna` con
    #: ``buscar_armadura=True`` (``None`` si no hubo armadura que alcance).
    diseno: aci318.DisenoColumna | None = None
    verificaciones: list[Verificacion] = field(default_factory=list)
    mensajes: list[str] = field(default_factory=list)

    @property
    def relacion(self) -> float | None:
        return max((v.relacion for v in self.verificaciones), default=None)


@dataclass
class DisenoColumnaFisica:
    """Resultado de una columna física: un diseño por tramo entre pisos."""

    id: int
    nombre: str
    #: ``"cumple"``, ``"no cumple"`` o ``"pendiente"`` (el peor de sus tramos).
    estado: str
    tramos: list[TramoColumnaDiseno] = field(default_factory=list)
    mensajes: list[str] = field(default_factory=list)

    @property
    def relacion(self) -> float | None:
        return max((r for t in self.tramos if (r := t.relacion) is not None), default=None)


#: Supuestos del diseño de columnas del edificio, para el mensaje de cada columna.
SUPUESTOS_COLUMNAS = (
    "Supuestos: k de pandeo de la columna (1 si no tiene), lu = altura del tramo entre "
    "pisos (del lado seguro) y βdns con el caso D. Cada piso es desplazable si su índice de "
    "estabilidad Q pasa de 0.05 (§6.6.4.3), con las inercias reducidas de §6.6.3.1.1; "
    "ahí los momentos de viento, empuje y sismo van con δs (§6.6.4.6), "
    "también en las vigas. Los estribos de columnas todavía no se diseñan."
)


def disenar_columnas(
    mc: ModeloCalculo,
    resultados: Resultados3D,
    mf: ModeloFisico,
    diseno: dict | None = None,
    ids: list[int] | None = None,
    *,
    estabilidad: EstabilidadEdificio | None = None,
) -> list[DisenoColumnaFisica]:
    """Diseña a flexocompresión biaxial cada tramo entre pisos de las columnas
    físicas ``ids`` (por omisión, todas).

    ``mc`` es el :class:`nervi.idealizacion.ModeloCalculo` de ``mf`` y
    ``resultados`` viene de ``mc.resolver(combinaciones)``: se verifican todas las
    estaciones de todas las combinaciones resueltas con sus ``(Pu, Mz, My)``
    simultáneos y, si el tramo es esbelto, los momentos magnificados (§6.6.4.5),
    con :func:`aci318.columna.solicitaciones_columna`. La armadura es la de menor
    área con barras iguales en el perímetro, elegida y verificada en Rust en un
    solo lote paralelo para todos los tramos; da exactamente lo mismo que
    :func:`aci318.disenar_columna` con ``buscar_armadura=True`` barra por barra.

    Datos de cada columna (Idea 6): la sección de su tramo, ``pandeo`` ``[kx,
    ky]`` (``kx`` para ``Mz``, alrededor del eje de la cara ``b``) y su
    ``recubrimiento``; sin ellos, ``k = 1`` y el recubrimiento de los criterios.
    """
    avisar()
    diseno = diseno if diseno is not None else _formato_diseno.nuevo()
    norma = norma_hormigon(diseno)
    if norma.id not in hormigon.MATERIALES:
        raise ValueError(f"la norma {norma.id} todavía no tiene diseño de columnas en Nervi")
    c = diseno["criterios"]
    fy = float(diseno["acero"]["fy"])
    diametros = diametros_columna(c)
    fl = A_METROS[mf.longitud]
    casos = [k for k in ("D",) if k in resultados.casos]
    permanentes = casos or None
    combinaciones = {n: resultados.factores(n) for n in resultados.combinaciones}
    if not combinaciones:
        raise ValueError("resolvé el modelo con combinaciones: ModeloCalculo.resolver(...)")
    if estabilidad is None:
        estabilidad = EstabilidadEdificio(mc, resultados, combinaciones)
    vista = _VistaResultados(resultados, [*casos, *estabilidad.laterales], mc.n_barras, fl)
    nivel_piso = sorted((z, p) for p, z in mc.niveles.items())

    def piso_en(z: float) -> int:
        return min(nivel_piso, key=lambda t: abs(t[0] - z))[1]

    secciones = {s["id"]: s for s in mf.lista("secciones")}
    familias: dict[tuple, tuple] = {}  # clave -> (índice, sección base, candidatas)
    lotes: list[tuple] = []
    con_barras: dict[tuple, aci318.SeccionColumna] = {}
    salida: list[DisenoColumnaFisica] = []
    pendientes: list[tuple] = []  # (tramo, clave, mat, puntos, esbeltez, avisos)
    for col in mf.lista("columnas") if ids is None else [mf.elemento("columnas", i) for i in ids]:
        r = DisenoColumnaFisica(col["id"], col.get("nombre") or f"C{col['id']}", "pendiente")
        salida.append(r)
        mat_f = mf.elemento("materiales", col["material"])
        if mat_f["tipo"] != "hormigon":
            r.mensajes.append("Solo se diseñan columnas de hormigón armado.")
            continue
        try:
            mat = hormigon.materiales(norma.id, fc=float(mat_f["fc"]), fy=fy)
        except ValueError as e:
            r.mensajes.append(str(e)[0].upper() + str(e)[1:] + ".")
            continue
        r.mensajes.append(SUPUESTOS_COLUMNAS)
        kx, ky = col.get("pandeo") or (1.0, 1.0)
        rec = col.get("recubrimiento")
        rec = float(c["recubrimiento"] if rec is None else rec)
        base = mf.nivel(col["desde"])
        tramos = mf.tramos_columna(col["id"])
        for k in mc.barras_de("columnas", col["id"]):
            o = mc.origenes[k]
            z1, z2 = base + o.s0, base + o.s1
            zm = 0.5 * (z1 + z2)
            sid = next(t["seccion"] for t in tramos if t["z1"] <= zm <= t["z2"])
            s = secciones[sid]
            circ = s["forma"] == "circular"
            dims = {"d": float(s["d"])} if circ else {"b": float(s["b"]), "h": float(s["h"])}
            t = TramoColumnaDiseno(k, piso_en(z1), piso_en(z2), sid, dims, "error")
            r.tramos.append(t)
            clave = (circ, *dims.values(), rec, float(c["d_estribo"]), float(c["d_agregado"]),
                     mat.fc, mat.fy)  # fmt: skip
            if clave not in familias:
                kw = {
                    "recubrimiento": rec,
                    "d_estribo": float(c["d_estribo"]),
                    "d_agregado": float(c["d_agregado"]),
                }
                try:
                    if circ:
                        sec = aci318.SeccionColumna.circular(dims["d"], 6, 16.0, **kw)
                    else:
                        sec = aci318.SeccionColumna.rectangular(
                            dims["h"], dims["b"], 2, 2, 16.0, **kw
                        )
                    cands, lote = _columna._lote_candidatas(sec, mat, False, diametros)
                except ValueError as e:
                    familias[clave] = (None, None, str(e))
                else:
                    familias[clave] = (len(lotes), sec, cands)
                    lotes.append(lote)
            indice, sec, cands = familias[clave]
            if indice is None:
                medida = f"Ø{dims['d']:g}" if circ else f"{dims['b']:g} × {dims['h']:g}"
                t.estado = "no cumple" if "ninguna armadura" in cands else "error"
                t.mensajes.append(f"Sección {medida} mm: {cands}.")
                continue
            q_tramo = estabilidad.de_tramo(k, z1, z2)
            if q_tramo is None:
                motivo = estabilidad.motivo or "el tramo no está entre pisos con diafragma"
                t.mensajes.append(
                    f"Sin índice de estabilidad ({motivo}): se tomó como no desplazable."
                )
            try:
                puntos, esbeltez, avisos = _columna.solicitaciones_columna(
                    vista, k, sec, mat, combinaciones,
                    permanentes=permanentes, k=(float(kx), float(ky)),
                    estabilidad=q_tramo, laterales=estabilidad.laterales,
                )  # fmt: skip
            except ValueError as e:
                t.mensajes.append(str(e)[0].upper() + str(e)[1:] + ".")
                continue
            pendientes.append((t, clave, mat, puntos, esbeltez, avisos))
    if not pendientes:
        for r in salida:
            _estado_columna(r)
            _citar(r, norma.id)
        return salida

    n_puntos = [len(p[3]) for p in pendientes]
    inicio = np.concatenate([[0], np.cumsum(n_puntos)]).astype(np.int64)
    todos = np.array([q[2:] for p in pendientes for q in p[3]], dtype=np.float64).reshape(-1, 3)
    elegida, phi_mn, _, _, razon = _core.columnas_tramos(
        _core.VERSION_CONTRATO_DISENO,
        lotes,
        np.array([familias[p[1]][0] for p in pendientes], dtype=np.int64),
        inicio,
        np.ascontiguousarray(todos),
        norma=norma.id,
    )
    for j, (t, clave, mat, puntos, esbeltez, avisos) in enumerate(pendientes):
        ie = int(elegida[j])
        if ie < 0:
            t.estado = "no cumple"
            t.mensajes.append(
                "Ninguna armadura con ρ ≤ 8 % resiste las solicitaciones: agrandá la sección "
                "o mejorá los materiales."
            )
            t.mensajes.extend(
                _verificar_estabilidad(esbeltez, combinaciones, estabilidad.laterales)[1]
            )
            continue
        _, sec_base, cands = familias[clave]
        if (clave, ie) not in con_barras:
            _, _, cant, d = cands[ie]
            con_barras[clave, ie] = sec_base.con_barras(cant, d)
        sec = con_barras[clave, ie]
        a, b = inicio[j], inicio[j + 1]
        demandas = [
            aci318.DemandaColumna(p[0], p[1], p[2], p[3], p[4], float(phi_mn[i]), float(razon[i]))
            for i, p in zip(range(a, b), puntos, strict=True)
        ]
        critica = demandas[int(np.argmax(razon[a:b]))]
        diseno_col = aci318.DisenoColumna(
            barra=t.barra,
            seccion=sec,
            zunchada=False,
            axial=aci318.resistencia_axial(sec, mat, False),
            critica=critica,
            demandas=demandas,
            esbeltez=esbeltez,
            avisos=avisos + _columna._avisos_seccion(sec, False),
        )
        t.diseno = diseno_col
        _verificar_tramo(t, diseno_col, combinaciones, estabilidad.laterales)
    for r in salida:
        _estado_columna(r)
        _citar(r, norma.id)
    return salida


def _verificar_tramo(
    t: TramoColumnaDiseno,
    r: aci318.DisenoColumna,
    combinaciones: dict[str, dict[str, float]],
    laterales: Sequence[str],
) -> None:
    """Verificaciones y mensajes del tramo (``r`` es su diseño, ``t.diseno``), como los
    de una columna del pórtico."""
    crit = r.critica
    flexo = "ACI 318-19 §10.5.1.1, §22.4"
    mu = math.hypot(crit.Mz, crit.My)
    if mu > 1e-9:
        donde = "con los momentos magnificados" if crit.x is None else f"en x = {crit.x:.3g} m"
        t.verificaciones.append(Verificacion("Flexocompresión", mu, crit.phiMn, "kN·m", flexo))
        t.mensajes.append(f"Manda {crit.combinacion} con Pu = {crit.Pu:.4g} kN {donde}.")
    pu_max = max(d.Pu for d in r.demandas)
    if pu_max > 0:
        t.verificaciones.append(
            Verificacion("Compresión axial", pu_max, r.axial.phiPn_max, "kN", "ACI 318-19 §22.4.2")
        )
    rho = 100.0 * r.seccion.cuantia
    art = "ACI 318-19 §10.6.1.1"
    t.verificaciones.append(Verificacion("Cuantía mínima", 1.0, rho, "%", art))
    t.verificaciones.append(Verificacion("Cuantía máxima", rho, 8.0, "%", art))
    verificaciones, mensajes = _verificar_estabilidad(r.esbeltez, combinaciones, laterales)
    t.verificaciones.extend(verificaciones)
    t.mensajes.extend(mensajes)
    for eje, nombre in (("z", "Mz"), ("y", "My")):
        esb = r.esbeltez.get(crit.combinacion, {}).get(eje)
        if esb is None:
            continue
        if esb.delta_s > 1.0:
            t.mensajes.append(
                f"Piso desplazable para {nombre} (Q = {esb.q:.3f} > 0.05): los momentos de "
                f"viento, empuje y sismo van con δs = {esb.delta_s:.3f} (§6.6.4.6)."
            )
        if esb.esbelta:
            t.mensajes.append(
                f"Esbelta para {nombre}: k·lu/r = {esb.esbeltez:.1f} > {esb.limite:.1f} "
                f"(§6.2.5.1); momentos magnificados con δ = {esb.delta:.3f} (§6.6.4.5)."
            )
    t.mensajes.extend(r.avisos)
    t.estado = "cumple" if r.cumple and all(v.cumple for v in t.verificaciones) else "no cumple"


def _verificar_estabilidad(
    esbeltez: dict[str, dict[str, _columna.MagnificacionEje]],
    combinaciones: dict[str, dict[str, float]],
    laterales: Sequence[str],
) -> tuple[list[Verificacion], list[str]]:
    """Límite de ``Q`` del piso en cada eje: ``δs ≤ 1.5`` en las combinaciones con
    cargas laterales (§6.6.4.6.2) y, en las demás, que el piso sea estable (``Q < 1``)."""
    verificaciones: list[Verificacion] = []
    mensajes: list[str] = []
    q_max = _columna.Q_MAXIMO
    for eje, nombre in (("z", "Mz"), ("y", "My")):
        con = sin = 0.0
        for comb, por_eje in esbeltez.items():
            q = por_eje[eje].q if eje in por_eje else None
            if q is None or not aci318.es_desplazable(q):
                continue
            if any(combinaciones[comb].get(c) for c in laterales):
                con = max(con, q)
            else:
                sin = max(sin, q)
        if con > 0.0:
            art = "ACI 318-19 §6.6.4.6.2"
            verificaciones.append(
                Verificacion(f"Estabilidad del piso ({nombre}), Q", con, q_max, "", art)
            )
        if con > q_max:
            mensajes.append(
                f"El piso es demasiado flexible para {nombre}: Q = {con:.3f} da δs mayor que "
                f"{_columna.LIMITE_DELTA_S:g} (§6.6.4.6.2). Agrandá columnas o vigas, o agregá "
                "muros."
            )
        if sin >= 1.0:
            art = "ACI 318-19 §6.6.4.4.1"
            verificaciones.append(
                Verificacion(f"Estabilidad con carga vertical ({nombre}), Q", sin, 1.0, "", art)
            )
            mensajes.append(
                f"El piso es inestable para {nombre} con la carga vertical: Q = {sin:.3f} ≥ 1."
            )
        elif sin > q_max and con == 0.0:
            mensajes.append(
                f"Piso muy flexible para {nombre}: Q = {sin:.3f}. No hay cargas laterales que "
                "verificar; con viento, δs pasaría de 1.5 (§6.6.4.6.2)."
            )
    return verificaciones, mensajes


def _estado_columna(r: DisenoColumnaFisica) -> None:
    if not r.tramos:
        return
    estados = {t.estado for t in r.tramos}
    if "no cumple" in estados:
        r.estado = "no cumple"
    elif estados == {"cumple"}:
        r.estado = "cumple"
    else:
        r.estado = "pendiente"


@dataclass
class DisenoEdificio:
    """Diseño de todo el edificio (U7): las vigas continuas y las columnas por tramo,
    en el orden del modelo físico. Los muros todavía no se diseñan."""

    vigas: list[DisenoVigaFisica]
    columnas: list[DisenoColumnaFisica]
    #: La envolvente con que se diseñaron las vigas, para editar su armado.
    demandas: DemandasVigas | None = None

    def viga(self, id: int) -> DisenoVigaFisica | None:
        return next((v for v in self.vigas if v.id == id), None)

    def columna(self, id: int) -> DisenoColumnaFisica | None:
        return next((c for c in self.columnas if c.id == id), None)

    def elemento(self, lista: str, id: int) -> DisenoVigaFisica | DisenoColumnaFisica | None:
        """El diseño de la viga o la columna ``id`` (``None`` si no está)."""
        if lista == "vigas":
            return next((v for v in self.vigas if v.id == id), None)
        if lista == "columnas":
            return next((c for c in self.columnas if c.id == id), None)
        return None

    def estado(self, lista: str, id: int) -> str:
        """``"cumple"``, ``"no cumple"`` o ``"pendiente"`` (también los muros y lo que
        no se diseñó)."""
        r = self.elemento(lista, id)
        return "pendiente" if r is None else r.estado

    @property
    def no_cumplen(self) -> list[tuple[str, int]]:
        """``(lista, id)`` de las vigas y columnas que no cumplen."""
        return [("vigas", v.id) for v in self.vigas if v.estado == "no cumple"] + [
            ("columnas", c.id) for c in self.columnas if c.estado == "no cumple"
        ]

    @property
    def pendientes(self) -> list[tuple[str, int]]:
        """``(lista, id)`` de las vigas y columnas sin diseño (por ejemplo, una viga
        apoyada en un muro en todo su largo o una columna que no es de hormigón)."""
        return [("vigas", v.id) for v in self.vigas if v.estado == "pendiente"] + [
            ("columnas", c.id) for c in self.columnas if c.estado == "pendiente"
        ]


def disenar(
    mc: ModeloCalculo,
    resultados: Resultados3D,
    mf: ModeloFisico,
    diseno: dict | None = None,
) -> DisenoEdificio:
    """Diseña todas las vigas (:func:`disenar_vigas`) y todas las columnas
    (:func:`disenar_columnas`) del edificio con los mismos datos. ``resultados``
    viene de ``mc.resolver(combinaciones, envolvente=True)``."""
    combinaciones = {n: resultados.factores(n) for n in resultados.combinaciones}
    estabilidad = EstabilidadEdificio(mc, resultados, combinaciones) if combinaciones else None
    demandas = DemandasVigas(mc, resultados, estabilidad)
    return DisenoEdificio(
        disenar_vigas(mc, resultados, mf, diseno, demandas=demandas),
        disenar_columnas(mc, resultados, mf, diseno, estabilidad=estabilidad),
        demandas,
    )
