# SPDX-License-Identifier: GPL-3.0-or-later
"""Banco de tiempos del sismo normativo por análisis modal espectral (C11, #81).

Arma el edificio de ``scripts/medir_modelo_calculo.py`` (``vanos x vanos`` vanos de
6 x 5 m, ``pisos`` pisos, columnas, vigas y losas) y mide, sobre su modelo de
cálculo: el análisis modal, el sismo de diseño con el espectro de ASCE 7-16 en X e
Y (CQC, 100 % + 30 %, escalado al cortante basal de la norma) y el cálculo de las
combinaciones con ``±E`` y su envolvente en Rust. Comprueba además que las
combinaciones sin sismo dan los mismos números, bit a bit, que sin pasar el sismo.

    python scripts/medir_sismo.py                  # 6 x 6 vanos, 8 pisos
    python scripts/medir_sismo.py --vanos 10 --pisos 20
"""

from __future__ import annotations

import argparse
import time

import numpy as np
from medir_modelo_calculo import edificio

from nervi import idealizacion
from nervi.dinamica import GRAVEDAD, EscaladoASCE7_16, EspectroASCE7_16


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--vanos", type=int, default=6)
    ap.add_argument("--pisos", type=int, default=8)
    ap.add_argument("--modos", type=int, default=12)
    a = ap.parse_args()
    mf = edificio(a.vanos, a.pisos)
    mc = mf.modelo_calculo()
    combs = idealizacion.combinaciones()
    t0 = time.perf_counter()
    modal = mc.modal(n_modos=a.modos)
    t1 = time.perf_counter()
    espectro = EspectroASCE7_16(SDS=1.0, SD1=0.6, TL=8.0, R=8.0, Cd=5.5)
    peso = float(modal.masa_total[0]) * GRAVEDAD
    escalado = EscaladoASCE7_16(peso=peso, S1=0.5, periodo=float(modal.periodos[0]))
    sismo = modal.sismo(espectro, escalado=escalado)
    t2 = time.perf_counter()
    con_e = {
        **combs,
        "1.2D+L+E": {"D": 1.2, "L": 1.0, "E": 1.0},
        "0.9D+E": {"D": 0.9, "E": 1.0},
    }
    r = mc.modelo.resolver(combinaciones=con_e, envolvente=True, sismo={"E": sismo})
    t3 = time.perf_counter()
    base = mc.modelo.resolver(combinaciones=combs, envolvente=True)
    t4 = time.perf_counter()
    for nombre in combs:
        assert np.array_equal(r[nombre].desplazamientos, base[nombre].desplazamientos)
    n_barras = len(mc.modelo.arreglos()["conectividad"])
    print(
        f"{n_barras} barras, {a.modos} modos (T1 = {modal.periodos[0]:.3f} s): "
        f"modal {t1 - t0:.3f} s; sismo X+Y escalado {t2 - t1:.3f} s"
    )
    esc = sismo.escalados or []
    print(
        "escalado: "
        + ", ".join(f"{e['Cs']:.4f} ({e['ecuacion']}), x{e['factor_fuerzas']:.3f}" for e in esc)
    )
    print(
        f"resolver {len(r.combinaciones)} combinaciones con ±E y envolvente: {t3 - t2:.3f} s "
        f"(sin sismo, {len(combs)} combinaciones: {t4 - t3:.3f} s); "
        "combinaciones sin sismo iguales bit a bit"
    )


if __name__ == "__main__":
    main()
