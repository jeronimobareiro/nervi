# SPDX-License-Identifier: GPL-3.0-or-later
"""Sismo normativo del pórtico espacial desde Python (C11, issue #81).

Espectro de ASCE 7-16 §11.4.6, ``Cs`` de §12.8.1.1, escalado de §12.9.1.4,
combinación de direcciones (§12.5.3.1(a) y SRSS) y el sismo como caso de las
combinaciones y las envolventes de ``Modelo3D.resolver``. Los valores esperados
salen a mano de las ecuaciones de la norma y, para un grado de libertad, de la
solución exacta ``V = m Sa`` (Chopra, *Dynamics of Structures*, §13.1).
"""

from __future__ import annotations

import math

import numpy as np
import pytest

import nervi
from nervi.dinamica import (
    GRAVEDAD,
    EscaladoASCE7_16,
    EspectroASCE7_16,
    ResultadoSismo3D,
)

ESPECTRO = EspectroASCE7_16(SDS=1.0, SD1=0.6, TL=8.0, R=8.0, Cd=5.5)


def test_espectro_por_tramos_y_continuo() -> None:
    e = ESPECTRO
    assert math.isclose(e.T0, 0.12) and math.isclose(e.TS, 0.6)
    t = np.array([0.0, 0.06, 0.12, 0.3, 0.6, 1.2, 8.0, 10.0])
    esperado = np.array([0.4, 0.7, 1.0, 1.0, 1.0, 0.5, 0.075, 0.048])
    np.testing.assert_allclose(e.sa_elastica(t), esperado, rtol=1e-15)
    np.testing.assert_allclose(e.sa(t), esperado * GRAVEDAD / 8.0, rtol=1e-15)
    for borde in (e.T0, e.TS, e.TL):
        a, b = e.sa_elastica([borde * (1 - 1e-12), borde * (1 + 1e-12)])
        assert math.isclose(a, b, rel_tol=1e-10)
    with pytest.raises(ValueError, match="SDS"):
        EspectroASCE7_16(SDS=0.0, SD1=0.6, TL=8.0, R=8.0, Cd=5.5).sa(1.0)


def test_coeficiente_sismico() -> None:
    c = ESPECTRO.coeficiente_sismico(periodo=0.5, S1=0.5)
    assert (c.Cs, c.ecuacion) == (0.125, "12.8-2")
    c = ESPECTRO.coeficiente_sismico(periodo=10.0, S1=0.5)
    assert (c.Cs, c.ecuacion) == (0.044, "12.8-5")
    c = ESPECTRO.coeficiente_sismico(periodo=3.0, S1=0.75)
    assert c.ecuacion == "12.8-6" and math.isclose(c.Cs, 0.046875)
    assert c.Cs_campo_cercano == c.Cs


def _columna(masa: float) -> nervi.Modelo3D:
    m = nervi.Modelo3D()
    a, b = m.agregar_nudo(0, 0, 0), m.agregar_nudo(0, 0, 3)
    m.agregar_barra(a, b, E=2.5e7, G=1e7, A=0.16, Iy=2e-3, Iz=2e-3, J=3e-3)
    m.apoyar(a)
    m.carga_nodal("D", b, fz=-100.0)
    m.masa_nodal(b, mx=masa, my=masa, mz=0.0)
    return m


def test_un_grado_de_libertad_escalado() -> None:
    masa = 200.0
    m = _columna(masa)
    modal = m.modal(n_modos=2)
    t = float(modal.periodos[0])
    peso = masa * GRAVEDAD
    s = modal.sismo(
        ESPECTRO,
        direcciones=["X"],
        escalado=EscaladoASCE7_16(peso=peso, S1=0.5, periodo=t / 2),
    )
    vt = masa * float(ESPECTRO.sa(t)[0])
    assert math.isclose(s.respuestas[0].cortante_basal_direccion, vt, rel_tol=1e-10)
    assert s.escalados is not None
    esc = s.escalados[0]
    cs = ESPECTRO.coeficiente_sismico(periodo=t / 2, S1=0.5).Cs
    assert math.isclose(float(esc["V"]), cs * peso, rel_tol=1e-15)
    assert math.isclose(float(esc["factor_fuerzas"]), cs * peso / vt, rel_tol=1e-10)
    # §12.9.1.4.1: el cortante escalado es V; §12.9.1.2: desplazamientos por Cd/Ie.
    assert math.isclose(s.cortante_basal[0, 0], cs * peso, rel_tol=1e-10)
    u = s.respuestas[0].desplazamientos[1, 0]
    assert math.isclose(s.desplazamientos[1, 0], 5.5 * u, rel_tol=1e-12)


def test_dos_direcciones_100_30_y_srss() -> None:
    m = _columna(12.0)
    modal = m.modal(n_modos=2)
    s = modal.sismo(ESPECTRO)
    sx, sy = s.respuestas
    assert isinstance(s, ResultadoSismo3D) and s.regla == "100-30"
    dx, dy = sx.diagrama(0), sy.diagrama(0)
    d = s.diagrama(0)
    np.testing.assert_allclose(
        d["My"], np.maximum(dx["My"] + 0.3 * dy["My"], dy["My"] + 0.3 * dx["My"]), rtol=1e-15
    )
    srss = modal.sismo(ESPECTRO, regla="SRSS")
    np.testing.assert_allclose(srss.diagrama(0)["Mz"], np.hypot(dx["Mz"], dy["Mz"]), rtol=1e-15)
    with pytest.raises(ValueError, match="regla"):
        modal.sismo(ESPECTRO, regla="otra")
    with pytest.raises(ValueError, match="escalado"):
        modal.sismo([(0.0, 1.0), (2.0, 1.0)], escalado=EscaladoASCE7_16(1.0, 0.5, 1.0))


def _portico() -> nervi.Modelo3D:
    m = nervi.Modelo3D()
    a, b = m.agregar_nudo(0, 0, 0), m.agregar_nudo(0, 0, 3)
    c, d = m.agregar_nudo(5, 0, 3), m.agregar_nudo(5, 0, 0)
    for i, j in ((a, b), (b, c), (c, d)):
        m.agregar_barra(i, j, E=2.5e7, G=1e7, A=0.16, Iy=2.1e-3, Iz=2.1e-3, J=3e-3)
    m.apoyar(a)
    m.apoyar(d)
    m.carga_uniforme("D", 1, qz=-20.0, ejes="global")
    m.carga_uniforme("L", 1, qz=-5.0, ejes="global")
    m.masa_nodal(b, 6.0)
    m.masa_nodal(c, 6.0)
    return m


def test_sismo_en_las_combinaciones_y_la_envolvente() -> None:
    m = _portico()
    s = m.modal(n_modos=6).sismo(ESPECTRO)
    combs = {
        "1.2D+1.6L": {"D": 1.2, "L": 1.6},
        "1.2D+L+E": {"D": 1.2, "L": 1.0, "E": 1.0},
        "0.9D+E": {"D": 0.9, "E": 1.0},
    }
    r = m.resolver(
        combinaciones=combs,
        envolvente=True,
        grupos={"sismo": ["1.2D+L+E", "0.9D+E"]},
        sismo={"E": s},
    )
    assert r.combinaciones == [
        "1.2D+1.6L",
        "1.2D+L+E (+E)",
        "1.2D+L+E (-E)",
        "0.9D+E (+E)",
        "0.9D+E (-E)",
    ]
    assert r.factores("1.2D+L+E (-E)") == {"D": 1.2, "L": 1.0, "E": -1.0}
    estatica = r.combinar("x", {"D": 1.2, "L": 1.0})
    for signo, nombre in ((1.0, "1.2D+L+E (+E)"), (-1.0, "1.2D+L+E (-E)")):
        np.testing.assert_allclose(
            r[nombre].reacciones, estatica.reacciones + signo * s.reacciones, rtol=1e-13, atol=1e-9
        )
    # La combinación sin sismo es la de siempre, bit a bit.
    sin = m.resolver(combinaciones={"1.2D+1.6L": combs["1.2D+1.6L"]}, envolvente=True)
    assert np.array_equal(sin["1.2D+1.6L"].desplazamientos, r["1.2D+1.6L"].desplazamientos)
    # La envolvente: el máximo con +E y el mínimo con -E donde el sismo manda.
    env = r.envolvente()
    assert np.all(env["Mz_max"] >= env["Mz_min"])
    viga = r.envolvente(1)
    assert set(viga["My_max_comb"]) | set(viga["My_min_comb"]) <= set(r.combinaciones)
    grupo = r.envolvente_grupo("sismo")
    assert set(np.unique(grupo["Mz_max_comb"])) <= {1, 2, 3, 4}
    with pytest.raises(ValueError, match="segundo orden"):
        m.resolver(combinaciones=combs, segundo_orden=True, sismo={"E": s})
    with pytest.raises(ValueError, match="nombre de un caso"):
        m.resolver(combinaciones=combs, sismo={"D": s})
    otro = _portico()
    otro.agregar_nudo(9, 9, 9)
    with pytest.raises(ValueError, match="no se calculó con este modelo"):
        otro.resolver(combinaciones=combs, sismo={"E": s})
