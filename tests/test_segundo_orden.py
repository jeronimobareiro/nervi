# SPDX-License-Identifier: GPL-3.0-or-later
"""Segundo orden del pórtico espacial desde Python (C6, issue #19).

Contra la carga de Euler, la solución exacta de la viga-columna (Timoshenko y Gere,
*Theory of Elastic Stability*, cap. 1) y, en un edificio con diafragmas, contra el
equilibrio en la geometría deformada y la amplificación ``1/(1 - Q)``.
"""

import math
from itertools import pairwise

import numpy as np
import pytest

import nervi
from nervi.design import aci318

E, G, I, L = 2.5e7, 1.0e7, 2.0e-3, 4.0


def voladizo(n: int, p: float, h: float = 0.0) -> nervi.Modelo3D:
    m = nervi.Modelo3D()
    nudos = [m.agregar_nudo(0, 0, L * k / n) for k in range(n + 1)]
    for a, b in pairwise(nudos):
        m.agregar_barra(a, b, E, G, A=0.16, Iy=I, Iz=I, J=3e-3)
    m.apoyar(nudos[0])
    m.carga_nodal("P", nudos[-1], fz=-p)
    m.carga_nodal("H", nudos[-1], fx=h)
    return m


def edificio() -> tuple[nervi.Modelo3D, list[int]]:
    """Tres pisos de 2 x 1 vanos con columnas esbeltas y diafragmas."""
    m = nervi.Modelo3D()
    plantas = []
    for k in range(4):
        plantas.append([m.agregar_nudo(x, y, 3.5 * k) for y in (0, 5) for x in (0, 6, 12)])
    for abajo, arriba in pairwise(plantas):
        for a, b in zip(abajo, arriba, strict=True):
            m.agregar_barra(a, b, E, G, A=0.09, Iy=6.75e-4, Iz=6.75e-4, J=1e-3)
        for a, b in ((0, 1), (1, 2), (3, 4), (4, 5), (0, 3), (1, 4), (2, 5)):
            v = m.agregar_barra(arriba[a], arriba[b], E, G, A=0.1, Iy=5e-4, Iz=2e-3, J=1e-3)
            m.carga_uniforme("D", v, qz=-60.0, ejes="global")
    for n in plantas[0]:
        m.apoyar(n)
    maestros = [m.diafragma(p) for p in plantas[1:]]
    pisos = [d[0] for d in m.diafragmas]
    assert len(maestros) == len(pisos) == 3
    for n in pisos:
        m.carga_nodal("Wx", n, fx=20.0)
        m.carga_nodal("Wy", n, fy=20.0)
    return m, pisos


def test_euler_y_viga_columna_exactas():
    pcr = math.pi**2 * E * I / (2 * L) ** 2
    m = voladizo(16, p=0.5 * pcr, h=10.0)
    r = m.pandeo({"P": 1.0})
    assert r.factores[0] == pytest.approx(2.0, rel=1e-5)
    assert np.abs(r.modos[0][:, :3]).max() == pytest.approx(1.0)
    assert r.axiles == pytest.approx(np.full(16, -0.5 * pcr))

    k = math.sqrt(0.5 * pcr / (E * I))
    comb = {"P + H": {"P": 1.0, "H": 1.0}}
    s = m.resolver(combinaciones=comb, segundo_orden=True)
    flecha = 10.0 / (0.5 * pcr * k) * (math.tan(k * L) - k * L)
    assert s["P + H"].desplazamientos[-1, 0] == pytest.approx(flecha, rel=5e-3)
    assert s.segundo_orden and s.iteraciones_pdelta["P + H"] >= 2
    # Los casos sueltos siguen siendo los del análisis lineal.
    lineal = m.resolver(combinaciones=comb)
    assert not lineal.segundo_orden
    for c in ("P", "H"):
        np.testing.assert_array_equal(s[c].fuerzas_extremo, lineal[c].fuerzas_extremo)


def test_supera_la_carga_critica():
    m = voladizo(8, p=1.0)
    critica = float(m.pandeo({"P": 1.0}, matriz="p-delta").factores[0])
    with pytest.raises(nervi.InestabilidadError, match="crítica"):
        m.resolver(combinaciones={"U": {"P": 1.05 * critica}}, segundo_orden=True)


def test_edificio_equilibrio_deformado_y_envolvente():
    m, pisos = edificio()
    combs = {"U1": {"D": 1.2, "Wx": 1.0}, "U2": {"D": 0.9, "Wy": -1.0}}
    r = m.resolver(combinaciones=combs, segundo_orden=True, envolvente=True)
    coords = m.arreglos()["coords"]
    lin = m.resolver(combinaciones=combs)
    for nombre, h in (("U1", (60.0, 0.0)), ("U2", (0.0, -60.0))):
        reac = r[nombre].reacciones
        np.testing.assert_allclose(reac[:, :2].sum(axis=0), [-v for v in h], atol=1e-8)
        assert reac[:, 2].sum() == pytest.approx(lin[nombre].reacciones[:, 2].sum(), rel=1e-10)
    # Momento de vuelco en la base = Σ H z + Σ P Δ, con los axiles de cada piso.
    c = r["U1"]
    f = c.fuerzas_extremo
    u = c.desplazamientos
    con = m.arreglos()["conectividad"]
    p_delta = 0.0
    for k, (i, j) in enumerate(con):
        if coords[i, 2] != coords[j, 2]:
            n = 0.5 * (f[k, 6] - f[k, 0])
            p_delta += -n * (u[j, 0] - u[i, 0])
    base = coords[:, 2] == 0.0
    x0 = coords[base, 0]
    reac = c.reacciones[base]
    vuelco = -(reac[:, 4] - x0 * reac[:, 2]).sum()
    carga = -lin["D"].reacciones[base, 4].sum() + (x0 * lin["D"].reacciones[base, 2]).sum()
    alturas = 20.0 * coords[pisos, 2].sum()
    assert vuelco == pytest.approx(1.2 * carga + alturas + p_delta, rel=1e-8)
    # La envolvente es la de los diagramas de las combinaciones P-Δ.
    for b in (0, 7, 20):
        env = r.envolvente(b)
        for e in ("N", "Mz", "My"):
            maximo = max(r[n].diagrama(b)[e].max() for n in combs)
            assert env[f"{e}_max"].max() == pytest.approx(maximo, rel=1e-12, abs=1e-9)


def test_estabilidad_da_la_amplificacion_del_p_delta():
    m, _ = edificio()
    comb = {"U": {"D": 1.2, "Wx": 1.0}}
    e = m.estabilidad(comb, {"x": "Wx"})
    assert e.indice.shape == (1, 3, 2)
    peso = 1.2 * 60.0 * (4 * 6 + 3 * 5)
    assert e.carga_vertical[0] == pytest.approx([3 * peso, 2 * peso, peso], rel=1e-10)
    # El reparto uniforme es el mismo que el de Wx: la flexibilidad no cambia.
    np.testing.assert_allclose(m.estabilidad(comb).flexibilidad, e.flexibilidad, rtol=1e-9)
    lin = m.resolver(combinaciones=comb)
    seg = m.resolver(combinaciones=comb, segundo_orden=True)
    amplificacion = seg.derivas("U")["deriva_x"] / lin.derivas("U")["deriva_x"]
    delta_s = np.array([aci318.factor_desplazable(q) for q in e.indice[0, :, 0]])
    assert delta_s.max() > 1.05
    # 1/(1 - Q) por piso es una aproximación del análisis P-Δ del conjunto.
    np.testing.assert_allclose(delta_s, amplificacion, rtol=0.05)


def test_factor_desplazable():
    assert aci318.factor_desplazable(-0.1) == 1.0
    assert aci318.factor_desplazable(0.0) == 1.0
    assert aci318.factor_desplazable(1.0) == math.inf
    assert not aci318.es_desplazable(0.05)
    assert aci318.es_desplazable(0.051)


def test_errores():
    m = voladizo(2, p=1.0)
    with pytest.raises(ValueError, match="combinación"):
        m.resolver(segundo_orden=True)
    with pytest.raises(ValueError, match="matriz geométrica"):
        m.pandeo({"P": 1.0}, matriz="otra")
    with pytest.raises(ValueError, match="inexistente"):
        m.pandeo({"X": 1.0})
    with pytest.raises(ValueError, match="al menos un modo"):
        m.pandeo({"P": 1.0}, n_modos=0)
    with pytest.raises(ValueError, match="diafragmas"):
        m.estabilidad({"U": {"P": 1.0}})
    ed, _ = edificio()
    with pytest.raises(ValueError, match="dirección"):
        ed.estabilidad({"U": {"D": 1.0}}, {"z": "Wx"})
    with pytest.raises(ValueError, match="cortante"):
        ed.estabilidad({"U": {"D": 1.0}}, {"x": "D"})
    with pytest.raises(ValueError, match="no existe"):
        ed.estabilidad({"U": {"D": 1.0}}, {"x": "viento"})


def test_grupos_y_primer_orden_en_la_misma_llamada():
    """Con segundo orden, la envolvente de cada grupo es la de sus combinaciones P-Δ y
    ``primer_orden`` trae, bit a bit, el análisis lineal de las mismas combinaciones."""
    m, _ = edificio()
    combs = {
        "U1": {"D": 1.2, "Wx": 1.0},
        "U2": {"D": 0.9, "Wy": -1.0},
        "U3": {"D": 1.4},
    }
    grupos = {"ELU": ["U1", "U2"], "Todas": ["U1", "U2", "U3"]}
    r = m.resolver(combinaciones=combs, segundo_orden=True, envolvente=True, grupos=grupos)
    lin = m.resolver(combinaciones=combs, envolvente=True, grupos=grupos)
    # El grupo de dos combinaciones es la envolvente P-Δ de solo esas dos.
    solo = m.resolver(
        combinaciones={k: combs[k] for k in ("U1", "U2")}, segundo_orden=True, envolvente=True
    )
    nombres = np.array(r.combinaciones, dtype=object)

    def igual_al_grupo(grupo: str, env: dict) -> None:
        de_grupo = r.envolvente_grupo(grupo)
        for clave, valor in env.items():
            if clave.endswith("_comb"):  # el grupo da la posición en r.combinaciones
                np.testing.assert_array_equal(nombres[de_grupo[clave]], valor)
            else:
                np.testing.assert_array_equal(de_grupo[clave], valor)

    igual_al_grupo("ELU", solo.envolvente())
    igual_al_grupo("Todas", r.envolvente())
    # Primer orden: lo mismo que el análisis lineal, sin tolerancia.
    p = r.primer_orden
    assert p is not None and not p.segundo_orden and lin.primer_orden is None
    for nombre in combs:
        for campo in ("desplazamientos", "reacciones", "fuerzas_extremo"):
            np.testing.assert_array_equal(getattr(p[nombre], campo), getattr(lin[nombre], campo))
        for clave, valor in lin[nombre].diagramas.items():
            np.testing.assert_array_equal(p[nombre].diagramas[clave], valor)
    for grupo in grupos:
        for clave, valor in lin.envolvente_grupo(grupo).items():
            np.testing.assert_array_equal(p.envolvente_grupo(grupo)[clave], valor)
    # Las combinaciones P-Δ no cambian por pedir grupos.
    sin_grupos = m.resolver(combinaciones=combs, segundo_orden=True)
    for nombre in combs:
        np.testing.assert_array_equal(r[nombre].desplazamientos, sin_grupos[nombre].desplazamientos)
    with pytest.raises(ValueError, match="envolvente"):
        m.resolver(combinaciones=combs, segundo_orden=True, grupos=grupos)
