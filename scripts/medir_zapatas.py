# SPDX-License-Identifier: GPL-3.0-or-later
"""Banco de tiempos de las zapatas aisladas (``nervi.design.zapatas``).

Arma ``columnas`` columnas con reacciones de servicio y mayoradas de un edificio
(compresión y momentos en las dos direcciones, algunas con despegue) y mide el
dimensionado de todas con ACI 318-19 y con CIRSOC 201-2005.

    python scripts/medir_zapatas.py                  # 200 columnas, 12 combinaciones
    python scripts/medir_zapatas.py --columnas 50
    python scripts/medir_zapatas.py --guardar ref.json    # medidas y armaduras
    python scripts/medir_zapatas.py --comparar ref.json   # falla si cambian

``--comparar`` exige las mismas medidas, diámetros y cantidades de barras y números
con una diferencia relativa menor que ``--tolerancia`` (por defecto 1e-12: solo el
redondeo de la aritmética de doble precisión; ``AGENTS.md`` §2).
"""

from __future__ import annotations

import argparse
import json
import math
import sys
import time
import warnings

import numpy as np

from nervi.design import ModuloExperimentalWarning, aci318, cirsoc201, zapatas


def reacciones(columnas: int, combinaciones: int) -> list[tuple[np.ndarray, np.ndarray]]:
    """Reacciones reproducibles ``(servicio, mayoradas)`` de cada columna."""
    rng = np.random.default_rng(20270102)
    datos = []
    for _ in range(columnas):
        p = rng.uniform(300.0, 2500.0)
        s = np.zeros((combinaciones, 5))
        s[:, 2] = p * rng.uniform(0.7, 1.0, combinaciones)
        s[:, 0:2] = rng.uniform(-0.03, 0.03, (combinaciones, 2)) * p
        s[:, 3:5] = rng.uniform(-0.15, 0.15, (combinaciones, 2)) * p
        datos.append((s, 1.4 * s))
    return datos


def medir(columnas: int, combinaciones: int) -> tuple[dict[str, list[list[float]]], float]:
    suelo = zapatas.Suelo(q_adm=250.0, q_sobre=18.0)
    datos = reacciones(columnas, combinaciones)
    resultados: dict[str, list[list[float]]] = {}
    t0 = time.perf_counter()
    for mat in (aci318.Materiales(fc=25.0), cirsoc201.Materiales(fc=25.0)):
        filas = []
        for serv, may in datos:
            r = zapatas.dimensionar(0.4, 0.4, mat, suelo, serv, may)
            fila = [r.zapata.bx, r.zapata.by, r.zapata.h, r.razon_suelo]
            for a in (r.armadura_x, r.armadura_y):
                fila += [a.diametro, a.n, a.area, a.mu] if a is not None else [0.0] * 4
            if r.punzonado is not None:
                fila += [r.punzonado.vu_max, r.punzonado.phi_vc]
            filas.append(fila)
        resultados[mat.NORMA] = filas
    return resultados, time.perf_counter() - t0


def comparar(a: dict[str, list[list[float]]], b: dict[str, list[list[float]]], tol: float) -> int:
    diferencias = 0
    for norma, filas in b.items():
        for i, (fa, fb) in enumerate(zip(a.get(norma, []), filas, strict=True)):
            if len(fa) != len(fb) or any(
                not math.isclose(x, y, rel_tol=tol, abs_tol=1e-300)
                for x, y in zip(fa, fb, strict=True)
            ):
                print(f"{norma}, columna {i}: {fa} != {fb}")
                diferencias += 1
    return diferencias


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--columnas", type=int, default=200)
    ap.add_argument("--combinaciones", type=int, default=12)
    ap.add_argument("--guardar")
    ap.add_argument("--comparar")
    ap.add_argument("--tolerancia", type=float, default=1e-12)
    args = ap.parse_args()
    warnings.simplefilter("ignore", ModuloExperimentalWarning)
    resultados, t = medir(args.columnas, args.combinaciones)
    print(
        f"{args.columnas} zapatas x 2 normas, {args.combinaciones} combinaciones de servicio"
        f" y {args.combinaciones} mayoradas: dimensionado {t:.3f} s"
    )
    if args.guardar:
        with open(args.guardar, "w", encoding="utf-8") as f:
            json.dump(resultados, f)
    if args.comparar:
        with open(args.comparar, encoding="utf-8") as f:
            ref = json.load(f)
        n = comparar(resultados, ref, args.tolerancia)
        print("igual a la referencia" if n == 0 else f"{n} zapatas distintas")
        return 1 if n else 0
    return 0


if __name__ == "__main__":
    sys.exit(main())
