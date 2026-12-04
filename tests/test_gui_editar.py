# SPDX-License-Identifier: GPL-3.0-or-later
"""Elegir por filtro, mover y copiar en la ventana (Idea 5, Modelo esencial: M2, M4, M5)."""

import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
pytest.importorskip("PySide6.QtWidgets", exc_type=ImportError)
pytest.importorskip("pytestqt")

from PySide6.QtWidgets import QPushButton
from test_gui_seleccion import preferencias_aparte, ventana  # noqa: F401


def _boton_filtro(prop) -> QPushButton:
    return prop.boton_filtro


def test_elegir_por_filtro(ventana):  # noqa: F811
    v, ids = ventana, ventana.ids
    _h, h30 = ids["materiales"]
    v.edificio.aplicar(lambda mf: mf.editar("vigas", ids["vigas"][1], material=h30), "x")
    prop = v.prop_edificio
    assert prop.filtro["lista"] == "vigas", prop.filtro
    assert _boton_filtro(prop).text() == "Elegir 2 vigas"
    prop.filtro["material"] = h30
    prop.actualizar()
    boton = _boton_filtro(prop)
    assert boton.text() == "Elegir 1 viga"
    boton.click()
    assert v.edificio.elegidos == [("vigas", ids["vigas"][1])]
    # Columnas de este piso, sin importar el material.
    v.edificio.elegir(None)
    prop.filtro.update(lista="columnas", material=None)
    prop.actualizar()
    _boton_filtro(prop).click()
    assert v.edificio.elegidos == [("columnas", c) for c in ids["cols"]]
    # El filtro sigue a la vista después de elegir varios.
    assert _boton_filtro(prop).text() == "Elegir 3 columnas"


def test_mover_lo_elegido(ventana):  # noqa: F811
    v, ids = ventana, ventana.ids
    elegidos = [("vigas", ids["vigas"][0]), ("losas", ids["losa"])]
    v.edificio.elegir_varios(elegidos)
    antes = v.edificio.modelo().a_json()
    v.elegir_herramienta("mover")
    d = v.planta.dibujo
    assert d.herramienta == "mover" and d.origen == elegidos
    assert v.panel_herramienta.lbl_cuenta.text() == "2 elementos elegidos"
    d.fijar((0.0, 0.0))
    # La vista previa se dibuja sin errores mientras se busca el destino.
    d.cursor = v.planta.transformacion().a_pantalla(0.0, 4.0)
    v.planta.grab()
    d.fijar((0.0, 4.0))
    mf = v.edificio.modelo()
    assert mf.elemento("vigas", ids["vigas"][0])["p1"] == [0.0, 4.0]
    assert mf.elemento("losas", ids["losa"])["contorno"][0] == [0.0, 4.0]
    assert d.herramienta == "seleccionar" and v.edificio.elegidos == elegidos
    v.sesion.deshacer()
    assert v.edificio.modelo().a_json() == antes


def test_copiar_varias_veces(ventana):  # noqa: F811
    v, ids = ventana, ventana.ids
    v.edificio.elegir_varios([("columnas", ids["cols"][0])])
    v.elegir_herramienta("copiar")
    d = v.planta.dibujo
    d.fijar((0.0, 0.0))
    d.fijar((0.0, 4.0))
    d.fijar((0.0, 8.0))
    assert d.herramienta == "copiar"
    puntos = sorted(tuple(c["punto"]) for c in v.edificio.modelo().lista("columnas"))
    assert (0.0, 4.0) in puntos and (0.0, 8.0) in puntos and len(puntos) == 5
    v.sesion.deshacer()
    assert len(v.edificio.modelo().lista("columnas")) == 4


def test_mover_sin_nada_elegido_avisa(ventana, qtbot):  # noqa: F811
    v = ventana
    v.edificio.elegir(None)
    with qtbot.waitSignal(v.edificio.mensaje) as aviso:
        v.elegir_herramienta("mover")
    assert "Elegí primero" in aviso.args[0]
    assert v.planta.dibujo.herramienta == "seleccionar"
