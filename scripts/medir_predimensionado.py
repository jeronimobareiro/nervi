# SPDX-License-Identifier: GPL-3.0-or-later
"""Banco de tiempos del predimensionado (C8, #82).

Arma un edificio de ``vanos x vanos`` losas de 6 x 5 m por piso, con vigas en todos
los ejes y columnas en cada cruce de la base al último piso, y mide
``nervi.predimensionado.predimensionar`` (losas, vigas y columnas por área de
tributaria con la sobrecarga reducida, por las vigas del reparto). Comprueba además
que el área tributaria que llega a las columnas es entera la de las losas.

    python scripts/medir_predimensionado.py                 # 10 x 10 vanos, 20 pisos
    python scripts/medir_predimensionado.py --vanos 4 --pisos 3
"""

from __future__ import annotations

import argparse
import math
import time
from itertools import pairwise

from nervi.fisico import ModeloFisico
from nervi.predimensionado import predimensionar


def edificio(vanos: int, pisos: int) -> ModeloFisico:
    mf = ModeloFisico()
    base = mf.agregar_piso("PB", 0.0)
    of = mf.agregar_destino("Oficinas", clave="oficina", valor=2.5)
    h = mf.agregar_material("H-25", "hormigon", fc=25.0)
    s = mf.agregar_seccion("V 25x50", "rectangular", b=250.0, h=500.0)
    c = mf.agregar_seccion("C 40x40", "rectangular", b=400.0, h=400.0)
    xs = [6.0 * i for i in range(vanos + 1)]
    ys = [5.0 * j for j in range(vanos + 1)]
    ultimo = base
    for k in range(1, pisos + 1):
        p = mf.agregar_piso(f"P{k}", 3.0 * k, permanente=1.5, destino=of)
        ultimo = p
        for y in ys:
            for x1, x2 in pairwise(xs):
                mf.agregar_viga(p, (x1, y), (x2, y), s, h)
        for x in xs:
            for y1, y2 in pairwise(ys):
                mf.agregar_viga(p, (x, y1), (x, y2), s, h)
        for x1, x2 in pairwise(xs):
            for y1, y2 in pairwise(ys):
                mf.agregar_losa(p, [(x1, y1), (x2, y1), (x2, y2), (x1, y2)], 120.0, h)
    for x in xs:
        for y in ys:
            mf.agregar_columna((x, y), base, ultimo, c, h)
    return mf


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--vanos", type=int, default=10)
    ap.add_argument("--pisos", type=int, default=20)
    ap.add_argument("--repeticiones", type=int, default=5)
    a = ap.parse_args()
    mf = edificio(a.vanos, a.pisos)
    tiempos = []
    r = None
    for _ in range(a.repeticiones):
        t0 = time.perf_counter()
        r = predimensionar(mf, reducir_sobrecarga=True)
        tiempos.append(time.perf_counter() - t0)
    assert r is not None
    area = sum(t.area_piso for pc in r.columnas for t in pc.tramos)
    esperada = 30.0 * a.vanos**2 * a.pisos
    if not math.isclose(area, esperada, rel_tol=1e-12):
        raise SystemExit(f"el área tributaria no cierra: {area} != {esperada}")
    tiempos.sort()
    print(
        f"{len(r.losas)} losas, {len(r.vigas)} vigas, {len(r.columnas)} columnas: "
        f"mejor {tiempos[0]:.3f} s, mediana {tiempos[len(tiempos) // 2]:.3f} s "
        f"({a.repeticiones} repeticiones). Área tributaria completa."
    )


if __name__ == "__main__":
    main()
