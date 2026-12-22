# SPDX-License-Identifier: GPL-3.0-or-later
"""Edificio de ejemplo que se abre desde la pantalla de inicio (22/12/2026).

Hormigón armado, planta baja y cuatro pisos de 3 m; ejes A a D en X (6, 5 y 6 m) y 1 a
3 en Y (5 m), columnas de 40 x 40, vigas de 25 x 50 y losas macizas de 14 cm. El
pórtico simple está en :func:`nervi.proyecto.documento_ejemplo`.

>>> mf = edificio()
>>> [len(mf.lista(x)) for x in ("pisos", "columnas", "vigas", "losas")]
[5, 48, 68, 24]
"""

from __future__ import annotations

from itertools import pairwise

from . import formato
from .fisico import ModeloFisico

#: Coordenadas de los ejes, en m.
XS = (0.0, 6.0, 11.0, 17.0)
YS = (0.0, 5.0, 10.0)
ALTURA_PISO = 3.0
N_PISOS = 4
#: Cuánto sale cada eje de la planta, en m.
VOLADO_EJE = 1.0


def edificio() -> ModeloFisico:
    """El modelo físico del edificio de 4 pisos."""
    mf = ModeloFisico("m")
    pisos = [mf.agregar_piso("Planta baja", 0.0)]
    for k in range(1, N_PISOS + 1):
        azotea = k == N_PISOS
        pisos.append(
            mf.agregar_piso(
                "Azotea" if azotea else f"Piso {k}",
                k * ALTURA_PISO,
                permanente=1.5,
                sobrecarga=1.0 if azotea else 2.0,
            )
        )
    for nombre, x in zip("ABCD", XS, strict=True):
        mf.agregar_eje(nombre, (x, YS[0] - VOLADO_EJE), (x, YS[-1] + VOLADO_EJE))
    for nombre, y in zip("123", YS, strict=True):
        mf.agregar_eje(nombre, (XS[0] - VOLADO_EJE, y), (XS[-1] + VOLADO_EJE, y))

    h25 = mf.agregar_material("H-25", "hormigon", fc=25.0)
    columna = mf.agregar_seccion("C 40x40", "rectangular", b=400.0, h=400.0)
    viga = mf.agregar_seccion("V 25x50", "rectangular", b=250.0, h=500.0)

    puntos = [(x, y) for y in YS for x in XS]
    tramos = [((a, y), (b, y)) for y in YS for a, b in pairwise(XS)]
    tramos += [((x, a), (x, b)) for x in XS for a, b in pairwise(YS)]
    for k, (abajo, arriba) in enumerate(pairwise(pisos), start=1):
        for j, punto in enumerate(puntos, start=1):
            mf.agregar_columna(punto, abajo, arriba, columna, h25, nombre=f"C{k}{j:02d}")
        for j, (p1, p2) in enumerate(tramos, start=1):
            mf.agregar_viga(arriba, p1, p2, viga, h25, nombre=f"V{k}{j:02d}")
        panos = [(x, y) for y in pairwise(YS) for x in pairwise(XS)]
        for j, ((x1, x2), (y1, y2)) in enumerate(panos, start=1):
            contorno = [(x1, y1), (x2, y1), (x2, y2), (x1, y2)]
            mf.agregar_losa(arriba, contorno, 140.0, h25, nombre=f"L{k}{j:02d}")
    return mf


def documento_edificio() -> formato.Documento:
    """Un proyecto nuevo con el edificio de 4 pisos."""
    doc = formato.Documento.nuevo("edificio")
    doc.fisico = edificio().a_json()
    return doc
