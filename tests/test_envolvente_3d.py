# SPDX-License-Identifier: GPL-3.0-or-later
"""Envolventes 3D sobre las combinaciones, por barra y por elemento físico (C5, tanda 1).

La envolvente se calcula en Rust en la unión de las estaciones de todas las
combinaciones, con cada combinación evaluada exacta. Se comprueba contra los
diagramas de cada combinación resueltos por separado: en cada estación de una
combinación la envolvente la acota, y el extremo es bit a bit el valor de la
combinación que lo da.
"""

from __future__ import annotations

from collections import Counter

import numpy as np
import pytest
from test_idealizacion import edificio

from nervi import Modelo3D
from nervi.envolvente import EnvolventeEdificio
from nervi.idealizacion import combinaciones

ESFUERZOS = ("N", "Vy", "Vz", "T", "My", "Mz")
COMBS = {"1.4D": {"D": 1.4}, "1.2D+1.6L": {"D": 1.2, "L": 1.6}, "0.9D": {"D": 0.9}}


def _viga():
    m = Modelo3D()
    a = m.agregar_nudo(0.0, 0.0, 0.0)
    b = m.agregar_nudo(6.0, 0.0, 0.0)
    c = m.agregar_nudo(6.0, 0.0, -3.0)
    m.agregar_barra(a, b, 2.0e8, 7.7e7, 0.012, 4.0e-5, 1.5e-4, 6.0e-6)
    m.agregar_barra(c, b, 2.0e8, 7.7e7, 0.012, 4.0e-5, 1.5e-4, 6.0e-6)
    m.apoyar(a)
    m.apoyar(c)
    m.caso("D")
    m.caso("L")
    m.carga_uniforme("D", 0, qz=-10.0, ejes="global")
    m.carga_puntual("L", 0, 5.0, pz=-5.0, py=2.0, ejes="global")
    m.carga_nodal("L", b, fx=3.0)
    return m


def _comprobar(env, res, barras):
    """En cada estación de cada combinación, la envolvente la acota y, si esa
    combinación es la que manda, el extremo es su valor bit a bit.

    En una carga puntual el diagrama tiene dos estaciones con la misma ``x``: la
    primera es la del lado izquierdo y la segunda la del derecho."""
    sel = np.isin(env["barra"], barras)
    e_b, e_x, e_d = env["barra"][sel], env["x"][sel], env["lado_derecho"][sel]
    indice = {
        k: i for i, k in enumerate(zip(e_b.tolist(), e_x.tolist(), e_d.tolist(), strict=True))
    }
    for nombre in res.combinaciones:
        d = res[nombre].diagramas
        msk = np.isin(d["barra"], barras)
        vistas: Counter = Counter()
        for j, (b, x) in enumerate(
            zip(d["barra"][msk].tolist(), d["x"][msk].tolist(), strict=True)
        ):
            i = indice[(b, x, vistas[(b, x)] == 1)]
            vistas[(b, x)] += 1
            for e in ESFUERZOS:
                v = d[e][msk][j]
                hi, lo = env[f"{e}_max"][sel][i], env[f"{e}_min"][sel][i]
                assert lo <= v <= hi
                if env[f"{e}_max_comb"][sel][i] == nombre:
                    assert hi == v
                if env[f"{e}_min_comb"][sel][i] == nombre:
                    assert lo == v


def test_envolvente_de_un_portico_simple():
    m = _viga()
    res = m.resolver(combinaciones=COMBS, envolvente=True)
    assert res.tiene_envolvente
    env = res.envolvente()
    _comprobar(env, res, [0, 1])
    # Una sola barra: lo mismo que filtrar.
    una = res.envolvente(0)
    assert "barra" not in una
    np.testing.assert_array_equal(una["Mz_max"], env["Mz_max"][env["barra"] == 0])
    # Dentro de cada barra, ordenada por x.
    for b in (0, 1):
        x = env["x"][env["barra"] == b]
        assert np.all(np.diff(x) >= 0)


def test_con_una_sola_combinacion_es_su_diagrama():
    m = _viga()
    res = m.resolver(combinaciones={"1.2D+1.6L": COMBS["1.2D+1.6L"]}, envolvente=True)
    env = res.envolvente()
    d = res["1.2D+1.6L"].diagramas
    np.testing.assert_array_equal(env["barra"], d["barra"])
    np.testing.assert_array_equal(env["x"], d["x"])
    for e in ESFUERZOS:
        np.testing.assert_array_equal(env[f"{e}_max"], d[e])
        np.testing.assert_array_equal(env[f"{e}_min"], d[e])


def test_la_envolvente_no_cambia_los_resultados():
    m = _viga()
    sin = m.resolver(combinaciones=COMBS)
    con = m.resolver(combinaciones=COMBS, envolvente=True)
    for n in sin.casos + sin.combinaciones:
        for k, v in sin[n].diagramas.items():
            np.testing.assert_array_equal(v, con[n].diagramas[k])
        np.testing.assert_array_equal(sin[n].fuerzas_extremo, con[n].fuerzas_extremo)


def test_errores():
    m = _viga()
    with pytest.raises(ValueError, match="al menos una combinación"):
        m.resolver(envolvente=True)
    with pytest.raises(ValueError, match="envolvente=True"):
        m.resolver(combinaciones=COMBS).envolvente()


def test_envolvente_por_elemento_fisico_del_edificio():
    mc = edificio().modelo_calculo()
    combs = dict(combinaciones())
    combs["0.9D"] = {"D": 0.9}
    res = mc.resolver(combs, envolvente=True)
    for lista in ("vigas", "columnas"):
        for id_ in sorted({o.id for o in mc.origenes if o.lista == lista})[:4]:
            barras = mc.barras_de(lista, id_)
            env = mc.envolvente(res, lista, id_)
            assert np.all(np.diff(env["s"]) >= 0)
            assert list(dict.fromkeys(env["barra"].tolist())) == barras
            # Igual a la envolvente por barra, con s en lugar de x.
            completa = res.envolvente()
            for b in barras:
                sel = completa["barra"] == b
                np.testing.assert_array_equal(
                    env["Mz_max"][env["barra"] == b], completa["Mz_max"][sel]
                )
            # Los diagramas de cada combinación quedan dentro de la envolvente.
            for nombre in res.combinaciones:
                d = mc.diagrama(res[nombre], lista, id_)
                for e in ESFUERZOS:
                    for b in barras:
                        v = d[e][d["barra"] == b]
                        lo = env[f"{e}_min"][env["barra"] == b].min()
                        hi = env[f"{e}_max"][env["barra"] == b].max()
                        assert lo <= v.min() and v.max() <= hi
            _comprobar(completa, res, barras)
    assert mc.envolvente(res, "vigas", 10**6) == {}


def test_resumen_de_la_envolvente_es_el_extremo_de_los_de_cada_combinacion():
    mc = edificio().modelo_calculo()
    combs = {**combinaciones(), "0.9D": {"D": 0.9}, "D+L": {"D": 1.0, "L": 1.0}}
    res = mc.resolver(combs)
    for lista in ("vigas", "columnas", "muros"):
        r = mc.resumen_envolvente(res, lista)
        cada = {n: mc.resumen(res[n], lista) for n in combs}
        for e in ESFUERZOS:
            for clave, de in ((f"{e}_i", f"{e}_i"), (f"{e}_j", f"{e}_j"), (e, None)):
                for lado, extremo in (("max", np.max), ("min", np.min)):
                    todos = [c[de or f"{e}_{lado}"] for c in cada.values()]
                    np.testing.assert_array_equal(r[f"{clave}_{lado}"], extremo(todos, axis=0))
                    # La combinación que dice es la que da ese valor.
                    for k, n in enumerate(r[f"{clave}_{lado}_comb"]):
                        assert cada[n][de or f"{e}_{lado}"][k] == r[f"{clave}_{lado}"][k]
        # El cortante resultante se compone dentro de cada combinación.
        np.testing.assert_array_equal(r["V_max"], np.max([c["V_max"] for c in cada.values()], 0))


def test_resumen_igual_al_que_se_hacia_con_numpy():
    mc = edificio().modelo_calculo()
    res = mc.resolver(combinaciones())
    for resultado in (res["D"], res[next(iter(combinaciones()))]):
        r = mc.resumen(resultado, "vigas")
        for k, i in enumerate(r["id"].tolist()):
            d = mc.diagrama(resultado, "vigas", i)
            assert r["barras"][k] == len(mc.barras_de("vigas", i))
            for e in ESFUERZOS:
                assert (r[f"{e}_i"][k], r[f"{e}_j"][k]) == (d[e][0], d[e][-1])
                assert (r[f"{e}_max"][k], r[f"{e}_min"][k]) == (d[e].max(), d[e].min())
            assert r["V_max"][k] == np.hypot(d["Vy"], d["Vz"]).max()


def test_grupos_de_combinaciones():
    mc = edificio().modelo_calculo()
    combs = {**combinaciones(), "D+L": {"D": 1.0, "L": 1.0}}
    elu = list(combinaciones())
    res = mc.resolver(combs, envolvente=True, grupos={"ELU": elu, "ELS": ["D+L"], "T": [*combs]})
    assert res.grupos == ["ELU", "ELS", "T"]
    sola = mc.resolver(combinaciones(), envolvente=True).envolvente()
    de_grupo = res.envolvente_grupo("ELU")
    for e in ESFUERZOS:
        np.testing.assert_array_equal(de_grupo[f"{e}_max"], sola[f"{e}_max"])
        nombres = np.array(res.combinaciones, dtype=object)[de_grupo[f"{e}_max_comb"]]
        np.testing.assert_array_equal(nombres, sola[f"{e}_max_comb"])
    # La de todas es la misma que ya se calcula.
    np.testing.assert_array_equal(res.envolvente_grupo("T")["Mz_min"], res.envolvente()["Mz_min"])
    with pytest.raises(ValueError, match="no lleva combinaciones"):
        mc.resolver(combs, envolvente=True, grupos={"X": ["no está"]})
    with pytest.raises(ValueError, match="envolvente=True"):
        mc.resolver(combs, grupos={"ELU": elu})


def test_extremos_por_nudo_y_por_piso():
    mc = edificio().modelo_calculo()
    combs = {**combinaciones(), "0.9D": {"D": 0.9}}
    res = mc.resolver(combs, envolvente=True, grupos={"ELU": list(combs)})
    env = EnvolventeEdificio("ELU", mc, res, list(combs))
    apoyos = np.array(mc.apoyos)
    r = env.reacciones(apoyos)
    todas = np.stack([res[n].reacciones[apoyos] for n in combs])
    np.testing.assert_array_equal(r["max"], todas.max(axis=0))
    np.testing.assert_array_equal(r["min"], todas.min(axis=0))
    assert res[r["max_comb"][0, 2]].reacciones[apoyos[0], 2] == r["max"][0, 2]
    pisos, d = env.derivas()
    assert d["max"].shape == (len(pisos["z"]), 4)
    np.testing.assert_array_equal(
        d["max"][:, 2], np.max([res.derivas(n)["deriva_x"] for n in combs], 0)
    )
