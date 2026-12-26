# SPDX-License-Identifier: GPL-3.0-or-later
"""Modelo generado completo (tarea C4, #74 y #21 en 3D): vínculos con la fundación,
articulaciones en los extremos, combinaciones del edificio resueltas en Rust y
análisis modal del edificio.

El criterio es el mismo que el del #74: el edificio de referencia del #73, con cada
ajuste nuevo, da los mismos desplazamientos, reacciones, fuerzas de extremo y modos
que el mismo modelo armado a mano con :class:`nervi.Modelo3D`.
"""

from __future__ import annotations

import math

import numpy as np
import pytest
from test_idealizacion import XS, YS, H, N, a_mano, edificio

from nervi import formato
from nervi.fisico import ModeloFisico
from nervi.formato.errores import FormatoError
from nervi.idealizacion import GRAVEDAD, combinaciones, generar, masa_por_defecto
from nervi.proyecto import Proyecto


def _por_coordenadas(nudos):
    return {tuple(np.round(p, 9)): k for k, p in enumerate(nudos)}


def _pares(mc, nudo):
    idx = _por_coordenadas(mc.nudos)
    return [(idx[(x, y, H * p)], k) for (p, x, y), k in nudo.items()]


def _iguales(r_gen, r_mano, pares, casos=("D", "L")):
    for caso in casos:
        ug, um = r_gen[caso].desplazamientos, r_mano[caso].desplazamientos
        rg, rm = r_gen[caso].reacciones, r_mano[caso].reacciones
        for g, k in pares:
            np.testing.assert_allclose(ug[g], um[k], rtol=0, atol=1e-9 * np.abs(um).max())
            np.testing.assert_allclose(rg[g], rm[k], rtol=0, atol=1e-9 * np.abs(rm).max())


def _base(nudo):
    return [k for (p, _x, _y), k in nudo.items() if p == 0]


# --- Vínculos con la fundación ----------------------------------------------------


def test_base_articulada_igual_que_a_mano():
    mf = edificio()
    for c in mf.lista("columnas"):
        if mf.nivel(c["desde"]) == 0.0:
            mf.editar("columnas", c["id"], apoyo="articulado")
    mc = generar(mf, peso_propio=False)
    mano, nudo = a_mano()
    for k in _base(nudo):
        mano._restricciones[k] = [True, True, True, False, False, False]
    r_gen, r_mano = mc.modelo.resolver(), mano.resolver()
    _iguales(r_gen, r_mano, _pares(mc, nudo))
    # Sin momentos en la base.
    for caso in ("D", "L"):
        assert np.abs(r_gen[caso].reacciones[mc.apoyos, 3:]).max() == 0.0


def test_base_elastica_igual_que_a_mano_y_en_cm():
    k = [2.0e5, 3.0e5, 5.0e5, 4.0e4, 6.0e4, 1.0e4]  # kN/m y kN·m/rad
    mf = edificio()
    for c in mf.lista("columnas"):
        if mf.nivel(c["desde"]) == 0.0:
            mf.editar("columnas", c["id"], apoyo="elastico", resortes=k)
    mc = generar(mf, peso_propio=False)
    mano, nudo = a_mano()
    for n in _base(nudo):
        del mano._restricciones[n]
        mano.resorte(n, *k)
    r_gen, r_mano = mc.modelo.resolver(), mano.resolver()
    _iguales(r_gen, r_mano, _pares(mc, nudo))
    # Las reacciones son las de los resortes: -k·u.
    u = r_gen["D"].desplazamientos[mc.apoyos]
    # El momento torsor de la base es nulo por simetría; lo que queda es redondeo
    # (~1e-31), que no se compara en relativo sino contra el tamaño de las reacciones.
    reac = r_gen["D"].reacciones[mc.apoyos]
    np.testing.assert_allclose(reac, -u * np.array(k), rtol=1e-9, atol=1e-15 * np.abs(reac).max())
    # En cm, las rigidades se convierten: mismas fuerzas, momentos por 100.
    mf_cm = edificio("cm")
    for c in mf_cm.lista("columnas"):
        if mf_cm.nivel(c["desde"]) == 0.0:
            mf_cm.editar("columnas", c["id"], apoyo="elastico", resortes=k)
    r_cm = generar(mf_cm, peso_propio=False).modelo.resolver()
    np.testing.assert_allclose(
        r_cm["D"].reacciones[:, :3], r_gen["D"].reacciones[:, :3], rtol=1e-9, atol=1e-9
    )
    np.testing.assert_allclose(
        r_cm["D"].reacciones[:, 3:], 100 * r_gen["D"].reacciones[:, 3:], rtol=1e-9, atol=1e-7
    )


def test_muro_articulado_en_la_base():
    mf = edificio(muro=True)
    muro = mf.lista("muros")[0]
    mf.editar("muros", muro["id"], apoyo="articulado")
    mc = generar(mf)
    r = mc.modelo.resolver()
    (b,) = mc.barras_de("muros", muro["id"])[:1]
    nudo_base = mc.modelo._barras[b]["nudos"][0]
    assert nudo_base in mc.apoyos
    assert np.abs(r["D"].reacciones[nudo_base, 3:]).max() == 0.0
    assert r["D"].reacciones[nudo_base, 2] > 0


# --- Articulaciones en los extremos -------------------------------------------------


def test_vigas_articuladas_igual_que_a_mano():
    mf = edificio()
    for v in mf.lista("vigas"):
        mf.editar("vigas", v["id"], articulada_p1=True, articulada_p2=True)
    mc = generar(mf, peso_propio=False)
    mano, nudo = a_mano()
    for b in mano._barras:
        i, j = b["nudos"]
        if mano._nudos[i][2] == mano._nudos[j][2]:  # vigas
            lib = [False] * 12
            lib[4] = lib[5] = lib[10] = lib[11] = True
            b["liberaciones"] = tuple(lib)
    r_gen, r_mano = mc.modelo.resolver(), mano.resolver()
    _iguales(r_gen, r_mano, _pares(mc, nudo))
    # Momentos de flexión nulos en la cara de los apoyos.
    for v in mf.lista("vigas"):
        for k in mc.barras_de("vigas", v["id"]):
            f = r_gen["D"].fuerzas_extremo[k]
            assert np.abs(f[[4, 5, 10, 11]]).max() < 1e-9 * np.abs(f).max()


def test_articulacion_solo_en_los_extremos_del_elemento():
    # Una viga de 0 a 12 m pasa por la columna del medio: se parte en dos barras y
    # la articulación de p2 va solo al final de la segunda.
    mf = ModeloFisico()
    pb, p1 = mf.agregar_piso("PB", 0.0), mf.agregar_piso("P1", 3.0)
    h = mf.agregar_material("H-25", "hormigon", fc=25.0)
    c = mf.agregar_seccion("C 40x40", "rectangular", b=400.0, h=400.0)
    s = mf.agregar_seccion("V 25x50", "rectangular", b=250.0, h=500.0)
    for x in XS:
        for y in YS:
            mf.agregar_columna((x, y), pb, p1, c, h, articulada_cabeza=(x == 12.0))
    v = mf.agregar_viga(p1, (0.0, 0.0), (12.0, 0.0), s, h, articulada_p2=True)
    mf.agregar_viga(p1, (0.0, 5.0), (12.0, 5.0), s, h)
    mc = generar(mf)
    barras = mc.barras_de("vigas", v)
    assert len(barras) == 2
    libs = [mc.modelo._barras[k]["liberaciones"] for k in barras]
    assert not any(libs[0])
    assert libs[1][10] and libs[1][11] and not any(libs[1][:10])
    # Columnas articuladas en la cabeza: solo la barra de arriba, en j.
    for col in mf.lista("columnas"):
        (k,) = mc.barras_de("columnas", col["id"])
        lib = mc.modelo._barras[k]["liberaciones"]
        assert lib[10] == lib[11] == (col["punto"][0] == 12.0)
        assert not any(lib[:10])
    r = mc.modelo.resolver()
    f = r["D"].fuerzas_extremo
    assert abs(f[barras[1], 11]) < 1e-9 * np.abs(f[barras[1]]).max()
    # En el apoyo intermedio la viga sigue continua: hay momento.
    assert abs(f[barras[0], 11]) > 1.0


# --- Combinaciones en Rust ----------------------------------------------------------


def test_combinaciones_resueltas_en_rust_iguales_a_la_superposicion():
    mc = generar(edificio(muro=True))
    combs = combinaciones()
    r = mc.resolver(combs)
    assert r.casos == ["D", "L"] and r.combinaciones == list(combs)
    for nombre, f in combs.items():
        c = r[nombre]
        py = r.combinar(nombre, f)
        for a, b in (
            (c.desplazamientos, py.desplazamientos),
            (c.reacciones, py.reacciones),
            (c.fuerzas_extremo, py.fuerzas_extremo),
        ):
            np.testing.assert_allclose(a, b, rtol=0, atol=1e-12 * np.abs(b).max())
        # Cada estación vale la suma de los casos evaluados en ella (exacto), y
        # el máximo del momento no es menor que el que daba la interpolación.
        d = c.diagramas
        for k in range(0, mc.n_barras, 7):
            sel = d["barra"] == k
            dk = {q: v[sel] for q, v in d.items()}
            assert np.abs(dk["Mz"]).max() >= np.abs(py.diagrama(k)["Mz"]).max() - 1e-9
    # Equilibrio vertical de 1.2D + 1.6L.
    nombre, f = list(combs.items())[1]
    rz = r[nombre].reacciones[:, 2].sum()
    esperado = sum(fc * r[caso].reacciones[:, 2].sum() for caso, fc in f.items())
    assert math.isclose(rz, esperado, rel_tol=1e-12)


def test_resolver_valida_las_combinaciones():
    mc = generar(edificio())
    with pytest.raises(ValueError, match="inexistente"):
        mc.resolver({"X": {"W": 1.0}})
    with pytest.raises(ValueError, match="nombre de un caso"):
        mc.resolver({"D": {"D": 1.0}})


# --- Análisis modal del edificio ----------------------------------------------------


def test_modal_del_edificio_igual_que_a_mano():
    mc = generar(edificio(), peso_propio=False)
    mano, _ = a_mano()
    md = mc.modal({"D": 1.0, "L": 0.25}, n_modos=6)
    mano.masa_desde_casos({"D": 1.0, "L": 0.25}, gravedad=GRAVEDAD)
    mm = mano.modal(6)
    np.testing.assert_allclose(md.periodos, mm.periodos, rtol=1e-9)
    # Masa total = peso de D + 0,25 L sobre g (todo va a los diafragmas).
    r = mc.modelo.resolver()
    peso = r["D"].reacciones[:, 2].sum() + 0.25 * r["L"].reacciones[:, 2].sum()
    assert math.isclose(md.masa_total[0], peso / GRAVEDAD, rel_tol=1e-9)
    # Primer modo traslacional: periodo razonable para 3 pisos de hormigón.
    assert 0.05 < md.periodos[0] < 1.0


def test_modal_en_cm_da_los_mismos_periodos():
    t_m = generar(edificio("m")).modal(n_modos=3).periodos
    t_cm = generar(edificio("cm")).modal(n_modos=3).periodos
    np.testing.assert_allclose(t_cm, t_m, rtol=1e-8)


def test_masa_por_defecto_de_la_norma():
    assert masa_por_defecto("ASCE 7-16") == {"D": 1.0}


# --- Proyecto y módulo edificio del .nrv --------------------------------------------


def _proyecto():
    p = Proyecto()
    p.doc.fisico = edificio().a_json()
    p.revisar()
    return p


def test_proyecto_calcula_con_las_combinaciones_propias(tmp_path):
    p = _proyecto()
    p.calcular_edificio()
    assert p.nombres_resultado()[:3] == ["Envolvente ELU", *combinaciones()]
    propias = {
        "combinaciones": [
            {"nombre": "1.2D+1.6L", "factores": {"D": 1.2, "L": 1.6}},
            {"nombre": "D+L", "factores": {"D": 1.0, "L": 1.0}, "estado": "servicio"},
        ],
        "modal": {"masa": {"D": 1.0, "L": 0.25}, "n_modos": 4},
    }
    p.editar_edificio(propias, "Combinaciones propias")
    assert p.combinaciones_edificio() == {
        "1.2D+1.6L": {"D": 1.2, "L": 1.6},
        "D+L": {"D": 1.0, "L": 1.0},
    }
    envolventes = {"Envolvente ELU": ["1.2D+1.6L"], "Envolvente ELS": ["D+L"]}
    assert p.envolventes_edificio() == envolventes
    assert p.nombres_resultado() == [*envolventes, "1.2D+1.6L", "D+L", "D", "L"]
    # Antes de volver a calcular, la combinación nueva se arma con los casos.
    p.combinacion = "D+L"
    antes = p.resultado_edificio()
    p.calcular_edificio()
    assert p.resultados_edificio.combinaciones == ["1.2D+1.6L", "D+L"]
    despues = p.resultado_edificio()
    assert despues is p.resultados_edificio["D+L"]
    np.testing.assert_allclose(antes.reacciones, despues.reacciones, atol=1e-9)
    md = p.calcular_modal_edificio()
    assert len(md.periodos) == 4
    # Se guarda en edificio.json y se vuelve a abrir igual.
    ruta = tmp_path / "edificio.nrv"
    formato.guardar(p.doc, ruta)
    doc = formato.abrir(ruta)
    assert doc.edificio == propias
    assert doc.manifiesto["modulos"]["edificio"]["version"] == formato.MODULOS["edificio"].version
    assert doc.manifiesto["modulos"]["fisico"]["version"] == formato.MODULOS["fisico"].version
    # Deshacer vuelve a las de la norma.
    p.deshacer()
    assert p.doc.edificio is None
    assert list(p.combinaciones_edificio()) == list(combinaciones())


@pytest.mark.parametrize(
    "datos, ruta",
    [
        ({"combinaciones": [{"nombre": "X", "factores": {"W": 1.0}}]}, "factores.W"),
        ({"combinaciones": [{"nombre": "D", "factores": {"D": 1.0}}]}, "nombre"),
        (
            {"combinaciones": [{"nombre": "A", "factores": {"D": 1}}] * 2},
            "combinaciones[1].nombre",
        ),
        ({"combinaciones": [{"nombre": "A", "factores": {}}]}, "factores"),
        ({"combinaciones": [{"nombre": "A", "factores": {"D": 1}, "estado": "x"}]}, "estado"),
        ({"modal": {"masa": {"D": -1.0}}}, "modal.masa.D"),
        ({"modal": {"n_modos": 0}}, "modal.n_modos"),
        ({"otra": 1}, "otra"),
    ],
)
def test_edificio_json_invalido(datos, ruta):
    with pytest.raises(FormatoError) as e:
        formato.edificio.validar(datos)
    assert ruta in str(e.value)


@pytest.mark.parametrize(
    "cambios, ruta",
    [
        ({"apoyo": "rotulado"}, "apoyo"),
        ({"apoyo": "elastico"}, "resortes"),
        ({"apoyo": "elastico", "resortes": [1, 2, 3]}, "resortes"),
        ({"apoyo": "elastico", "resortes": [1, 2, 3, 4, 5, -6]}, "resortes[5]"),
        ({"apoyo": "elastico", "resortes": [0] * 6}, "resortes"),
        ({"resortes": [1] * 6}, "resortes"),
        ({"articulada_base": 1}, "articulada_base"),
    ],
)
def test_vinculos_invalidos(cambios, ruta):
    mf = edificio()
    c = mf.lista("columnas")[0]
    with pytest.raises(FormatoError) as e:
        mf.editar("columnas", c["id"], **cambios)
    assert ruta in str(e.value)
    assert mf.elemento("columnas", c["id"]) == c


def test_agregar_con_vinculos_y_articulaciones():
    mf = ModeloFisico()
    pb, p1 = mf.agregar_piso("PB", 0.0), mf.agregar_piso("P1", 3.0)
    h = mf.agregar_material("H-25", "hormigon", fc=25.0)
    s = mf.agregar_seccion("C 40x40", "rectangular", b=400.0, h=400.0)
    c = mf.agregar_columna((0, 0), pb, p1, s, h, apoyo="elastico", resortes=[1, 1, 1, 1, 1, 1])
    v = mf.agregar_viga(p1, (0, 0), (5, 0), s, h, articulada_p1=True)
    m = mf.agregar_muro((0, 0), (0, 4), pb, p1, 200.0, h, apoyo="articulado")
    assert mf.elemento("columnas", c)["resortes"] == [1.0] * 6
    assert "articulada_base" not in mf.elemento("columnas", c)
    assert mf.elemento("vigas", v)["articulada_p1"] is True
    assert "articulada_p2" not in mf.elemento("vigas", v)
    assert mf.elemento("muros", m)["apoyo"] == "articulado"


def test_mecanismo_si_todo_esta_articulado():
    mf = edificio()
    for c in mf.lista("columnas"):
        mf.editar("columnas", c["id"], apoyo="articulado", articulada_cabeza=True)
    for v in mf.lista("vigas"):
        mf.editar("vigas", v["id"], articulada_p1=True, articulada_p2=True)
    from nervi import MecanismoError

    with pytest.raises(MecanismoError):
        generar(mf).resolver()


def test_resolver_del_ejemplo_tiene_todos_los_pisos():
    # Lo que el edificio de referencia lleva por defecto: empotrado y continuo, igual
    # que antes de C4.
    mc = generar(edificio())
    assert len(mc.apoyos) == len(XS) * len(YS)
    assert all(not any(b["liberaciones"]) for b in mc.modelo._barras)
    assert len(mc.maestros) == N


def test_envolvente_sigue_a_las_combinaciones_sin_volver_a_calcular():
    p = _proyecto()
    p.calcular()
    antes = p.envolvente_edificio()
    assert antes is p.envolvente_edificio()  # guardada mientras no cambie nada
    propias = [
        {"nombre": "2D", "factores": {"D": 2.0}},
        {"nombre": "Servicio", "factores": {"D": 1.0}, "estado": "servicio"},
    ]
    p.editar_edificio({"combinaciones": propias}, "Combinaciones propias")
    env = p.envolvente_edificio()
    assert env is not antes and env.combinaciones == ["2D"]
    d = p.modelo_calculo().resolver({"2D": {"D": 2.0}})["2D"].diagramas
    np.testing.assert_array_equal(env.minima.diagramas["Mz"], d["Mz"])
    # La de servicio es aparte, y sin resultados al día no hay ninguna.
    p.elegir_combinacion("Envolvente ELS")
    assert p.envolvente_edificio().combinaciones == ["Servicio"]
    p.editar_fisico(edificio().a_json())
    assert p.envolvente_edificio() is None


def test_combinacion_propia_que_se_llama_como_la_envolvente():
    p = _proyecto()
    propia = {"nombre": "Envolvente ELU", "factores": {"D": 1.0}}
    p.editar_edificio({"combinaciones": [propia]}, "Combinaciones propias")
    p.calcular()
    assert p.envolventes_edificio() == {} and p.envolvente_edificio() is None
    assert p.resultado_edificio() is not None
