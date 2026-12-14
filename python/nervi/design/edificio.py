# SPDX-License-Identifier: GPL-3.0-or-later
"""Dimensionamiento del edificio (C5): vigas continuas por elemento físico (experimental).

Tanda 2b de C5 (issues #22 y #23). Cada viga física del modelo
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

Unidades: secciones en mm y MPa, momentos en kN·m, cortantes en kN y abscisas en
la unidad de longitud del modelo. La norma de hormigón es la del proyecto
(``diseno.json``); hoy solo ACI 318-19.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field

import numpy as np

from .. import _core
from ..formato import diseno as _formato_diseno
from ..reparto import A_METROS
from .aci318.cortante import Estribos, ResultadoCortante
from .aci318.flexion import (
    DIAMETROS_COMERCIALES,
    DisposicionBarras,
    ResistenciaFlexion,
    armadura_minima,
)
from .aci318.materiales import Materiales, avisar
from .proyecto import Verificacion, norma_hormigon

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


def _disposicion(t, diametros) -> DisposicionBarras:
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
    mc,
    resultados,
    mf,
    diseno: dict | None = None,
    ids: list[int] | None = None,
    *,
    diametros: tuple[int, ...] = DIAMETROS_COMERCIALES,
) -> list[DisenoVigaFisica]:
    """Diseña como vigas continuas las vigas físicas ``ids`` (por omisión, todas).

    ``mc`` es el :class:`nervi.idealizacion.ModeloCalculo` de ``mf`` y
    ``resultados`` viene de ``mc.resolver(combinaciones, envolvente=True)``.
    ``diseno`` son los datos de ``diseno.json`` (acero, criterios y norma; por
    omisión los de :func:`nervi.formato.diseno.nuevo`); el hormigón de cada viga
    es el de su material en el modelo físico.
    """
    avisar()
    diseno = diseno if diseno is not None else _formato_diseno.nuevo()
    norma = norma_hormigon(diseno)
    if norma.id != "ACI 318-19":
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
            Materiales(fc=r.fc, fy=fy, fyt=fyt)
        except ValueError as e:
            r.mensajes.append(str(e)[0].upper() + str(e)[1:] + ".")
            continue
        lote.append(r)
        barras_lote.append(barras)
    if not lote:
        return salida

    todas = [k for bs in barras_lote for k in bs]
    env = resultados.envolvente_barras(todas)
    b_est = env["barra"]
    cambios = np.flatnonzero(b_est[1:] != b_est[:-1]) + 1
    est_de_barra = np.concatenate([[0], cambios, [b_est.size]]).astype(np.int64)
    barras_de_viga = np.cumsum([0] + [len(bs) for bs in barras_lote], dtype=np.int64)
    origen = [mc.origenes[k] for k in todas]
    inicio = np.array([o.s0 + o.brazo_i for o in origen])
    eje_s = env["x"] + np.repeat(inicio, np.diff(est_de_barra))
    lim = fy / 200_000.0 + 0.003  # εty + 0.003 (§21.2.2, §9.3.3.1)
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
    )
    # Torsión y axil, para avisar: máximo por viga sobre sus estaciones.
    primeras = est_de_barra[barras_de_viga[:-1]]
    t_max = np.maximum.reduceat(np.maximum(np.abs(env["T_max"]), np.abs(env["T_min"])), primeras)
    n_max = np.maximum.reduceat(np.maximum(np.abs(env["N_max"]), np.abs(env["N_min"])), primeras)
    for j, (r, (apoyos, inferior, cortante)) in enumerate(zip(lote, crudo, strict=True)):
        _armar(r, apoyos, inferior, cortante, env, eje_s, diametros, c, fl, fy)
        if t_max[j] * fl > 1e-6:
            r.mensajes.append(
                f"La torsión (|T| hasta {t_max[j] * fl:.3g} kN·m) todavía no se verifica."
            )
        if n_max[j] * 1e3 > 0.1 * r.fc * r.b * r.h:
            r.mensajes.append(
                f"|Nu| = {n_max[j]:.4g} kN > 0.1·f'c·Ag: no se comporta como viga (§9.3.3.1) "
                "y el diseño a flexión simple no aplica."
            )
    return salida


def _armar(
    r: DisenoVigaFisica, apoyos, inferior, cortante, env, eje_s, diametros, c, fl, fy
) -> None:
    flex = "ACI 318-19 §9.5.1.1, §22.2"
    mat = Materiales(fc=r.fc, fy=float(fy))

    def seccion(cara: str, t, comb_clave: str) -> SeccionFlexion:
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
            *datos, req = e
            estribos = Estribos(*datos, requerido=ResultadoCortante(*req))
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
                f"Vu = {vu:.4g} kN supera φ(Vc + 0.66√f'c·bw·d) = {extra[2]:.4g} kN (§22.5.1.2): "
                "hay que agrandar la sección"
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
