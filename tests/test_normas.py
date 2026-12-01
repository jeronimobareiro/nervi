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


def test_alias_y_errores():
    assert normas.obtener("cargas", "aci318-19").id == "ASCE 7-16"
    with pytest.raises(ValueError, match="desconocida"):
        normas.obtener("hormigon", "CIRSOC 201")
    with pytest.raises(ValueError, match="familia"):
        normas.obtener("madera", "NDS")
    with pytest.raises(ValueError, match="ya está registrada"):
        normas.registrar(normas.Norma(id="ACI 318-19", familia="hormigon", titulo="x"))


def test_articulo():
    assert normas.obtener("hormigon", "ACI 318-19").articulo("22.5.1.1") == "ACI 318-19 §22.5.1.1"


def test_motor_y_registro_conocen_las_mismas_normas_de_hormigon():
    # Toda norma de hormigón implementada en Python tiene su tipo en nervi-core.
    implementadas = [n.id for n in normas.disponibles("hormigon", solo_implementadas=True)]
    assert implementadas == list(_core.NORMAS_HORMIGON)
    assert set(proyecto.DISENADORES_POR_NORMA) == set(implementadas)


def test_combinaciones_por_id_y_por_alias_son_las_mismas():
    with pytest.warns(design.ModuloExperimentalWarning):
        a = design.generar({"D": "D", "L": "L", "W": "W"}, norma="aci318-19")
    with pytest.warns(design.ModuloExperimentalWarning):
        b = design.generar({"D": "D", "L": "L", "W": "W"}, norma="ASCE 7-16")
    assert a == b
    assert design.normas_disponibles() == ["ASCE 7-16", "aci318-19"]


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
