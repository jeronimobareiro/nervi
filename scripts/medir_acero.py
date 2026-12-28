# SPDX-License-Identifier: GPL-3.0-or-later
"""Banco de tiempos de la verificación de barras de acero según AISC 360-22.

Arma un lote determinista de barras I (laminadas y soldadas, de 2 a 12 m) con
``estaciones x combinaciones`` filas de solicitaciones cada una y mide
``nervi.design.aisc360.verificar_barras`` (Rust). Con ``--python`` también mide la
referencia en Python puro (``tests/_referencia_acero_python.py``), que hace el mismo
cálculo barra por barra y fila por fila, y compara los resultados.

    python scripts/medir_acero.py                    # 2000 barras x 11 x 20 filas
    python scripts/medir_acero.py --barras 200 --python
    python scripts/medir_acero.py --guardar ref.json  # relaciones por barra
    python scripts/medir_acero.py --comparar ref.json # falla si cambian

``--comparar`` exige la misma fila y la misma verificación que gobierna en cada barra
y relaciones con una diferencia relativa menor que ``--tolerancia`` (1e-12 por
defecto: solo el redondeo de la doble precisión; ``AGENTS.md`` §2).
"""

from __future__ import annotations

import argparse
import json
import sys
import time
import warnings
from pathlib import Path

import numpy as np

from nervi.design import ModuloExperimentalWarning, aisc360


def lote(
    barras: int, filas: int, semilla: int = 2026
) -> tuple[list[tuple[aisc360.PerfilI, aisc360.MaterialAcero, aisc360.DatosBarra]], list]:
    """Barras I y sus solicitaciones (N, mm, MPa), siempre las mismas para una semilla."""
    rng = np.random.default_rng(semilla)
    acero = aisc360.MaterialAcero(fy=345.0, fu=450.0)
    salida = []
    sol = []
    for i in range(barras):
        soldado = i % 3 == 0
        d = float(rng.uniform(200, 900))
        bf = float(rng.uniform(0.3, 0.6) * d) if d < 500 else float(rng.uniform(180, 400))
        tf = float(rng.uniform(8, 25))
        tw = float(max(d / rng.uniform(25, 150 if soldado else 60), 5.0))
        r = 0.0 if soldado else float(rng.uniform(8, 25))
        perfil = aisc360.PerfilI.desde_dimensiones(d, bf, tf, tw, r, soldado=soldado)
        largo = float(rng.uniform(2000, 12000))
        datos = aisc360.DatosBarra(
            lcx=largo, lcy=largo / rng.integers(1, 4), cb=float(rng.uniform(1.0, 2.3))
        )
        salida.append((perfil, acero, datos))
        escala = [
            0.5 * perfil.a * acero.fy,
            0.4 * perfil.zx * acero.fy,
            0.2 * perfil.zy * acero.fy,
            0.2 * d * tw * acero.fy,
            0.05 * bf * tf * acero.fy,
        ]
        sol.append(rng.normal(scale=escala, size=(filas, 5)))
    return salida, sol


def resumen(v: list[aisc360.Verificacion]) -> list[dict]:
    return [{"razon": x.razon, "fila": x.fila, "gobierna": x.gobierna} for x in v]


def comparar(actual: list[dict], referencia: list[dict], tol: float) -> list[str]:
    errores = []
    if len(actual) != len(referencia):
        return [f"{len(actual)} barras contra {len(referencia)} de la referencia"]
    for i, (a, r) in enumerate(zip(actual, referencia, strict=True)):
        if a["fila"] != r["fila"] or a["gobierna"] != r["gobierna"]:
            errores.append(f"barra {i}: {a} contra {r}")
        elif abs(a["razon"] - r["razon"]) > tol * max(abs(r["razon"]), 1e-300):
            errores.append(f"barra {i}: razón {a['razon']!r} contra {r['razon']!r}")
    return errores


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--barras", type=int, default=2000)
    p.add_argument("--estaciones", type=int, default=11)
    p.add_argument("--combinaciones", type=int, default=20)
    p.add_argument("--repeticiones", type=int, default=5)
    p.add_argument("--python", action="store_true", help="mide y compara la referencia en Python")
    p.add_argument("--guardar", help="guarda las relaciones por barra en este JSON")
    p.add_argument("--comparar", help="compara con un JSON guardado antes")
    p.add_argument("--tolerancia", type=float, default=1e-12)
    a = p.parse_args(argv)
    warnings.simplefilter("ignore", ModuloExperimentalWarning)

    filas = a.estaciones * a.combinaciones
    barras, sol = lote(a.barras, filas)
    tiempos = []
    for _ in range(a.repeticiones):
        t0 = time.perf_counter()
        v = aisc360.verificar_barras(barras, sol)
        tiempos.append(time.perf_counter() - t0)
    print(
        f"{a.barras} barras x {filas} filas ({a.barras * filas} secciones): "
        f"{1e3 * min(tiempos):.1f} ms (mínimo de {a.repeticiones})"
    )
    actual = resumen(v)
    codigo = 0
    if a.python:
        sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tests"))
        import _referencia_acero_python as ref

        t0 = time.perf_counter()
        vr = [ref.verificar(pf, m, d, s) for (pf, m, d), s in zip(barras, sol, strict=True)]
        tp = time.perf_counter() - t0
        print(f"referencia en Python: {1e3 * tp:.1f} ms ({tp / min(tiempos):.0f} veces más)")
        errores = comparar(actual, resumen(vr), a.tolerancia)
        print("Rust y Python dan lo mismo" if not errores else "\n".join(errores[:20]))
        codigo = 1 if errores else 0
    if a.guardar:
        Path(a.guardar).write_text(json.dumps(actual), encoding="utf-8")
    if a.comparar:
        errores = comparar(actual, json.loads(Path(a.comparar).read_text("utf-8")), a.tolerancia)
        print("igual a la referencia" if not errores else "\n".join(errores[:20]))
        codigo = 1 if errores else codigo
    return codigo


if __name__ == "__main__":
    raise SystemExit(main())
