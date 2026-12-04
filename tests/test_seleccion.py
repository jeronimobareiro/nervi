# SPDX-License-Identifier: GPL-3.0-or-later
"""Elegir varios y editarlos juntos (Idea 5: M1 y M3), sin interfaz."""

import pytest

from nervi.fisico import ModeloFisico
from nervi.formato import FormatoError
from nervi.seleccion import combinar, en_rectangulo


def _modelo():
    """Pórtico de 2 vanos de 5 m en el P1: 3 columnas, 2 vigas y una losa en el primero."""
    mf = ModeloFisico()
    pb = mf.agregar_piso("PB", 0.0)
    p1 = mf.agregar_piso("P1", 3.0)
    h = mf.agregar_material("H-25", "hormigon", fc=25.0)
    h30 = mf.agregar_material("H-30", "hormigon", fc=30.0)
    c = mf.agregar_seccion("C 30x30", "rectangular", b=300.0, h=300.0)
    v = mf.agregar_seccion("V 20x50", "rectangular", b=200.0, h=500.0)
    cols = [mf.agregar_columna((x, 0.0), pb, p1, c, h) for x in (0.0, 5.0, 10.0)]
    vigas = [mf.agregar_viga(p1, (x, 0.0), (x + 5.0, 0.0), v, h) for x in (0.0, 5.0)]
    losa = mf.agregar_losa(p1, [(0.0, 0.0), (5.0, 0.0), (5.0, 4.0), (0.0, 4.0)], 120.0, h)
    return mf, p1, cols, vigas, losa, (h, h30)


def test_ventana_elige_lo_que_queda_entero_dentro():
    mf, p1, cols, vigas, _losa, _ = _modelo()
    elegidos = en_rectangulo(mf, p1, (-1.0, -1.0), (6.0, 1.0), cruce=False)
    # Las columnas de x = 0 y 5 (con su contorno) y la viga del primer vano; la losa no.
    assert elegidos == [("columnas", cols[0]), ("columnas", cols[1]), ("vigas", vigas[0])]


def test_cruce_elige_lo_que_toca():
    mf, p1, cols, vigas, losa, _ = _modelo()
    elegidos = en_rectangulo(mf, p1, (6.0, 1.0), (4.0, -1.0), cruce=True)
    assert elegidos == [
        ("columnas", cols[1]),
        ("vigas", vigas[0]),
        ("vigas", vigas[1]),
        ("losas", losa),
    ]
    # Un rectángulo dentro de la losa la toca aunque no corte su borde.
    assert en_rectangulo(mf, p1, (1.0, 1.0), (2.0, 2.0), cruce=True) == [("losas", losa)]
    assert en_rectangulo(mf, p1, (1.0, 1.0), (2.0, 2.0), cruce=False) == []


def test_columna_por_su_contorno():
    mf, p1, cols, *_ = _modelo()
    # El eje pasa por dentro, pero el contorno de 30 cm sale del rectángulo de 20 cm.
    assert en_rectangulo(mf, p1, (-0.1, -0.1), (0.1, 0.1), cruce=False) == []
    assert ("columnas", cols[0]) in en_rectangulo(mf, p1, (-0.1, -0.1), (0.1, 0.1), cruce=True)


def test_combinar():
    a, b, c = ("vigas", 1), ("vigas", 2), ("columnas", 3)
    assert combinar([a, b], [c], "reemplazar") == [c]
    assert combinar([a, b], [b, c], "sumar") == [a, b, c]
    assert combinar([a, b, c], [b], "quitar") == [a, c]
    with pytest.raises(ValueError):
        combinar([], [], "otro")


def test_editar_varios_y_quitar_varios():
    mf, p1, _cols, vigas, losa, (h, h30) = _modelo()
    mf.editar_varios("vigas", vigas, material=h30)
    assert {v["material"] for v in mf.lista("vigas")} == {h30}
    antes = mf.a_json()
    # Todo o nada: una sección que no existe no cambia ninguna.
    with pytest.raises((FormatoError, KeyError, ValueError)):
        mf.editar_varios("vigas", vigas, seccion=999)
    with pytest.raises(KeyError):
        mf.editar_varios("vigas", [vigas[0], 999], material=h)
    assert mf.a_json() == antes
    assert mf.quitar_varios([("vigas", vigas[0]), ("losas", losa)]) == 2
    assert [v["id"] for v in mf.lista("vigas")] == [vigas[1]] and mf.lista("losas") == []
    with pytest.raises(ValueError):
        mf.quitar_varios([("pisos", p1)])
