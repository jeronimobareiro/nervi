# SPDX-License-Identifier: GPL-3.0-or-later
"""Comparación cruzada: el motor en Rust contra la referencia en Python puro
(``_referencia_acero_python.py``), en un lote de barras I laminadas y soldadas que
recorre todas las ramas (secciones compactas, no compactas y esbeltas; pandeo
lateral inelástico y elástico; tracción y compresión)."""

from __future__ import annotations

import sys
import warnings
from pathlib import Path

import _referencia_acero_python as ref  # junto a esta prueba (rootdir de pytest)

from nervi.design import ModuloExperimentalWarning, aisc360

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import medir_acero


def test_rust_igual_a_python():
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", ModuloExperimentalWarning)
        barras, sol = medir_acero.lote(1500, 10, semilla=11)
        rust = aisc360.verificar_barras(barras, sol)
        clases = set()
        for (p, m, d), s, v in zip(barras, sol, rust, strict=True):
            r = ref.verificar(p, m, d, s)
            assert v.fila == r.fila and v.gobierna == r.gobierna and v.articulo == r.articulo
            for a, b in (
                (v.razon, r.razon),
                (v.razon_h1, r.razon_h1),
                (v.razon_corte_alma, r.razon_corte_alma),
                (v.razon_corte_alas, r.razon_corte_alas),
            ):
                assert abs(a - b) <= 1e-12 * max(abs(b), 1e-300), (a, b)
            res = aisc360.resistencias(p, m, d)
            clases.add((res.ala_flexion.clase, res.alma_flexion.clase))
            clases.add(("plt", res.flexion_x.estado))
    # El lote pasa por las ramas principales.
    for alma in ("compacta", "no compacta", "esbelta"):
        assert any(c[1] == alma for c in clases if c[0] != "plt"), clases
    assert ("plt", "pandeo lateral-torsional") in clases
