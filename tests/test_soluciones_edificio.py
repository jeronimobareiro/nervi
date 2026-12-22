# SPDX-License-Identifier: GPL-3.0-or-later
"""Soluciones a lo que no cumple (U7, paso 5): ``nervi.design.soluciones`` y
``Proyecto.aplicar_solucion``."""

from __future__ import annotations

import copy

import pytest
from test_dimensionar_edificio import _edificio, _proyecto

from nervi.design import soluciones
from nervi.fisico import ModeloFisico

pytestmark = pytest.mark.filterwarnings(
    "ignore::nervi.design.aci318.materiales.ModuloExperimentalWarning"
)


def _columnas_con_tramos(sobrecarga: float = 20.0) -> ModeloFisico:
    """Dos pisos con columnas enteras de la planta baja al techo: 40x40 abajo y
    20x20 arriba (el tramo de arriba no cumple con 20 kN/m²)."""
    mf = ModeloFisico()
    pb = mf.agregar_piso("PB", 0.0)
    pisos = [
        mf.agregar_piso(f"P{k}", 3.0 * k, permanente=1.0, sobrecarga=sobrecarga) for k in (1, 2)
    ]
    h = mf.agregar_material("H-25", "hormigon", fc=25.0)
    c = mf.agregar_seccion("C 40x40", "rectangular", b=400.0, h=400.0)
    c2 = mf.agregar_seccion("C 20x20", "rectangular", b=200.0, h=200.0)
    v = mf.agregar_seccion("V 25x60", "rectangular", b=250.0, h=600.0)
    esquinas = [(0.0, 0.0), (6.0, 0.0), (6.0, 4.0), (0.0, 4.0)]
    for q in esquinas:
        i = mf.agregar_columna(q, pb, pisos[1], c, h)
        mf.editar("columnas", i, tramos=[{"piso": pisos[0], "seccion": c2}])
    for p in pisos:
        for k in range(4):
            mf.agregar_viga(p, esquinas[k], esquinas[(k + 1) % 4], v, h)
        mf.agregar_losa(p, esquinas, 120.0, h)
    return mf


def test_vigas_que_no_cumplen_se_resuelven_juntas():
    p = _proyecto(_edificio(30.0))
    r = p.disenar_edificio()
    mf = ModeloFisico.desde_json(p.fisico)
    assert r.no_cumplen == [("vigas", 1), ("vigas", 3), ("vigas", 5), ("vigas", 7)]
    juntos = soluciones.parecidos(mf, r, "vigas", 1)
    assert juntos == [3, 5, 7]
    antes = copy.deepcopy(p.fisico)
    sols = soluciones.proponer(p, "vigas", 1, juntos)
    # Proponer no cambia el proyecto.
    assert p.fisico == antes and p.diseno_edificio is r and p.diseno_edificio_al_dia
    assert [(s.b, s.h) for s in sols] == [(200.0, 600.0), (250.0, 600.0), (200.0, 700.0)]
    for s in sols:
        assert s.elementos == [("vigas", 1), ("vigas", 3), ("vigas", 5), ("vigas", 7)]
        assert s.cumple and s.nuevas_fallas == []
        assert all(d.estado == "cumple" for d in s.disenos)
        assert s.relacion == max(d.relacion for d in s.disenos) <= 1.0


def test_aplicar_da_el_mismo_diseno_que_la_propuesta_y_se_deshace_de_una():
    p = _proyecto(_edificio(30.0))
    p.disenar_edificio()
    antes = copy.deepcopy(p.fisico)
    s = soluciones.proponer(p, "vigas", 1, [3, 5, 7])[0]
    p.aplicar_solucion(s)
    r = p.diseno_edificio
    assert p.diseno_edificio_al_dia and r.no_cumplen == []
    # Exactitud: lo que se aplica es exactamente lo que se propuso.
    assert [(v.id, v.estado, v.relacion, v.apoyos, v.tramos) for v in r.vigas] == [
        (v.id, v.estado, v.relacion, v.apoyos, v.tramos) for v in s.diseno.vigas
    ]
    mf = ModeloFisico.desde_json(p.fisico)
    nueva = mf.elemento("secciones", mf.elemento("vigas", 1)["seccion"])
    assert (nueva["nombre"], nueva["b"], nueva["h"]) == ("V 20x60", 200.0, 600.0)
    assert {mf.elemento("vigas", i)["seccion"] for i in (1, 3, 5, 7)} == {nueva["id"]}
    assert mf.elemento("vigas", 2)["seccion"] != nueva["id"]
    # Un solo paso de deshacer.
    p.deshacer()
    assert p.fisico == antes
    assert not p.diseno_edificio_al_dia


def test_aplicar_reusa_una_seccion_igual():
    p = _proyecto(_edificio(30.0))
    r = p.disenar_edificio()
    n = len(p.fisico["secciones"])
    nuevo = soluciones.aplicar(p.fisico, r, [("vigas", 1)], 400.0, 400.0)
    mf = ModeloFisico.desde_json(nuevo)
    assert len(mf.lista("secciones")) == n
    assert mf.elemento("secciones", mf.elemento("vigas", 1)["seccion"])["nombre"] == "C 40x40"


def test_columna_cambia_solo_el_tramo_que_no_cumple():
    p = _proyecto(_columnas_con_tramos())
    r = p.disenar_edificio()
    assert r.no_cumplen == [("columnas", i) for i in (1, 2, 3, 4)]
    mf = ModeloFisico.desde_json(p.fisico)
    abajo, arriba = (t["seccion"] for t in mf.tramos_columna(1))
    assert soluciones.seccion_de(mf, r, "columnas", 1)["id"] == arriba
    assert soluciones.parecidos(mf, r, "columnas", 1) == [2, 3, 4]
    sols = soluciones.proponer(p, "columnas", 1, [2, 3, 4])
    assert sols[0].cumple and (sols[0].b, sols[0].h) == (300.0, 300.0)
    p.aplicar_solucion(sols[0])
    mf = ModeloFisico.desde_json(p.fisico)
    for i in (1, 2, 3, 4):
        t = mf.tramos_columna(i)
        assert t[0]["seccion"] == abajo
        assert mf.elemento("secciones", t[1]["seccion"])["nombre"] == "C 30x30"
    assert p.diseno_edificio.no_cumplen == []


def test_tramos_iguales_se_unen():
    p = _proyecto(_columnas_con_tramos())
    r = p.disenar_edificio()
    nuevo = soluciones.aplicar(p.fisico, r, [("columnas", 1)], 400.0, 400.0)
    mf = ModeloFisico.desde_json(nuevo)
    assert not mf.elemento("columnas", 1).get("tramos")
    assert len(mf.tramos_columna(1)) == 1


def test_sin_diseno_al_dia_no_propone():
    p = _proyecto(_edificio(30.0))
    with pytest.raises(ValueError):
        soluciones.proponer(p, "vigas", 1)
    p.disenar_edificio()
    fisico = p.fisico
    fisico["pisos"][1]["sobrecarga"] = 31.0
    p.editar_fisico(fisico)
    with pytest.raises(ValueError):
        soluciones.proponer(p, "vigas", 1)


def test_aplicar_sin_dimensionar_es_un_error():
    p = _proyecto(_edificio(30.0))
    otro = _proyecto(_edificio(30.0))
    otro.disenar_edificio()
    s = soluciones.proponer(otro, "vigas", 1)[0]
    with pytest.raises(ValueError):
        p.aplicar_solucion(s)


def test_proponer_por_partes_da_lo_mismo():
    p = _proyecto(_edificio(30.0))
    p.disenar_edificio()
    prueba = soluciones.preparar(p, "vigas", 1, [3, 5, 7])
    assert prueba.candidatas() == [(200.0, 600.0), (250.0, 600.0), (200.0, 700.0)]
    juntas = soluciones.proponer(p, "vigas", 1, [3, 5, 7])
    por_partes = [soluciones.probar(prueba, b, h) for b, h in prueba.candidatas()]
    assert [(s.b, s.h, s.relacion, s.nuevas_fallas) for s in juntas] == [
        (s.b, s.h, s.relacion, s.nuevas_fallas) for s in por_partes
    ]
    mejor = soluciones.recomendada(juntas)
    assert mejor is not None and (mejor.b, mejor.h) == (200.0, 600.0)
    assert soluciones.recomendada([s for s in juntas if not s.cumple]) is None


def test_grupos_por_seccion():
    p = _proyecto(_edificio(40.0))
    r = p.disenar_edificio()
    mf = ModeloFisico.desde_json(p.fisico)
    gs = soluciones.grupos(mf, r)
    assert gs == [("vigas", [1, 3, 5, 7]), ("columnas", [5, 6, 7, 8])]
    assert sorted((lista, i) for lista, ids in gs for i in ids) == sorted(set(r.no_cumplen))


def test_resolver_todo_en_un_solo_ctrl_z():
    p = _proyecto(_edificio(40.0))
    p.disenar_edificio()
    antes = copy.deepcopy(p.fisico)
    avances = []
    res = soluciones.resolver_todo(p.doc, avances.append)
    # No cambia el proyecto hasta aplicarlo.
    assert p.fisico == antes and p.diseno_edificio_al_dia
    assert avances and avances[0].ronda == 1 and avances[0].candidata == 0
    assert res.diseno.no_cumplen == [] and not res.detenido
    # Con las vigas más altas, las columnas también pasan a cumplir.
    assert [c.elementos[0][0] for c in res.cambios] == ["vigas"]
    p.aplicar_resolver_todo(res)
    # Exactitud: lo aplicado da el mismo diseño que el que calculó Resolver todo.
    r = p.diseno_edificio
    assert [(v.id, v.estado, v.relacion) for v in r.vigas] == [
        (v.id, v.estado, v.relacion) for v in res.diseno.vigas
    ]
    assert r.no_cumplen == []
    p.deshacer()
    assert p.fisico == antes


def test_resolver_todo_se_detiene():
    p = _proyecto(_edificio(40.0))
    p.disenar_edificio()
    res = soluciones.resolver_todo(p.doc, detener=lambda: True)
    assert res.detenido and res.pasos == []
    antes = copy.deepcopy(p.fisico)
    p.aplicar_resolver_todo(res)  # sin cambios: no hace nada
    assert p.diseno_edificio_al_dia and p.fisico == antes
    assert p.deshacer() is None
