# SPDX-License-Identifier: GPL-3.0-or-later
"""Deformada muestreada a lo largo de las barras (Idea 13) desde Python.

Se compara con lo que ya calcula el motor: los desplazamientos locales ``u, v, w`` y
el giro de torsión ``rx`` de los diagramas en las estaciones equidistantes (las
mismas secciones exactas), los desplazamientos de los nudos en los extremos y los
modos. Las pruebas de la elástica contra fórmulas cerradas están en
``crates/nervi-core/tests/deformada_3d.rs``.
"""

from __future__ import annotations

import numpy as np
import pytest

from nervi import ejemplos
from nervi.deformada import CON_SIGNO, VARIABLES

COMB = {"C1": {"D": 1.2, "L": 1.6}, "C2": {"D": 0.9, "L": 0.5}}


@pytest.fixture(scope="module")
def mc():
    return ejemplos.edificio().modelo_calculo()


@pytest.fixture(scope="module")
def res(mc):
    return mc.resolver(COMB)


def _en_locales(res, d, barra):
    sel = d.barra == barra
    return d.x[sel], d.desplazamiento[sel] @ res.ejes[barra].T, d.giro[sel] @ res.ejes[barra].T


@pytest.mark.parametrize("nombre", ["D", "L", "C1"])
def test_coincide_con_las_estaciones_de_los_diagramas(res, nombre):
    # 11 estaciones equidistantes = 10 tramos: los mismos puntos.
    d = res.deformada(nombre, n_tramos=res.n_estaciones - 1)
    escala = np.abs(d.desplazamiento).max()
    for barra in range(len(res.ejes)):
        x, u, r = _en_locales(res, d, barra)
        diag = res[nombre].diagrama(barra)
        for k, xk in enumerate(x):
            j = np.flatnonzero(np.isclose(diag["x"], xk, rtol=0, atol=1e-12))[0]
            for c, clave in enumerate("uvw"):
                assert u[k, c] == pytest.approx(diag[clave][j], abs=1e-11 * escala)
            assert r[k, 0] == pytest.approx(diag["rx"][j], abs=1e-11 * escala)


def test_extremos_y_variables(res):
    d = res.deformada("C1")
    assert d.valores.shape == (len(res.ejes) * 13, 6)
    assert VARIABLES == ("U", "Ux", "Uy", "Uz", "Rz", "D")
    assert CON_SIGNO == {"Ux", "Uy", "Uz", "Rz"}
    u = d.valor("U")
    assert np.array_equal(u, np.linalg.norm(d.desplazamiento, axis=1))
    punto, valor = d.extremo("U")
    assert valor == u.max() and u[punto] == valor
    punto, valor = d.extremo("Uz")
    assert abs(valor) == np.abs(d.valor("Uz")).max()
    barra, deriva = d.deriva_maxima()
    assert deriva == np.nanmax(d.deriva)
    assert d.deriva[barra] == deriva
    assert np.array_equal(d.puntos(0.5, 10.0), d.posicion + 5.0 * d.desplazamiento)
    with pytest.raises(ValueError, match="desconocida"):
        d.valor("Q")


def test_combinacion_armada_en_python_es_la_misma(res):
    resuelta = res.deformada("C1")
    armada = res.deformada("otra", factores=COMB["C1"])
    assert np.allclose(
        armada.desplazamiento,
        resuelta.desplazamiento,
        rtol=0,
        atol=1e-12 * np.abs(resuelta.desplazamiento).max(),
    )
    with pytest.raises(ValueError, match="desconocidos"):
        res.deformada("otra", factores={"Z": 1.0})
    with pytest.raises(KeyError):
        res.deformada("no existe")


def test_extremos_de_barra_son_los_desplazamientos_de_los_nudos(mc, res):
    d = res.deformada("D", n_tramos=4)
    u = res["D"].desplazamientos
    escala = np.abs(u).max()
    con = mc.modelo.arreglos()
    sin_brazos = ~np.any(con["brazos"][:, :3] != 0, axis=1)
    assert sin_brazos.any()
    for barra, (i, _j) in enumerate(con["conectividad"]):
        if not sin_brazos[barra]:
            continue
        p = barra * 5
        assert np.allclose(d.desplazamiento[p], u[i, :3], rtol=0, atol=1e-11 * escala)


def test_modo_y_segundo_orden(mc):
    modal = mc.modal({"D": 1.0}, 3)
    d = modal.deformada(0, n_tramos=6)
    assert d.nombre == "Modo 1"
    assert np.abs(d.desplazamiento).max() > 0
    with pytest.raises(IndexError):
        modal.deformada(3)
    r2 = mc.resolver(COMB, segundo_orden=True)
    d2 = r2.deformada("C1", n_tramos=10)
    escala = np.abs(d2.desplazamiento).max()
    for barra in range(len(r2.ejes)):
        x, u, _r = _en_locales(r2, d2, barra)
        diag = r2["C1"].diagrama(barra)
        for k, xk in enumerate(x):
            j = np.flatnonzero(np.isclose(diag["x"], xk, rtol=0, atol=1e-12))[0]
            assert u[k, 1] == pytest.approx(diag["v"][j], abs=1e-11 * escala)
    with pytest.raises(ValueError, match="superposición"):
        r2.deformada("otra", factores={"D": 1.0})
