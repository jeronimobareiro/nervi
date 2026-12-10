# SPDX-License-Identifier: GPL-3.0-or-later
"""Columnas de varios tramos con sección por planta, pandeo y recubrimiento (Idea 6,
tarea U4): formato ``fisico`` 4, API de :class:`nervi.fisico.ModeloFisico` y modelo
de cálculo generado por tramo."""

import math

import numpy as np
import pytest

from nervi.fisico import ModeloFisico
from nervi.formato import fisico as fmt
from nervi.formato.errores import FormatoError
from nervi.secciones import rectangular


def _torre(tramos=None, **datos) -> tuple[ModeloFisico, dict]:
    """Tres pisos de 3 m y una viga por piso entre dos columnas: la de (0, 0) de una
    pieza de Planta baja a Piso 3 y la de (6, 0) en tres columnas apiladas."""
    mf = ModeloFisico()
    p = [mf.agregar_piso(n, 3.0 * k) for k, n in enumerate(("PB", "P1", "P2", "P3"))]
    h = mf.agregar_material("H-25", "hormigon", fc=25.0)
    c40 = mf.agregar_seccion("C 40x40", "rectangular", b=400.0, h=400.0)
    c30 = mf.agregar_seccion("C 30x30", "rectangular", b=300.0, h=300.0)
    v = mf.agregar_seccion("V 25x50", "rectangular", b=250.0, h=500.0)
    tramos = [(p[t[0]], {40: c40, 30: c30}[t[1]]) for t in (tramos or [])]
    col = mf.agregar_columna((0.0, 0.0), p[0], p[3], c40, h, nombre="C1", tramos=tramos, **datos)
    for k in range(3):
        mf.agregar_columna((6.0, 0.0), p[k], p[k + 1], c40, h, nombre="C2")
        mf.agregar_viga(p[k + 1], (0.0, 0.0), (6.0, 0.0), v, h)
        mf.agregar_losa(p[k + 1], [(0.0, 0.0), (6.0, 0.0), (6.0, 4.0), (0.0, 4.0)], 120.0, h)
    return mf, {"pisos": p, "c40": c40, "c30": c30, "col": col, "h": h}


# --- Formato ---------------------------------------------------------------------------
def test_se_guardan_tramos_pandeo_y_recubrimiento():
    mf, d = _torre([(2, 30)], pandeo=[1.2, 0.8], recubrimiento=40)
    c = mf.elemento("columnas", d["col"])
    assert c["tramos"] == [{"piso": d["pisos"][2], "seccion": d["c30"]}]
    assert c["pandeo"] == [1.2, 0.8] and c["recubrimiento"] == 40.0
    otra = ModeloFisico.desde_json(mf.a_json())
    assert otra.a_json() == mf.a_json()


def test_sin_tramos_no_se_escribe_la_clave():
    mf, d = _torre([])
    assert "tramos" not in mf.elemento("columnas", d["col"])


@pytest.mark.parametrize(
    ("cambio", "ruta"),
    [
        ({"pandeo": [1.0]}, "pandeo"),
        ({"pandeo": [1.0, 0.0]}, "pandeo[1]"),
        ({"pandeo": [1.0, float("inf")]}, "pandeo[1]"),
        ({"recubrimiento": 0}, "recubrimiento"),
        ({"tramos": {"piso": 2}}, "tramos"),
        ({"tramos": [{"piso": 1, "seccion": 2}]}, "tramos[0].piso"),  # el pie
        ({"tramos": [{"piso": 4, "seccion": 2}]}, "tramos[0].piso"),  # la cabeza
        ({"tramos": [{"piso": 2, "seccion": 99}]}, "tramos[0].seccion"),
        ({"tramos": [{"piso": 2}]}, "tramos[0].seccion"),
        ({"tramos": [{"piso": 2, "seccion": 2, "x": 1}]}, "tramos[0].x"),
        (
            {"tramos": [{"piso": 2, "seccion": 2}, {"piso": 2, "seccion": 1}]},
            "tramos[1].piso",
        ),
    ],
)
def test_datos_invalidos_dicen_la_ruta(cambio, ruta):
    mf, d = _torre([])
    antes = mf.a_json()
    with pytest.raises(FormatoError) as e:
        mf.editar("columnas", d["col"], **cambio)
    assert f"columnas[0].{ruta}" in str(e.value)
    assert mf.a_json() == antes


def test_secciones_por_tramo_une_los_iguales_y_ordena():
    nivel = {1: 0.0, 2: 3.0, 3: 6.0, 4: 9.0}
    c = {"desde": 1, "hasta": 4, "seccion": 1}
    assert fmt.secciones_por_tramo(c, nivel) == [(0.0, 9.0, 1)]
    c["tramos"] = [{"piso": 3, "seccion": 2}, {"piso": 2, "seccion": 1}]
    assert fmt.secciones_por_tramo(c, nivel) == [(0.0, 6.0, 1), (6.0, 9.0, 2)]


# --- API -------------------------------------------------------------------------------
def test_tramos_y_seccion_en_cada_planta():
    mf, d = _torre([(2, 30)])
    pb, p1, p2, p3 = d["pisos"]
    t = mf.tramos_columna(d["col"])
    assert [(x["desde"], x["hasta"], x["seccion"]) for x in t] == [
        (pb, p2, d["c40"]),
        (p2, p3, d["c30"]),
    ]
    assert mf.seccion_columna(d["col"], p1) == d["c40"]
    assert mf.seccion_columna(d["col"], p2) == d["c40"]  # el tramo que llega desde abajo
    assert mf.seccion_columna(d["col"], p3) == d["c30"]
    assert mf.seccion_columna(d["col"]) == d["c30"]
    with pytest.raises(KeyError):
        mf.seccion_columna(d["col"], pb)


def test_la_columna_se_ve_en_cada_planta_que_cruza():
    mf, d = _torre([(2, 30)])
    for piso in d["pisos"][1:]:
        assert d["col"] in [c["id"] for c in mf.en_piso(piso)["columnas"]]
    assert mf.en_piso(d["pisos"][0])["columnas"] == []


def test_no_se_quita_una_seccion_o_un_piso_que_usa_un_tramo():
    mf, d = _torre([(2, 30)])
    antes = mf.a_json()
    with pytest.raises(FormatoError, match="lo usa columnas"):
        mf.quitar("secciones", d["c30"])
    with pytest.raises(FormatoError, match="lo usa columnas"):
        mf.quitar("pisos", d["pisos"][2])
    assert mf.a_json() == antes


def test_quitar_el_piso_de_un_cambio_de_seccion():
    # Con el piso se va su cambio de sección: el tramo de abajo sigue hasta arriba.
    mf, d = _torre([(2, 30)])
    mf.quitar_piso(d["pisos"][2])
    c = mf.elemento("columnas", d["col"])
    assert "tramos" not in c and c["desde"] == d["pisos"][0] and c["hasta"] == d["pisos"][3]


def test_copiar_planta_lleva_la_seccion_que_se_ve():
    mf, d = _torre([(2, 30)])
    nuevo = mf.agregar_piso("P4", 12.0)
    mf.copiar_piso(d["pisos"][3], [nuevo], ["columnas"])
    copia = [c for c in mf.lista("columnas") if c["hasta"] == nuevo and c["punto"] == [0.0, 0.0]]
    assert len(copia) == 1 and copia[0]["seccion"] == d["c30"] and "tramos" not in copia[0]
    assert copia[0]["desde"] == d["pisos"][3]


# --- Modelo de cálculo -----------------------------------------------------------------
def _por_coordenadas(mc, r, caso):
    clave = {tuple(np.round(p, 9)): k for k, p in enumerate(mc.nudos)}
    orden = sorted(clave)
    return orden, r[caso].desplazamientos[[clave[k] for k in orden]]


def test_columna_de_tres_tramos_iguales_es_como_tres_apiladas():
    # Verificación cruzada: la columna de una pieza de PB a P3 y otra de tres columnas
    # apiladas, en el mismo lugar, dan el mismo modelo y los mismos resultados.
    una, _ = _torre([])
    apiladas, d = _torre([])
    c = apiladas.elemento("columnas", d["col"])
    apiladas.quitar("columnas", d["col"])
    for k in range(3):
        apiladas.agregar_columna(
            c["punto"], d["pisos"][k], d["pisos"][k + 1], c["seccion"], c["material"]
        )
    a, b = una.modelo_calculo(), apiladas.modelo_calculo()
    assert a.n_barras == b.n_barras and len(a.apoyos) == len(b.apoyos)
    ra, rb = a.resolver({}), b.resolver({})
    for caso in ("D", "L"):
        na, da = _por_coordenadas(a, ra, caso)
        nb, db = _por_coordenadas(b, rb, caso)
        assert na == nb
        np.testing.assert_allclose(da, db, rtol=1e-9, atol=1e-15)
        np.testing.assert_allclose(
            ra[caso].reacciones[a.apoyos].sum(axis=0),
            rb[caso].reacciones[b.apoyos].sum(axis=0),
            rtol=1e-12,
        )


def test_cada_tramo_lleva_su_seccion_y_su_peso():
    mf, d = _torre([(2, 30)])
    mc = mf.modelo_calculo()
    barras = mc.barras_de("columnas", d["col"])
    assert len(barras) == 3  # partida en los pisos 1 y 2
    origenes = [mc.origenes[b] for b in barras]
    # Abscisas desde el pie de la columna, no del tramo.
    assert [(o.s0, o.s1) for o in origenes] == [(0.0, 3.0), (3.0, 6.0), (6.0, 9.0)]
    mm = 1e-3
    areas = [mc.modelo._barras[b]["props"][2] for b in barras]
    assert areas == [
        rectangular(400 * mm, 400 * mm)["A"],
        rectangular(400 * mm, 400 * mm)["A"],
        rectangular(300 * mm, 300 * mm)["A"],
    ]
    # Equilibrio vertical en D: losas + vigas + columnas con el área de cada tramo.
    r = mc.resolver({})
    rep = mf.repartir_cargas()
    peso = 25.0 * (
        3 * 6.0 * 0.125  # vigas
        + 3 * 3.0 * 0.16  # columnas apiladas de 40 x 40
        + 2 * 3.0 * 0.16  # dos tramos de 40 x 40
        + 3.0 * 0.09  # tramo de 30 x 30
    )
    total = rep.total_losas("peso_propio") + rep.total_losas("permanente") + peso
    assert math.isclose(r["D"].reacciones[:, 2].sum(), total, rel_tol=1e-12)


def test_brazo_de_la_viga_hasta_la_cara_del_tramo_mas_ancho():
    # En el piso 2 se encuentran el tramo de 40 x 40 (abajo) y el de 30 x 30 (arriba):
    # la viga llega a la cara del más ancho; en el piso 3, a la del de 30 x 30.
    mf, _d = _torre([(2, 30)])
    mc = mf.modelo_calculo()
    vigas = {
        mc.origenes[b].id: mc.origenes[b]
        for b in range(mc.n_barras)
        if mc.origenes[b].lista == "vigas"
    }
    v = sorted(vigas.values(), key=lambda o: o.id)
    assert v[1].brazo_i == pytest.approx(0.2) and v[2].brazo_i == pytest.approx(0.15)


def test_articulacion_en_la_cabeza_queda_en_el_ultimo_tramo():
    mf, d = _torre([(2, 30)], articulada_cabeza=True)
    mc = mf.modelo_calculo()
    lib = [mc.modelo._barras[b]["liberaciones"] for b in mc.barras_de("columnas", d["col"])]
    assert [any(x) for x in lib] == [False, False, True]
    assert lib[2][10] and lib[2][11] and not lib[2][4]
