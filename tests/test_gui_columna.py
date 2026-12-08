# SPDX-License-Identifier: GPL-3.0-or-later
"""Ventana *Columna* (Idea 6, parte hormigón, tarea U4): tramos con su sección,
vínculo en la base y datos para el diseño, en un solo Ctrl+Z (pytest-qt, sin
pantalla)."""

import importlib.util
import os
from pathlib import Path

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
pytest.importorskip("PySide6.QtWidgets", exc_type=ImportError)
pytest.importorskip("pytestqt")

from PySide6.QtCore import Qt

from nervi.gui import columna, etapas
from nervi.gui.columna import DatosColumna, DialogoColumna
from nervi.gui.sesion import Sesion, documento_ejemplo
from nervi.gui.ventana import Ventana

RAIZ = Path(__file__).resolve().parents[1]


def _edificio():
    spec = importlib.util.spec_from_file_location(
        "edificio_fisico", RAIZ / "examples" / "edificio_fisico.py"
    )
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod.armar()


@pytest.fixture(autouse=True)
def preferencias_aparte(tmp_path, monkeypatch):
    from nervi.gui import ajustes

    monkeypatch.setattr(ajustes, "ARCHIVO", str(tmp_path / "preferencias.ini"))


@pytest.fixture
def ventana(qtbot):
    s = Sesion(documento_ejemplo())
    s.editar_fisico(_edificio().a_json(), "Edificio de ejemplo")
    v = Ventana(s)
    v.show()
    qtbot.waitExposed(v)
    v.elegir_modo("edificio")
    yield v
    v.sesion.modificado = False
    v.close()
    v.deleteLater()


def _pisos(v):
    return {p["nombre"]: p["id"] for p in v.edificio.modelo().lista("pisos")}


def _columna(v, nombre, piso):
    mf = v.edificio.modelo()
    return next(
        c["id"] for c in mf.lista("columnas") if c["nombre"] == nombre and c["hasta"] == piso
    )


def test_una_columna_de_tres_plantas_con_dos_secciones(ventana, qtbot):
    v = ventana
    p = _pisos(v)
    id = _columna(v, "CA1", p["Piso 1"])
    d = DialogoColumna(v.edificio, id, v)
    qtbot.addWidget(d)
    # Hasta Piso 3: tres entrepisos, de arriba hacia abajo en la tabla.
    d.hasta.setCurrentIndex(d.hasta.findData(p["Piso 3"]))
    assert d.tabla.rowCount() == 3
    assert d.datos.entrepisos() == [p["Piso 1"], p["Piso 2"], p["Piso 3"]]
    # El tramo de arriba pasa a 30 x 30.
    d.tabla.selectRow(0)
    d.ancho_x.setValue(30.0)
    d.ancho_y.setValue(30.0)
    assert "30 \u00d7 30" in d.tabla.item(0, 1).text()
    # Articulada en la base, pandeo y recubrimiento propios.
    d.vinculos["articulado"].click()
    d.pandeo[0].setText("1.5")
    d.recubrimiento.setText("30")
    assert d.aceptar.isEnabled()
    d.aplicar()
    assert d.result() == d.DialogCode.Accepted
    mf = v.edificio.modelo()
    c = mf.elemento("columnas", id)
    assert c["desde"] == p["Planta baja"] and c["hasta"] == p["Piso 3"]
    assert c["apoyo"] == "articulado" and c["pandeo"] == [1.5, 1.0]
    assert c["recubrimiento"] == 30.0
    secciones = {s["id"]: s for s in mf.lista("secciones")}
    tramos = mf.tramos_columna(id)
    assert [(secciones[t["seccion"]]["b"], t["desde"]) for t in tramos] == [
        (400.0, p["Planta baja"]),
        (300.0, p["Piso 2"]),
    ]
    assert c["tramos"] == [{"piso": p["Piso 2"], "seccion": tramos[1]["seccion"]}]
    # Un solo Ctrl+Z deshace la columna entera, con la sección nueva.
    assert v.deshacer()
    mf = v.edificio.modelo()
    assert mf.elemento("columnas", id)["hasta"] == p["Piso 1"]
    assert "30x30" not in {s["nombre"] for s in mf.lista("secciones")}


def test_cancelar_no_cambia_nada(ventana, qtbot):
    v = ventana
    antes = v.sesion.fisico
    id = _columna(v, "CB2", _pisos(v)["Piso 1"])
    d = DialogoColumna(v.edificio, id, v)
    qtbot.addWidget(d)
    d.vinculos["elastico"].click()
    assert d.resortes_caja.isVisibleTo(d)
    d.reject()
    assert v.sesion.fisico == antes


def test_elastica_lleva_resortes_y_un_dato_invalido_no_deja_aceptar(ventana, qtbot):
    v = ventana
    id = _columna(v, "CB2", _pisos(v)["Piso 1"])
    d = DialogoColumna(v.edificio, id, v)
    qtbot.addWidget(d)
    d.recubrimiento.setText("abc")
    assert not d.aceptar.isEnabled() and d.lbl_error.isVisibleTo(d)
    d.recubrimiento.setText("")
    assert d.aceptar.isEnabled()
    d.vinculos["elastico"].click()
    for s, k in zip(d.resortes, (1e5, 1e5, 4e5, 2e4, 2e4, 1e4), strict=True):
        s.setValue(k)
    d.aplicar()
    c = v.edificio.modelo().elemento("columnas", id)
    assert c["apoyo"] == "elastico" and c["resortes"] == [1e5, 1e5, 4e5, 2e4, 2e4, 1e4]
    assert "recubrimiento" not in c


def test_el_vinculo_solo_vale_en_la_base(ventana, qtbot):
    v = ventana
    id = _columna(v, "CA1", _pisos(v)["Piso 2"])
    d = DialogoColumna(v.edificio, id, v)
    qtbot.addWidget(d)
    assert not d.vinculos["empotrado"].isEnabled()
    assert d.lbl_vinculo.isVisibleTo(d)


def test_igual_en_todos_y_circular(ventana, qtbot):
    v = ventana
    p = _pisos(v)
    id = _columna(v, "CA1", p["Piso 1"])
    d = DialogoColumna(v.edificio, id, v)
    qtbot.addWidget(d)
    d.hasta.setCurrentIndex(d.hasta.findData(p["Piso 2"]))
    d.tabla.selectRow(1)
    d.formas["circular"].click()
    d.ancho_x.setValue(45.0)
    assert not d.ancho_y.isVisibleTo(d)
    d.igual.click()
    assert all(f == {"forma": "circular", "x": 450.0, "y": 450.0} for f in d.datos.formas.values())
    d.aplicar()
    mf = v.edificio.modelo()
    c = mf.elemento("columnas", id)
    assert "tramos" not in c
    assert mf.elemento("secciones", c["seccion"]) == {
        "id": c["seccion"],
        "nombre": "Ø45",
        "forma": "circular",
        "d": 450.0,
    }


def test_copiar_de_otra_columna(ventana, qtbot):
    v = ventana
    p = _pisos(v)
    otra = _columna(v, "CC2", p["Piso 1"])
    v.edificio.aplicar(
        lambda mf: mf.editar("columnas", otra, pandeo=[2.0, 2.0], angulo=30.0), "datos"
    )
    id = _columna(v, "CA1", p["Piso 1"])
    d = DialogoColumna(v.edificio, id, v)
    qtbot.addWidget(d)
    d.copiar_de(otra)
    assert d.pandeo[0].text() == "2" and d.angulo.value() == 30.0
    d.aplicar()
    c = v.edificio.modelo().elemento("columnas", id)
    assert c["pandeo"] == [2.0, 2.0] and c["angulo"] == 30.0


def test_doble_clic_abre_la_ventana_solo_en_modelo(ventana, qtbot, monkeypatch):
    v = ventana
    abiertas = []
    monkeypatch.setattr(columna, "abrir", lambda estado, id, parent=None: abiertas.append(id))
    t = v.planta.transformacion()
    punto = t.a_pantalla(6.0, 5.0).toPoint()
    qtbot.mouseDClick(v.planta, Qt.LeftButton, pos=punto)
    assert len(abiertas) == 1
    assert v.edificio.modelo().elemento("columnas", abiertas[0])["punto"] == [6.0, 5.0]
    v.ir_a_etapa(etapas.CALCULO)
    assert v.planta.emergentes == ()
    qtbot.mouseDClick(v.planta, Qt.LeftButton, pos=punto)
    assert len(abiertas) == 1


def test_propiedades_muestra_los_tramos_y_el_boton(ventana, qtbot):
    v = ventana
    p = _pisos(v)
    id = _columna(v, "CA1", p["Piso 1"])
    d = DialogoColumna(v.edificio, id, v)
    qtbot.addWidget(d)
    d.hasta.setCurrentIndex(d.hasta.findData(p["Piso 2"]))
    d.tabla.selectRow(0)
    d.ancho_x.setValue(30.0)
    d.ancho_y.setValue(30.0)
    d.aplicar()
    v.edificio.elegir("columnas", id)
    pr = v.prop_edificio
    textos = [
        pr.form.itemAt(k, pr.form.ItemRole.FieldRole).widget()
        for k in range(pr.form.rowCount())
        if pr.form.itemAt(k, pr.form.ItemRole.FieldRole) is not None
    ]
    etiquetas = [w.text() for w in textos if hasattr(w, "text")]
    assert any("→" in t and "30x30" in t for t in etiquetas)
    botones = [
        pr.form.itemAt(k, pr.form.ItemRole.SpanningRole).widget()
        for k in range(pr.form.rowCount())
        if pr.form.itemAt(k, pr.form.ItemRole.SpanningRole) is not None
    ]
    assert any(b.text() == "Columna completa…" for b in botones)


def test_datos_columna_sin_qt():
    mf = _edificio()
    pisos = {q["nombre"]: q["id"] for q in mf.lista("pisos")}
    id = next(c["id"] for c in mf.lista("columnas") if c["hasta"] == pisos["Piso 1"])
    d = DatosColumna(mf, id)
    d.poner_plantas(pisos["Planta baja"], pisos["Piso 3"])
    assert len(d.formas) == 3
    with pytest.raises(ValueError):
        d.poner_plantas(pisos["Piso 2"], pisos["Piso 1"])
    d.escribir(mf)
    c = mf.elemento("columnas", id)
    assert c["hasta"] == pisos["Piso 3"] and "tramos" not in c and "apoyo" not in c
