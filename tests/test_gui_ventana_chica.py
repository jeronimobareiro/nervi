# SPDX-License-Identifier: GPL-3.0-or-later
"""Error E1: la ventana tiene que entrar en media pantalla sin recortarse.

En Windows, una distribución de Snap o una pantalla con escala de 125 a 150 % puede
darle a la ventana menos lugar que su tamaño mínimo, y la ventana quedaba recortada
(sin el botón de cerrar ni la parte de abajo). El mínimo tiene que ser chico en todas
las etapas y en los dos modos (pórtico y edificio)."""

import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
pytest.importorskip("PySide6.QtWidgets", exc_type=ImportError)
pytest.importorskip("pytestqt")

from nervi.gui import ajustes
from nervi.gui.etapas import ETAPAS, MODELO
from nervi.gui.sesion import Sesion, documento_ejemplo
from nervi.gui.ventana import Ventana

#: Media pantalla de 1280 px (1920 px con escala de 150 %) y el alto útil de una
#: pantalla de 1366 x 768 con escala de 125 % (sin la barra de tareas).
ANCHO_MAXIMO, ALTO_MAXIMO = 640, 580


@pytest.fixture(autouse=True)
def preferencias_aparte(tmp_path, monkeypatch):
    monkeypatch.setattr(ajustes, "ARCHIVO", str(tmp_path / "preferencias.ini"))


def _ventana(qtbot) -> Ventana:
    v = Ventana(Sesion(documento_ejemplo()))
    qtbot.addWidget(v)
    v.resize(1400, 900)
    v.show()
    qtbot.waitExposed(v)
    return v


def _cerrar(v: Ventana) -> None:
    v.sesion.modificado = False
    v.close()


def _achicar(qtbot, v: Ventana) -> None:
    # Varias pasadas: al quedar angosta, la fila superior se compacta y baja el mínimo.
    for _ in range(3):
        v.resize(400, 300)
        qtbot.wait(10)


@pytest.mark.parametrize("modo", ["calculo", "edificio"])
def test_minimo_entra_en_media_pantalla(qtbot, modo):
    v = _ventana(qtbot)
    if v.modo != modo:
        v.elegir_modo(modo)
    for n in range(len(ETAPAS)):
        if not v.botones_etapa[n].isEnabled():
            continue
        v.ir_a_etapa(n)
        _achicar(qtbot, v)
        assert v.width() <= ANCHO_MAXIMO + 10, (ETAPAS[n], v.size())  # 10: bordes en Linux
        assert v.height() <= ALTO_MAXIMO + 10, (ETAPAS[n], v.size())
        # Los botones de la ventana quedan adentro.
        c = v.botones_ventana.b_cerrar
        assert c.mapTo(v, c.rect().topRight()).x() < v.width()
        v.resize(1400, 900)
        qtbot.wait(10)
    _cerrar(v)


def test_nombre_de_la_etapa_segun_el_ancho(qtbot):
    v = _ventana(qtbot)
    b = v.botones_etapa[MODELO]
    assert "Modelo" in b.text()
    _achicar(qtbot, v)
    assert "Modelo" not in b.text()
    assert b.toolTip().startswith("Modelo")  # el nombre queda en la ayuda emergente
    v.resize(1400, 900)
    qtbot.wait(10)
    assert "Modelo" in b.text()
    _cerrar(v)


def test_paneles_sin_desplazamiento_en_tamano_normal(qtbot):
    """Con la ventana de tamaño normal, los paneles se ven como siempre: sin barras."""
    v = _ventana(qtbot)
    for clave, panel in v.paneles.items():
        if panel.isVisible():
            area = panel.widget()
            assert not area.verticalScrollBar().isVisible(), clave
            assert not area.horizontalScrollBar().isVisible(), clave
    _cerrar(v)
