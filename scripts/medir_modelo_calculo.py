# SPDX-License-Identifier: GPL-3.0-or-later
"""Banco de tiempos de la generación del modelo de cálculo desde el edificio (#74).

Arma un edificio de ``vanos x vanos`` vanos de 6 x 5 m por piso, con columnas en
todos los cruces de ejes, vigas en todos los ejes y losas, y mide
``nervi.idealizacion.generar`` separando el reparto de las losas, la
idealización en Rust y el armado del ``Modelo3D``. Con ``--resolver`` mide además
el cálculo con las combinaciones de la norma (``ModeloCalculo.resolver``, casos y
combinaciones en Rust en una sola llamada, C4) y el análisis modal del edificio, y
comprueba el equilibrio: las reacciones verticales suman el peso de las losas y de
las barras. También mide la envolvente 3D de las combinaciones (C5, tanda 1):
resolver con ``envolvente=True`` y armarla por elemento físico para todas las vigas
y columnas, el diseño de todas las vigas como vigas continuas (C5, tanda 2b) y el
de todos los tramos de columna a flexocompresión biaxial (C5, tanda 3). Con
``--resolver`` también el análisis de segundo orden (C6): P-Δ de las combinaciones,
el P-Δ como lo pide la ventana (con la envolvente y el primer orden, #19), índice de
estabilidad de los pisos y carga crítica.

    python scripts/medir_modelo_calculo.py                    # 10 x 10 vanos, 20 pisos
    python scripts/medir_modelo_calculo.py --vanos 4 --pisos 3 --resolver
"""

from __future__ import annotations

import argparse
import math
import time
from itertools import pairwise

from nervi import idealizacion
from nervi.fisico import ModeloFisico


def edificio(vanos: int, pisos: int) -> ModeloFisico:
    mf = ModeloFisico()
    anterior = mf.agregar_piso("PB", 0.0)
    h = mf.agregar_material("H-25", "hormigon", fc=25.0)
    c = mf.agregar_seccion("C 40x40", "rectangular", b=400.0, h=400.0)
    s = mf.agregar_seccion("V 25x50", "rectangular", b=250.0, h=500.0)
    xs = [6.0 * i for i in range(vanos + 1)]
    ys = [5.0 * j for j in range(vanos + 1)]
    for k in range(1, pisos + 1):
        p = mf.agregar_piso(f"P{k}", 3.0 * k, permanente=1.5, sobrecarga=2.0)
        for x in xs:
            for y in ys:
                mf.agregar_columna((x, y), anterior, p, c, h)
        for y in ys:
            for x1, x2 in pairwise(xs):
                mf.agregar_viga(p, (x1, y), (x2, y), s, h)
        for x in xs:
            for y1, y2 in pairwise(ys):
                mf.agregar_viga(p, (x, y1), (x, y2), s, h)
        for x1, x2 in pairwise(xs):
            for y1, y2 in pairwise(ys):
                mf.agregar_losa(p, [(x1, y1), (x2, y1), (x2, y2), (x1, y2)], 120.0, h)
        anterior = p
    return mf


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--vanos", type=int, default=10)
    ap.add_argument("--pisos", type=int, default=20)
    ap.add_argument("--repeticiones", type=int, default=5)
    ap.add_argument("--resolver", action="store_true", help="también resolver y comprobar")
    a = ap.parse_args()
    mf = edificio(a.vanos, a.pisos)
    tiempos, reparto = [], []
    for _ in range(a.repeticiones):
        t0 = time.perf_counter()
        mf.repartir_cargas()
        t1 = time.perf_counter()
        mc = idealizacion.generar(mf)
        tiempos.append(time.perf_counter() - t1)
        reparto.append(t1 - t0)
    n = len(mf.lista("columnas")), len(mf.lista("vigas")), len(mf.lista("losas"))
    print(
        f"{n[0]} columnas, {n[1]} vigas, {n[2]} losas -> {len(mc.nudos)} nudos, "
        f"{mc.n_barras} barras, {len(mc.maestros)} diafragmas"
    )
    print(
        f"generar (con su reparto): mejor {min(tiempos):.3f} s, mediana "
        f"{sorted(tiempos)[len(tiempos) // 2]:.3f} s; de eso, el reparto solo: "
        f"{min(reparto):.3f} s ({a.repeticiones} repeticiones)"
    )
    if a.resolver:
        combs = idealizacion.combinaciones()
        t0 = time.perf_counter()
        r = mc.resolver(combs)
        t1 = time.perf_counter()
        md = mc.modal(n_modos=12)
        t2 = time.perf_counter()
        print(
            f"resolver D, L y {len(combs)} combinaciones: {t1 - t0:.3f} s; "
            f"modal (12 modos): {t2 - t1:.3f} s, T1 = {md.periodos[0]:.4f} s"
        )
        # Segundo orden (C6): P-Δ de cada combinación, estabilidad y carga crítica.
        ultima = {list(combs)[-1]: combs[list(combs)[-1]]}
        t0 = time.perf_counter()
        rp = mc.modelo.resolver(combinaciones=combs, segundo_orden=True)
        t1 = time.perf_counter()
        est = mc.modelo.estabilidad(combs)
        t2 = time.perf_counter()
        critica = mc.modelo.pandeo(*ultima.values())
        t3 = time.perf_counter()
        print(
            f"P-Δ de {len(combs)} combinaciones: {t1 - t0:.3f} s "
            f"(pasos: {list((rp.iteraciones_pdelta or {}).values())}); estabilidad: "
            f"{t2 - t1:.3f} s, Q máximo = {est.indice.max():.4f}; "
            f"carga crítica: {t3 - t2:.3f} s, λ = {critica.factores[0]:.3f}"
        )
        # Como lo pide la ventana con P-Δ prendido (#19): envolvente con su grupo y el
        # primer orden de las mismas combinaciones, en una sola llamada.
        t0 = time.perf_counter()
        rv = mc.resolver(combs, envolvente=True, grupos={"ELU": list(combs)}, segundo_orden=True)
        t1 = time.perf_counter()
        assert rv.primer_orden is not None
        print(f"P-Δ como en la ventana (envolvente y primer orden): {t1 - t0:.3f} s")
        rep = mf.repartir_cargas()
        peso = 25.0 * (
            n[0] * 0.16 * 3.0 + sum(mf.largo_viga(v["id"]) for v in mf.lista("vigas")) * 0.125
        )
        d = rep.total_losas("peso_propio") + rep.total_losas("permanente") + peso
        assert math.isclose(r["D"].reacciones[:, 2].sum(), d, rel_tol=1e-10)
        print("Equilibrio vertical exacto en D.")
        # Lo que la interfaz arma después de calcular (#74): esfuerzos por elemento
        # y la escena 3D con el diagrama de momentos.
        c = r[list(combs)[1]]  # 1.2D + 1.6L
        t0 = time.perf_counter()
        for lista in ("vigas", "columnas", "muros"):
            mc.resumen(c, lista)
        t1 = time.perf_counter()
        try:
            from nervi.gui import escena3d
        except ImportError:
            escena3d = None
        if escena3d is not None:
            escena3d.armar_edificio(mc, mf, r, c, "M", "ambos")
        t2 = time.perf_counter()
        print(f"resumen por elemento: {t1 - t0:.3f} s; escena 3D: {t2 - t1:.3f} s")
        # Envolvente 3D sobre las combinaciones, calculada en Rust en la misma
        # llamada, y por elemento físico (C5, tanda 1).
        t0 = time.perf_counter()
        re = mc.resolver(combs, envolvente=True)
        t1 = time.perf_counter()
        n_el = 0
        for lista in ("vigas", "columnas"):
            for e in mf.lista(lista):
                mc.envolvente(re, lista, e["id"])
                n_el += 1
        t2 = time.perf_counter()
        print(
            f"resolver con envolvente: {t1 - t0:.3f} s "
            f"({len(re.envolvente()['x'])} estaciones); "
            f"envolvente de {n_el} elementos: {t2 - t1:.3f} s"
        )
        from nervi.design.edificio import disenar_vigas

        t0 = time.perf_counter()
        vigas = disenar_vigas(mc, re, mf)
        t1 = time.perf_counter()
        cumplen = sum(v.estado == "cumple" for v in vigas)
        print(f"diseño de {len(vigas)} vigas continuas: {t1 - t0:.3f} s ({cumplen} cumplen)")
        from nervi.design.edificio import disenar_columnas

        t0 = time.perf_counter()
        columnas = disenar_columnas(mc, re, mf)
        t1 = time.perf_counter()
        tramos = [t for col in columnas for t in col.tramos]
        cumplen = sum(t.estado == "cumple" for t in tramos)
        print(f"diseño de {len(tramos)} tramos de columna: {t1 - t0:.3f} s ({cumplen} cumplen)")


if __name__ == "__main__":
    main()
