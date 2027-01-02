# SPDX-License-Identifier: GPL-3.0-or-later
"""Sismo de diseño en el edificio (C11, issue #81, segunda parte).

El efecto sísmico de ASCE 7-16 §12.4.2 en las combinaciones (``Ev = 0.2 SDS D`` y
``ρ``), el sismo modal espectral del modelo generado con ``W`` de §12.7.2 y el
escalado de §12.9.1.4, cada combinación con ``+E`` y ``-E``, el ``δs`` de los pisos
desplazables con el sismo (ACI 318-19 §6.6.4.6) y el sismo en ``edificio.json``
(versión 4). Los valores esperados salen de las ecuaciones de la norma y de la
superposición de los casos resueltos por separado.
"""

from __future__ import annotations

import copy
import warnings

import numpy as np
import pytest
from test_idealizacion import edificio

from nervi import formato
from nervi.design import combinaciones as comb
from nervi.design.aci318.columna import FACTORES_INERCIA
from nervi.design.estabilidad import DemandasVigas, EstabilidadEdificio
from nervi.dinamica import GRAVEDAD
from nervi.formato.errores import FormatoError
from nervi.idealizacion import CASO_SISMO, combinaciones, expandir_sismo, generar
from nervi.proyecto import Proyecto

SISMO = {
    "norma": "ASCE 7-16",
    "SDS": 1.0,
    "SD1": 0.6,
    "TL": 8.0,
    "R": 8.0,
    "Cd": 5.5,
    "Ie": 1.25,
    "redundancia": 1.3,
    "escalado": {"S1": 0.5, "periodo": {"X": 0.6, "Y": 0.6}},
}


def _generar(tipos, **opciones):
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", comb.ModuloExperimentalWarning)
        return comb.como_diccionario(comb.generar(tipos, **opciones))


# --- Combinaciones con el efecto sísmico (ASCE 7-16 §12.4.2) ---------------------------


def test_ev_y_redundancia_en_las_combinaciones_sismicas():
    tipos = {"D": "D", "L": "L", "E": "E"}
    base = _generar(tipos)
    con = _generar(tipos, sismo_vertical=0.2 * 0.8, redundancia=1.3)
    assert len(con) == len(base)
    for (nb, fb), (nc, fc) in zip(base.items(), con.items(), strict=True):
        if "E" not in fb:
            # Sin sismo, las mismas combinaciones, con los mismos factores.
            assert (nb, fb) == (nc, fc)
            continue
        assert fc["E"] == pytest.approx(1.3 * fb["E"], rel=1e-15)
        # 5.3.1e = 2.3.6(6): (1.2 + 0.2 SDS) D; 5.3.1g = 2.3.6(7): (0.9 - 0.2 SDS) D.
        esperado = 1.2 + 0.16 if nb.startswith("5.3.1e") else 0.9 - 0.16
        assert fc["D"] == pytest.approx(esperado, rel=1e-15)
        assert fc.get("L") == fb.get("L")
    # Por omisión, lo mismo que antes de las opciones.
    assert _generar(tipos, sismo_vertical=0.0, redundancia=1.0) == base
    with pytest.raises(ValueError, match="sismo_vertical"):
        _generar(tipos, sismo_vertical=-0.1)
    with pytest.raises(ValueError, match="redundancia"):
        _generar(tipos, redundancia=0.0)


def test_combinaciones_del_edificio_con_sismo():
    sin = combinaciones("ASCE 7-16", ["D", "L"])
    con = combinaciones("ASCE 7-16", ["D", "L", CASO_SISMO], sismo=SISMO)
    # Las de antes siguen iguales y se agregan las sísmicas, una vez cada una: el
    # sismo espectral no tiene signo.
    assert {k: v for k, v in con.items() if CASO_SISMO not in v} == sin
    sismicas = {k: v for k, v in con.items() if CASO_SISMO in v}
    assert sismicas == {
        "2.3.6(6): 1.4·D + 1.3·E + 1·L": {"D": pytest.approx(1.4), "E": 1.3, "L": 1.0},
        "2.3.6(7): 0.7·D + 1.3·E": {"D": pytest.approx(0.7), "E": 1.3},
    }
    # Sin Ev (vertical falso) y con ρ = 1.
    plano = combinaciones("ASCE 7-16", ["D", CASO_SISMO], sismo={**SISMO, "vertical": False})
    assert {k: v["D"] for k, v in plano.items() if CASO_SISMO in v} == {
        "2.3.6(6): 1.2·D + 1.3·E": 1.2,
        "2.3.6(7): 0.9·D + 1.3·E": 0.9,
    }
    with pytest.raises(ValueError, match="desconocido"):
        combinaciones("ASCE 7-16", ["D", "Ex"])


def test_expandir_sismo_en_dos_estados():
    combs = {"1.4D": {"D": 1.4}, "0.9D+E": {"D": 0.9, "E": 1.3}}
    assert expandir_sismo(combs) == {
        "1.4D": {"D": 1.4},
        "0.9D+E (+E)": {"D": 0.9, "E": 1.3},
        "0.9D+E (-E)": {"D": 0.9, "E": -1.3},
    }
    with pytest.raises(ValueError, match="ya existe"):
        expandir_sismo({**combs, "0.9D+E (+E)": {"D": 1.0}})


# --- Sismo del modelo generado -----------------------------------------------------------


@pytest.fixture(scope="module")
def calculo():
    mc = generar(edificio())
    modal = mc.modal(n_modos=12)
    sismo = mc.sismo(SISMO, modal)
    combs = expandir_sismo(combinaciones("ASCE 7-16", [*mc.casos, CASO_SISMO], sismo=SISMO))
    res = mc.resolver(combs, envolvente=True, sismo=sismo)
    return mc, modal, sismo, combs, res


def test_peso_sismico_y_escalado_al_cortante_basal(calculo):
    mc, modal, sismo, _, _ = calculo
    assert sismo.escalados is not None
    for k, e in enumerate(sismo.escalados):
        # W = masa · g (§12.7.2) y Cs = SDS / (R/Ie) (ecuación 12.8-2).
        w = float(modal.masa_total[k]) * GRAVEDAD
        assert e["Cs"] == pytest.approx(1.0 / (8.0 / 1.25), rel=1e-15)
        assert e["V"] == pytest.approx(e["Cs"] * w, rel=1e-12)
        assert e["factor_fuerzas"] == pytest.approx(max(1.0, e["V"] / e["Vt"]), rel=1e-12)
        # La componente de la dirección ya escalada da V (§12.9.1.4.1).
        vt = sismo.respuestas[k].cortante_basal_direccion * sismo.factores_fuerzas[k]
        assert vt == pytest.approx(max(e["V"], e["Vt"]), rel=1e-12)
    # Los desplazamientos van por Cd/Ie (§12.9.1.2).
    np.testing.assert_allclose(sismo.factores_desplazamientos, 5.5 / 1.25)
    assert mc.casos == ["D", "L"]


def test_cada_estado_es_la_combinacion_mas_o_menos_el_sismo(calculo):
    _, _, sismo, combs, res = calculo
    assert res.sismo is not None and res.sismo[1] is sismo
    assert res.combinaciones == list(combs)
    for nombre, f in combs.items():
        fe = f.get(CASO_SISMO, 0.0)
        estatico = {c: v for c, v in f.items() if c != CASO_SISMO}
        esperado = sum(v * res[c].reacciones for c, v in estatico.items()) + fe * sismo.reacciones
        np.testing.assert_allclose(res[nombre].reacciones, esperado, rtol=1e-12, atol=1e-9)
    # Una combinación con sismo no se arma por superposición.
    with pytest.raises(ValueError, match="sismo"):
        res.combinar("x", {"D": 1.0, CASO_SISMO: 1.0})


def test_la_envolvente_amplificada_lleva_el_sismo(calculo):
    mc, _, _, combs, res = calculo
    vigas = [k for k, o in enumerate(mc.origenes) if o.lista == "vigas"]
    unos = np.ones((len(combs), len(vigas)))
    env = mc.modelo.envolvente_amplificada(combs, [], vigas, unos, sismo=res.sismo)
    ref = res.envolvente_barras(vigas)
    for k in ("Mz_max", "Mz_min", "Vy_max", "N_min"):
        np.testing.assert_array_equal(env[k], ref[k])
    # Con δs en el sismo, los estados sísmicos crecen y los demás no.
    amp = np.where([CASO_SISMO in f for f in combs.values()], 1.5, 1.0)[:, None] * unos
    mayor = mc.modelo.envolvente_amplificada(combs, [], vigas, amp, sismo=res.sismo)
    assert (mayor["Mz_max"] >= ref["Mz_max"] - 1e-9).all()
    assert (mayor["Mz_max"] > ref["Mz_max"] + 1e-6).any()


def test_el_sismo_es_carga_lateral_para_el_diseno(calculo):
    mc, _, sismo, combs, res = calculo
    est = EstabilidadEdificio(mc, res, combs)
    assert est.laterales == [CASO_SISMO]
    assert est.motivo is None
    # ΣPu sale de las cargas verticales: el sismo horizontal no la cambia.
    sin = {k: {c: v for c, v in f.items() if c != CASO_SISMO} for k, f in combs.items()}
    inercias = np.array([FACTORES_INERCIA[o.lista] for o in mc.origenes])
    referencia = mc.modelo.estabilidad(sin, {}, inercias)
    assert est._e is not None
    assert est._e.combinaciones == list(combs)
    np.testing.assert_array_equal(est._e.carga_vertical, referencia.carga_vertical)
    np.testing.assert_array_equal(est._e.indice, referencia.indice)
    demandas = DemandasVigas(mc, res, est)
    assert all(v >= 1.0 for v in demandas.delta_s.values())
    # Los diagramas del sismo, como los de un caso, para Ms (§6.6.4.6.1).
    from nervi.design.edificio import _VistaResultados

    vista = _VistaResultados(res, ["D", CASO_SISMO], mc.n_barras, 1.0)
    columna = mc.barras_de("columnas", 1)[0]
    np.testing.assert_array_equal(
        vista[CASO_SISMO].diagrama(columna)["Mz"], sismo.diagrama(columna)["Mz"]
    )


# --- Proyecto y edificio.json --------------------------------------------------------------


def _proyecto():
    p = Proyecto()
    p.doc.fisico = edificio().a_json()
    p.revisar()
    return p


def test_proyecto_calcula_y_disena_con_el_sismo():
    p = _proyecto()
    p.calcular_edificio()
    antes = p.combinaciones_edificio()
    assert p.sismo is None and p.resultados_edificio.sismo is None
    p.editar_edificio({"sismo": copy.deepcopy(SISMO)}, "Sismo")
    assert not p.edificio_al_dia
    combs = p.combinaciones_edificio()
    assert {k: v for k, v in combs.items() if CASO_SISMO not in v} == antes
    con_e = [k for k, v in combs.items() if CASO_SISMO in v]
    assert len(con_e) == 4 and all(k.endswith(("(+E)", "(-E)")) for k in con_e)
    p.calcular_edificio()
    r = p.resultados_edificio
    assert r.sismo is not None and p.modal_edificio is not None
    assert r.combinaciones == list(combs)
    assert set(con_e) <= set(p.envolventes_edificio()["Envolvente ELU"])
    p.combinacion = con_e[1]
    assert p.resultado_edificio() is r[con_e[1]]
    assert p.rotulos_combinacion()[con_e[1]].nombre == "1,4 D − 1,3 E + L"
    p.combinacion = "Envolvente ELU"
    assert p.envolvente_edificio() is not None
    d = p.disenar_edificio()
    assert d.vigas and d.columnas
    # Con P-Δ, el sismo espectral no va todavía.
    p.poner_segundo_orden(True)
    with pytest.raises(ValueError, match="segundo orden"):
        p.calcular_edificio()


def test_propias_con_sismo_y_su_estado():
    p = _proyecto()
    propias = {
        "combinaciones": [
            {"nombre": "1.2D+E", "factores": {"D": 1.2, "E": 1.0}},
            {"nombre": "D+0.7E", "factores": {"D": 1.0, "E": 0.7}, "estado": "servicio"},
        ],
        "sismo": copy.deepcopy(SISMO),
    }
    p.editar_edificio(propias, "Propias con sismo")
    assert list(p.combinaciones_edificio()) == [
        "1.2D+E (+E)",
        "1.2D+E (-E)",
        "D+0.7E (+E)",
        "D+0.7E (-E)",
    ]
    assert p.envolventes_edificio() == {
        "Envolvente ELU": ["1.2D+E (+E)", "1.2D+E (-E)"],
        "Envolvente ELS": ["D+0.7E (+E)", "D+0.7E (-E)"],
    }
    # Se guarda en edificio.json 4 y se vuelve a abrir igual.
    formato.edificio.validar(p.edificio)
    assert formato.MODULOS["edificio"].version == 4


@pytest.mark.parametrize(
    ("cambio", "ruta"),
    [
        (lambda d: d.pop("sismo"), "combinaciones[0].factores.E"),
        (lambda d: d["sismo"].update(norma="NSR-10"), "sismo.norma"),
        (lambda d: d["sismo"].pop("SD1"), "sismo.SD1"),
        (lambda d: d["sismo"].update(R=0), "sismo.R"),
        (lambda d: d["sismo"].update(direcciones=["X", "X"]), "sismo.direcciones"),
        (lambda d: d["sismo"].update(regla="30-100"), "sismo.regla"),
        (lambda d: d["sismo"].update(amortiguamiento=1.0), "sismo.amortiguamiento"),
        (lambda d: d["sismo"].update(vertical=1), "sismo.vertical"),
        (lambda d: d["sismo"]["escalado"]["periodo"].pop("Y"), "sismo.escalado.periodo.Y"),
        (lambda d: d["sismo"].update(otra=1), "sismo.otra"),
        (lambda d: d.update(modal={"masa": {"D": 1.0, "E": 1.0}}), "modal.masa.E"),
    ],
)
def test_sismo_invalido_en_edificio_json(cambio, ruta):
    d = {
        "combinaciones": [{"nombre": "D+E", "factores": {"D": 1.0, "E": 1.0}}],
        "sismo": copy.deepcopy(SISMO),
    }
    formato.edificio.validar(copy.deepcopy(d))
    cambio(d)
    with pytest.raises(FormatoError) as e:
        formato.edificio.validar(d)
    assert e.value.ruta == ruta


def test_delta_s_de_los_pisos_desplazables_con_el_sismo():
    # Con columnas de 20 x 20 los pisos son desplazables (Q > 0.05, §6.6.4.3): el
    # sismo es la carga lateral que va con δs en las vigas y en las columnas.
    from nervi.design.aci318.columna import _momento_lateral
    from nervi.design.edificio import _VistaResultados
    from nervi.fisico import ModeloFisico

    datos = edificio().a_json()
    for s in datos["secciones"]:
        if s["nombre"].startswith("C"):
            s["b"] = s["h"] = 200.0
    mc = generar(ModeloFisico.desde_json(datos))
    sismo = mc.sismo(SISMO, mc.modal(n_modos=12))
    combs = expandir_sismo(combinaciones("ASCE 7-16", [*mc.casos, CASO_SISMO], sismo=SISMO))
    res = mc.resolver(combs, envolvente=True, sismo=sismo)
    est = EstabilidadEdificio(mc, res, combs)
    demandas = DemandasVigas(mc, res, est)
    assert demandas.delta_s and max(demandas.delta_s.values()) > 1.0
    vigas = sorted(demandas.delta_s)
    amplificada = demandas.envolvente_barras(vigas)
    lineal = res.envolvente_barras(vigas)
    assert (amplificada["Mz_max"] >= lineal["Mz_max"] - 1e-9).all()
    assert (amplificada["Mz_max"] > lineal["Mz_max"] + 1e-6).any()
    # En una columna, Ms de un estado sísmico es fE·|E| (§6.6.4.6.1).
    vista = _VistaResultados(res, est.laterales, mc.n_barras, 1.0)
    columna = mc.barras_de("columnas", 1)[0]
    nombre = next(n for n, f in combs.items() if f.get(CASO_SISMO, 0.0) < 0.0)
    x = vista[nombre].diagrama(columna)["x"]
    ms = _momento_lateral(vista, combs[nombre], est.laterales, columna, "Mz", x)
    np.testing.assert_array_equal(ms, combs[nombre][CASO_SISMO] * sismo.diagrama(columna)["Mz"])
