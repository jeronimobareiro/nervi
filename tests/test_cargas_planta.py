# SPDX-License-Identifier: GPL-3.0-or-later
"""Cargas en planta del edificio (U19, issue #78): puntuales, lineales y en zonas.

Se dibujan en la planta de un piso y se reparten a vigas y muros como la carga de la
losa (``nervi_core::losas::cargas``): sobre el eje de un apoyo la recibe entera; sobre
una losa, cada punto va al borde apoyado más cercano. Las pruebas comprueban el
formato, el equilibrio exacto, el reparto a mano en casos simples y que el modelo de
cálculo recibe lo mismo."""

import math

import numpy as np
import pytest

from nervi.fisico import ModeloFisico
from nervi.formato.errores import FormatoError
from nervi.ia import operaciones as ops
from nervi.ia.herramientas import FuenteTrabajo, Herramientas
from nervi.reparto import resultante_carga


def _paño() -> tuple[ModeloFisico, int, dict[str, int]]:
    """Losa de 6 x 5 m apoyada en cuatro vigas, sin carga de superficie (el peso
    propio va en su caso y no se mezcla con las cargas en planta)."""
    mf = ModeloFisico()
    pb = mf.agregar_piso("Planta baja", 0.0)
    p1 = mf.agregar_piso("Piso 1", 3.0)
    h = mf.agregar_material("H-25", "hormigon", fc=25.0)
    c = mf.agregar_seccion("C 30x30", "rectangular", b=300.0, h=300.0)
    v = mf.agregar_seccion("V 20x50", "rectangular", b=200.0, h=500.0)
    for punto in [(0, 0), (6, 0), (6, 5), (0, 5)]:
        mf.agregar_columna(punto, pb, p1, c, h)
    vigas = {
        nombre: mf.agregar_viga(p1, a, b, v, h, nombre=nombre)
        for nombre, a, b in [
            ("abajo", (0, 0), (6, 0)),
            ("derecha", (6, 0), (6, 5)),
            ("arriba", (6, 5), (0, 5)),
            ("izquierda", (0, 5), (0, 0)),
        ]
    }
    mf.agregar_losa(p1, [(0, 0), (6, 0), (6, 5), (0, 5)], 120.0, h)
    return mf, p1, vigas


def test_formato_valida_la_forma_el_caso_y_el_valor():
    mf, p1, _ = _paño()
    mf.agregar_carga(p1, "permanente", 10.0, punto=(1.0, 1.0))
    mf.agregar_carga(p1, "sobrecarga", 4.0, p1=(0, 1), p2=(6, 1), valor_fin=8.0)
    mf.agregar_carga(p1, "techo", 1.5, contorno=[(1, 1), (2, 1), (2, 2)])
    assert len(mf.lista("cargas")) == 3
    with pytest.raises(FormatoError):
        mf.agregar_carga(p1, "permanente", 1.0)  # sin geometría
    with pytest.raises(FormatoError):
        mf.agregar_carga(p1, "permanente", 1.0, punto=(0, 0), p1=(0, 0), p2=(1, 0))
    with pytest.raises(FormatoError):
        mf.agregar_carga(p1, "permanente", 1.0, punto=(0, 0), valor_fin=2.0)
    with pytest.raises(FormatoError):
        mf.agregar_carga(p1, "viento", 1.0, punto=(0, 0))
    with pytest.raises(FormatoError):
        mf.agregar_carga(p1, "permanente", -1.0, punto=(0, 0))
    with pytest.raises(FormatoError):
        mf.agregar_carga(p1, "permanente", 1.0, contorno=[(0, 0), (1, 0)])
    with pytest.raises((FormatoError, KeyError)):
        mf.agregar_carga(99, "permanente", 1.0, punto=(0, 0))
    # Ida y vuelta por fisico.json.
    assert ModeloFisico.desde_json(mf.a_json()).a_json() == mf.a_json()


def test_resultante_de_cada_forma():
    puntual = {"punto": [0, 0], "valor": 12.0}
    lineal = {"p1": [0, 0], "p2": [3, 4], "valor": 2.0, "valor_fin": 6.0}
    zona = {"contorno": [[0, 0], [2, 0], [2, 3], [0, 3]], "valor": 1.5}
    assert resultante_carga(puntual, 1.0) == 12.0
    assert resultante_carga(lineal, 1.0) == pytest.approx(0.5 * (2 + 6) * 5)
    assert resultante_carga(zona, 1.0) == pytest.approx(9.0)
    # En centímetros: el largo y el área pasan a metros.
    assert resultante_carga(lineal, 0.01) == pytest.approx(0.5 * (2 + 6) * 0.05)
    assert resultante_carga(zona, 0.01) == pytest.approx(1.5 * 6 * 1e-4)


def test_sobre_una_viga_la_recibe_entera():
    mf, p1, vigas = _paño()
    mf.agregar_carga(p1, "permanente", 10.0, p1=(0, 0), p2=(6, 0))
    mf.agregar_carga(p1, "permanente", 20.0, punto=(6, 2))
    r = mf.repartir_cargas()
    assert r.de_carga(1) == {("vigas", vigas["abajo"]): pytest.approx(60.0)}
    assert r.de_carga(2) == {("vigas", vigas["derecha"]): pytest.approx(20.0)}
    (f,) = r.puntuales_de(("vigas", vigas["derecha"]))
    assert f.s == pytest.approx(2.0) and f.cargas["permanente"] == pytest.approx(20.0)
    tramos = [t for t in r.de(("vigas", vigas["abajo"])) if t.carga == 1]
    assert [(t.a, t.b) for t in tramos] == [(pytest.approx(0.0), pytest.approx(6.0))]
    assert tramos[0].cargas["permanente"] == (pytest.approx(10.0), pytest.approx(10.0))


def test_tabique_que_cruza_la_losa():
    # A lo ancho en y = 2,5 (la mitad): cada punto va al borde más cercano. El tramo
    # central (de 2,5 a 3,5 m) queda a 2,5 m de las dos vigas largas y los extremos
    # cruzan en perpendicular las zonas de las vigas cortas: llegan como fuerzas.
    mf, p1, vigas = _paño()
    mf.agregar_carga(p1, "permanente", 6.0, p1=(0, 2.5), p2=(6, 2.5))
    r = mf.repartir_cargas()
    recibe = r.de_carga(1)
    assert math.fsum(recibe.values()) == pytest.approx(36.0)
    assert recibe[("vigas", vigas["izquierda"])] == pytest.approx(15.0)
    assert recibe[("vigas", vigas["derecha"])] == pytest.approx(15.0)
    assert r.puntuales_de(("vigas", vigas["izquierda"]))[0].s == pytest.approx(2.5)


def test_equilibrio_exacto_y_lo_que_no_se_reparte():
    mf, p1, _ = _paño()
    mf.editar("pisos", p1, permanente=1.5, sobrecarga=2.0)
    mf.agregar_hueco(p1, [(4, 1), (5, 1), (5, 2), (4, 2)])
    mf.agregar_carga(p1, "permanente", 3.0, contorno=[(3, 0.5), (5.5, 0.5), (5.5, 3), (3, 3)])
    mf.agregar_carga(p1, "sobrecarga", 7.0, punto=(4.5, 1.5))  # en el hueco
    mf.agregar_carga(p1, "sobrecarga", 5.0, p1=(-1, 4), p2=(3, 4))  # sale de la losa
    r = mf.repartir_cargas()
    assert r.sin_repartir[1] == pytest.approx(3.0)  # 1 m² de hueco
    assert r.sin_repartir[2] == pytest.approx(7.0)
    assert r.sin_repartir[3] == pytest.approx(5.0)
    assert {a.motivo for a in r.avisos_cargas} == {"fuera_de_losas"}
    for caso in r.casos:
        assert r.total(caso) == pytest.approx(r.total_losas(caso) + r.total_cargas(caso))
    for c in mf.lista("cargas"):
        total = resultante_carga(c, 1.0) - r.sin_repartir.get(c["id"], 0.0)
        assert math.fsum(r.de_carga(c["id"]).values()) == pytest.approx(total)


def test_sin_cargas_el_reparto_es_el_de_antes():
    mf, p1, _ = _paño()
    mf.editar("pisos", p1, permanente=1.5, sobrecarga=2.0)
    antes = mf.repartir_cargas()
    mf.agregar_carga(p1, "permanente", 0.0, punto=(2, 2))
    despues = mf.repartir_cargas()
    for caso in antes.casos:
        assert despues.total(caso) == antes.total(caso)
    assert [t.cargas for t in antes.tramos] == [t.cargas for t in despues.tramos if t.carga is None]


def test_el_modelo_de_calculo_recibe_las_cargas():
    # Las reacciones suben exactamente lo que suman las cargas (estática), y la
    # puntual cae como carga puntual de barra en su lugar.
    mf, p1, _ = _paño()
    antes = mf.modelo_calculo()
    r0 = antes.resolver()
    mf.agregar_carga(p1, "permanente", 20.0, punto=(2.0, 0.0))
    mf.agregar_carga(p1, "permanente", 6.0, p1=(0, 2.5), p2=(6, 2.5))
    mf.agregar_carga(p1, "techo", 1.0, contorno=[(1, 1), (5, 1), (5, 4), (1, 4)])
    mc = mf.modelo_calculo()
    assert "Lr" in mc.casos
    res = mc.resolver()
    d = res["D"].reacciones[mc.apoyos][:, 2].sum()
    suma_d = d - r0["D"].reacciones[antes.apoyos][:, 2].sum()
    assert suma_d == pytest.approx(20.0 + 36.0, rel=1e-9)
    assert res["Lr"].reacciones[mc.apoyos][:, 2].sum() == pytest.approx(12.0, rel=1e-9)


def test_copiar_mover_y_quitar_el_piso_llevan_sus_cargas():
    mf, p1, _ = _paño()
    c = mf.agregar_carga(p1, "permanente", 5.0, p1=(1, 1), p2=(2, 1))
    mf.mover([("cargas", c)], 1.0, 0.5)
    assert mf.elemento("cargas", c)["p1"] == [2.0, 1.5]
    p2 = mf.agregar_piso("Piso 2", 6.0)
    mf.copiar_piso(p1, [p2])
    assert [x["piso"] for x in mf.lista("cargas")] == [p1, p2]
    mf.quitar_piso(p2)
    assert [x["piso"] for x in mf.lista("cargas")] == [p1]


def test_los_agentes_de_ia_agregan_cargas():
    assert "agregar_carga" in ops.OPERACIONES_EDIFICIO
    h = Herramientas(FuenteTrabajo())
    lote = [
        {"operacion": "agregar_piso", "nombre": "Planta baja", "nivel": 0.0},
        {"operacion": "agregar_piso", "nombre": "Piso 1", "nivel": 3.0},
        {
            "operacion": "agregar_carga",
            "piso": "Piso 1",
            "caso": "permanente",
            "valor": 6.0,
            "p1": [0, 2],
            "p2": [5, 2],
            "nombre": "Tabique",
        },
    ]
    r = h.editar_edificio(lote, "Tabique")
    assert r["resultados"][-1] == 1
    (carga,) = ModeloFisico.desde_json(h.fuente.vivo.fisico).lista("cargas")
    assert carga["nombre"] == "Tabique" and carga["p2"] == [5.0, 2.0]


def test_en_centimetros_da_lo_mismo_que_en_metros():
    mf, p1, vigas = _paño()
    mf.agregar_carga(p1, "permanente", 6.0, p1=(0, 2.5), p2=(6, 2.5))
    mf.agregar_carga(p1, "permanente", 3.0, contorno=[(1, 1), (5, 1), (5, 4), (1, 4)])
    en_m = mf.repartir_cargas()
    datos = mf.a_json()
    datos["unidades"]["longitud"] = "cm"
    for lista in ("columnas", "vigas", "losas", "cargas"):
        for el in datos[lista]:
            for clave in ("punto", "p1", "p2"):
                if el.get(clave) is not None:
                    el[clave] = [100 * x for x in el[clave]]
            if el.get("contorno") is not None:
                el["contorno"] = [[100 * x for x in q] for q in el["contorno"]]
    for p in datos["pisos"]:
        p["nivel"] *= 100
    en_cm = ModeloFisico.desde_json(datos).repartir_cargas()
    for nombre, id in vigas.items():
        np.testing.assert_allclose(
            en_cm.resultante(("vigas", id), "permanente"),
            en_m.resultante(("vigas", id), "permanente"),
            rtol=1e-12,
            err_msg=nombre,
        )


def test_ventana_de_eleccion_con_cargas():
    from nervi.seleccion import en_rectangulo

    mf, p1, _ = _paño()
    mf.agregar_carga(p1, "permanente", 1.0, punto=(1.0, 1.0))
    mf.agregar_carga(p1, "permanente", 1.0, p1=(2, 1), p2=(4, 1))
    mf.agregar_carga(p1, "permanente", 1.0, contorno=[(1, 2), (2, 2), (2, 3)])
    # Ventana: enteras dentro; cruce: las que toca. Sin cargas, ni las ve.
    assert en_rectangulo(mf, p1, (0.5, 0.5), (3.0, 3.5), False, cargas=True) == [
        ("cargas", 1),
        ("cargas", 3),
    ]
    assert en_rectangulo(mf, p1, (3.0, 3.5), (0.5, 0.5), True, cargas=True) == [
        ("cargas", 1),
        ("cargas", 2),
        ("cargas", 3),
    ]
    assert all(e[0] != "cargas" for e in en_rectangulo(mf, p1, (-1, -1), (7, 6), False))
