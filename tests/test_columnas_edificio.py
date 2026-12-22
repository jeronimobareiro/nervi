# SPDX-License-Identifier: GPL-3.0-or-later
"""Columnas biaxiales por tramo del edificio (C5, tanda 3; #22 y #24).

``nervi.design.edificio.disenar_columnas`` diseña cada tramo entre pisos de las
columnas físicas con todas las estaciones de todas las combinaciones resueltas
(``Pu``, ``Mz`` y ``My`` simultáneos) y elige y verifica la armadura en Rust en
un solo lote. Se comprueba:

- que cada tramo da bit a bit lo mismo que :func:`aci318.disenar_columna` con
  ``buscar_armadura=True`` sobre su barra (sección, demandas, razones, esbeltez
  y avisos);
- que una columna de varios pisos toma en cada tramo la sección, el pandeo
  ``[kx, ky]`` y el recubrimiento de la columna;
- que el modelo en cm da lo mismo que en m;
- los tramos sin armadura que alcance y las columnas que no se diseñan;
- los pisos desplazables: ``Q`` contra el modelo con las inercias reducidas y los
  momentos ``Mns + δs·Ms`` armados a mano desde los casos (§6.6.4.6), el límite de
  ``δs`` y los edificios sin diafragma.
"""

from __future__ import annotations

import math
import warnings
from dataclasses import replace
from itertools import pairwise

import numpy as np
import pytest
from test_idealizacion import CARGAS, ESPESOR, edificio

from nervi.design import aci318
from nervi.design.edificio import disenar_columnas
from nervi.design.proyecto import diametros_columna
from nervi.fisico import ModeloFisico
from nervi.formato import diseno as formato_diseno
from nervi.idealizacion import combinaciones


@pytest.fixture(autouse=True)
def _sin_avisos():
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        yield


def _resolver(mf):
    mc = mf.modelo_calculo()
    return mc, mc.resolver(combinaciones())


def _por_barra(res, mf, t, diseno, rec=None, k=(1.0, 1.0), fc=25.0):
    """El diseño del tramo con la API por barra (modelo en kN y m)."""
    c = diseno["criterios"]
    kw = {
        "recubrimiento": c["recubrimiento"] if rec is None else rec,
        "d_estribo": c["d_estribo"],
        "d_agregado": c["d_agregado"],
    }
    sec = aci318.SeccionColumna.rectangular(
        t.dimensiones["h"], t.dimensiones["b"], 2, 2, 16.0, **kw
    )
    mat = aci318.Materiales(fc=fc, fy=diseno["acero"]["fy"])
    return aci318.disenar_columna(
        res, t.barra, sec, mat, {n: res.factores(n) for n in res.combinaciones},
        permanentes=["D"], k=k, buscar_armadura=True, diametros=diametros_columna(c),
    )  # fmt: skip


def _sin_q(esbeltez):
    """La esbeltez sin el índice ``Q`` del piso, que la API por barra no conoce."""
    return {
        n: {e: replace(m, q=None) for e, m in por_eje.items()} for n, por_eje in esbeltez.items()
    }


def _iguales(a, b) -> bool:
    return (
        a.seccion.descripcion == b.seccion.descripcion
        and np.array_equal(a.seccion.barras, b.seccion.barras)
        and a.demandas == b.demandas
        and a.critica == b.critica
        and a.axial == b.axial
        and _sin_q(a.esbeltez) == b.esbeltez
        and a.avisos == b.avisos
    )


def test_cada_tramo_igual_a_la_api_por_barra():
    mf = edificio()
    mc, res = _resolver(mf)
    diseno = formato_diseno.nuevo()
    out = disenar_columnas(mc, res, mf, diseno)
    assert len(out) == len(mf.lista("columnas"))
    n = 0
    for col in out:
        assert [t.barra for t in col.tramos] == mc.barras_de("columnas", col.id)
        for t in col.tramos:
            assert t.diseno is not None and t.estado == "cumple"
            assert _iguales(t.diseno, _por_barra(res, mf, t, diseno))
            # Flexión biaxial: las demandas traen los dos momentos.
            assert any(abs(d.My) > 1e-6 for d in t.diseno.demandas)
            assert t.relacion == max(v.relacion for v in t.verificaciones) <= 1.0
            n += 1
        assert col.estado == "cumple"
    assert n == len(mf.lista("columnas"))


def _torre(longitud="m", fc=25.0):
    """Un paño de 6 x 5 m y 3 pisos con columnas de una pieza en las esquinas: la
    primera cambia de sección en P2 y trae pandeo y recubrimiento propios."""
    f = {"m": 1.0, "cm": 100.0}[longitud]
    mf = ModeloFisico(longitud)
    pisos = [mf.agregar_piso("PB", 0.0)]
    pisos += [mf.agregar_piso(f"P{k}", 3.0 * k * f, **CARGAS) for k in (1, 2, 3)]
    h = mf.agregar_material("H", "hormigon", fc=fc)
    c50 = mf.agregar_seccion("C 50x40", "rectangular", b=400.0, h=500.0)
    c30 = mf.agregar_seccion("C 30x30", "rectangular", b=300.0, h=300.0)
    v = mf.agregar_seccion("V 25x50", "rectangular", b=250.0, h=500.0)
    esquinas = [(0.0, 0.0), (6.0 * f, 0.0), (6.0 * f, 5.0 * f), (0.0, 5.0 * f)]
    a = mf.agregar_columna(
        esquinas[0], pisos[0], pisos[-1], c50, h,
        tramos=[(pisos[2], c30)], pandeo=[1.3, 0.8], recubrimiento=30.0,
    )  # fmt: skip
    b = mf.agregar_columna(esquinas[1], pisos[0], pisos[-1], c50, h)
    for e in esquinas[2:]:
        mf.agregar_columna(e, pisos[0], pisos[-1], c50, h)
    for p in pisos[1:]:
        for p1, p2 in pairwise([*esquinas, esquinas[0]]):
            mf.agregar_viga(p, p1, p2, v, h)
        mf.agregar_losa(p, esquinas, ESPESOR, h)
    return mf, a, b


def test_columna_de_varios_pisos_por_tramo():
    mf, a, b = _torre()
    mc, res = _resolver(mf)
    diseno = formato_diseno.nuevo()
    out = {r.id: r for r in disenar_columnas(mc, res, mf, diseno)}
    ta = out[a].tramos
    ids = [p["id"] for p in mf.lista("pisos")]
    assert [(t.desde, t.hasta) for t in ta] == list(pairwise(ids))
    assert [t.dimensiones for t in ta] == [{"b": 400.0, "h": 500.0}] * 2 + [
        {"b": 300.0, "h": 300.0}
    ]
    for t in ta:
        assert t.diseno.seccion.recubrimiento == 30.0
        assert all(e["z"].k == 1.3 and e["y"].k == 0.8 for e in t.diseno.esbeltez.values())
        assert _iguales(t.diseno, _por_barra(res, mf, t, diseno, rec=30.0, k=(1.3, 0.8)))
    for t in out[b].tramos:
        assert t.diseno.seccion.recubrimiento == diseno["criterios"]["recubrimiento"]
        assert _iguales(t.diseno, _por_barra(res, mf, t, diseno))
    # Solo los tramos pedidos.
    assert [r.id for r in disenar_columnas(mc, res, mf, diseno, ids=[b])] == [b]


def test_en_cm_da_lo_mismo_que_en_m():
    (mf_m, _, _), (mf_cm, _, _) = _torre("m"), _torre("cm")
    out_m = disenar_columnas(*_resolver(mf_m), mf_m)
    out_cm = disenar_columnas(*_resolver(mf_cm), mf_cm)
    for cm, cc in zip(out_m, out_cm, strict=True):
        for tm, tc in zip(cm.tramos, cc.tramos, strict=True):
            assert tm.diseno.seccion.descripcion == tc.diseno.seccion.descripcion
            dm, dc = tm.diseno.critica, tc.diseno.critica
            assert dm.combinacion == dc.combinacion
            assert dm.razon == pytest.approx(dc.razon, rel=1e-9)
            for x, y in ((dm.Pu, dc.Pu), (dm.Mz, dc.Mz), (dm.My, dc.My)):
                assert x == pytest.approx(y, rel=1e-9, abs=1e-9)
            if dm.x is not None:
                assert dm.x == pytest.approx(dc.x, rel=1e-12)


def test_sin_armadura_que_alcance_y_pendientes():
    mf, a, _ = _torre(fc=17.0)
    # Cargas enormes: los tramos de 30x30 no alcanzan.
    mc = mf.modelo_calculo()
    res_grande = mc.resolver({"U": {"D": 60.0, "L": 60.0}})
    out = {r.id: r for r in disenar_columnas(mc, res_grande, mf)}
    arriba = out[a].tramos[-1]
    assert arriba.estado == "no cumple" and arriba.diseno is None
    assert "agrandá la sección" in arriba.mensajes[0]
    assert out[a].estado == "no cumple"
    # Una columna de acero no se diseña.
    mf2 = ModeloFisico("m")
    p0, p1 = mf2.agregar_piso("PB", 0.0), mf2.agregar_piso("P1", 3.0)
    s = mf2.agregar_seccion("C", "rectangular", b=300.0, h=300.0)
    ac = mf2.agregar_material("A", "acero", fy=250.0)
    hc = mf2.agregar_material("H", "hormigon", fc=25.0)
    k1 = mf2.agregar_columna((0.0, 0.0), p0, p1, s, ac)
    k2 = mf2.agregar_columna((5.0, 0.0), p0, p1, s, hc)
    mf2.agregar_viga(p1, (0.0, 0.0), (5.0, 0.0), s, hc)
    out2 = {r.id: r for r in disenar_columnas(*_resolver(mf2), mf2)}
    assert out2[k1].estado == "pendiente" and not out2[k1].tramos
    assert "hormigón armado" in out2[k1].mensajes[0]
    assert out2[k2].tramos and out2[k2].estado in ("cumple", "no cumple")
    with pytest.raises(ValueError, match="combinaciones"):
        disenar_columnas(mc, mc.resolver({}), mf)


# --- Pisos desplazables (δs) -----------------------------------------------------------


def _portico(
    lado=350.0, viento=(20.0, 15.0), angulo=None, losas=True, carga=5.0, alto=4.5, viga=500.0
):
    """Edificio de 2 pisos sin muros, con viento y columnas cuadradas."""
    mf = ModeloFisico("m")
    pisos = [mf.agregar_piso("PB", 0.0)]
    for k in (1, 2):
        pisos.append(
            mf.agregar_piso(f"P{k}", alto * k, permanente=carga, sobrecarga=3.0, viento=viento)
        )
    h = mf.agregar_material("H", "hormigon", fc=30.0)
    c = mf.agregar_seccion("C", "rectangular", b=lado, h=lado)
    v = mf.agregar_seccion("V", "rectangular", b=250.0, h=viga)
    esquinas = [(0.0, 0.0), (6.0, 0.0), (6.0, 5.0), (0.0, 5.0)]
    for e in esquinas:
        mf.agregar_columna(e, pisos[0], pisos[-1], c, h, angulo=angulo)
    for p in pisos[1:]:
        for p1, p2 in pairwise([*esquinas, esquinas[0]]):
            mf.agregar_viga(p, p1, p2, v, h)
        if losas:
            mf.agregar_losa(p, esquinas, ESPESOR, h)
    return mf


def test_piso_desplazable_lleva_delta_s():
    mf = _portico(carga=8.0, alto=6.0, viga=300.0)
    mc = mf.modelo_calculo()
    combs = combinaciones(casos=mc.casos)
    res = mc.resolver(combs)
    est = mc.modelo.estabilidad(
        combs, {"x": "Wx", "y": "Wy"},
        np.array([aci318.columna.FACTORES_INERCIA[o.lista] for o in mc.origenes]),
    )  # fmt: skip
    magnificados = 0
    for col in disenar_columnas(mc, res, mf):
        for piso, t in enumerate(col.tramos):
            for n, comb in enumerate(combs):
                for eje, comp in (("z", "Mz"), ("y", "My")):
                    m = t.diseno.esbeltez[comb][eje]
                    # Mz flexiona en la dirección del eje local y de la columna.
                    local = res.ejes[t.barra][1 if eje == "z" else 2]
                    q = est.indice[n, piso, int(np.argmax(np.abs(local[:2])))]
                    assert m.q == pytest.approx(q, rel=1e-12)
                    assert m.limite == 22.0 or q <= 0.05
                    factores = res.factores(comb)
                    extremos = np.zeros(2)
                    hay_viento = any(factores.get(c) for c in ("Wx", "Wy"))
                    ds = 1.0 / (1.0 - q) if q > 0.05 and hay_viento else 1.0
                    for caso, f in factores.items():
                        d = res[caso].diagrama(t.barra)[comp]
                        extremos += f * (ds if caso in ("Wx", "Wy") else 1.0) * d[[0, -1]]
                    assert m.delta_s == pytest.approx(ds, rel=1e-12)
                    assert sorted((abs(m.M1), abs(m.M2))) == pytest.approx(
                        sorted(np.abs(extremos)), rel=1e-9, abs=1e-9
                    )
                    magnificados += ds > 1.0
            critica = t.diseno.esbeltez[t.diseno.critica.combinacion]
            assert any("van con δs" in x for x in t.mensajes) == any(
                m.delta_s > 1.0 for m in critica.values()
            )
            # La verificación del piso sale solo en los ejes con Q > 0.05 y viento.
            con_viento = [n for n in combs if any(combs[n].get(c) for c in ("Wx", "Wy"))]
            desplazables = {
                eje for n in con_viento for eje, m in t.diseno.esbeltez[n].items() if m.q > 0.05
            }
            nombres = [v.nombre for v in t.verificaciones if "Estabilidad del piso" in v.nombre]
            assert len(nombres) == len(desplazables)
    assert magnificados > 0


def test_piso_demasiado_flexible_no_cumple():
    mf = _portico(viento=(2.0, 2.0), carga=8.0, alto=10.0, viga=250.0)
    out = disenar_columnas(*_resolver_con_viento(mf), mf)
    malos = [
        t for c in out for t in c.tramos
        if any(v.nombre.startswith("Estabilidad del piso") and not v.cumple
               for v in t.verificaciones)
    ]  # fmt: skip
    assert malos
    for t in malos:
        assert t.estado == "no cumple"
        assert any("demasiado flexible" in m for m in t.mensajes)


def _resolver_con_viento(mf):
    mc = mf.modelo_calculo()
    return mc, mc.resolver(combinaciones(casos=mc.casos))


def test_columna_girada_toma_el_mayor_q():
    mf = _portico(angulo=30.0)
    mc, res = _resolver_con_viento(mf)
    for col in disenar_columnas(mc, res, mf):
        for t in col.tramos:
            for por_eje in t.diseno.esbeltez.values():
                assert por_eje["z"].q == por_eje["y"].q


def test_sin_diafragma_avisa():
    mf = _portico(viento=None, losas=False)
    mc, res = _resolver(mf)
    for col in disenar_columnas(mc, res, mf):
        for t in col.tramos:
            assert any("Sin índice de estabilidad" in m for m in t.mensajes)
            assert all(m.q is None for e in t.diseno.esbeltez.values() for m in e.values())


def test_estabilidad_con_inercias_reducidas():
    mc = _portico().modelo_calculo()
    combs, n = combinaciones(casos=mc.casos), len(mc.origenes)
    casos = {"x": "Wx", "y": "Wy"}
    todo = mc.modelo.estabilidad(combs, casos)
    igual = mc.modelo.estabilidad(combs, casos, np.ones(n))
    assert np.array_equal(todo.indice, igual.indice)
    # Con las inercias a la mitad el piso es el doble de flexible (salvo lo axil).
    mitad = mc.modelo.estabilidad(combs, casos, np.full(n, 0.5))
    assert np.allclose(mitad.indice, 2.0 * todo.indice, rtol=0.03)
    assert np.all(mitad.indice > todo.indice)
    for malo in (np.ones(n + 1), np.zeros(n), np.full(n, math.nan)):
        with pytest.raises(ValueError, match="factores_inercia"):
            mc.modelo.estabilidad(combs, casos, malo)


def test_estabilidad_reemplaza_a_desplazable():
    _, res = _resolver_con_viento(_portico())
    sec = aci318.SeccionColumna.rectangular(350.0, 350.0, 2, 2, 16.0)
    combs = {n: res.factores(n) for n in res.combinaciones}
    with pytest.raises(ValueError, match="reemplaza"):
        aci318.columna.solicitaciones_columna(
            res, 0, sec, aci318.Materiales(30.0, 420.0), combs,
            desplazable=True, estabilidad={n: (0.1, 0.1) for n in combs},
        )  # fmt: skip
