# SPDX-License-Identifier: GPL-3.0-or-later
"""Casos Lr, S, H y W del edificio y sus combinaciones (issue #150)."""

from __future__ import annotations

import math
import warnings

import numpy as np
import pytest

from nervi import formato
from nervi.design import combinaciones as comb
from nervi.fisico import ModeloFisico
from nervi.formato.errores import FormatoError
from nervi.idealizacion import casos_de, combinaciones


def _generar(tipos, **opciones):
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", comb.ModuloExperimentalWarning)
        return comb.generar(tipos, norma="ASCE 7-16", **opciones)


def _edificio(
    longitud: str = "m",
    *,
    piso: dict | None = None,
    losa: dict | None = None,
    empuje=None,
    con_losa: bool = True,
) -> ModeloFisico:
    """Una planta de 6 x 4 m a 3 m con cuatro columnas, cuatro vigas, una losa y un
    muro de 4 m en el lado x = 0 (de (0, 0) a (0, 4))."""
    e = {"mm": 1000.0, "cm": 100.0, "m": 1.0}[longitud]
    mf = ModeloFisico(longitud=longitud)
    pb = mf.agregar_piso("PB", 0.0)
    p1 = mf.agregar_piso("P1", 3.0 * e, permanente=1.0, sobrecarga=2.0, **(piso or {}))
    h = mf.agregar_material("H-25", "hormigon", fc=25.0)
    c = mf.agregar_seccion("C", "rectangular", b=400.0, h=400.0)
    v = mf.agregar_seccion("V", "rectangular", b=200.0, h=500.0)
    esquinas = [(0.0, 0.0), (6.0 * e, 0.0), (6.0 * e, 4.0 * e), (0.0, 4.0 * e)]
    for k, p in enumerate(esquinas):
        if k in (1, 2):
            mf.agregar_columna(p, pb, p1, c, h)
    mf.agregar_muro(esquinas[0], esquinas[3], pb, p1, 200.0, h, empuje=empuje)
    for k in range(4):
        mf.agregar_viga(p1, esquinas[k], esquinas[(k + 1) % 4], v, h)
    if con_losa:
        mf.agregar_losa(p1, esquinas, 120.0, h, **(losa or {}))
    return mf


# --- Combinaciones -------------------------------------------------------------------


def test_sin_casos_nuevos_las_combinaciones_no_cambian():
    # Un edificio sin techo, nieve, viento ni empuje: las mismas de antes del #150.
    mf = _edificio()
    assert casos_de(mf) == ["D", "L"]
    assert combinaciones(casos=casos_de(mf)) == {
        "2.3.1(1): 1.4·D": {"D": 1.4},
        "2.3.1(2): 1.2·D + 1.6·L": {"D": 1.2, "L": 1.6},
    }


def test_empuje_con_su_factor_cuando_suma_y_cuando_se_opone():
    # ASCE 7-16 §2.3.1 y ACI 318-19 §5.3.8: 1.6H si suma; 0.9H si se opone y es
    # permanente, sin H si no lo es. En servicio, 1.0H.
    nombres = [c.factores for c in _generar({"D": "D", "L": "L", "H": "H"})]
    assert nombres == [
        {"D": 1.4, "H": 1.6},
        {"D": 1.4, "H": 0.9},
        {"D": 1.2, "L": 1.6, "H": 1.6},
        {"D": 1.2, "L": 1.6, "H": 0.9},
    ]
    sin_permanente = _generar({"D": "D", "L": "L", "H": "H"}, empuje_permanente=False)
    assert [c.factores for c in sin_permanente] == [
        {"D": 1.4, "H": 1.6},
        {"D": 1.4},
        {"D": 1.2, "L": 1.6, "H": 1.6},
        {"D": 1.2, "L": 1.6},
    ]
    servicio = _generar({"D": "D", "L": "L", "H": "H"}, estados=("servicio",))
    assert [c.factores for c in servicio] == [
        {"D": 1.0, "H": 1.0},
        {"D": 1.0, "L": 1.0, "H": 1.0},
    ]


def test_combinaciones_con_techo_nieve_y_viento():
    # Lr y S son alternativos ("Lr o S o R"); cada viento con los dos signos.
    c = combinaciones(casos=["D", "L", "Lr", "S", "Wx", "Wy"])
    assert c["2.3.1(2): 1.2·D + 1.6·L + 0.5·Lr"] == {"D": 1.2, "L": 1.6, "Lr": 0.5}
    assert c["2.3.1(3): 1.2·D + 1.6·S + 0.5·Wx"] == {"D": 1.2, "S": 1.6, "Wx": 0.5}
    assert c["2.3.1(4): 1.2·D - 1·Wy + 1·L + 0.5·S"] == {"D": 1.2, "Wy": -1.0, "L": 1.0, "S": 0.5}
    assert c["2.3.1(5): 0.9·D - 1·Wx"] == {"D": 0.9, "Wx": -1.0}
    # Ninguna combinación suma Lr y S a la vez.
    assert not any("Lr" in f and "S" in f for f in c.values())
    with pytest.raises(ValueError, match="desconocido"):
        combinaciones(casos=["D", "Ex"])


# --- Casos del modelo generado ----------------------------------------------------


def test_casos_solo_si_hay_cargas():
    assert casos_de(_edificio(piso={"techo": 0.0, "viento": [0.0, 0.0]})) == ["D", "L"]
    assert casos_de(_edificio(losa={"nieve": 0.5})) == ["D", "L", "S"]
    assert casos_de(_edificio(piso={"techo": 1.0, "viento": [0.0, 3.0]}, empuje=[0, 10])) == [
        "D",
        "L",
        "Lr",
        "H",
        "Wy",
    ]
    mc = _edificio(piso={"techo": 1.0}).modelo_calculo()
    assert mc.casos == ["D", "L", "Lr"]
    assert [c.nombre for c in mc.modelo._casos] == ["D", "L", "Lr"]


def test_techo_y_nieve_se_reparten_como_la_sobrecarga():
    # Con el mismo valor que la sobrecarga, Lr y S dan exactamente lo mismo que L.
    mf = _edificio(piso={"techo": 2.0}, losa={"nieve": 2.0})
    mc = mf.modelo_calculo()
    r = mc.resolver({})
    for caso in ("Lr", "S"):
        assert np.array_equal(r[caso].desplazamientos, r["L"].desplazamientos)
        assert np.array_equal(r[caso].reacciones, r["L"].reacciones)
    # Equilibrio: 2 kN/m² · 24 m².
    assert r["S"].reacciones[mc.apoyos, 2].sum() == pytest.approx(48.0, rel=1e-12)


def test_la_losa_reemplaza_el_techo_del_piso():
    mf = _edificio(piso={"techo": 0.96}, losa={"techo": 0.5})
    assert mf.cargas_losa(1)["techo"] == 0.5
    r = mf.repartir_cargas()
    assert r.total("techo") == pytest.approx(0.5 * 24.0, rel=1e-12)


def test_viento_en_el_diafragma():
    mf = _edificio(piso={"viento": [12.0, -5.0]})
    mc = mf.modelo_calculo()
    assert mc.casos == ["D", "L", "Wx", "Wy"]
    r = mc.resolver()
    reac = r["Wx"].reacciones[mc.apoyos].sum(axis=0)
    assert reac[:3] == pytest.approx([-12.0, 0.0, 0.0], abs=1e-9)
    reac = r["Wy"].reacciones[mc.apoyos].sum(axis=0)
    assert reac[:3] == pytest.approx([0.0, 5.0, 0.0], abs=1e-9)
    # Las combinaciones por omisión del modelo usan los dos vientos con los dos signos.
    assert "2.3.1(5): 0.9·D - 1·Wy" in r.combinaciones


def test_viento_sin_losa_no_tiene_donde_aplicarse():
    mf = _edificio(piso={"viento": [12.0, 0.0]}, con_losa=False)
    with pytest.raises(ValueError, match="viento pero no tiene losas"):
        mf.modelo_calculo()


@pytest.mark.parametrize("longitud", ["m", "mm"])
def test_empuje_sobre_el_muro(longitud):
    # Presión de 30 kN/m² abajo y 6 arriba sobre un muro de 4 m de largo y 3 m de
    # alto: resultante (30 + 6) / 2 · 3 · 4 = 216 kN, a z = h (2·6 + 30) / (3 (6 + 30))
    # = 1,1667 m de la base. El muro va de (0, 0) a (0, 4): positivo empuja hacia la
    # izquierda, -x.
    mf = _edificio(longitud, empuje=[6.0, 30.0])
    mc = mf.modelo_calculo()
    assert mc.casos == ["D", "L", "H"]
    r = mc.resolver({})
    reac = r["H"].reacciones[mc.apoyos]
    assert reac[:, 0].sum() == pytest.approx(216.0, rel=1e-12)
    assert reac[:, 1].sum() == pytest.approx(0.0, abs=1e-9)
    # Momento de las reacciones respecto del eje y por el origen: equilibra el del
    # empuje, F · z (las reacciones están en z = 0).
    e = {"m": 1.0, "mm": 1000.0}[longitud]
    nudos = mc.nudos[mc.apoyos]
    my = reac[:, 4].sum() + (nudos[:, 2] * reac[:, 0] - nudos[:, 0] * reac[:, 2]).sum()
    z = 3.0 * (2 * 6.0 + 30.0) / (3 * (6.0 + 30.0))
    # El empuje (-216 kN en x a la altura z) da My = z · Fx alrededor del origen.
    assert my / e == pytest.approx(216.0 * z, rel=1e-9)


def test_empuje_negativo_empuja_al_otro_lado():
    a = _edificio(empuje=[0.0, 20.0]).modelo_calculo()
    b = _edificio(empuje=[0.0, -20.0]).modelo_calculo()
    ra, rb = a.resolver({})["H"], b.resolver({})["H"]
    np.testing.assert_allclose(ra.reacciones, -rb.reacciones, atol=1e-9)
    # 20 / 2 · 3 m · 4 m = 120 kN hacia -x: las reacciones van hacia +x.
    assert ra.reacciones[a.apoyos, 0].sum() == pytest.approx(120.0, rel=1e-12)


# --- Formato -------------------------------------------------------------------------


def test_formato_valida_las_cargas_nuevas():
    mf = ModeloFisico()
    with pytest.raises(FormatoError, match="no puede ser negativa"):
        mf.agregar_piso("P", 3.0, techo=-1.0)
    with pytest.raises(FormatoError, match="2 números"):
        mf.agregar_piso("P", 3.0, viento=[1.0])
    pb = mf.agregar_piso("PB", 0.0)
    p1 = mf.agregar_piso("P1", 3.0, viento=[1.0, -2.0], nieve=0.5)
    h = mf.agregar_material("H", "hormigon", fc=25.0)
    with pytest.raises(FormatoError, match="2 números"):
        mf.agregar_muro((0, 0), (0, 4), pb, p1, 200.0, h, empuje=[1.0, float("nan")])
    formato.edificio.validar(
        {"combinaciones": [{"nombre": "0.9D+Wx", "factores": {"D": 0.9, "Wx": 1.0, "H": 0.9}}]}
    )
    with pytest.raises(FormatoError, match="caso desconocido"):
        formato.edificio.validar({"combinaciones": [{"nombre": "X", "factores": {"Ex": 1.0}}]})
    # El sismo E solo va con los datos del sismo (edificio.json 4, C11).
    with pytest.raises(FormatoError, match="datos del sismo"):
        formato.edificio.validar({"combinaciones": [{"nombre": "D+E", "factores": {"E": 1.0}}]})


def test_se_guardan_en_el_nrv(tmp_path):
    from nervi.proyecto import Proyecto

    mf = _edificio(piso={"techo": 0.96, "viento": [3.0, 4.0]}, empuje=[0.0, 15.0])
    doc = formato.Documento.nuevo("edificio")
    doc.fisico = mf.a_json()
    ruta = tmp_path / "e.nrv"
    formato.guardar(doc, ruta)
    abierto = formato.abrir(ruta)
    assert abierto.fisico == mf.a_json()
    p = Proyecto(abierto)
    assert p.casos_edificio() == ["D", "L", "Lr", "H", "Wx", "Wy"]
    p.calcular_edificio()
    assert p.nombres_resultado()[-6:] == p.casos_edificio()
    assert math.isfinite(float(p.resultados_edificio["H"].desplazamientos.max()))
