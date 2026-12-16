# SPDX-License-Identifier: GPL-3.0-or-later
"""Dimensionar el edificio desde el proyecto (U7, paso 2): ``Proyecto.disenar_edificio``."""

from __future__ import annotations

import copy
import warnings

import numpy as np
import pytest

from nervi import formato
from nervi.design import edificio as de
from nervi.design.aci318.materiales import ModuloExperimentalWarning
from nervi.fisico import ModeloFisico
from nervi.proyecto import Proyecto

pytestmark = pytest.mark.filterwarnings(
    "ignore::nervi.design.aci318.materiales.ModuloExperimentalWarning"
)


def _edificio(sobrecarga: float = 2.0) -> ModeloFisico:
    """Dos pisos de 6 x 4 m con cuatro columnas, cuatro vigas y una losa por piso y
    un muro en la planta baja bajo la viga de x = 0 (que queda sin diseño)."""
    mf = ModeloFisico()
    pb = mf.agregar_piso("PB", 0.0)
    pisos = [
        mf.agregar_piso(f"P{k}", 3.0 * k, permanente=1.0, sobrecarga=sobrecarga) for k in (1, 2)
    ]
    h = mf.agregar_material("H-25", "hormigon", fc=25.0)
    c = mf.agregar_seccion("C 40x40", "rectangular", b=400.0, h=400.0)
    v = mf.agregar_seccion("V 20x50", "rectangular", b=200.0, h=500.0)
    esquinas = [(0.0, 0.0), (6.0, 0.0), (6.0, 4.0), (0.0, 4.0)]
    abajo = pb
    for p in pisos:
        for q in esquinas:
            mf.agregar_columna(q, abajo, p, c, h)
        for k in range(4):
            mf.agregar_viga(p, esquinas[k], esquinas[(k + 1) % 4], v, h)
        mf.agregar_losa(p, esquinas, 120.0, h)
        abajo = p
    mf.agregar_muro(esquinas[3], esquinas[0], pb, pisos[0], 200.0, h)
    return mf


def _proyecto(mf: ModeloFisico | None = None) -> Proyecto:
    doc = formato.Documento.nuevo("edificio")
    doc.fisico = (mf or _edificio()).a_json()
    return Proyecto(doc)


def test_da_lo_mismo_que_el_diseno_directo():
    p = _proyecto()
    r = p.disenar_edificio()
    mf = ModeloFisico.desde_json(p.fisico)
    mc = mf.modelo_calculo()
    res = mc.resolver(p.combinaciones_edificio(), envolvente=True)
    vigas = de.disenar_vigas(mc, res, mf, p.diseno)
    columnas = de.disenar_columnas(mc, res, mf, p.diseno)
    assert [(v.id, v.estado, v.relacion) for v in r.vigas] == [
        (v.id, v.estado, v.relacion) for v in vigas
    ]
    assert [v.apoyos for v in r.vigas] == [v.apoyos for v in vigas]
    assert [v.tramos for v in r.vigas] == [v.tramos for v in vigas]
    assert [(t.estado, t.relacion) for c in r.columnas for t in c.tramos] == [
        (t.estado, t.relacion) for c in columnas for t in c.tramos
    ]
    assert p.diseno_edificio is r and p.diseno_edificio_al_dia
    assert len(r.vigas) == 8 and len(r.columnas) == 8


def test_estados_y_consultas():
    p = _proyecto()
    r = p.disenar_edificio()
    sobre_muro = [v for v in r.vigas if v.estado == "pendiente"]
    assert len(sobre_muro) == 1
    assert r.pendientes == [("vigas", sobre_muro[0].id)]
    assert r.no_cumplen == []
    assert r.estado("vigas", r.vigas[0].id) == r.vigas[0].estado
    assert r.elemento("columnas", r.columnas[0].id) is r.columnas[0]
    assert r.estado("muros", 1) == "pendiente"
    assert r.elemento("vigas", 999) is None


def test_no_cumplen():
    # Una sobrecarga enorme: las vigas de 20 x 50 no alcanzan.
    r = _proyecto(_edificio(sobrecarga=60.0)).disenar_edificio()
    assert r.no_cumplen
    assert all(r.estado(lista, i) == "no cumple" for lista, i in r.no_cumplen)


def test_calcula_con_envolvente_si_hace_falta_y_despues_la_reusa():
    p = _proyecto()
    p.calcular()
    sin = p.resultados_edificio
    assert not sin.tiene_envolvente
    p.disenar_edificio()
    con = p.resultados_edificio
    assert con is not sin and con.tiene_envolvente
    # Exactitud: el cálculo con envolvente da los mismos resultados bit a bit.
    for nombre in sin.combinaciones:
        np.testing.assert_array_equal(sin[nombre].desplazamientos, con[nombre].desplazamientos)
        np.testing.assert_array_equal(sin[nombre].reacciones, con[nombre].reacciones)
    # Al día y con envolvente: no se resuelve de nuevo.
    p.disenar_edificio()
    assert p.resultados_edificio is con
    # Después de dimensionar, Calcular ya deja la envolvente.
    p.calcular()
    assert p.resultados_edificio.tiene_envolvente


def test_queda_vencido_con_cada_cambio():
    p = _proyecto()
    p.disenar_edificio()
    fisico = copy.deepcopy(p.fisico)
    fisico["pisos"][1]["sobrecarga"] = 3.0
    p.editar_fisico(fisico)
    assert not p.diseno_edificio_al_dia
    p.disenar_edificio()
    d = copy.deepcopy(p.diseno)
    d["acero"]["fy"] = 500.0
    p.editar_diseno(d)
    assert not p.diseno_edificio_al_dia
    p.disenar_edificio()
    p.editar_edificio({"combinaciones": [{"nombre": "1.4D", "factores": {"D": 1.4}}]})
    assert not p.diseno_edificio_al_dia
    r = p.disenar_edificio()
    assert list(p.resultados_edificio.combinaciones) == ["1.4D"]
    assert r is p.diseno_edificio
    p.deshacer()
    assert not p.diseno_edificio_al_dia


def test_avisa_y_guarda_los_datos_de_diseno():
    p = _proyecto()
    eventos: list[str] = []
    p.suscribir(eventos.append)
    assert p.doc.diseno is None
    p.disenar_edificio()
    assert "diseno" in eventos and "resultados" in eventos
    assert p.doc.diseno is not None and p.modificado


def test_un_proyecto_de_barras_no_se_dimensiona_como_edificio():
    with pytest.raises(ValueError):
        Proyecto(formato.Documento.nuevo("barras")).disenar_edificio()


def test_advierte_que_es_experimental():
    p = _proyecto()
    with warnings.catch_warnings(record=True) as w:
        warnings.simplefilter("always")
        p.disenar_edificio()
    assert any(issubclass(x.category, ModuloExperimentalWarning) for x in w)
