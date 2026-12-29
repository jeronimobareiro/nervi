# SPDX-License-Identifier: GPL-3.0-or-later
"""Banco de tiempos de la generación automática del edificio (Idea 5: M14, M15, M16).

Arma una planta de ``vanos x vanos`` paños de 6 x 5 m: la grilla de ejes en un paso
(M14), una columna en cada cruce, las vigas automáticas (M15) y las losas
automáticas (M16), y mide cada paso, más la revisión de geometría (M32) y la fusión
de nudos (M33) del resultado. Además mide la herramienta *Losa* con un clic
(``pano_en``) en paños al azar y comprueba que cada losa automática es el paño que
da ``pano_en`` con un punto de adentro.

Con ``--guardar`` escribe los contornos de ``pano_en`` en un JSON, y con
``--comparar`` los compara con los de otra versión: tienen que ser bit a bit iguales.

    python scripts/medir_generacion.py                 # 40 x 40 vanos
    python scripts/medir_generacion.py --vanos 10 --guardar antes.json
    python scripts/medir_generacion.py --vanos 10 --comparar antes.json
"""

from __future__ import annotations

import argparse
import json
import random
import time
from itertools import pairwise

from nervi.enganche import pano_en

_Punto = tuple[float, float]
_Segmento = tuple[_Punto, _Punto]


def segmentos_planta(vanos: int) -> tuple[list[_Segmento], list[float], list[float]]:
    xs = [6.0 * i for i in range(vanos + 1)]
    ys = [5.0 * j for j in range(vanos + 1)]
    seg = [((a, y), (b, y)) for y in ys for a, b in pairwise(xs)]
    seg += [((x, a), (x, b)) for x in xs for a, b in pairwise(ys)]
    return seg, xs, ys


def medir_pano_en(vanos: int, clics: int) -> tuple[float, list[list[_Punto] | None]]:
    seg, xs, ys = segmentos_planta(vanos)
    rnd = random.Random(1)
    puntos = [(rnd.uniform(0, xs[-1]), rnd.uniform(0, ys[-1])) for _ in range(clics)]
    t0 = time.perf_counter()
    contornos = [pano_en(seg, p) for p in puntos]
    return (time.perf_counter() - t0) / clics, contornos


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--vanos", type=int, default=40)
    ap.add_argument("--clics", type=int, default=50, help="clics de la herramienta Losa")
    ap.add_argument("--guardar", help="JSON donde guardar los contornos de pano_en")
    ap.add_argument("--comparar", help="JSON de otra versión para comparar")
    a = ap.parse_args()

    t_clic, contornos = medir_pano_en(a.vanos, a.clics)
    print(f"Planta de {a.vanos} x {a.vanos} vanos")
    print(f"  Losa con un clic (pano_en): {t_clic * 1e3:8.2f} ms por clic")
    if a.guardar:
        with open(a.guardar, "w", encoding="utf-8") as f:
            json.dump(contornos, f)
    if a.comparar:
        with open(a.comparar, encoding="utf-8") as f:
            otros = json.load(f)
        iguales = [list(map(list, c)) if c else c for c in contornos] == otros
        print(f"  Contornos iguales a {a.comparar}: {'sí' if iguales else 'NO'}")
        if not iguales:
            raise SystemExit(1)

    try:
        from nervi.fisico import ModeloFisico
    except ImportError:  # versión anterior a la generación automática
        return
    if not hasattr(ModeloFisico, "agregar_grilla"):
        return
    mf = ModeloFisico()
    pb, p1 = mf.agregar_piso("PB", 0.0), mf.agregar_piso("P1", 3.0)
    h = mf.agregar_material("H-25", "hormigon", fc=25.0)
    c = mf.agregar_seccion("C 40x40", "rectangular", b=400.0, h=400.0)
    v = mf.agregar_seccion("V 25x50", "rectangular", b=250.0, h=500.0)
    t0 = time.perf_counter()
    mf.agregar_grilla([6.0] * a.vanos, [5.0] * a.vanos)
    t_grilla = time.perf_counter() - t0
    for x in range(a.vanos + 1):
        for y in range(a.vanos + 1):
            mf.agregar_columna((6.0 * x, 5.0 * y), pb, p1, c, h)
    t0 = time.perf_counter()
    vigas = mf.vigas_automaticas(p1, v, h)
    t_vigas = time.perf_counter() - t0
    t0 = time.perf_counter()
    losas = mf.losas_automaticas(p1, 120.0, h)
    t_losas = time.perf_counter() - t0
    print(f"  Grilla de ejes (M14):      {t_grilla * 1e3:8.2f} ms, {2 * a.vanos + 2} ejes")
    print(f"  Vigas automáticas (M15):   {t_vigas * 1e3:8.2f} ms, {len(vigas)} vigas")
    print(f"  Losas automáticas (M16):   {t_losas * 1e3:8.2f} ms, {len(losas)} losas")
    assert len(vigas) == 2 * a.vanos * (a.vanos + 1)
    assert len(losas) == a.vanos * a.vanos
    # Cada losa automática es el paño que da la herramienta Losa con un clic adentro.
    seg, _, _ = segmentos_planta(a.vanos)
    rnd = random.Random(2)
    for i in rnd.sample(losas, min(20, len(losas))):
        contorno = [tuple(q) for q in mf.elemento("losas", i)["contorno"]]
        cx = sum(q[0] for q in contorno) / len(contorno)
        cy = sum(q[1] for q in contorno) / len(contorno)
        assert pano_en(seg, (cx, cy)) == contorno
    print("  Cada losa automática es el paño de la herramienta Losa: sí")
    # Revisión de geometría (M32) y fusión de nudos (M33) sobre la misma planta.
    if hasattr(mf, "revisar_geometria"):
        t0 = time.perf_counter()
        problemas = mf.revisar_geometria()
        t_rev = time.perf_counter() - t0
        t0 = time.perf_counter()
        r = mf.fusionar_nudos()
        t_fus = time.perf_counter() - t0
        n = len(mf)
        print(f"  Revisión de geometría (M32): {t_rev * 1e3:6.2f} ms, {n} elementos, ", end="")
        print(f"{len(problemas)} problemas")
        print(f"  Fusionar nudos (M33):        {t_fus * 1e3:6.2f} ms, {r['puntos']} movidos")
        assert problemas == [] and r["puntos"] == 0
    # Elegir con ventana y con cruce (M1) toda la planta y la mitad.
    try:
        from nervi.seleccion import en_rectangulo
    except ImportError:
        return
    lado = a.vanos * 6.0  # cubre la grilla de arriba (6 x 5 m)
    for nombre, e1, e2, cruce in (
        ("ventana, toda la planta", (-1.0, -1.0), (lado + 1, lado + 1), False),
        ("cruce, la mitad", (lado / 2, lado + 1), (-1.0, -1.0), True),
    ):
        t0 = time.perf_counter()
        elegidos = en_rectangulo(mf, p1, e1, e2, cruce)
        t = time.perf_counter() - t0
        print(f"  Elegir con {nombre} (M1): {t * 1e3:6.2f} ms, {len(elegidos)} elementos")


if __name__ == "__main__":
    main()
