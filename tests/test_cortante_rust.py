# SPDX-License-Identifier: GPL-3.0-or-later
"""Comparación cruzada: cortante de vigas en Rust contra la versión en Python.

El cálculo de ``nervi.design.aci318.cortante`` pasó a
``nervi_core::diseno::cortante`` (C5, tanda 2a, entrada 2026-12-10-02). Estas
pruebas comparan bit a bit contra la versión anterior en Python
(``_referencia_cortante_python.py``), en una grilla de materiales, secciones,
cortantes y cuantías, incluidos los errores y sus mensajes.
"""

import itertools
import warnings

import _referencia_cortante_python as ref  # junto a esta prueba (rootdir de pytest)
import pytest

from nervi.design.aci318 import Materiales, cortante

MATERIALES = [
    Materiales(fc=21),
    Materiales(fc=25, fyt=280),
    Materiales(fc=30, fy=500, fyt=420, lam=0.85),
    Materiales(fc=40, lam=0.75),
    Materiales(fc=90),
    Materiales(fc=25, fy=500),
]
ESTRIBOS = [((8, 10, 12), (2,)), ((10,), (2, 4)), ((6,), (2,))]


@pytest.fixture(autouse=True)
def _sin_avisos():
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        yield


def _correr(f, *args, **kw):
    try:
        r = f(*args, **kw)
    except ValueError as e:
        return ("error", str(e))
    if r is None:
        return None
    return repr(r)


@pytest.mark.parametrize("mat", MATERIALES, ids=lambda m: f"fc{m.fc}-fy{m.fy}-fyt{m.fyt}")
def test_igual_bit_a_bit_a_la_version_en_python(mat):
    for b, d, vu, rho in itertools.product(
        [200, 250, 300, 450],
        [250, 400, 555.5, 900],
        [0, 5, 30, 80.5, 150, 300, 600, 1200],
        [None, 0.002, 0.0123],
    ):
        assert _correr(cortante.armadura_cortante, vu, b, d, mat, rho_w=rho) == _correr(
            ref.armadura_cortante, vu, b, d, mat, rho_w=rho
        )
        for dia, ramas in ESTRIBOS:
            kw = {"rho_w": rho, "diametros": dia, "ramas": ramas}
            assert _correr(cortante.elegir_estribos, vu, b, d, mat, **kw) == _correr(
                ref.elegir_estribos, vu, b, d, mat, **kw
            )
        assert cortante.separacion_maxima(vu, b, d, mat) == ref.separacion_maxima(vu, b, d, mat)
