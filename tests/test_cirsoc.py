# SPDX-License-Identifier: GPL-3.0-or-later
"""Normativa argentina: combinaciones de CIRSOC 201-2005 §9.2.1 con las cargas de
CIRSOC 101-2005 y secciones de hormigón según CIRSOC 201-2005 (Idea 7, experimental).

Ejemplos resueltos de *Ejemplos de aplicación del Reglamento Argentino de
Estructuras de Hormigón* (INTI-CIRSOC, 2005): 2.I.1 (flexión simple) y 3.I
(cortante con estribos). Se citan los datos y los resultados publicados.
"""

import pytest

from nervi import _core, design, normas
from nervi.design import aci318, cirsoc201

pytestmark = pytest.mark.filterwarnings("ignore::nervi.design.ModuloExperimentalWarning")

NORMA_CARGAS = "CIRSOC 101-2005"


def _factores(combs):
    return {frozenset(c.factores.items()) for c in combs}


# --- Combinaciones -------------------------------------------------------------------


def test_registro():
    n = normas.obtener("cargas", NORMA_CARGAS)
    assert n.implementada
    assert NORMA_CARGAS in design.normas_disponibles()
    assert normas.cita_caso(NORMA_CARGAS, "Lr") == "§4.9"
    assert normas.cita_caso(NORMA_CARGAS, "H") == ""
    h = normas.obtener("hormigon", "CIRSOC 201-2005")
    # Desde la entrada 2026-12-28-03 dimensiona vigas y columnas del proyecto.
    assert h.implementada and h.modulo == "nervi.design.cirsoc201"
    assert "CIRSOC 201-2005" in _core.NORMAS_HORMIGON


def test_combinaciones_coinciden_con_la_lista_hecha_a_mano():
    # D, L, Lr y un viento W en ambos sentidos, CIRSOC 201-2005 §9.2.1.
    combs = design.generar({"D": "D", "L": "L", "Lr": "Lr", "W": "W"}, norma=NORMA_CARGAS)
    a_mano = [
        {"D": 1.4},  # 9-1
        {"D": 1.2, "L": 1.6},  # 9-2 sin cubierta
        {"D": 1.2, "L": 1.6, "Lr": 0.5},  # 9-2
        {"D": 1.2, "Lr": 1.6, "L": 1.0},  # 9-3 con f1·L
        {"D": 1.2, "Lr": 1.6, "W": 0.8},  # 9-3 con 0.8 W
        {"D": 1.2, "Lr": 1.6, "W": -0.8},
        {"D": 1.2, "W": 1.6, "L": 1.0},  # 9-4 sin cubierta
        {"D": 1.2, "W": 1.6, "L": 1.0, "Lr": 0.5},  # 9-4
        {"D": 1.2, "W": -1.6, "L": 1.0},
        {"D": 1.2, "W": -1.6, "L": 1.0, "Lr": 0.5},
        {"D": 0.9, "W": 1.6},  # 9-6
        {"D": 0.9, "W": -1.6},
    ]
    assert len(combs) == len(a_mano)
    assert _factores(combs) == {frozenset(f.items()) for f in a_mano}
    assert combs[0].nombre == "(9-1): 1.4·D"
    assert combs[0].referencia == "CIRSOC 201-2005 9.2.1 (9-1)"


def test_sismo_nieve_f1_f2_empuje_y_servicio():
    tipos = {"D": "D", "L": "L", "S": "S", "E": "E", "H": "H"}
    combs = design.generar(
        tipos,
        norma=NORMA_CARGAS,
        estados=("resistencia", "servicio"),
        invertir_laterales=False,
        reducir_sobrecarga=True,
    )
    f = _factores(combs)
    # 9-5 con f1 = 0.5 y f2 = 0.2; 9-7 con y sin H; 9-2 con 1.6 H.
    assert frozenset({"D": 1.2, "E": 1.0, "L": 0.5, "S": 0.2}.items()) in f
    assert frozenset({"D": 0.9, "E": 1.0, "H": 1.6}.items()) in f
    assert frozenset({"D": 0.9, "E": 1.0}.items()) in f
    assert frozenset({"D": 1.2, "L": 1.6, "H": 1.6}.items()) in f
    # H no entra en 9-1 ni con 0.9 (eso es de ASCE 7-16 y ACI 318-19).
    assert frozenset({"D": 1.4, "H": 1.6}.items()) not in f
    assert not any(c.factores.get("H") == 0.9 for c in combs)
    servicio = [c for c in combs if c.estado == "servicio"]
    assert all(c.referencia == "CIRSOC 201-2005 9.5" for c in servicio)
    assert frozenset({"D": 1.0, "L": 1.0, "H": 1.0}.items()) in _factores(servicio)
    # Cubiertas que no dejan escurrir la nieve: f2 = 0.7.
    nieve = design.generar(
        tipos, norma=NORMA_CARGAS, invertir_laterales=False, nieve_sin_evacuar=True
    )
    assert frozenset({"D": 1.2, "E": 1.0, "L": 1.0, "S": 0.7}.items()) in _factores(nieve)


def test_el_edificio_puede_usar_cirsoc():
    from nervi import idealizacion

    assert idealizacion.combinaciones(NORMA_CARGAS) == {
        "(9-1): 1.4·D": {"D": 1.4},
        "(9-2): 1.2·D + 1.6·L": {"D": 1.2, "L": 1.6},
    }
    assert idealizacion.masa_por_defecto(NORMA_CARGAS) == {"D": 1.0}


# --- Hormigón ------------------------------------------------------------------------


def test_ejemplo_2_i_1_flexion():
    # H-25, ADN 420, bw = 120 mm, d = 366 mm, Mu = 52 kN·m → As = 415 mm².
    mat = cirsoc201.Materiales(fc=25.0)
    r = cirsoc201.armadura_flexion(52.0, 120.0, 366.0, mat)
    assert round(r.As_req) == 415
    assert r.As == r.As_req
    assert r.As_min == pytest.approx(1.4 * 120 * 366 / 420)
    assert r.resistencia.phi == 0.90
    assert r.resistencia.phiMn == pytest.approx(52.0, rel=1e-6)
    # Con 4Ø12 (452 mm², adoptada en el ejemplo) la sección resiste.
    r452 = cirsoc201.resistencia_flexion(120.0, 366.0, 452.0, mat)
    assert r452.phiMn >= 52.0


def test_ejemplo_3_i_cortante():
    # H-20, ADN 420, bw = 200 mm, d = 575 mm, Vu = 174,6 kN: Vc = 85,8 kN,
    # Av/s = 609 mm²/m, mínimo 159 mm²/m, separación máxima 0,29 m.
    mat = cirsoc201.Materiales(fc=20.0)
    r = cirsoc201.armadura_cortante(174.6, 200.0, 575.0, mat)
    assert r.Vc == pytest.approx(85.8, abs=0.1)
    assert round(r.Av_s * 1e3) == 609
    assert round(r.Av_s_min * 1e3) == 159
    assert r.s_max == 287.5
    # 2Ø8 c/0,17 m (592 mm²/m) no alcanza y 2Ø10 c/0,26 m (604 mm²/m) tampoco por
    # redondeo del ejemplo; con pasos de 25 mm queda 2Ø10 c/250 mm.
    e = cirsoc201.elegir_estribos(174.6, 200.0, 575.0, mat, diametros=(10,))
    assert e is not None
    assert (e.diametro, e.ramas, e.s) == (10, 2, 250.0)
    assert e.phiVn >= 174.6


def test_cirsoc_difiere_de_aci_donde_corresponde():
    # β1 con f'c = 30 MPa: CIRSOC 0.85 (§10.2.7.3), ACI 318-19 0.836.
    cir = cirsoc201.resistencia_flexion(300.0, 500.0, 3000.0, cirsoc201.Materiales(fc=30.0))
    aci = aci318.resistencia_flexion(300.0, 500.0, 3000.0, aci318.Materiales(fc=30.0))
    assert cir.a / cir.c == pytest.approx(0.85)
    assert aci.a / aci.c == pytest.approx(0.85 - 0.05 * 2 / 7)
    # Separación máxima de estribos: 400 mm en CIRSOC, 600 mm en ACI 318-19.
    mat = cirsoc201.Materiales(fc=25.0)
    assert cirsoc201.separacion_maxima(0.0, 300.0, 1000.0, mat) == 400.0
    assert aci318.separacion_maxima(0.0, 300.0, 1000.0, aci318.Materiales(fc=25.0)) == 500.0


def test_errores():
    with pytest.raises(ValueError, match=r"11\.5\.7\.9"):
        cirsoc201.armadura_cortante(2000.0, 200.0, 400.0, cirsoc201.Materiales(fc=20.0))
    with pytest.raises(ValueError, match=r"10\.3\.5"):
        cirsoc201.armadura_flexion(
            10.0, 200.0, 400.0, cirsoc201.Materiales(fc=20.0), eps_t_min=0.003
        )
    with pytest.raises(ValueError, match="desconocida"):
        _core.viga_separacion_maxima(
            _core.VERSION_CONTRATO_DISENO, 0.0, 200.0, 400.0, 25.0, norma="NBR 6118"
        )
