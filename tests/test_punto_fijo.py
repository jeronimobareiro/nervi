# SPDX-License-Identifier: GPL-3.0-or-later
"""Punto fijo de las columnas (issue #144): formato ``fisico`` 7, API de
:class:`nervi.fisico.ModeloFisico` y columna excéntrica en el modelo de cálculo."""

import math

import numpy as np
import pytest

from nervi import idealizacion
from nervi.fisico import ModeloFisico
from nervi.formato import fisico as fmt
from nervi.formato.errores import FormatoError


def _base(longitud: str = "m") -> tuple[ModeloFisico, dict]:
    mf = ModeloFisico(longitud)
    p = [
        mf.agregar_piso(n, 3.0 * k * (100.0 if longitud == "cm" else 1.0))
        for k, n in enumerate(("PB", "P1", "P2"))
    ]
    h = mf.agregar_material("H-25", "hormigon", fc=25.0)
    c40 = mf.agregar_seccion("C 40x30", "rectangular", b=400.0, h=300.0)
    c30 = mf.agregar_seccion("C 30x30", "rectangular", b=300.0, h=300.0)
    d50 = mf.agregar_seccion("D 50", "circular", d=500.0)
    v = mf.agregar_seccion("V 25x50", "rectangular", b=250.0, h=500.0)
    return mf, {"p": p, "h": h, "c40": c40, "c30": c30, "d50": d50, "v": v}


# --- Formato y API ----------------------------------------------------------------------
def test_fijos_y_excentricidad():
    assert set(fmt.FIJOS) == {"centro", "x-", "x+", "y-", "y+", "x-y-", "x+y-", "x-y+", "x+y+"}
    assert fmt.excentricidad("centro", 400.0, 300.0, 37.0) == (0.0, 0.0)
    assert fmt.excentricidad("x-y-", 400.0, 300.0, 0.0) == (200.0, 150.0)
    assert fmt.excentricidad("y+", 400.0, 300.0, 0.0) == (0.0, -150.0)
    # Girada 90°: el x local apunta a +Y, así que la cara +x queda arriba del eje.
    ex, ey = fmt.excentricidad("x+", 600.0, 200.0, 90.0)
    assert math.isclose(ex, 0.0, abs_tol=1e-12) and math.isclose(ey, -300.0)
    assert fmt.dimensiones({"forma": "circular", "d": 500.0}) == (500.0, 500.0)


def test_se_guarda_el_punto_fijo_y_centro_no_escribe_la_clave():
    mf, d = _base()
    a = mf.agregar_columna((0.0, 0.0), d["p"][0], d["p"][1], d["c40"], d["h"], fijo="x-y-")
    b = mf.agregar_columna((5.0, 0.0), d["p"][0], d["p"][1], d["c40"], d["h"], fijo="centro")
    assert mf.elemento("columnas", a)["fijo"] == "x-y-"
    assert "fijo" not in mf.elemento("columnas", b)
    assert ModeloFisico.desde_json(mf.a_json()).a_json() == mf.a_json()


def test_punto_fijo_invalido():
    mf, d = _base()
    with pytest.raises(FormatoError) as e:
        mf.agregar_columna((0.0, 0.0), d["p"][0], d["p"][1], d["c40"], d["h"], fijo="esquina")
    assert e.value.ruta.endswith(".fijo")
    mf.agregar_columna((0.0, 0.0), d["p"][0], d["p"][1], d["c40"], d["h"])
    with pytest.raises(FormatoError):
        mf.editar("columnas", 1, fijo="norte")
    assert "fijo" not in mf.elemento("columnas", 1)


def test_centro_de_la_columna_en_cada_unidad():
    for longitud, escala in (("m", 1.0), ("cm", 100.0)):
        mf, d = _base(longitud)
        c = mf.agregar_columna((1.0, 2.0), d["p"][0], d["p"][1], d["c40"], d["h"], fijo="x-y+")
        cx, cy = mf.centro_columna(c)
        assert math.isclose(cx, 1.0 + 0.2 * escala) and math.isclose(cy, 2.0 - 0.15 * escala)


def test_cambiar_la_seccion_o_el_angulo_mantiene_el_punto_fijo():
    mf, d = _base()
    c = mf.agregar_columna((0.0, 0.0), d["p"][0], d["p"][1], d["c30"], d["h"], fijo="y-")
    assert mf.centro_columna(c) == (0.0, 0.15)
    mf.editar("columnas", c, seccion=d["c40"])
    assert mf.elemento("columnas", c)["punto"] == [0.0, 0.0]
    assert mf.centro_columna(c) == (0.0, 0.15)
    mf.editar("columnas", c, angulo=90.0)
    cx, cy = mf.centro_columna(c)
    assert math.isclose(cx, -0.15) and math.isclose(cy, 0.0, abs_tol=1e-12)


def test_cambiar_el_punto_fijo_mantiene_el_punto():
    """Con ``editar(fijo=...)`` el punto queda donde estaba (es el nudo adonde llegan
    las vigas) y la columna se acomoda: por la esquina +x +y, el eje pasa a
    (-0.2, -0.15) del punto."""
    mf, d = _base()
    c = mf.agregar_columna((2.0, 3.0), d["p"][0], d["p"][1], d["c40"], d["h"])
    mf.editar("columnas", c, fijo="x+y+")
    assert mf.elemento("columnas", c)["punto"] == [2.0, 3.0]
    cx, cy = mf.centro_columna(c)
    assert math.isclose(cx, 1.8) and math.isclose(cy, 2.85)


def test_centro_por_tramo():
    mf, d = _base()
    c = mf.agregar_columna(
        (0.0, 0.0),
        d["p"][0],
        d["p"][2],
        d["c40"],
        d["h"],
        fijo="x-",
        tramos=[(d["p"][1], d["c30"])],
    )
    assert mf.centro_columna(c) == (0.2, 0.0)
    assert mf.centro_columna(c, d["p"][1]) == (0.2, 0.0)  # el tramo que llega a P1 es el de abajo
    assert mf.centro_columna(c, d["p"][2]) == (0.15, 0.0)


# --- Modelo de cálculo --------------------------------------------------------------------
def _columna_sola(fijo: str | None, punto) -> tuple[ModeloFisico, int]:
    mf, d = _base()
    c = mf.agregar_columna(punto, d["p"][0], d["p"][1], d["c40"], d["h"], fijo=fijo)
    return mf, c


def test_columna_excentrica_aislada_contra_la_centrada():
    """Una ménsula de 40x30 con su peso propio. Ubicada por la cara -x en (0, 0), su
    eje está en (0.2, 0): la barra tiene el mismo eje que la centrada en (0.2, 0), así
    que acorta lo mismo, y la reacción suma el momento del peso por la excentricidad
    (estática: M = r x F con r = (0.2, 0, 0) y F = (0, 0, -W))."""
    mf_a, _ = _columna_sola(None, (0.2, 0.0))
    mf_b, _ = _columna_sola("x-", (0.0, 0.0))
    ra = mf_a.modelo_calculo().resolver()["D"]
    mc_b = mf_b.modelo_calculo()
    rb = mc_b.resolver()["D"]
    assert mc_b.nudos.tolist() == [[0.0, 0.0, 0.0], [0.0, 0.0, 3.0]]
    W = 25.0 * 0.4 * 0.3 * 3.0
    np.testing.assert_allclose(ra.reacciones[:, 2].sum(), W, rtol=1e-12)
    np.testing.assert_allclose(rb.reacciones[:, 2].sum(), W, rtol=1e-12)
    np.testing.assert_allclose(rb.reacciones[0, 3:], [0.0, -0.2 * W, 0.0], atol=1e-12 * W)
    # Desplazamiento vertical del eje en la cabeza: el nudo más el giro por el brazo.
    u = rb.desplazamientos[1]
    r = np.array([0.2, 0.0, 0.0])
    eje = u[:3] + np.cross(u[3:], r)
    np.testing.assert_allclose(eje[2], ra.desplazamientos[1, 2], rtol=1e-12)


def test_viga_de_borde_llega_al_punto_fijo():
    """Dos columnas de 40x30 por la cara -y sobre el eje y = 0 y una viga sobre ese
    eje: la viga va de punto fijo a punto fijo (un solo nudo en cada extremo, sin
    correr las columnas) y sus brazos son medio ancho de la columna. El peso de la
    viga entera llega a los apoyos (lo de los brazos pasa al nudo)."""
    mf, d = _base()
    for x in (0.0, 6.0):
        mf.agregar_columna((x, 0.0), d["p"][0], d["p"][1], d["c40"], d["h"], fijo="y-")
    mf.agregar_viga(d["p"][1], (0.0, 0.0), (6.0, 0.0), d["v"], d["h"])
    mc = mf.modelo_calculo()
    assert len(mc.nudos) == 4
    viga = [o for o in mc.origenes if o.lista == "vigas"]
    assert len(viga) == 1
    assert math.isclose(viga[0].brazo_i, 0.2) and math.isclose(viga[0].brazo_j, 0.2)
    r = mc.resolver()["D"]
    peso = 25.0 * (2 * 0.4 * 0.3 * 3.0 + 0.25 * 0.5 * 6.0)  # la viga entera
    np.testing.assert_allclose(r.reacciones[:, 2].sum(), peso, rtol=1e-12)


def test_esquina_con_dos_vigas_y_tramos_a_plomo():
    """Columna de esquina por la esquina -x -y, de dos tramos (40x30 y 30x30): las
    dos vigas de borde llegan al mismo nudo y los tramos comparten el nudo del cambio.
    El equilibrio vertical es exacto."""
    mf, d = _base()
    c = mf.agregar_columna(
        (0.0, 0.0),
        d["p"][0],
        d["p"][2],
        d["c40"],
        d["h"],
        fijo="x-y-",
        tramos=[(d["p"][1], d["c30"])],
    )
    for piso in d["p"][1:]:
        mf.agregar_columna((5.0, 0.0), piso - 1, piso, d["c30"], d["h"])
        mf.agregar_columna((0.0, 4.0), piso - 1, piso, d["c30"], d["h"])
        mf.agregar_viga(piso, (0.0, 0.0), (5.0, 0.0), d["v"], d["h"])
        mf.agregar_viga(piso, (0.0, 0.0), (0.0, 4.0), d["v"], d["h"])
    mc = mf.modelo_calculo()
    de_c = [k for k, o in enumerate(mc.origenes) if o.lista == "columnas" and o.id == c]
    assert len(de_c) == 2
    b0, b1 = (mc.modelo._barras[k] for k in de_c)
    assert b0["nudos"][1] == b1["nudos"][0]
    np.testing.assert_allclose(b0["brazos"][0], (0.2, 0.15, 0.0))
    np.testing.assert_allclose(b1["brazos"][1], (0.15, 0.15, 0.0))
    r = mc.resolver()["D"]
    largo_vigas = sum(mf.largo_viga(v["id"]) for v in mf.lista("vigas"))
    peso = 25.0 * (
        0.4 * 0.3 * 3.0 + 0.3 * 0.3 * 3.0 + 4 * 0.3 * 0.3 * 3.0 + 0.25 * 0.5 * largo_vigas
    )
    np.testing.assert_allclose(r.reacciones[:, 2].sum(), peso, rtol=1e-12)


def test_sin_punto_fijo_el_modelo_no_cambia():
    """``fijo="centro"`` y sin la clave dan el mismo modelo de cálculo, barra por barra."""
    a, d = _base()
    b, _ = _base()
    for mf, fijo in ((a, None), (b, "centro")):
        mf.agregar_columna((0.0, 0.0), d["p"][0], d["p"][1], d["d50"], d["h"], fijo=fijo)
        mf.agregar_columna((5.0, 0.0), d["p"][0], d["p"][1], d["c40"], d["h"], fijo=fijo)
        mf.agregar_viga(d["p"][1], (0.0, 0.0), (5.0, 0.0), d["v"], d["h"])
    ma, mb = a.modelo_calculo(), b.modelo_calculo()
    assert ma.origenes == mb.origenes
    assert [x["brazos"] for x in ma.modelo._barras] == [x["brazos"] for x in mb.modelo._barras]


def test_generar_con_todos_los_puntos_fijos():
    """Las nueve ubicaciones de una columna circular y una rectangular girada se
    idealizan con el equilibrio vertical exacto (peso de las columnas)."""
    mf, d = _base()
    for k, fijo in enumerate(fmt.FIJOS):
        mf.agregar_columna((3.0 * k, 0.0), d["p"][0], d["p"][1], d["d50"], d["h"], fijo=fijo)
        mf.agregar_columna(
            (3.0 * k, 5.0), d["p"][0], d["p"][1], d["c40"], d["h"], fijo=fijo, angulo=25.0
        )
    r = idealizacion.generar(mf).resolver()["D"]
    peso = 25.0 * 3.0 * 9 * (math.pi * 0.25**2 + 0.4 * 0.3)
    np.testing.assert_allclose(r.reacciones[:, 2].sum(), peso, rtol=1e-12)


def test_tramos_alineados_al_eje():
    """Con ``alinear="eje"`` el tramo de arriba (30x30) queda centrado en el eje del
    de abajo (40x30 por la cara -x: eje en x = 0.2), en vez de tener la cara a plomo
    (eje en x = 0.15). El nudo del cambio sigue en el punto fijo."""
    mf, d = _base()
    c = mf.agregar_columna(
        (0.0, 0.0),
        d["p"][0],
        d["p"][2],
        d["c40"],
        d["h"],
        fijo="x-",
        alinear="eje",
        tramos=[(d["p"][1], d["c30"])],
    )
    assert mf.elemento("columnas", c)["alinear"] == "eje"
    assert mf.centro_columna(c, d["p"][2]) == (0.2, 0.0)
    mc = mf.modelo_calculo()
    b0, b1 = (mc.modelo._barras[k] for k, o in enumerate(mc.origenes) if o.lista == "columnas")
    assert b0["nudos"][1] == b1["nudos"][0]
    np.testing.assert_allclose(b1["brazos"][0], (0.2, 0.0, 0.0))
    r = mc.resolver()["D"]
    peso = 25.0 * 3.0 * (0.4 * 0.3 + 0.3 * 0.3)
    np.testing.assert_allclose(r.reacciones[:, 2].sum(), peso, rtol=1e-12)
    # "fijo" es el valor por omisión y no se escribe; otro valor no entra.
    mf.editar("columnas", c, alinear=None)
    assert mf.centro_columna(c, d["p"][2]) == (0.15, 0.0)
    with pytest.raises(FormatoError):
        mf.editar("columnas", c, alinear="medio")
