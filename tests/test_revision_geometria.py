# SPDX-License-Identifier: GPL-3.0-or-later
"""Revisión de geometría y fusión de nudos cercanos (Idea 5: M32 y M33)."""

import pytest
from test_generacion import generado

from nervi.fisico import ModeloFisico


def _base():
    mf = ModeloFisico()
    pb, p1, p2 = (mf.agregar_piso(n, z) for n, z in (("PB", 0.0), ("P1", 3.0), ("P2", 6.0)))
    h = mf.agregar_material("H-25", "hormigon", fc=25.0)
    c = mf.agregar_seccion("C", "rectangular", b=300.0, h=300.0)
    v = mf.agregar_seccion("V", "rectangular", b=200.0, h=400.0)
    return mf, (pb, p1, p2), h, c, v


def _tipos(problemas):
    return [p.tipo for p in problemas]


def test_un_edificio_bien_dibujado_no_tiene_problemas():
    assert generado().revisar_geometria() == []
    assert generado("cm").revisar_geometria() == []


def test_cada_problema():
    mf, (pb, p1, p2), h, c, v = _base()
    for x in (0.0, 6.0):
        for y in (0.0, 5.0):
            mf.agregar_columna((x, y), pb, p1, c, h)
    mf.agregar_viga(p1, (0.0, 0.0), (6.0, 0.0), v, h)
    mf.agregar_viga(p1, (6.0, 0.0), (6.0, 5.0), v, h)
    mf.agregar_viga(p1, (6.0, 5.0), (0.0, 5.0), v, h)
    # Viga que termina a 6 mm de la columna (0, 0) y se encima con la de y = 0.
    v4 = mf.agregar_viga(p1, (3.0, 5.0), (0.006, 0.0), v, h)
    v5 = mf.agregar_viga(p1, (5.6, 0.0), (8.0, 0.0), v, h)
    v6 = mf.agregar_viga(p1, (8.0, 0.0), (8.05, 0.0), v, h)
    # Losa con el borde izquierdo sin viga.
    mf.agregar_losa(p1, [(0.0, 0.0), (6.0, 0.0), (6.0, 5.0), (0.0, 5.0)], 120.0, h)
    # Columna del P2 que no nace de nada, y una repetida.
    c5 = mf.agregar_columna((3.0, 0.0), p1, p2, c, h)
    c6 = mf.agregar_columna((0.0, 0.0), pb, p1, c, h)
    r = mf.revisar_geometria()
    tipos = _tipos(r)
    assert tipos == sorted(
        tipos,
        key=list(("nudos_cercanos", "superpuestos", "corto", "sin_apoyo", "losa_sin_cerrar")).index,
    )
    cercanos = [p for p in r if p.tipo == "nudos_cercanos"]
    assert any(("vigas", v4) in p.elementos for p in cercanos)
    assert "0,006 m" in cercanos[0].detalle
    sup = [set(p.elementos) for p in r if p.tipo == "superpuestos"]
    assert {("vigas", 1), ("vigas", v5)} in sup
    assert {("columnas", 1), ("columnas", c6)} in sup
    assert [p.elementos for p in r if p.tipo == "corto"] == [(("vigas", v6),)]
    assert [p.elementos for p in r if p.tipo == "sin_apoyo"] == [(("columnas", c5),)]
    losa = [p for p in r if p.tipo == "losa_sin_cerrar"]
    assert len(losa) == 1 and losa[0].detalle.startswith("1 borde")
    assert losa[0].punto == (0.0, 2.5) and losa[0].piso == p1


def test_columna_sobre_muro_o_columna_larga_tiene_apoyo():
    mf, (pb, p1, p2), h, c, _ = _base()
    mf.agregar_muro((0.0, 0.0), (4.0, 0.0), pb, p1, 200.0, h)
    mf.agregar_columna((2.0, 0.0), p1, p2, c, h)  # sobre el muro
    mf.agregar_columna((9.0, 0.0), pb, p2, c, h)  # pasa por P1
    mf.agregar_columna((9.0, 0.0), p2, mf.agregar_piso("P3", 9.0), c, h)
    assert "sin_apoyo" not in _tipos(mf.revisar_geometria())


def test_tolerancia_y_unidades():
    mf, (pb, p1, _), h, c, v = _base()
    mf.agregar_columna((0.0, 0.0), pb, p1, c, h)
    mf.agregar_viga(p1, (0.02, 0.0), (5.0, 0.0), v, h)
    assert "nudos_cercanos" not in _tipos(mf.revisar_geometria())
    assert "nudos_cercanos" in _tipos(mf.revisar_geometria(tolerancia=0.05))


def test_fusionar_nudos():
    mf, (pb, p1, _), h, c, v = _base()
    mf.agregar_columna((0.0, 0.0), pb, p1, c, h)
    mf.agregar_columna((6.0, 0.0), pb, p1, c, h)
    mf.agregar_viga(p1, (0.004, 0.003), (5.995, 0.0), v, h)
    mf.agregar_viga(p1, (6.0, 0.0), (6.008, 0.0), v, h)  # queda sin largo
    mf.agregar_losa(p1, [(0.0, 0.0), (6.0, 0.0), (6.002, 0.001), (6.0, 5.0), (0.0, 5.0)], 120.0, h)
    from nervi.revision_geometria import nudos_a_fusionar

    antes = mf.a_json()
    assert nudos_a_fusionar(mf) == 4
    assert mf.a_json() == antes  # contar no cambia el modelo
    assert nudos_a_fusionar(ModeloFisico()) == 0
    r = mf.fusionar_nudos()
    assert r == {"puntos": 4, "quitados": 1}
    assert nudos_a_fusionar(mf) == 0
    vigas = mf.lista("vigas")
    assert len(vigas) == 1 and vigas[0]["p1"] == [0.0, 0.0] and vigas[0]["p2"] == [6.0, 0.0]
    assert mf.lista("losas")[0]["contorno"] == [[0.0, 0.0], [6.0, 0.0], [6.0, 5.0], [0.0, 5.0]]
    assert [c["punto"] for c in mf.lista("columnas")] == [[0.0, 0.0], [6.0, 0.0]]
    assert mf.revisar_geometria() == [] or "nudos_cercanos" not in _tipos(mf.revisar_geometria())
    # Nada que fusionar: no cambia.
    antes = mf.a_json()
    assert mf.fusionar_nudos() == {"puntos": 0, "quitados": 0}
    assert mf.a_json() == antes


def test_fusionar_no_cambia_resultados_de_un_modelo_limpio():
    mf = generado()
    antes = mf.a_json()
    assert mf.fusionar_nudos() == {"puntos": 0, "quitados": 0}
    assert mf.a_json() == antes


@pytest.mark.parametrize("longitud, f", [("m", 1.0), ("mm", 1000.0)])
def test_tolerancia_por_omision_en_la_unidad(longitud, f):
    mf = ModeloFisico(longitud)
    pb, p1 = mf.agregar_piso("PB", 0.0), mf.agregar_piso("P1", 3.0 * f)
    h = mf.agregar_material("H", "hormigon", fc=25.0)
    c = mf.agregar_seccion("C", "rectangular", b=300.0, h=300.0)
    v = mf.agregar_seccion("V", "rectangular", b=200.0, h=400.0)
    mf.agregar_columna((0.0, 0.0), pb, p1, c, h)
    mf.agregar_viga(p1, (0.005 * f, 0.0), (4.0 * f, 0.0), v, h)
    assert "nudos_cercanos" in _tipos(mf.revisar_geometria())
