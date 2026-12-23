# SPDX-License-Identifier: GPL-3.0-or-later
"""Cotas de la planta: entre ejes y luces de las vigas (Idea 1, U9)."""

import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
pytest.importorskip("PySide6.QtWidgets", exc_type=ImportError)
pytest.importorskip("pytestqt")

from test_gui_edificio import ventana  # noqa: F401  (edificio de ejemplo)

from nervi.gui import ajustes
from nervi.gui.cotas import familias_ejes, texto_medida
from nervi.gui.etapas import CALCULO, MODELO


@pytest.fixture(autouse=True)
def preferencias_aparte(tmp_path, monkeypatch):
    monkeypatch.setattr(ajustes, "ARCHIVO", str(tmp_path / "preferencias.ini"))


def _eje(nombre, p1, p2):
    return {"nombre": nombre, "p1": p1, "p2": p2}


def test_familias_de_ejes_paralelos():
    ejes = [
        _eje("B", (6.0, -1.0), (6.0, 13.0)),
        _eje("A", (0.0, -1.0), (0.0, 13.0)),
        _eje("C", (13.0, -1.0), (13.0, 13.0)),
        _eje("1", (-1.0, 0.0), (20.0, 0.0)),
        _eje("2", (-1.0, 6.0), (20.0, 6.0)),
    ]
    verticales, horizontales = familias_ejes(ejes)
    assert not verticales.horizontal and horizontales.horizontal
    # La normal de los verticales apunta a -x: A queda al final.
    assert verticales.nombres == ("C", "B", "A")
    assert [round(d, 12) for d in verticales.parciales()] == [7.0, 6.0]
    assert verticales.total() == pytest.approx(13.0, rel=1e-15)
    assert verticales.tramo == (-1.0, 13.0) and verticales.burbuja_al_final
    assert horizontales.parciales() == [pytest.approx(6.0, rel=1e-15)]


def test_ejes_dibujados_al_reves_y_oblicuos():
    # p1 y p2 invertidos: misma familia, la burbuja queda al principio del tramo.
    ejes = [_eje("A", (0.0, 5.0), (0.0, 0.0)), _eje("B", (4.0, 5.0), (4.0, 0.0))]
    (f,) = familias_ejes(ejes)
    assert f.direccion == (0.0, 1.0) and not f.burbuja_al_final
    assert f.parciales() == [pytest.approx(4.0, rel=1e-15)]
    # Dos ejes a 45° separados 3 m en perpendicular.
    r = 2**-0.5
    ejes = [_eje("X", (0.0, 0.0), (10.0, 10.0)), _eje("Y", (3 / r, 0.0), (3 / r + 10, 10.0))]
    (f,) = familias_ejes(ejes)
    assert abs(f.total()) == pytest.approx(3.0, rel=1e-12)


def test_ejes_sueltos_o_repetidos_no_se_acotan():
    assert familias_ejes([_eje("A", (0.0, 0.0), (0.0, 5.0))]) == []
    assert familias_ejes([_eje("A", (0.0, 0.0), (0.0, 0.0))]) == []
    repetidos = [_eje("A", (0.0, 0.0), (0.0, 5.0)), _eje("A'", (0.0, 1.0), (0.0, 7.0))]
    assert familias_ejes(repetidos) == []


def test_texto_medida_con_coma_decimal():
    assert texto_medida(6.0, "m") == "6,00"
    assert texto_medida(612.5, "cm") == "612"  # redondeo al par de Python, como el resto
    assert texto_medida(6000.0, "mm") == "6000"


def test_ver_cotas_desde_el_menu_y_las_preferencias(ventana):  # noqa: F811
    planta = ventana.planta
    assert planta.ver_cotas and ventana.a_cotas.isChecked()
    assert ventana.a_cotas in ventana.menus_riel["ver"].actions()
    ventana.a_cotas.trigger()
    assert not planta.ver_cotas and ajustes.leer("interfaz/cotas") == "no"
    ajustes.guardar("interfaz/cotas", "si")
    ventana._aplicar_experiencia()
    assert planta.ver_cotas and ventana.a_cotas.isChecked()


def test_luces_fuera_de_calculo_y_la_planta_se_pinta(ventana):  # noqa: F811
    planta = ventana.planta
    assert planta.luces_vigas
    planta.grab()  # pinta cotas y luces sin errores
    ventana.ir_a_etapa(CALCULO)
    assert not planta.luces_vigas
    ventana.ir_a_etapa(MODELO)
    assert planta.luces_vigas
    planta.ver_cotas = False
    planta.grab()


def test_boton_de_cotas_en_la_planta(ventana):  # noqa: F811
    boton = ventana.planta.boton_cotas.boton
    assert boton.isChecked()
    boton.click()
    assert not ventana.planta.ver_cotas and not ventana.a_cotas.isChecked()
    assert ajustes.leer("interfaz/cotas") == "no"
    ventana.a_cotas.trigger()
    assert ventana.planta.ver_cotas and boton.isChecked()
