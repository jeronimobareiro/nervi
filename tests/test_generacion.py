# SPDX-License-Identifier: GPL-3.0-or-later
"""Generación automática del edificio (Idea 5, Modelo esencial: M14, M15 y M16).

El criterio principal: el edificio de referencia del #73 armado con la grilla de
ejes, las vigas automáticas y las losas automáticas es el mismo que el armado
elemento por elemento (``tests/test_idealizacion.py``): las mismas vigas y losas, y
el mismo modelo de cálculo con los mismos desplazamientos y reacciones.
"""

from itertools import pairwise

import numpy as np
import pytest
from test_idealizacion import CARGAS, ESPESOR, XS, YS, H, N, edificio

from nervi.fisico import ModeloFisico
from nervi.formato.errores import FormatoError
from nervi.generacion import letras


def generado(longitud="m"):
    """El edificio de referencia con M14, M15 y M16."""
    f = {"m": 1.0, "cm": 100.0, "mm": 1000.0}[longitud]
    mf = ModeloFisico(longitud)
    pisos = [mf.agregar_piso("PB", 0.0)]
    pisos += [mf.agregar_piso(f"P{k}", k * H * f, **CARGAS) for k in range(1, N + 1)]
    h25 = mf.agregar_material("H-25", "hormigon", fc=25.0, E=25_000.0)
    col = mf.agregar_seccion("C 40x40", "rectangular", b=400.0, h=400.0)
    vig = mf.agregar_seccion("V 25x50", "rectangular", b=250.0, h=500.0)
    sep_x = [(b - a) * f for a, b in pairwise(XS)]
    sep_y = [(b - a) * f for a, b in pairwise(YS)]
    mf.agregar_grilla(sep_x, sep_y, vuelo=1.0 * f)
    for abajo, arriba in pairwise(pisos):
        for x in XS:
            for y in YS:
                mf.agregar_columna((x * f, y * f), abajo, arriba, col, h25)
        mf.vigas_automaticas(arriba, vig, h25)
        mf.losas_automaticas(arriba, ESPESOR, h25)
    return mf


def _tramo(v):
    return tuple(sorted((tuple(v["p1"]), tuple(v["p2"]))))


def _contorno(losa):
    return frozenset(tuple(q) for q in losa["contorno"])


def test_grilla_de_ejes():
    mf = ModeloFisico()
    ids = mf.agregar_grilla([6.0, 4.5], [5.0], origen=(1.0, 2.0), vuelo=0.5)
    ejes = mf.lista("ejes")
    assert [e["id"] for e in ejes] == ids
    assert [e["nombre"] for e in ejes] == ["A", "B", "C", "1", "2"]
    assert ejes[0]["p1"] == [1.0, 1.5] and ejes[0]["p2"] == [1.0, 7.5]
    assert ejes[2]["p1"] == [11.5, 1.5] and ejes[2]["p2"] == [11.5, 7.5]
    assert ejes[3]["p1"] == [0.5, 2.0] and ejes[3]["p2"] == [12.0, 2.0]
    assert ejes[4]["p1"] == [0.5, 7.0] and ejes[4]["p2"] == [12.0, 7.0]
    # Una segunda grilla saltea los nombres que ya se usan.
    mf.agregar_grilla([3.0], [3.0], origen=(20.0, 0.0))
    assert [e["nombre"] for e in mf.lista("ejes")][5:] == ["D", "E", "3", "4"]
    # Nombres propios.
    mf.agregar_grilla([], [2.0], origen=(40.0, 0.0), nombres_x=["X"], nombres_y=["a", "b"])
    assert [e["nombre"] for e in mf.lista("ejes")][9:] == ["X", "a", "b"]


def test_grilla_invalida_no_cambia_nada():
    mf = ModeloFisico()
    mf.agregar_grilla([5.0], [5.0])
    antes = mf.a_json()
    with pytest.raises(ValueError):
        mf.agregar_grilla([5.0, 0.0], [5.0])
    with pytest.raises(ValueError):
        mf.agregar_grilla([5.0], [5.0], nombres_x=["A"])
    with pytest.raises(ValueError):
        mf.agregar_grilla([5.0], [5.0], vuelo=-1.0)
    assert mf.a_json() == antes


def test_letras():
    nombres = letras()
    primeros = [next(nombres) for _ in range(28)]
    assert primeros[:3] == ["A", "B", "C"] and primeros[25:] == ["Z", "AA", "AB"]


@pytest.mark.parametrize("longitud", ["m", "cm"])
def test_mismo_edificio_que_elemento_por_elemento(longitud):
    a_mano, gen = edificio(longitud), generado(longitud)
    for lista in ("columnas", "vigas", "losas"):
        assert len(gen.lista(lista)) == len(a_mano.lista(lista)), lista
    for piso in [p["id"] for p in a_mano.lista("pisos")]:
        en_a, en_g = a_mano.en_piso(piso), gen.en_piso(piso)
        assert {_tramo(v) for v in en_g["vigas"]} == {_tramo(v) for v in en_a["vigas"]}
        assert {_contorno(s) for s in en_g["losas"]} == {_contorno(s) for s in en_a["losas"]}
        for s in en_g["losas"]:
            assert s["espesor"] == ESPESOR
    # El mismo modelo de cálculo: mismos desplazamientos y reacciones en cada nudo.
    r_a, r_g = a_mano.modelo_calculo(), gen.modelo_calculo()
    assert r_a.n_barras == r_g.n_barras
    res_a, res_g = r_a.modelo.resolver(), r_g.modelo.resolver()
    idx = {tuple(np.round(p, 9)): k for k, p in enumerate(r_g.nudos)}
    for caso in ("D", "L"):
        ua, ug = res_a[caso].desplazamientos, res_g[caso].desplazamientos
        ra, rg = res_a[caso].reacciones, res_g[caso].reacciones
        for k, p in enumerate(r_a.nudos):
            g = idx[tuple(np.round(p, 9))]
            np.testing.assert_allclose(ug[g], ua[k], rtol=0, atol=1e-9 * np.abs(ua).max())
            np.testing.assert_allclose(rg[g], ra[k], rtol=0, atol=1e-9 * np.abs(ra).max())


def test_no_repite_lo_que_ya_hay():
    mf = generado()
    antes = mf.a_json()
    piso = mf.lista("pisos")[1]["id"]
    v = mf.lista("secciones")[1]["id"]
    h = mf.lista("materiales")[0]["id"]
    assert mf.vigas_automaticas(piso, v, h) == []
    assert mf.losas_automaticas(piso, ESPESOR, h) == []
    assert mf.a_json() == antes


def test_vigas_solo_donde_faltan():
    mf = ModeloFisico()
    pb, p1 = mf.agregar_piso("PB", 0.0), mf.agregar_piso("P1", 3.0)
    h = mf.agregar_material("H-25", "hormigon", fc=25.0)
    c = mf.agregar_seccion("C", "rectangular", b=300.0, h=300.0)
    v = mf.agregar_seccion("V", "rectangular", b=200.0, h=400.0)
    mf.agregar_grilla([4.0, 4.0, 4.0], [5.0])
    # Columnas en A, B y D del eje 1 (falta C) y solo en A del eje 2.
    for x in (0.0, 4.0, 12.0):
        mf.agregar_columna((x, 0.0), pb, p1, c, h)
    mf.agregar_columna((0.0, 5.0), pb, p1, c, h)
    # Una viga a mano de B a D por el eje 1: no hace falta otra ahí.
    mf.agregar_viga(p1, (4.0, 0.0), (12.0, 0.0), v, h)
    ids = mf.vigas_automaticas(p1, v, h)
    nuevas = {_tramo(mf.elemento("vigas", i)) for i in ids}
    assert nuevas == {((0.0, 0.0), (0.0, 5.0)), ((0.0, 0.0), (4.0, 0.0))}
    for i in ids:
        el = mf.elemento("vigas", i)
        assert (el["piso"], el["seccion"], el["material"]) == (p1, v, h)
    # La planta baja también tiene columnas (las que salen hacia arriba).
    assert len(mf.vigas_automaticas(pb, v, h)) == 3


def test_losas_con_muros_y_losa_existente():
    mf = ModeloFisico()
    pb, p1 = mf.agregar_piso("PB", 0.0), mf.agregar_piso("P1", 3.0)
    h = mf.agregar_material("H-25", "hormigon", fc=25.0)
    v = mf.agregar_seccion("V", "rectangular", b=200.0, h=400.0)
    # Tres paños de 4 x 5: el borde izquierdo es un muro y el del medio ya tiene losa.
    mf.agregar_muro((0.0, 0.0), (0.0, 5.0), pb, p1, 200.0, h)
    for x1, x2 in pairwise((0.0, 4.0, 8.0, 12.0)):
        mf.agregar_viga(p1, (x1, 0.0), (x2, 0.0), v, h)
        mf.agregar_viga(p1, (x1, 5.0), (x2, 5.0), v, h)
    for x in (4.0, 8.0, 12.0):
        mf.agregar_viga(p1, (x, 0.0), (x, 5.0), v, h)
    mf.agregar_losa(p1, [(4.0, 0.0), (8.0, 0.0), (8.0, 5.0), (4.0, 5.0)], 150.0, h)
    ids = mf.losas_automaticas(p1, 120.0, h)
    assert [mf.elemento("losas", i)["contorno"] for i in ids] == [
        [[0.0, 0.0], [4.0, 0.0], [4.0, 5.0], [0.0, 5.0]],
        [[8.0, 0.0], [12.0, 0.0], [12.0, 5.0], [8.0, 5.0]],
    ]
    assert mf.area_losa(ids[0]) == 20.0
    # Sin vigas ni muros en la planta baja no hay paños.
    assert mf.losas_automaticas(pb, 120.0, h) == []


def test_material_invalido_no_cambia_nada():
    mf = generado()
    piso = mf.lista("pisos")[1]["id"]
    for losa in mf.en_piso(piso)["losas"]:
        mf.quitar("losas", losa["id"])
    antes = mf.a_json()
    with pytest.raises(FormatoError):
        mf.losas_automaticas(piso, ESPESOR, 999)
    assert mf.a_json() == antes
