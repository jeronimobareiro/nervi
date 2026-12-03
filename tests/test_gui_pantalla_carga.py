# SPDX-License-Identifier: GPL-3.0-or-later
"""Pantalla de carga al iniciar (``nervi.gui.pantalla_carga``, Idea 4)."""

import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
pytest.importorskip("PySide6.QtWidgets", exc_type=ImportError)
pytest.importorskip("pytestqt")

from PySide6.QtCore import Qt

from nervi.gui import app, estilo
from nervi.gui import pantalla_carga as pc


def test_triangulo_de_21_isotipos_por_diagonales():
    celdas = pc.posiciones()
    assert len(celdas) == 21 and len(set(celdas)) == 21
    # La fila f lleva 6 - f isotipos.
    for f in range(6):
        assert sum(1 for fila, _ in celdas if fila == f) == 6 - f
    # Aparecen por diagonales desde la esquina superior izquierda.
    diagonales = [f + c for f, c in celdas]
    assert diagonales == sorted(diagonales) and celdas[0] == (0, 0)
    assert pc.completos(0) == 0 and pc.completos(0.4) == 8 and pc.completos(1) == 21


@pytest.mark.parametrize("tema", [estilo.CLARO, estilo.OSCURO])
def test_ventana_sin_marco_y_translucida(qtbot, tema):
    pantalla = pc.PantallaCarga(["Uno", "Dos", "Tres"], tema)
    qtbot.addWidget(pantalla)
    assert pantalla.windowFlags() & Qt.FramelessWindowHint
    assert pantalla.testAttribute(Qt.WA_TranslucentBackground)
    pantalla.show()
    pantalla.paso(1)
    assert pantalla.texto == "Dos" and pantalla.fraccion() == pytest.approx(1 / 3)
    imagen = pantalla.grab().toImage()
    # Fuera de la tarjeta (abajo a la izquierda, sin isotipos) es transparente.
    assert imagen.pixelColor(2, imagen.height() - 2).alpha() == 0
    # El primer isotipo empieza a dibujarse enseguida; los demás, de a uno.
    assert pantalla._inicio[0] is not None
    assert sum(t is not None for t in pantalla._inicio) <= pc.completos(1 / 3)


def test_al_terminar_completa_los_isotipos_y_se_cierra(qtbot):
    pantalla = pc.PantallaCarga(["Uno", "Dos"])
    inicios = pantalla._inicio  # la pantalla se borra al cerrarse
    cerrada = []
    pantalla.destroyed.connect(lambda: cerrada.append(True))
    pantalla.show()
    pantalla.terminar()
    assert pantalla.fraccion() == 1
    qtbot.waitUntil(lambda: bool(cerrada), timeout=5000)
    assert all(t is not None for t in inicios)


def test_pasos_de_carga_del_arranque():
    textos = [t for t, _ in app.PASOS_CARGA]
    assert textos[1] == "Cargando el núcleo de cálculo (nervi_core)…"
    for _texto, cargar in app.PASOS_CARGA:
        cargar()
