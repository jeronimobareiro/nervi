# SPDX-License-Identifier: GPL-3.0-or-later
"""Barras de acero según AISC 360-22 desde Python (``nervi.design.aisc360``).

Los ejemplos de diseño de AISC se verifican a fondo en
``crates/nervi-core/tests/acero_aisc360.rs``; acá se comprueba que la API de Python
llega a los mismos números (kips, in, ksi), sus valores por defecto y sus errores.
"""

from __future__ import annotations

import doctest
import math
import warnings

import numpy as np
import pytest

from nervi import normas
from nervi.design import ModuloExperimentalWarning, aisc360

A992 = aisc360.MaterialAcero(fy=50.0, fu=65.0, e=29000.0, g=11200.0)
PIE = 12.0


def w14x99() -> aisc360.PerfilI:
    a, ix, iy, sx = 29.1, 1110.0, 402.0, 157.0
    cw = 18000.0
    return aisc360.PerfilI(
        d=14.2,
        bf=14.6,
        tf=0.780,
        tw=0.485,
        h=14.2 - 2 * 1.38,
        ho=14.2 - 0.780,
        a=a,
        ix=ix,
        iy=iy,
        sx=sx,
        sy=55.2,
        zx=173.0,
        zy=83.6,
        rx=math.sqrt(ix / a),
        ry=math.sqrt(iy / a),
        j=5.37,
        cw=cw,
        rts=math.sqrt(math.sqrt(iy * cw) / sx),
    )


@pytest.fixture(autouse=True)
def _sin_avisos():
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", ModuloExperimentalWarning)
        yield


def cerca(calculado: float, publicado: float) -> None:
    assert abs(calculado / publicado - 1) < 0.005, (calculado, publicado)


def test_h1b_desde_python():
    # Ejemplo H.1B de AISC: W14x99, L = 14 ft.
    p = w14x99()
    b = aisc360.DatosBarra(lcx=14 * PIE, lcy=14 * PIE)
    r = aisc360.resistencias(p, A992, b)
    cerca(r.compresion.disponible, 1130)
    cerca(r.flexion_x.disponible / PIE, 642)
    cerca(r.flexion_y.disponible / PIE, 311)
    assert r.ala_flexion.clase == "no compacta"
    assert r.flexion_x.articulo.startswith("AISC 360-22 F")
    v = aisc360.verificar(p, A992, b, (-400, 250 * PIE, 80 * PIE, 0, 0))
    cerca(v.razon, 0.929)
    assert v.cumple and v.gobierna == "H1-1a" and v.articulo == "AISC 360-22 H1.1 (H1-1a)"
    a = aisc360.verificar(p, A992, b, (-267, 167 * PIE, 53.3 * PIE, 0, 0), metodo="ASD")
    cerca(a.razon, 0.931)


def test_valores_por_defecto_de_la_barra():
    p = w14x99()
    b = aisc360.DatosBarra(lcx=100.0, lcy=50.0)
    v = b.vector(p)
    assert list(v) == [100.0, 50.0, 50.0, 50.0, 1.0, p.a, 1.0]
    assert aisc360.MaterialAcero(fy=345, fu=450).e == aisc360.E_ACERO


def test_lote_igual_a_una_por_una():
    rng = np.random.default_rng(7)
    p = w14x99()
    barras = []
    sol = []
    for i in range(20):
        lb = (4 + i) * PIE
        barras.append((p, A992, aisc360.DatosBarra(lcx=lb, lcy=lb, cb=1.0 + 0.05 * (i % 4))))
        sol.append(rng.normal(scale=[300, 3000, 1000, 50, 20], size=(30, 5)))
    lote = aisc360.verificar_barras(barras, sol)
    for (perfil, mat, datos), s, v in zip(barras, sol, lote, strict=True):
        assert aisc360.verificar(perfil, mat, datos, s) == v
        assert 0 <= v.fila < 30
        # La fila elegida es la de mayor relación.
        razones = [aisc360.verificar(perfil, mat, datos, f).razon for f in s]
        assert v.razon == max(razones)
        assert v.fila == int(np.argmax(razones))


def test_barra_sin_solicitaciones():
    p = w14x99()
    v = aisc360.verificar_barras([(p, A992, aisc360.DatosBarra(1.0, 1.0))], [np.zeros((0, 5))])
    assert v[0].fila == -1 and v[0].razon == 0.0 and v[0].gobierna == ""


def test_perfil_desde_dimensiones_y_errores():
    p = aisc360.PerfilI.desde_dimensiones(d=300, bf=150, tf=10, tw=6, soldado=True)
    assert p.a == pytest.approx(2 * 150 * 10 + 280 * 6)
    assert p.h == 280 and p.ho == 290
    with pytest.raises(ValueError, match="positiva"):
        aisc360.PerfilI.desde_dimensiones(d=300, bf=150, tf=-1, tw=6)
    with pytest.raises(ValueError, match="método"):
        aisc360.resistencias(p, A992, aisc360.DatosBarra(1, 1), metodo="X")  # type: ignore[arg-type]
    with pytest.raises(ValueError, match="Cb"):
        aisc360.resistencias(p, A992, aisc360.DatosBarra(1, 1, cb=0))
    with pytest.raises(ValueError, match="barra 1"):
        aisc360.verificar_barras(
            [(p, A992, aisc360.DatosBarra(1, 1)), (p, A992, aisc360.DatosBarra(1, 1, u=2))],
            [np.zeros((1, 5)), np.zeros((1, 5))],
        )
    with pytest.raises(ValueError, match="filas"):
        aisc360.verificar(p, A992, aisc360.DatosBarra(1, 1), np.zeros((2, 4)))


def test_aviso_experimental():
    with warnings.catch_warnings(record=True) as w:
        warnings.simplefilter("always")
        aisc360.resistencias(w14x99(), A992, aisc360.DatosBarra(1, 1))
    assert any(issubclass(x.category, ModuloExperimentalWarning) for x in w)


def test_norma_registrada():
    assert normas.obtener("acero", aisc360.NORMA).id == "AISC 360-22"


def test_doctest():
    r = doctest.testmod(aisc360)
    assert r.failed == 0 and r.attempted > 0
