# SPDX-License-Identifier: GPL-3.0-or-later
"""Predimensionado y cargas por uso (C8, issues #79 y #82): un edificio de prueba
contra el cálculo a mano con las fórmulas citadas en ``nervi.predimensionado``."""

from __future__ import annotations

import math
from itertools import pairwise

import pytest

from nervi import usos
from nervi.fisico import ModeloFisico
from nervi.formato.errores import FormatoError
from nervi.predimensionado import aplicar, predimensionar


def _edificio(pisos: int = 2) -> ModeloFisico:
    """Dos paños de 5 × 5 m por piso (10 × 5 m), seis columnas de 30 x 30 y vigas
    de 20 x 50 sobre la grilla; losas de 120 mm y destino Oficinas."""
    mf = ModeloFisico()
    of = mf.agregar_destino("Oficinas", clave="oficina", valor=2.5)
    ids = [mf.agregar_piso("PB", 0.0)]
    for k in range(1, pisos + 1):
        ids.append(mf.agregar_piso(f"P{k}", 3.0 * k, permanente=1.5, destino=of))
    h25 = mf.agregar_material("H-25", "hormigon", fc=25.0)
    c30 = mf.agregar_seccion("30x30", "rectangular", b=300.0, h=300.0)
    v = mf.agregar_seccion("20x50", "rectangular", b=200.0, h=500.0)
    for x in (0.0, 5.0, 10.0):
        for y in (0.0, 5.0):
            mf.agregar_columna((x, y), ids[0], ids[-1], c30, h25)
    for p in ids[1:]:
        for y in (0.0, 5.0):
            mf.agregar_viga(p, (0.0, y), (5.0, y), v, h25)
            mf.agregar_viga(p, (5.0, y), (10.0, y), v, h25)
        for x in (0.0, 5.0, 10.0):
            mf.agregar_viga(p, (x, 0.0), (x, 5.0), v, h25)
        mf.agregar_losa(p, [(0, 0), (5, 0), (5, 5), (0, 5)], 120.0, h25)
        mf.agregar_losa(p, [(5, 0), (10, 0), (10, 5), (5, 5)], 120.0, h25)
    return mf


def test_losas_vigas_y_columnas_a_mano():
    mf = _edificio()
    r = predimensionar(mf)
    # Losas 5 × 5 en dos direcciones: ℓn = 5 − 0,2 = 4,8 m, β = 1; vigas 20 x 50.
    # Bordes: tres extremos con ℓ2 = 2,5 m y uno interior con ℓ2 = 5 m;
    # αf·h³ = 12 Ib/ℓ2 (mismo hormigón), Ib = 0,2·0,5³/12.
    ib = 0.2 * 0.5**3 / 12
    c = (3 * 12 * ib / 2.5 + 12 * ib / 5.0) / 4
    h_rigida = 4.8 * (0.8 + 420 / 1400) / (36 + 9)
    assert c / h_rigida**3 > 2  # vigas rígidas: manda (36 + 9β)
    for pl in r.losas:
        assert pl.tipo == "dos_direcciones"
        assert pl.h_minima == pytest.approx(max(h_rigida, 0.09) * 1e3, rel=1e-12)
        assert pl.espesor == 120.0  # 117,3 mm redondeado a 10 mm
        assert pl.cita == "ACI 318-19 §8.3.1.2"
    # Vigas de 5 m: las de y = 0 y 5 son continuas en x = 5 (ℓ/18,5); las de x = 0 y
    # 10 simplemente apoyadas (ℓ/16); la de x = 5 también (no sigue en su recta).
    h = {pv.id: pv.h_minima for pv in r.vigas}
    vigas = mf.lista("vigas")
    for v, pv in zip(vigas, r.vigas, strict=True):
        horizontal = v["p1"][1] == v["p2"][1]
        esperado = 5.0 / (18.5 if horizontal else 16.0) * 1e3
        assert h[pv.id] == pytest.approx(esperado, rel=1e-12)
        assert pv.h == math.ceil(esperado / 50) * 50 and pv.b == 200.0
    # Columnas: la central de y = 0 recibe 5 × 2,5 m por piso.
    pb = r.columnas[2]  # (5, 0)
    assert [t.area_piso for t in pb.tramos] == pytest.approx([12.5, 12.5])
    d = 0.12 * 25 + 1.5
    pu = 2 * 12.5 * (1.2 * d + 1.6 * 2.5)
    assert pb.tramos[0].pu == pytest.approx(pu, rel=1e-12)
    ag = pu / (0.65 * 0.8 * (0.85 * 25 * 0.99 + 420 * 0.01) * 1000) * 1e6
    assert pb.tramos[0].ag == pytest.approx(ag, rel=1e-12)
    assert pb.tramos[0].lado == max(math.ceil(math.sqrt(ag) / 50) * 50, 200)
    assert "ASCE 7-16" in pb.cita
    # El área de influencia reparte toda la losa.
    total = sum(t.area_piso for pc in r.columnas for t in pc.tramos)
    assert total == pytest.approx(2 * 50.0)


def test_columnas_apiladas_dan_lo_mismo():
    # Las columnas de una pieza de la base al último piso, o una por piso en el mismo
    # punto, bajan la misma carga.
    entera = predimensionar(_edificio(pisos=3), reducir_sobrecarga=True)
    mf = _edificio(pisos=3)
    pisos = [p["id"] for p in mf.pisos_ordenados()]
    for c in mf.lista("columnas"):
        mf.quitar("columnas", c["id"])
        for a, b in pairwise(pisos):
            mf.agregar_columna(c["punto"], a, b, c["seccion"], c["material"])
    apiladas = predimensionar(mf, reducir_sobrecarga=True)
    abajo = [pc.tramos[0] for pc in apiladas.columnas if pc.tramos[0].piso == pisos[1]]
    assert len(abajo) == len(entera.columnas)
    for pc, t in zip(entera.columnas, abajo, strict=True):
        assert t == pc.tramos[0]


def test_reduccion_de_sobrecarga_y_destinos():
    mf = _edificio(pisos=4)
    sin = predimensionar(mf)
    con = predimensionar(mf, reducir_sobrecarga=True)
    t = con.columnas[2].tramos[0]  # 4 pisos × 12,5 m² = 50 m², KLL·AT = 200 m²
    assert t.area == pytest.approx(50.0)
    assert t.factor == pytest.approx(0.25 + 4.57 / math.sqrt(200.0), rel=1e-12)
    assert t.l_reducida == pytest.approx(t.factor * 50.0 * 2.5, rel=1e-12)
    assert t.pu < sin.columnas[2].tramos[0].pu
    # Un destino no reducible (reunión) no se reduce.
    reu = mf.agregar_destino("Reunión", clave="reunion_moviles", valor=4.79)
    for p in mf.lista("pisos")[1:]:
        mf.editar("pisos", p["id"], destino=reu)
    t = predimensionar(mf, reducir_sobrecarga=True).columnas[2].tramos[0]
    assert t.factor == 1.0


def test_sobrecarga_por_destino_en_el_reparto():
    mf = _edificio()
    piso = mf.lista("pisos")[1]["id"]
    losa = mf.lista("losas")[0]
    assert mf.cargas_losa(losa["id"])["sobrecarga"] == 2.5
    # La losa con su propio destino de cubierta: techo, sin sobrecarga.
    cub = mf.agregar_destino("Cubierta", "techo", clave="cubierta", valor=1.0)
    mf.editar("losas", losa["id"], destino=cub)
    q = mf.cargas_losa(losa["id"])
    assert (q["sobrecarga"], q["techo"]) == (0.0, 1.0)
    # Su valor propio manda sobre el del destino.
    mf.editar("losas", losa["id"], sobrecarga=3.0)
    assert mf.cargas_losa(losa["id"])["sobrecarga"] == 3.0
    # Un destino sin valor se ignora: queda el del piso.
    nada = mf.agregar_destino("Sin cargar", clave="aula")
    mf.editar("losas", losa["id"], destino=nada, sobrecarga=None)
    assert mf.cargas_losa(losa["id"])["sobrecarga"] == 2.5
    assert nada in usos.sin_valor(mf)
    assert any("Sin cargar" in a for a in predimensionar(mf).avisos)
    # Un destino en uso no se quita.
    with pytest.raises(FormatoError):
        mf.quitar("destinos", nada)
    with pytest.raises(FormatoError):
        mf.editar("pisos", piso, destino=999)


def test_catalogo_de_destinos_por_norma():
    asce = usos.catalogo("ASCE 7-16")
    cirsoc = usos.catalogo("CIRSOC 101-2005")
    # Las mismas claves en las dos normas: el destino sigue al cambiar de norma.
    assert [d.clave for d in asce] == [d.clave for d in cirsoc]
    assert usos.del_catalogo("ASCE 7-16", "oficina").cita == "ASCE 7-16 Tabla 4.3-1"
    assert usos.del_catalogo("CIRSOC 101-2005", "cubierta").cita == "CIRSOC 101-2005 §4.9"
    mf = ModeloFisico()
    sin = usos.agregar_destino(mf, "vivienda", "CIRSOC 101-2005")
    assert "valor" not in mf.elemento("destinos", sin)
    con = usos.agregar_destino(mf, "garaje", "ASCE 7-16", biblioteca={"garaje": 2.4})
    d = mf.elemento("destinos", con)
    assert d["valor"] == 2.4 and not usos.reducible(d, "ASCE 7-16")
    # Más de 4,79 kN/m² nunca se reduce.
    assert not usos.reducible({"caso": "sobrecarga", "valor": 6.0, "reducible": True})
    with pytest.raises(KeyError):
        usos.del_catalogo("ASCE 7-16", "nave_espacial")


def test_aplicar_propuestas():
    mf = _edificio(pisos=4)
    mf.editar("losas", 1, espesor=100.0)
    r = predimensionar(mf, lado_minimo=250.0)
    antes = mf.a_json()
    n = aplicar(mf, r)
    assert n > 0
    assert mf.elemento("losas", 1)["espesor"] == 120.0
    v = mf.elemento("vigas", 1)
    s = mf.elemento("secciones", v["seccion"])
    assert (s["b"], s["h"]) == (200.0, 300.0)  # 5 m / 18,5 = 270 mm → 300
    # La columna central de y = 0 cambia de sección donde cambia la propuesta.
    pc = r.columnas[2]
    col = mf.elemento("columnas", pc.id)
    lados = [t.lado for t in pc.tramos]
    assert mf.elemento("secciones", col["seccion"])["b"] == lados[0]
    assert len(col.get("tramos", [])) == sum(1 for a, b in pairwise(lados) if a != b)
    # Aplicar otra vez la misma propuesta no cambia nada. (Predimensionar de nuevo
    # sí puede: con vigas más bajas, αf baja y las losas en dos direcciones engrosan.)
    assert aplicar(mf, r) == 0
    assert antes != mf.a_json()


def test_norma_de_hormigon_sin_predimensionado():
    with pytest.raises(ValueError):
        predimensionar(_edificio(), norma_hormigon="ACI 318-25")
    r = predimensionar(
        _edificio(), norma_hormigon="CIRSOC 201-2005", norma_cargas="CIRSOC 101-2005"
    )
    assert r.vigas[0].cita == "CIRSOC 201-2005 Tabla 9.5(a)"
    assert "CIRSOC 201-2005 §9.2.1" in r.columnas[0].cita
