# SPDX-License-Identifier: GPL-3.0-or-later
"""Elegir varios en la ventana y editarlos juntos (Idea 5, Modelo esencial: M1, M3)."""

import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
pytest.importorskip("PySide6.QtWidgets", exc_type=ImportError)
pytest.importorskip("pytestqt")

from PySide6.QtCore import QEvent, QPointF, Qt
from PySide6.QtGui import QMouseEvent
from PySide6.QtWidgets import QComboBox, QFormLayout, QLineEdit
from test_seleccion import _modelo

from nervi.gui import etapas as et
from nervi.gui.edificio import VARIOS
from nervi.gui.sesion import Sesion, documento_ejemplo
from nervi.gui.ventana import Ventana


@pytest.fixture(autouse=True)
def preferencias_aparte(tmp_path, monkeypatch):
    from nervi.gui import ajustes

    monkeypatch.setattr(ajustes, "ARCHIVO", str(tmp_path / "preferencias.ini"))


@pytest.fixture
def ventana(qtbot):
    mf, p1, cols, vigas, losa, materiales = _modelo()
    s = Sesion(documento_ejemplo())
    s.editar_fisico(mf.a_json(), "Modelo")
    v = Ventana(s)
    v.resize(1400, 900)
    v.show()
    qtbot.waitExposed(v)
    v.elegir_modo("edificio")
    v.ir_a_etapa(et.MODELO)
    v.edificio.ir_a_piso(p1)
    v.ids = {"cols": cols, "vigas": vigas, "losa": losa, "materiales": materiales}
    yield v
    v.sesion.modificado = False
    v.close()
    v.deleteLater()


def _px(v, x, y) -> QPointF:
    return v.planta.transformacion().a_pantalla(x, y)


def _arrastrar(v, desde, hasta, mods=Qt.NoModifier):
    """Arrastra con el botón izquierdo de ``desde`` a ``hasta`` (coordenadas del modelo)."""
    planta = v.planta
    a, b = _px(v, *desde), _px(v, *hasta)
    for tipo, pos, botones in (
        (QEvent.MouseButtonPress, a, Qt.LeftButton),
        (QEvent.MouseMove, (a + b) / 2, Qt.LeftButton),
        (QEvent.MouseMove, b, Qt.LeftButton),
        (QEvent.MouseButtonRelease, b, Qt.NoButton),
    ):
        ev = QMouseEvent(tipo, pos, pos, Qt.LeftButton, botones, mods)
        {
            QEvent.MouseButtonPress: planta.mousePressEvent,
            QEvent.MouseMove: planta.mouseMoveEvent,
            QEvent.MouseButtonRelease: planta.mouseReleaseEvent,
        }[tipo](ev)
        if tipo == QEvent.MouseMove and pos == b:
            v.arrastre_en_curso = planta.rectangulo_arrastrado()


def _filas(prop):
    """Filas ``(etiqueta, campo)`` de Propiedades antes de *Elegir por filtro*."""
    filas = []
    for k in range(prop.form.rowCount()):
        etiqueta = prop.form.itemAt(k, QFormLayout.LabelRole)
        if etiqueta is None:
            break  # el título de Elegir por filtro ocupa la fila entera
        filas.append(
            (etiqueta.widget().text(), prop.form.itemAt(k, QFormLayout.FieldRole).widget())
        )
    return filas


def test_ventana_y_cruce_con_el_mouse(ventana):
    v, ids = ventana, ventana.ids
    # De izquierda a derecha: ventana, solo lo que queda entero dentro.
    _arrastrar(v, (-1.0, -1.0), (6.0, 1.0))
    rect, cruce = v.arrastre_en_curso
    assert not cruce and rect.width() > 0
    assert v.edificio.elegidos == [
        ("columnas", ids["cols"][0]),
        ("columnas", ids["cols"][1]),
        ("vigas", ids["vigas"][0]),
    ]
    assert v.planta.rectangulo_arrastrado() is None  # al soltar se borra
    # De derecha a izquierda: cruce; con Shift se suma a lo que había.
    _arrastrar(v, (9.0, 1.0), (8.0, -1.0), Qt.ShiftModifier)
    assert v.arrastre_en_curso[1]
    assert ("vigas", ids["vigas"][1]) in v.edificio.elegidos
    assert len(v.edificio.elegidos) == 4
    # Con Ctrl se quita.
    _arrastrar(v, (-1.0, -1.0), (0.5, 1.0), Qt.ControlModifier)
    assert ("columnas", ids["cols"][0]) not in v.edificio.elegidos
    # Un clic en el vacío deja todo sin elegir.
    v.edificio.elegir(None)
    assert v.edificio.elegidos == [] and v.edificio.eleccion is None


def test_shift_y_ctrl_con_clic(ventana, qtbot):
    v, ids = ventana, ventana.ids
    planta = v.planta
    qtbot.mouseClick(planta, Qt.LeftButton, Qt.NoModifier, _px(v, 2.5, 0.0).toPoint())
    assert v.edificio.elegidos == [("vigas", ids["vigas"][0])]
    qtbot.mouseClick(planta, Qt.LeftButton, Qt.ShiftModifier, _px(v, 7.5, 0.0).toPoint())
    assert v.edificio.elegidos == [("vigas", ids["vigas"][0]), ("vigas", ids["vigas"][1])]
    qtbot.mouseClick(planta, Qt.LeftButton, Qt.ControlModifier, _px(v, 2.5, 0.0).toPoint())
    assert v.edificio.elegidos == [("vigas", ids["vigas"][1])]
    assert v.edificio.eleccion == ("vigas", ids["vigas"][1])


def test_propiedades_de_varios_y_un_ctrl_z(ventana):
    v, ids = ventana, ventana.ids
    h, h30 = ids["materiales"]
    v.edificio.elegir_varios([("vigas", i) for i in ids["vigas"]])
    prop = v.prop_edificio
    assert prop.lbl_tipo.text() == "2 VIGAS ELEGIDAS"
    combos = dict(_filas(prop))
    # Solo lo que comparten: sin coordenadas ni nombre (y los extremos, U5).
    assert set(combos) == {"Sección", "Material", "Art. 1", "Art. 2"}
    material = combos["Material"]
    assert isinstance(material, QComboBox) and material.currentText() == "H-25"
    material.setCurrentText("H-30")
    material.activated.emit(material.currentIndex())
    assert {x["material"] for x in v.edificio.modelo().lista("vigas")} == {h30}
    assert v.edificio.elegidos == [("vigas", i) for i in ids["vigas"]]
    v.sesion.deshacer()
    assert {x["material"] for x in v.edificio.modelo().lista("vigas")} == {h}


def test_varios_con_valores_distintos_dicen_varios(ventana):
    v, ids = ventana, ventana.ids
    _h, h30 = ids["materiales"]
    v.edificio.aplicar(lambda mf: mf.editar("vigas", ids["vigas"][1], material=h30), "x")
    v.edificio.elegir_varios([("vigas", i) for i in ids["vigas"]])
    prop = v.prop_edificio
    campos = [w for _, w in _filas(prop)]
    combo = next(c for c in campos if isinstance(c, QComboBox) and c.currentText() == VARIOS)
    assert combo.itemText(0) == VARIOS
    # Elegir de nuevo «(varios)» no cambia nada.
    antes = v.edificio.modelo().a_json()
    combo.activated.emit(0)
    assert v.edificio.modelo().a_json() == antes


def test_tipos_mezclados_y_supr_borra_todos(ventana, qtbot):
    v, ids = ventana, ventana.ids
    v.edificio.elegir_varios([("vigas", ids["vigas"][0]), ("losas", ids["losa"])])
    prop = v.prop_edificio
    assert prop.lbl_tipo.text() == "2 ELEMENTOS ELEGIDOS"
    assert _filas(prop) == []  # nada que editar juntos
    assert not any(isinstance(w, QLineEdit) for w in prop.findChildren(QLineEdit) if w.isVisible())
    v.planta.setFocus()
    qtbot.keyClick(v.planta, Qt.Key_Delete)
    mf = v.edificio.modelo()
    assert [x["id"] for x in mf.lista("vigas")] == [ids["vigas"][1]] and mf.lista("losas") == []
    assert v.edificio.elegidos == []
    v.sesion.deshacer()
    assert len(v.edificio.modelo().lista("vigas")) == 2


def test_la_tabla_sigue_la_eleccion_y_elige_varias_filas(ventana):
    v, ids = ventana, ventana.ids
    v.mostrar_tabla_edificio("vigas")
    editor = v.tablas_edificio.editores["vigas"]
    v.edificio.elegir_varios([("vigas", i) for i in ids["vigas"]])
    assert len(editor.tabla.selectionModel().selectedRows()) == 2
    # Elegir varias filas en la tabla las elige en la planta.
    v.edificio.elegir(None)
    editor.tabla.selectAll()
    assert sorted(v.edificio.elegidos) == sorted(("vigas", i) for i in ids["vigas"])
