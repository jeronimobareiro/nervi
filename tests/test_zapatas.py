# SPDX-License-Identifier: GPL-3.0-or-later
"""Zapatas aisladas desde Python (``nervi.design.zapatas``).

Los ejemplos publicados (INTI-CIRSOC 7.I y el ejemplo de zapata aislada del ACI)
se verifican en ``crates/nervi-core/tests/zapatas.rs``; acá se comprueba que la API
de Python llega a los mismos números que la estática cerrada, que elige la norma
por los materiales y sus errores.
"""

from __future__ import annotations

import doctest
import math
import warnings

import pytest

from nervi.design import ModuloExperimentalWarning, aci318, cirsoc201, zapatas


@pytest.fixture(autouse=True)
def _sin_avisos() -> None:
    warnings.simplefilter("ignore", ModuloExperimentalWarning)


SUELO = zapatas.Suelo(q_adm=200.0, q_sobre=18.0)


def test_doctest() -> None:
    r = doctest.testmod(zapatas)
    assert r.failed == 0


def test_carga_centrada_con_estatica_cerrada() -> None:
    z = zapatas.Zapata(bx=2.5, by=2.5, h=0.6, cx=0.4, cy=0.4)
    r = zapatas.disenar(
        z, aci318.Materiales(fc=25.0), SUELO, [(0, 0, 900.0, 0, 0)], [(0, 0, 1250.0, 0, 0)]
    )
    assert r.norma == "ACI 318-19"
    (s,) = r.suelo
    w = (24.0 * 0.6 + 18.0) * 2.5 * 2.5
    assert math.isclose(s.q_max, (900.0 + w) / 6.25, rel_tol=1e-14)
    assert s.fraccion == 1.0
    ax = r.armadura_x
    assert ax is not None
    qu = 1250.0 / 6.25
    assert math.isclose(ax.mu, qu * 2.5 * 1.05**2 / 2.0, rel_tol=1e-13)
    assert ax.phi_mn >= ax.mu
    assert ax.anclaje.tipo in ("recto", "gancho")
    assert r.punzonado is not None and r.punzonado.alfa_s == 40.0


def test_la_norma_sale_de_los_materiales() -> None:
    z = zapatas.Zapata(bx=2.4, by=2.4, h=0.5, cx=0.4, cy=0.4)
    serv, may = [(0, 0, 900.0, 0, 0)], [(0, 0, 1250.0, 0, 0)]
    # Un solo diámetro, para que la altura útil sea la misma.
    d = (16.0,)
    ra = zapatas.disenar(z, aci318.Materiales(fc=25.0), SUELO, serv, may, diametros=d)
    rc = zapatas.disenar(z, cirsoc201.Materiales(fc=25.0), SUELO, serv, may, diametros=d)
    assert rc.norma == "CIRSOC 201-2005"
    assert ra.suelo == rc.suelo
    assert ra.punzonado is not None and rc.punzonado is not None
    # Mismo corte que atraviesa el perímetro, otra resistencia.
    assert ra.punzonado.vu == rc.punzonado.vu
    assert ra.punzonado.phi_vc != rc.punzonado.phi_vc


def test_despegue_y_fallas() -> None:
    z = zapatas.Zapata(bx=2.0, by=2.0, h=0.5, cx=0.4, cy=0.4)
    # Mucho momento: la base se despega y la tensión supera la admisible.
    r = zapatas.disenar(
        z, aci318.Materiales(fc=25.0), SUELO, [(0, 0, 500.0, 0, -300.0)], [(0, 0, 700.0, 0, -420.0)]
    )
    (s,) = r.suelo
    assert s.fraccion < 1.0 and s.q_min == 0.0
    assert not r.cumple
    assert any(f.tipo == "suelo" for f in r.fallas)
    # La resultante fuera de la base: vuelca.
    r = zapatas.disenar(
        z, aci318.Materiales(fc=25.0), SUELO, [(0, 0, 100.0, 0, -500.0)], [(0, 0, 100.0, 0, -500.0)]
    )
    tipos = {f.tipo for f in r.fallas}
    assert {"contacto_servicio", "contacto_mayorada"} <= tipos


def test_dimensionar_base_rectangular() -> None:
    r = zapatas.dimensionar(
        0.5,
        0.3,
        cirsoc201.Materiales(fc=25.0),
        SUELO,
        [(0, 0, 900.0, 0, 0)],
        [(0, 0, 1250.0, 0, 0)],
        relacion=0.8,
    )
    assert r.cumple
    z = r.zapata
    assert math.isclose(z.by, math.ceil(z.bx * 0.8 / 0.05 - 1e-9) * 0.05, abs_tol=1e-12)
    # Lado corto sobre Y: las barras paralelas a Y llevan la banda central.
    assert r.armadura_y is not None and r.armadura_y.banda is not None
    assert r.armadura_x is not None and r.armadura_x.inferior


def test_errores() -> None:
    with pytest.raises(ValueError, match="columna"):
        zapatas.disenar(
            zapatas.Zapata(bx=1.0, by=1.0, h=0.5, cx=0.4, cy=0.4, x_col=0.5),
            aci318.Materiales(fc=25.0),
            SUELO,
            [(0, 0, 100.0, 0, 0)],
            [(0, 0, 100.0, 0, 0)],
        )
    with pytest.raises(ValueError, match="norma"):
        zapatas.disenar(
            zapatas.Zapata(bx=1.0, by=1.0, h=0.5, cx=0.4, cy=0.4),
            _MaterialesRaros(fc=25.0),
            SUELO,
            [(0, 0, 100.0, 0, 0)],
            [(0, 0, 100.0, 0, 0)],
        )


class _MaterialesRaros(aci318.Materiales):
    NORMA = "NORMA INEXISTENTE"
