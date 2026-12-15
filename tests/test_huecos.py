# SPDX-License-Identifier: GPL-3.0-or-later
"""Huecos en las losas (issue #148): se declaran por piso, descuentan área, peso
propio y cargas de superficie de las losas que tocan, viajan con la edición del
modelo físico y *Losas automáticas* no crea losas en los paños que tapan."""

import math

import pytest

from nervi.fisico import ModeloFisico
from nervi.formato.errores import FormatoError
from nervi.ia import operaciones as ops


def _losa_con_vigas(lx: float = 4.0, ly: float = 4.0) -> tuple[ModeloFisico, int, int]:
    mf = ModeloFisico()
    mf.agregar_piso("PB", 0.0)
    p1 = mf.agregar_piso("P1", 3.0, permanente=1.0, sobrecarga=2.0)
    h = mf.agregar_material("H-25", "hormigon", fc=25.0)
    v = mf.agregar_seccion("V 20x50", "rectangular", b=200.0, h=500.0)
    esquinas = [(0.0, 0.0), (lx, 0.0), (lx, ly), (0.0, ly)]
    for k in range(4):
        mf.agregar_viga(p1, esquinas[k], esquinas[(k + 1) % 4], v, h)
    mf.agregar_losa(p1, esquinas, 120.0, h)
    return mf, p1, h


def test_hueco_descuenta_area_peso_y_cargas():
    # Losa de 4 x 4 con un hueco de 2 x 2 en el centro: 12 m² netos. Cada viga recibe
    # su triángulo de 4 m² menos 1 m² de hueco (cuenta a mano en
    # crates/nervi-core/tests/huecos_losas.rs).
    mf, p1, _ = _losa_con_vigas()
    sin = mf.repartir_cargas()
    hid = mf.agregar_hueco(p1, [(1.0, 1.0), (3.0, 1.0), (3.0, 3.0), (1.0, 3.0)], nombre="Escalera")
    assert mf.elemento("huecos", hid)["nombre"] == "Escalera"
    assert mf.area_losa(1) == pytest.approx(12.0, rel=1e-14)
    r = mf.repartir_cargas()
    assert r.areas[1] == pytest.approx(12.0, rel=1e-14)
    for caso, q in (("peso_propio", 0.12 * 25.0), ("permanente", 1.0), ("sobrecarga", 2.0)):
        assert r.total(caso) == pytest.approx(12.0 * q, rel=1e-12)
        assert r.total_losas(caso) == pytest.approx(r.total(caso), rel=1e-12)
        assert sin.total(caso) == pytest.approx(16.0 * q, rel=1e-12)
        for k in range(1, 5):
            assert r.resultante(("vigas", k), caso) == pytest.approx(3.0 * q, rel=1e-12)


def test_hueco_baja_las_cargas_del_modelo_de_calculo():
    # El peso de la losa que se va con el hueco deja de llegar a las columnas.
    mf, p1, h = _losa_con_vigas()
    c = mf.agregar_seccion("C 30x30", "rectangular", b=300.0, h=300.0)
    pb = mf.pisos_ordenados()[0]["id"]
    for x, y in [(0.0, 0.0), (4.0, 0.0), (4.0, 4.0), (0.0, 4.0)]:
        mf.agregar_columna((x, y), pb, p1, c, h)

    def reaccion_vertical(m: ModeloFisico) -> float:
        mc = m.modelo_calculo(peso_propio=False)
        res = mc.resolver({"solo D": {"D": 1.0}})
        return math.fsum(res["D"].reacciones[mc.apoyos][:, 2])

    llena = reaccion_vertical(mf)
    mf.agregar_hueco(p1, [(1.0, 1.0), (3.0, 1.0), (3.0, 3.0), (1.0, 3.0)])
    con_hueco = reaccion_vertical(mf)
    # D = peso propio (3 kN/m²) + permanente (1 kN/m²) de la losa.
    assert llena == pytest.approx(16.0 * 4.0, rel=1e-9)
    assert con_hueco == pytest.approx(12.0 * 4.0, rel=1e-9)


def test_huecos_que_se_tocan_no_entran():
    mf, p1, _ = _losa_con_vigas()
    mf.agregar_hueco(p1, [(0.5, 0.5), (1.5, 0.5), (1.5, 1.5), (0.5, 1.5)])
    with pytest.raises(FormatoError, match="toca o se superpone con el hueco 1"):
        mf.agregar_hueco(p1, [(1.5, 0.5), (2.5, 0.5), (2.5, 1.5), (1.5, 1.5)])
    with pytest.raises(FormatoError, match="toca o se superpone"):
        mf.agregar_hueco(p1, [(0.7, 0.7), (1.0, 0.7), (1.0, 1.0)])  # adentro de otro
    with pytest.raises(FormatoError, match="se corta a sí mismo"):
        mf.agregar_hueco(p1, [(2, 2), (3, 3), (3, 2), (2, 3)])
    with pytest.raises(FormatoError, match="no existe el piso"):
        mf.agregar_hueco(77, [(2, 2), (3, 2), (3, 3)])
    # En otro piso, el mismo lugar sí.
    p2 = mf.agregar_piso("P2", 6.0)
    mf.agregar_hueco(p2, [(0.5, 0.5), (1.5, 0.5), (1.5, 1.5), (0.5, 1.5)])
    assert len(mf.huecos_en_piso(p1)) == 1 and len(mf.huecos_en_piso(p2)) == 1


def test_huecos_se_mueven_copian_y_quitan_con_el_piso():
    mf, p1, _ = _losa_con_vigas()
    hid = mf.agregar_hueco(p1, [(1.0, 1.0), (2.0, 1.0), (2.0, 2.0), (1.0, 2.0)])
    mf.mover([("huecos", hid)], 1.0, 0.5)
    assert mf.elemento("huecos", hid)["contorno"][0] == [2.0, 1.5]
    copias = mf.copiar([("huecos", hid)], 0.0, 1.5)
    assert copias == [("huecos", hid + 1)]
    p2 = mf.agregar_piso("P2", 6.0)
    # copiar_piso lleva los huecos; si el destino ya tiene uno ahí, no lo repite.
    assert mf.copiar_piso(p1, [p2], ["huecos"]) == 2
    assert mf.copiar_piso(p1, [p2], ["huecos"]) == 0
    with pytest.raises(FormatoError, match="lo usa huecos"):
        mf.quitar("pisos", p2)
    assert mf.quitar_varios([("huecos", hid)]) == 1
    n = mf.quitar_piso(p2)
    assert n == 2 and mf.lista("huecos") == [mf.elemento("huecos", hid + 1)]


def test_losas_automaticas_saltean_los_panos_tapados():
    mf, p1, h = _losa_con_vigas(12.0, 5.0)
    mf.quitar("losas", 1)
    v = mf.lista("secciones")[0]["id"]
    mf.agregar_viga(p1, (6.0, 0.0), (6.0, 5.0), v, h)
    # El hueco tapa entero el paño de la derecha; uno chico no tapa el de la izquierda.
    mf.agregar_hueco(p1, [(6.0, 0.0), (12.0, 0.0), (12.0, 5.0), (6.0, 5.0)])
    mf.agregar_hueco(p1, [(2.0, 2.0), (3.0, 2.0), (3.0, 3.0), (2.0, 3.0)])
    nuevas = mf.losas_automaticas(p1, 120.0, h)
    assert len(nuevas) == 1
    assert mf.area_losa(nuevas[0]) == pytest.approx(29.0, rel=1e-14)


def test_operacion_de_agente_agregar_hueco():
    mf, p1, _ = _losa_con_vigas()
    nuevo, resultados = ops.aplicar_edificio(
        mf.a_json(),
        [{"operacion": "agregar_hueco", "piso": p1, "contorno": [[1, 1], [3, 1], [3, 3], [1, 3]]}],
    )
    assert resultados == [1]
    assert ModeloFisico.desde_json(nuevo).area_losa(1) == pytest.approx(12.0)


def test_operacion_de_agente_agregar_hueco_con_nombre_de_piso():
    mf, p1, _ = _losa_con_vigas()
    nombre = mf.elemento("pisos", p1)["nombre"]
    nuevo, _ = ops.aplicar_edificio(
        mf.a_json(),
        [
            {
                "operacion": "agregar_hueco",
                "piso": nombre,
                "contorno": [[1, 1], [3, 1], [3, 3], [1, 3]],
            }
        ],
    )
    assert ModeloFisico.desde_json(nuevo).area_losa(1) == pytest.approx(12.0)
