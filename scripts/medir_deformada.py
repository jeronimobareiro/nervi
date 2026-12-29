# SPDX-License-Identifier: GPL-3.0-or-later
"""Banco de tiempos de la deformada muestreada a lo largo de las barras (Idea 13).

Arma el edificio de ``scripts/medir_modelo_calculo.py`` (``vanos x vanos`` vanos de
6 x 5 m por piso), lo resuelve una vez con las combinaciones de la norma y mide
``Resultados3D.deformada`` (todo en Rust: elástica exacta en ``n_tramos`` tramos por
barra, giros, variables, extremos y deriva de cada columna) en un caso, en una
combinación y en el primer modo. Es lo que pide la ventana de deformada cada vez que
se elige un caso. Mide además el pórtico de referencia (edificio de ejemplo de 4
pisos) para informar en el PR.

    python scripts/medir_deformada.py                  # 10 x 10 vanos, 20 pisos
    python scripts/medir_deformada.py --vanos 4 --pisos 3 --tramos 12
"""

from __future__ import annotations

import argparse
import statistics
import time
from collections.abc import Callable

from medir_modelo_calculo import edificio

from nervi import ejemplos, idealizacion
from nervi.fisico import ModeloFisico


def medir(f: Callable[[], object], repeticiones: int) -> float:
    tiempos = []
    for _ in range(repeticiones):
        t0 = time.perf_counter()
        f()
        tiempos.append(time.perf_counter() - t0)
    return statistics.median(tiempos)


def informe(nombre: str, mf: ModeloFisico, tramos: int, repeticiones: int) -> None:
    mc = mf.modelo_calculo()
    combinaciones = idealizacion.combinaciones(casos=idealizacion.casos_de(mf))
    t0 = time.perf_counter()
    res = mc.resolver(combinaciones)
    t_res = time.perf_counter() - t0
    caso = res.casos[0]
    comb = res.combinaciones[0]
    modal = mc.modal({"D": 1.0, "L": 0.25}, 1)
    t_caso = medir(lambda: res.deformada(caso, n_tramos=tramos), repeticiones)
    t_comb = medir(lambda: res.deformada(comb, n_tramos=tramos), repeticiones)
    t_modo = medir(lambda: modal.deformada(0, n_tramos=tramos), repeticiones)
    puntos = mc.n_barras * (tramos + 1)
    print(
        f"{nombre}: {mc.n_barras} barras, {len(res.casos)} casos, "
        f"{len(res.combinaciones)} combinaciones, {puntos} puntos"
    )
    print(f"  resolver (una vez)       {1e3 * t_res:9.2f} ms")
    print(f"  deformada de un caso     {1e3 * t_caso:9.2f} ms")
    print(f"  deformada de {comb!r:12} {1e3 * t_comb:9.2f} ms")
    print(f"  deformada del modo 1     {1e3 * t_modo:9.2f} ms")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--vanos", type=int, default=10)
    ap.add_argument("--pisos", type=int, default=20)
    ap.add_argument("--tramos", type=int, default=12)
    ap.add_argument("--repeticiones", type=int, default=5)
    a = ap.parse_args()
    informe("Pórtico de referencia (ejemplo, 4 pisos)", ejemplos.edificio(), a.tramos, 20)
    informe(
        f"Edificio {a.vanos} x {a.vanos} vanos, {a.pisos} pisos",
        edificio(a.vanos, a.pisos),
        a.tramos,
        a.repeticiones,
    )


if __name__ == "__main__":
    main()
