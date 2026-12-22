# SPDX-License-Identifier: GPL-3.0-or-later
"""Vigas de los pisos desplazables con ``δs`` (#177, ACI 318-19 §6.6.4.6.3).

Se comprueba que la envolvente con que se diseñan es, barra por barra, la del
edificio resuelto con los factores de viento ya multiplicados por ``δs``; que en un
edificio rígido o sin viento nada cambia; el límite de ``δs`` y que el editor de
armado usa la misma envolvente.
"""

from __future__ import annotations

import warnings

import numpy as np
import pytest
from test_columnas_edificio import _portico
from test_idealizacion import edificio

from nervi.design import aci318
from nervi.design.armado import viga_armable
from nervi.design.edificio import disenar, disenar_vigas
from nervi.design.estabilidad import DemandasVigas
from nervi.idealizacion import combinaciones

VIENTO = ("Wx", "Wy")


@pytest.fixture(autouse=True)
def _sin_avisos():
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        yield


def _resolver(mf):
    mc = mf.modelo_calculo()
    return mc, mc.resolver(combinaciones(casos=mc.casos), envolvente=True)


def _iguales(a, b):
    assert a.keys() == b.keys()
    for k in a:
        assert np.array_equal(a[k], b[k]), k


def test_envolvente_con_los_factores_de_viento_por_delta_s():
    mf = _portico(carga=8.0, alto=6.0, viga=300.0)
    mc, res = _resolver(mf)
    combs = combinaciones(casos=mc.casos)
    inercias = np.array([aci318.columna.FACTORES_INERCIA[o.lista] for o in mc.origenes])
    est = mc.modelo.estabilidad(combs, {"x": "Wx", "y": "Wy"}, inercias)
    demandas = DemandasVigas(mc, res)
    cotas = [p["nivel"] for p in mf.lista("pisos")][1:]
    amplificadas = 0
    for v in mf.lista("vigas"):
        eje = 0 if v["p1"][1] == v["p2"][1] else 1
        piso = cotas.index(next(p["nivel"] for p in mf.lista("pisos") if p["id"] == v["piso"]))
        # El primer nivel recibe columnas de los dos pisos; el último, solo del suyo.
        q = est.indice[:, piso : piso + 2, eje].max(axis=1)
        nuevas = {}
        for n, (nombre, factores) in enumerate(combs.items()):
            viento = any(factores.get(c) for c in VIENTO)
            ds = 1.0 / (1.0 - q[n]) if viento and q[n] > 0.05 else 1.0
            amplificadas += ds > 1.0
            nuevas[nombre] = {c: f * ds if c in VIENTO else f for c, f in factores.items()}
        a_mano = mc.resolver(nuevas, envolvente=True)
        barras = mc.barras_de("vigas", v["id"])
        _iguales(demandas.envolvente_barras(barras), a_mano.envolvente_barras(barras))
    assert amplificadas > 0


def test_las_vigas_se_disenan_con_esos_momentos():
    mf = _portico(carga=8.0, alto=6.0, viga=300.0, viento=(60.0, 45.0))
    mc, res = _resolver(mf)
    demandas = DemandasVigas(mc, res)
    vigas = disenar_vigas(mc, res, mf)
    mayores = 0
    for v in vigas:
        barras = mc.barras_de("vigas", v.id)
        env, primero = demandas.envolvente_barras(barras), res.envolvente_barras(barras)
        assert min(a.Mu for a in v.apoyos) == pytest.approx(env["Mz_min"].min(), rel=1e-12)
        mayores += env["Mz_min"].min() < primero["Mz_min"].min() * (1 + 1e-6)
        assert any("δs" in m for m in v.mensajes)
    assert mayores > 0
    # El dimensionamiento completo y el editor de armado usan la misma envolvente.
    completo = disenar(mc, res, mf)
    assert [v.apoyos for v in completo.vigas] == [v.apoyos for v in vigas]
    for d in (None, completo.demandas):
        armable = viga_armable(mc, res, mf, vigas[0].id, demandas=d)
        env = demandas.envolvente_barras(mc.barras_de("vigas", vigas[0].id))
        assert np.array_equal(armable.Mz_min, env["Mz_min"])
        assert np.array_equal(armable.Vy_max, env["Vy_max"])


@pytest.mark.parametrize("caso", ["sin viento", "rigido", "segundo orden"])
def test_sin_amplificar_es_la_envolvente_del_analisis(caso):
    if caso == "sin viento":
        mc, res = _resolver(edificio())
    elif caso == "rigido":
        mc, res = _resolver(_portico(lado=700.0, alto=3.0, viga=700.0))
    else:
        # El P-Δ ya incluye el segundo orden: no se suma dos veces.
        mc = _portico(carga=8.0, alto=6.0, viga=300.0).modelo_calculo()
        res = mc.modelo.resolver(
            combinaciones=combinaciones(casos=mc.casos), envolvente=True, segundo_orden=True
        )
    demandas = DemandasVigas(mc, res)
    assert not demandas.q_max and not demandas.delta_s
    barras = [k for k, o in enumerate(mc.origenes) if o.lista == "vigas"]
    _iguales(demandas.envolvente_barras(barras), res.envolvente_barras(barras))


def test_piso_demasiado_flexible():
    mf = _portico(viento=(2.0, 2.0), carga=8.0, alto=10.0, viga=250.0)
    mc, res = _resolver(mf)
    malas = [
        v for v in disenar_vigas(mc, res, mf)
        if any(x.nombre.startswith("Estabilidad") and not x.cumple for x in v.verificaciones)
    ]  # fmt: skip
    assert malas
    for v in malas:
        assert v.estado == "no cumple"
        assert any("demasiado flexible" in m for m in v.mensajes)


def test_envolvente_amplificada_valida_sus_datos():
    m = _portico().modelo_calculo().modelo
    combs = {"U": {"D": 1.0, "Wx": 1.0}}
    with pytest.raises(ValueError, match="no existe"):
        m.envolvente_amplificada(combs, ["Wz"], [0], np.ones((1, 1)))
    with pytest.raises(ValueError, match="amplificacion"):
        m.envolvente_amplificada(combs, ["Wx"], [0], np.ones((1, 2)))
    with pytest.raises(ValueError, match="finitos"):
        m.envolvente_amplificada(combs, ["Wx"], [0], np.full((1, 1), np.nan))
    with pytest.raises(ValueError, match="inválida"):
        m.envolvente_amplificada(combs, ["Wx"], [999], np.ones((1, 1)))
