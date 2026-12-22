# SPDX-License-Identifier: GPL-3.0-or-later
"""Armado de vigas barra por barra (Idea 12): verificar, proponer, optimizar,
copiar y guardar.

Los valores esperados de flexión salen de :func:`nervi.design.aci318.resistencia_flexion`
(ACI 318-19 §22.2, ya verificada a mano en ``test_design_vigas_aci318.py``) y de la
estática de una viga simplemente apoyada con carga uniforme: ``M(x) = w x (L - x) / 2``,
``V(x) = w (L/2 - x)``. Los largos de anclaje, de ``aci318.detalle`` (§25.4.2.3).
"""

import copy
import math

import numpy as np
import pytest

from nervi import formato
from nervi.design import aci318
from nervi.design import armado as ar
from nervi.fisico import ModeloFisico
from nervi.formato.errores import FormatoError
from nervi.proyecto import Proyecto

pytestmark = pytest.mark.filterwarnings("ignore::nervi.design.ModuloExperimentalWarning")

L = 6.0
W = 20.0  # kN/m
B, H = 250.0, 500.0


def viga_simple(largo: float = L, w: float = W, id: int = 1) -> ar.VigaArmable:
    s = np.linspace(0.0, largo, 61)
    m = w * s * (largo - s) / 2
    v = w * (largo / 2 - s)
    cero = np.zeros_like(s)
    comb = np.zeros(s.shape, dtype=int)
    return ar.VigaArmable(
        id=id,
        nombre=f"V{id}",
        piso="P1",
        b=B,
        h=H,
        fc=25.0,
        fy=420.0,
        fyt=420.0,
        recubrimiento=40.0,
        d_estribo=10.0,
        d_agregado=19.0,
        seccion_critica_a_d=False,
        largo=largo,
        apoyos=[ar.Apoyo(0.0, 0.0, 0.0, "A"), ar.Apoyo(largo, 0.0, 0.0, "B")],
        s=s,
        Mz_max=m,
        Mz_min=cero,
        Vy_max=v,
        Vy_min=v,
        comb_Mz_max=comb,
        comb_Mz_min=comb,
        comb_Vy=comb,
    )


def barra(marca, tipo, n, db, desde, hasta, capa=1, extremos=("gancho", "gancho")):
    return {
        "marca": marca,
        "tipo": tipo,
        "cantidad": n,
        "diametro": db,
        "desde": desde,
        "hasta": hasta,
        "capa": capa,
        "extremos": list(extremos),
    }


def armado_simple(largo: float = L) -> dict:
    return {
        "barras": [barra("P1", "positiva", 3, 16, 0.0, largo)],  # φMn ≈ 95 kN·m
        "estribos": [{"desde": 0.0, "hasta": largo, "diametro": 10, "ramas": 2, "s": 200.0}],
    }


def test_flexion_igual_a_resistencia_flexion():
    # En el centro, 3Ø16 abajo sin barras arriba: lo mismo que la sección simple.
    viga = viga_simple()
    r = ar.verificar_armado(viga, armado_simple())
    k = int(np.argmin(np.abs(viga.s - L / 2)))
    d = H - 40 - 10 - 8
    ref = aci318.resistencia_flexion(B, d, 3 * aci318.area_barra(16), viga.materiales)
    assert r.phi_mn_pos[k] == pytest.approx(ref.phiMn, rel=1e-9)
    assert r.d_inf[k] == pytest.approx(d, rel=1e-12)
    flex = next(v for v in r.verificaciones if v.nombre == "Flexión positiva")
    assert flex.solicitacion == pytest.approx(W * L**2 / 8, rel=1e-12)
    assert flex.resistencia == pytest.approx(ref.phiMn, rel=1e-9)
    assert r.estado == "cumple"


def test_el_refuerzo_cuenta_lo_que_desarrolla():
    # Un refuerzo recto de 1,5 a 4,5 m: en su extremo no aporta (la capacidad que se
    # dibuja es la de 3Ø16) y a un largo de anclaje de él, todo (4Ø16).
    viga = viga_simple()
    arm = armado_simple()
    arm["barras"].append(barra("R1", "refuerzo_inferior", 1, 16, 1.5, 4.5, 1, ("recto", "recto")))
    r = ar.verificar_armado(viga, arm)
    ld = aci318.detalle.longitud_desarrollo_simplificada(
        16, viga.materiales, condiciones_favorables=True
    ).ld
    a1 = aci318.area_barra(16)
    k0 = int(np.argmin(np.abs(viga.s - 1.5)))
    k1 = int(np.argmin(np.abs(viga.s - 3.0)))
    assert 1.5 + ld / 1e3 < 3.0
    assert r.as_inf[k0] == pytest.approx(3 * a1, rel=1e-12)
    assert r.as_inf[k1] == pytest.approx(4 * a1, rel=1e-12)
    nombres = [v.nombre for v in r.verificaciones]
    assert "Anclaje de las barras" in nombres


def test_el_anclaje_se_verifica_aparte():
    # La positiva termina recta 0,1 m después del apoyo: alcanza para la flexión
    # con toda el área, pero no se desarrolla donde ya hay momento.
    viga = viga_simple()
    arm = {
        "barras": [barra("P1", "positiva", 3, 16, 0.4, L, 1, ("recto", "gancho"))],
        "estribos": armado_simple()["estribos"],
    }
    r = ar.verificar_armado(viga, arm)
    por_nombre = {v.nombre: v for v in r.verificaciones}
    assert not por_nombre["Anclaje de las barras"].cumple
    assert por_nombre["Anclaje de las barras"].articulo == "ACI 318-19 §9.7.1.1, §25.4"
    assert r.estado == "no cumple"


def test_cortante_con_estribos():
    # φVn = 0,75 (Vc + Av fyt d / s), Vc = 0,17 λ √f'c b d (§22.5.5.1, §22.5.8.5.3).
    viga = viga_simple()
    r = ar.verificar_armado(viga, armado_simple())
    d = H - 40 - 10 - 8
    av = 2 * aci318.area_barra(10)
    vc = 0.17 * math.sqrt(25) * B * d / 1e3
    vs = av * 420 * d / 200 / 1e3
    k = int(np.argmin(np.abs(viga.s - L / 2)))
    assert r.phi_vn[k] == pytest.approx(0.75 * (vc + vs), rel=1e-9)


def test_optimizar_baja_el_acero_y_sigue_cumpliendo():
    viga = viga_simple()
    arm = {
        "barras": [
            barra("P1", "positiva", 3, 20, 0.0, L),  # φMn ≈ 141 kN·m
            barra("N1", "negativa", 2, 16, 0.0, 2.0, 1, ("gancho", "recto")),
            barra("M1", "montaje", 2, 10, 2.0, L),
        ],
        "estribos": armado_simple()["estribos"],
    }
    antes = ar.verificar_armado(viga, arm)
    assert antes.cumple
    o = ar.optimizar_armado(viga, arm)
    despues = ar.verificar_armado(viga, o)
    assert despues.cumple
    assert despues.peso < antes.peso
    # Las positivas no se acortan: siguen de apoyo a apoyo.
    p = next(b for b in o["barras"] if b["tipo"] == "positiva")
    assert (p["desde"], p["hasta"]) == (0.0, L)
    # El montaje se estira hasta donde termina la negativa.
    n = next(b for b in o["barras"] if b["tipo"] == "negativa")
    m = next(b for b in o["barras"] if b["tipo"] == "montaje")
    assert m["desde"] <= n["hasta"] + 1e-9


def test_igual_a_lleva_las_abscisas_en_proporcion():
    origen, destino = viga_simple(), viga_simple(largo=2 * L, id=2)
    arm = armado_simple()
    arm["barras"].append(barra("R1", "refuerzo_inferior", 1, 16, 1.5, 4.5, 2, ("recto", "recto")))
    nuevo = ar.igual_a(origen, arm, destino)
    r = nuevo["barras"][1]
    assert (r["desde"], r["hasta"]) == (3.0, 9.0)
    assert nuevo["estribos"][0]["hasta"] == 2 * L
    assert arm["barras"][1]["desde"] == 1.5  # no toca el original


def test_un_armado_invalido_no_se_verifica():
    arm = armado_simple()
    arm["barras"][0]["tipo"] = "diagonal"
    with pytest.raises(FormatoError):
        ar.verificar_armado(viga_simple(), arm)
    arm = armado_simple()
    arm["barras"][0]["hasta"] = -1.0
    with pytest.raises(FormatoError):
        ar.verificar_armado(viga_simple(), arm)


def test_barras_en_una_seccion():
    arm = armado_simple()
    arm["barras"].append(barra("M1", "montaje", 2, 10, 0.0, L))
    en = ar.barras_en(viga_simple(), arm, 3.0)
    assert sorted((b.marca, b.diametro) for b in en) == [("M1", 10)] * 2 + [("P1", 16)] * 3


# --- En el proyecto -------------------------------------------------------------------


def proyecto_dos_tramos() -> tuple[Proyecto, int]:
    mf = ModeloFisico()
    pb = mf.agregar_piso("PB", 0.0)
    p1 = mf.agregar_piso("P1", 3.0, permanente=2.0, sobrecarga=3.0)
    h = mf.agregar_material("H-25", "hormigon", fc=25.0)
    c = mf.agregar_seccion("C 30x30", "rectangular", b=300.0, h=300.0)
    v = mf.agregar_seccion("V 20x50", "rectangular", b=200.0, h=500.0)
    for x in (0, 5, 9):
        for y in (0, 4):
            mf.agregar_columna((x, y), pb, p1, c, h)
    for y in (0, 4):
        mf.agregar_viga(p1, (0, y), (9, y), v, h)
    for x in (0, 5, 9):
        mf.agregar_viga(p1, (x, 0), (x, 4), v, h)
    mf.agregar_losa(p1, [(0, 0), (5, 0), (5, 4), (0, 4)], 120.0, h)
    mf.agregar_losa(p1, [(5, 0), (9, 0), (9, 4), (5, 4)], 120.0, h)
    doc = formato.Documento.nuevo("edificio")
    doc.fisico = mf.a_json()
    p = Proyecto(doc)
    return p, mf.lista("vigas")[0]["id"]


def test_la_propuesta_cumple_y_se_guarda_con_deshacer(tmp_path):
    p, vid = proyecto_dos_tramos()
    viga = p.viga_armable(vid)
    assert len(viga.apoyos) == 3
    propuesta = p.armado_propuesto(vid)
    assert ar.verificar_armado(viga, propuesta).estado == "cumple"
    assert p.armado_viga(vid) is None

    editado = copy.deepcopy(propuesta)
    editado["estribos"][0]["s"] = 150.0
    p.editar_armado(vid, editado, "Estribos más juntos")
    assert p.armado_viga(vid) == {"viga": vid, **editado}
    p.deshacer()
    assert p.armado_viga(vid) is None
    p.rehacer()
    assert p.armado_viga(vid)["estribos"][0]["s"] == 150.0

    ruta = tmp_path / "armado.nrv"
    p.guardar(ruta)
    q = Proyecto()
    q.abrir(ruta)
    assert q.armados == p.armados

    p.editar_armado(vid, None)
    assert p.armado_viga(vid) is None
    with pytest.raises(FormatoError):
        p.editar_armado(vid, {"barras": [{"tipo": "positiva"}], "estribos": []})
