# SPDX-License-Identifier: GPL-3.0-or-later
"""Registro de normas (nervi.normas) y su uso en el diseño y el formato .nrv."""

import pytest

from nervi import _core, design, formato, normas
from nervi.design import proyecto
from nervi.formato import migraciones


def test_familias_y_normas_por_defecto():
    assert list(normas.FAMILIAS) == ["cargas", "hormigon", "acero"]
    act = normas.activas(None)
    assert {f: n.id for f, n in act.items()} == normas.POR_DEFECTO
    assert act["hormigon"].implementada and act["cargas"].implementada
    assert not act["acero"].implementada
    with pytest.raises(ValueError, match="todavía no está implementada"):
        act["acero"].cargar()


def test_errores():
    with pytest.raises(ValueError, match="desconocida"):
        normas.obtener("hormigon", "CIRSOC 201")
    with pytest.raises(ValueError, match="familia"):
        normas.obtener("madera", "NDS")
    with pytest.raises(ValueError, match="ya está registrada"):
        normas.registrar(normas.Norma(id="ACI 318-19", familia="hormigon", titulo="x"))


def test_articulo():
    assert normas.obtener("hormigon", "ACI 318-19").articulo("22.5.1.1") == "ACI 318-19 §22.5.1.1"


def test_motor_y_registro_conocen_las_mismas_normas_de_hormigon():
    # Toda norma de hormigón implementada en Python tiene su tipo en nervi-core. El
    # motor puede saber más (CIRSOC 201-2005 calcula secciones antes de tener los
    # diseñadores del proyecto), pero cada norma del motor está registrada.
    implementadas = [n.id for n in normas.disponibles("hormigon", solo_implementadas=True)]
    assert set(implementadas) <= set(_core.NORMAS_HORMIGON)
    assert set(_core.NORMAS_HORMIGON) <= set(normas.ids("hormigon"))
    assert set(proyecto.DISENADORES_POR_NORMA) == set(implementadas)


def test_asce7_16_da_los_mismos_factores_que_aci318_19_citando_asce():
    # ACI 318-19 §5.3.1 reproduce las combinaciones de ASCE 7-16 §2.3: mismos
    # factores, en el mismo orden; solo cambian el nombre y la cita.
    grupos = {"D": "D", "L": "L", "Lr": "Lr", "W": "W", "E": "E"}
    with pytest.warns(design.ModuloExperimentalWarning):
        aci = design.generar(grupos, norma="aci318-19")
    with pytest.warns(design.ModuloExperimentalWarning):
        asce = design.generar(grupos, norma="ASCE 7-16")
    assert [(c.factores, c.estado) for c in aci] == [(c.factores, c.estado) for c in asce]
    resistencia = [c for c in asce if c.estado == "resistencia"]
    assert all(c.referencia.startswith("ASCE 7-16 2.3.") for c in resistencia)
    assert resistencia[0].nombre == "2.3.1(1): 1.4·D"
    assert design.normas_disponibles() == ["ASCE 7-16", "CIRSOC 101-2005", "aci318-19"]


def test_el_edificio_usa_la_norma_de_cargas_del_proyecto():
    from nervi import idealizacion
    from nervi.proyecto import Proyecto

    p = Proyecto()
    assert p.combinaciones_edificio() == idealizacion.combinaciones("ASCE 7-16")
    assert list(p.combinaciones_edificio()) == ["2.3.1(1): 1.4·D", "2.3.1(2): 1.2·D + 1.6·L"]


def test_norma_de_hormigon_sin_disenadores():
    d = formato.diseno.nuevo()
    assert proyecto.norma_hormigon(d).id == "ACI 318-19"
    falsa = normas.Norma(id="Prueba 1", familia="hormigon", titulo="Norma de prueba")
    normas._REGISTRO["hormigon"][falsa.id] = falsa
    try:
        d["normas"]["hormigon"] = "Prueba 1"
        formato.diseno.validar(d)
        with pytest.raises(ValueError, match="Prueba 1"):
            proyecto.disenar({}, d, None)
    finally:
        del normas._REGISTRO["hormigon"][falsa.id]


def test_migracion_diseno_2_a_3():
    v2 = formato.diseno.nuevo()
    del v2["normas"]
    v2 = {"norma": "ACI 318-19", **v2}
    v3 = migraciones.diseno_2_a_3({"diseno.json": v2})["diseno.json"]
    assert next(iter(v3)) == "normas"
    assert v3["normas"] == {"cargas": "ASCE 7-16", "hormigon": "ACI 318-19", "acero": "AISC 360-22"}
    formato.diseno.validar(v3)
