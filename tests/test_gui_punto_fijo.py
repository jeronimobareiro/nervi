# SPDX-License-Identifier: GPL-3.0-or-later
"""Punto fijo de las columnas en la ventana (#144): herramienta Columna con
*Automático* y Espacio, Propiedades, tiradores en la planta y ventana Columna
(pytest-qt, sin pantalla)."""

import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
pytest.importorskip("PySide6.QtWidgets", exc_type=ImportError)
pytest.importorskip("pytestqt")

from PySide6.QtCore import Qt
from test_gui_columna import _columna, _edificio, _pisos

from nervi.gui.columna import DialogoColumna
from nervi.gui.sesion import Sesion, documento_ejemplo
from nervi.gui.ventana import Ventana


@pytest.fixture(autouse=True)
def preferencias_aparte(tmp_path, monkeypatch):
    from nervi.gui import ajustes

    monkeypatch.setattr(ajustes, "ARCHIVO", str(tmp_path / "preferencias.ini"))


@pytest.fixture
def ventana(qtbot):
    mf = _edificio()
    # Sin las columnas de Piso 2 a Piso 3, para dibujarlas.
    for c in [c for c in mf.lista("columnas") if c["hasta"] == 4]:
        mf.quitar("columnas", c["id"])
    s = Sesion(documento_ejemplo())
    s.editar_fisico(mf.a_json(), "Edificio de ejemplo")
    v = Ventana(s)
    v.show()
    qtbot.waitExposed(v)
    v.elegir_modo("edificio")
    yield v
    v.sesion.modificado = False
    v.close()
    v.deleteLater()


def _ir_al_piso(v, nombre):
    v.edificio.ir_a_piso(_pisos(v)[nombre])


def test_herramienta_columna_automatico_y_espacio(ventana, qtbot):
    v = ventana
    p = _pisos(v)
    _ir_al_piso(v, "Piso 3")
    dib = v.planta.dibujo
    v.elegir_herramienta("columnas")
    panel = v.panel_herramienta
    assert not panel.fijo.isHidden() and panel.fijo.currentText() == "Automático"
    # Automático: esquina exterior, cara exterior y, con el edificio de 2 ejes en Y,
    # la de (6, 0) va por la cara Y-.
    dib.fijar((0.0, 0.0))
    dib.fijar((6.0, 5.0))
    mf = v.edificio.modelo()
    nuevas = {
        tuple(c["punto"]): c.get("fijo") for c in mf.lista("columnas") if c["hasta"] == p["Piso 3"]
    }
    assert nuevas == {(0.0, 0.0): "x-y-", (6.0, 5.0): "y+"}
    # Espacio pasa al centro, y el panel lo muestra.
    v.planta.setFocus()
    qtbot.keyClick(v.planta, Qt.Key_Space)
    assert dib.opciones.fijo == "centro" and panel.fijo.currentData() == "centro"
    dib.fijar((12.0, 0.0))
    c = next(
        c
        for c in v.edificio.modelo().lista("columnas")
        if c["punto"] == [12.0, 0.0] and c["hasta"] == p["Piso 3"]
    )
    assert "fijo" not in c
    v.planta.grab()  # la columna nueva punteada se dibuja sin errores


def test_propiedades_y_tiradores_cambian_el_punto_fijo(ventana, qtbot):
    v = ventana
    p = _pisos(v)
    id = _columna(v, "CA1", p["Piso 1"])
    _ir_al_piso(v, "Piso 1")
    v.edificio.elegir("columnas", id)
    # Nueve tiradores sobre la sección de 40x40 centrada en (0, 0).
    tiradores = dict(v.planta.tiradores())
    assert len(tiradores) == 9
    t = v.planta.transformacion()
    q = t.a_modelo(tiradores["x-y-"])
    assert q[0] == pytest.approx(-0.2) and q[1] == pytest.approx(-0.2)
    v.planta.grab()
    # Clic en el tirador de la esquina -x -y: pasa a ser el punto fijo, en un Ctrl+Z.
    qtbot.mouseClick(v.planta, Qt.LeftButton, pos=tiradores["x-y-"].toPoint())
    c = v.edificio.modelo().elemento("columnas", id)
    assert c["fijo"] == "x-y-" and c["punto"] == [0.0, 0.0]
    assert v.edificio.modelo().centro_columna(id) == (0.2, 0.2)
    assert v.edificio.eleccion == ("columnas", id)
    # Propiedades muestra el punto fijo y lo cambia.
    pr = v.prop_edificio
    combos = [
        pr.form.itemAt(k, pr.form.ItemRole.FieldRole).widget()
        for k in range(pr.form.rowCount())
        if pr.form.itemAt(k, pr.form.ItemRole.LabelRole) is not None
        and pr.form.itemAt(k, pr.form.ItemRole.LabelRole).widget().text() == "Punto fijo"
    ]
    assert len(combos) == 1 and combos[0].currentData() == "x-y-"
    combos[0].activated.emit(combos[0].findData("y+"))
    assert v.edificio.modelo().elemento("columnas", id)["fijo"] == "y+"
    v.deshacer()
    v.deshacer()
    assert "fijo" not in v.edificio.modelo().elemento("columnas", id)


def test_ventana_columna_punto_fijo_y_alinear(ventana, qtbot):
    v = ventana
    p = _pisos(v)
    id = _columna(v, "CA1", p["Piso 1"])
    d = DialogoColumna(v.edificio, id, v)
    qtbot.addWidget(d)
    assert d.alinear.isHidden()
    d.hasta.setCurrentIndex(d.hasta.findData(p["Piso 2"]))
    d._llenar()
    assert not d.alinear.isHidden()
    d.tabla.selectRow(0)
    d.ancho_x.setValue(30.0)
    d.ancho_y.setValue(30.0)
    # Clic en la esquina de abajo a la izquierda del selector: X- Y-.
    sel = d.selector_fijo
    esquina = sel._puntos()["x-y-"].toPoint()
    qtbot.mouseClick(sel, Qt.LeftButton, pos=esquina)
    assert d.lbl_fijo.text() == "Esquina X\N{MINUS SIGN} Y\N{MINUS SIGN}"
    d.alinear.setCurrentIndex(d.alinear.findData("eje"))
    d.grab()
    d.aplicar()
    mf = v.edificio.modelo()
    c = mf.elemento("columnas", id)
    assert c["fijo"] == "x-y-" and c["alinear"] == "eje" and c["punto"] == [0.0, 0.0]
    assert mf.centro_columna(id, p["Piso 2"]) == (0.2, 0.2)
