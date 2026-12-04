# SPDX-License-Identifier: GPL-3.0-or-later
"""Generación automática en la ventana (Idea 5, Modelo esencial: M14, M15, M16)."""

import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
pytest.importorskip("PySide6.QtWidgets", exc_type=ImportError)
pytest.importorskip("pytestqt")

from PySide6.QtCore import Qt

from nervi.fisico import ModeloFisico
from nervi.gui.generacion import nombres, separaciones
from nervi.gui.sesion import Sesion, documento_ejemplo
from nervi.gui.ventana import Ventana


@pytest.fixture(autouse=True)
def preferencias_aparte(tmp_path, monkeypatch):
    from nervi.gui import ajustes

    monkeypatch.setattr(ajustes, "ARCHIVO", str(tmp_path / "preferencias.ini"))


@pytest.fixture
def ventana(qtbot):
    """Edificio con planta baja y un piso, sin elementos: se trabaja en el Piso 1."""
    mf = ModeloFisico()
    mf.agregar_piso("Planta baja", 0.0)
    p1 = mf.agregar_piso("Piso 1", 3.0)
    s = Sesion(documento_ejemplo())
    s.editar_fisico(mf.a_json(), "Pisos")
    v = Ventana(s)
    v.resize(1400, 900)
    v.show()
    qtbot.waitExposed(v)
    v.elegir_modo("edificio")
    v.edificio.ir_a_piso(p1)
    yield v
    v.sesion.modificado = False
    v.close()
    v.deleteLater()


def _modelo(v):
    return v.edificio.modelo()


def _grilla_y_columnas(v):
    """Grilla 3 x 2 y columnas en los cruces con la ventana emergente y la herramienta
    Columna."""
    d = v.abrir_grilla()
    d.cant_x.setValue(3)
    d.sep_x.setText("6")
    d.cant_y.setValue(2)
    d.sep_y.setText("5")
    d.aceptar.click()
    v.planta.dibujo.elegir("columnas")
    v.planta.dibujo.columnas_en_ventana((-1.0, -1.0), (13.0, 6.0))
    v.planta.dibujo.elegir("seleccionar")


def test_botones_solo_con_icono_en_la_barra(ventana):
    b = ventana.botones_herramienta
    for clave, nombre in (
        ("grilla_ejes", "Grilla de ejes"),
        ("vigas_auto", "Vigas automáticas"),
        ("losas_auto", "Losas automáticas"),
    ):
        assert not b[clave].icon().isNull() and not b[clave].text()
        assert nombre in b[clave].toolTip()


def test_grilla_con_vista_previa_y_un_ctrl_z(ventana, qtbot):
    v = ventana
    d = v.abrir_grilla()
    assert v.planta.dibujo.herramienta == "grilla_ejes"
    d.cant_x.setValue(3)
    d.sep_x.setText("4,5 6")
    d.cant_y.setValue(2)
    d.sep_y.setText("5")
    previos = v.planta.dibujo.ejes_previos
    assert [n for n, _, _ in previos] == ["A", "B", "C", "1", "2"]
    assert previos[2][1] == (10.5, -1.0)
    # Separaciones que no cierran: aviso junto al campo y Aceptar apagado.
    d.sep_x.setText("4,5 6 3")
    assert not d.aceptar.isEnabled() and not d.lbl_error.isHidden()
    assert v.planta.dibujo.ejes_previos == []
    d.sep_x.setText("4,5 6")
    d.aceptar.click()
    assert [e["nombre"] for e in _modelo(v).lista("ejes")] == ["A", "B", "C", "1", "2"]
    assert v.planta.dibujo.herramienta == "seleccionar"
    v.sesion.deshacer()
    assert _modelo(v).lista("ejes") == []


def test_cancelar_la_grilla_no_cambia_nada(ventana):
    v = ventana
    d = v.abrir_grilla()
    d.reject()
    assert _modelo(v).lista("ejes") == [] and v.planta.dibujo.ejes_previos == []
    assert v.planta.dibujo.herramienta == "seleccionar"


def test_vigas_y_losas_automaticas(ventana, qtbot):
    v = ventana
    _grilla_y_columnas(v)
    dib, panel = v.planta.dibujo, v.panel_herramienta
    v.elegir_herramienta("vigas_auto")
    assert v.pila_prop.currentWidget() is panel
    assert len(dib.previa()) == 7
    assert panel.agregar.isVisible() and panel.agregar.text() == "Agregar 7 vigas"
    panel.agregar.click()
    assert len(_modelo(v).lista("vigas")) == 7 and dib.herramienta == "seleccionar"
    v.elegir_herramienta("losas_auto")
    assert panel.agregar.text() == "Agregar 2 losas"
    qtbot.keyClick(v.planta, Qt.Key_Return)
    assert len(_modelo(v).lista("losas")) == 2
    # Un solo Ctrl+Z por generación.
    v.sesion.deshacer()
    assert _modelo(v).lista("losas") == [] and len(_modelo(v).lista("vigas")) == 7
    # Sin nada para agregar, el botón queda apagado y Enter avisa en la barra de estado.
    v.elegir_herramienta("vigas_auto")
    assert dib.previa() == [] and not panel.agregar.isEnabled()
    qtbot.keyClick(v.planta, Qt.Key_Return)
    assert "No hay vigas" in v.statusBar().currentMessage()
    qtbot.keyClick(v.planta, Qt.Key_Escape)
    assert dib.herramienta == "seleccionar"


def test_textos_de_la_grilla():
    assert separaciones("3*4,5 2.5", 5) == [4.5, 4.5, 4.5, 2.5]
    assert separaciones("", 1) == []
    with pytest.raises(ValueError):
        separaciones("4 x", 3)
    assert nombres("", 3) is None
    assert nombres("b", 3) == ["B", "C", "D"]
    assert nombres("7", 2) == ["7", "8"]
    with pytest.raises(ValueError):
        nombres("A1", 2)
