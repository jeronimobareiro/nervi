# SPDX-License-Identifier: GPL-3.0-or-later
"""Edición de los casos Lr, S, W y H del edificio en la etapa Cargas (issue #150):
tablas, Propiedades con el artículo de la norma de cargas, selector de caso y dibujo
del viento y del empuje en la planta (pytest-qt, sin pantalla)."""

import importlib.util
import os
from pathlib import Path

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
pytest.importorskip("PySide6.QtWidgets", exc_type=ImportError)
pytest.importorskip("pytestqt")

from PySide6.QtWidgets import QComboBox, QLabel, QLineEdit

from nervi import normas
from nervi.gui import edificio, etapas
from nervi.gui.edificio import (
    DiagramaEmpuje,
    TablaFisico,
    casos_vista,
    empuje_con_presion,
    empuje_del_lado,
    lado_suelo,
)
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
    piso1 = next(p["id"] for p in v.edificio.modelo().lista("pisos") if p["nombre"] == "Piso 1")
    v.edificio.ir_a_piso(piso1)
    yield v
    v.sesion.modificado = False
    v.close()
    v.deleteLater()


def _campos(form) -> dict:
    campos: dict = {}
    for k in range(form.count()):
        w = form.itemAt(k).widget()
        if w is None:
            continue
        for e in [w, *w.findChildren(QLineEdit)]:
            if isinstance(e, QLineEdit):
                campos.setdefault(e.property("clave"), []).append(e)
    return campos


def _widgets(form, tipo) -> list:
    hallados = []
    for k in range(form.count()):
        w = form.itemAt(k).widget()
        if w is None:
            continue
        hallados += [e for e in [w, *w.findChildren(tipo)] if isinstance(e, tipo)]
    return hallados


def _col(lista: str, titulo: str) -> int:
    return next(k for k, c in enumerate(edificio.COLUMNAS[lista]) if c.titulo == titulo)


def _muro(v) -> int:
    return v.edificio.modelo().lista("muros")[0]["id"]


# --- Lo que cita la norma -----------------------------------------------------------------


def test_cada_caso_cita_su_articulo_de_la_norma_de_cargas():
    cita = {t: normas.cita_caso("ASCE 7-16", t) for t in ("D", "L", "Lr", "S", "W", "H")}
    assert cita == {
        "D": "§3.1",
        "L": "§4.3",
        "Lr": "§4.8",
        "S": "§7.3",
        "W": "Cap. 26 y 27",
        "H": "§3.2",
    }
    assert normas.cita_caso("ASCE 7-16", "combinaciones") == "§2.3.1"
    assert normas.cita_caso("ASCE 7-16", "E") == "§12.4.2"
    with pytest.raises(ValueError):
        normas.cita_caso("NB 1225", "D")


def test_cada_columna_de_carga_tiene_su_simbolo():
    for lista in ("pisos", "losas", "muros"):
        for col in edificio.COLUMNAS[lista]:
            if col.clave in etapas.COLUMNAS_CARGA and col.tipo not in ("lado", "destino"):
                simbolo, _, tipo, _ = edificio.campo_carga(col)
                assert col.titulo.startswith(simbolo) and tipo in edificio.NOMBRE_TIPO


# --- Empuje: presión sin signo y lado del suelo -------------------------------------------


def test_empuje_con_lado_del_suelo():
    # Positivo empuja a la izquierda de p1 -> p2: el suelo está a la derecha.
    assert lado_suelo([5.0, 30.0]) == "Derecha"
    assert lado_suelo([-5.0, -30.0]) == "Izquierda"
    assert lado_suelo([-5.0, 30.0]) == "Mixto"
    assert empuje_con_presion(None, 1, 30.0) == [0.0, 30.0]
    assert empuje_con_presion([-5.0, -30.0], 0, 8.0) == [-8.0, -30.0]
    assert empuje_con_presion([0.0, -30.0], 0, 8.0) == [-8.0, -30.0]
    assert empuje_con_presion([0.0, 30.0], 1, None) is None
    assert empuje_del_lado([5.0, 30.0], "Izquierda") == [-5.0, -30.0]
    with pytest.raises(ValueError):
        empuje_con_presion([5.0, 30.0], 0, -1.0)
    with pytest.raises(ValueError):
        empuje_del_lado(None, "Izquierda")


def test_tabla_de_muros_edita_el_empuje_y_se_deshace(ventana):
    v = ventana
    t = TablaFisico(v.edificio, "muros")
    muro = _muro(v)
    cabeza, base = _col("muros", "H cabeza [kN/m²]"), _col("muros", "H base [kN/m²]")
    lado = _col("muros", "Lado del suelo")
    assert t.data(t.index(0, lado)) == ""
    assert t.setData(t.index(0, base), "30")
    assert t.setData(t.index(0, cabeza), "5")
    assert v.edificio.modelo().elemento("muros", muro)["empuje"] == [5.0, 30.0]
    assert t.data(t.index(0, lado)) == "Derecha"
    assert t.setData(t.index(0, lado), "Izquierda")
    assert v.edificio.modelo().elemento("muros", muro)["empuje"] == [-5.0, -30.0]
    assert t.data(t.index(0, cabeza)) == "5"  # sin signo: el lado va aparte
    assert not t.setData(t.index(0, cabeza), "-5")  # el signo no se escribe
    assert t.setData(t.index(0, base), "40")
    assert v.edificio.modelo().elemento("muros", muro)["empuje"] == [-5.0, -40.0]
    v.sesion.deshacer()
    v.sesion.deshacer()
    assert v.edificio.modelo().elemento("muros", muro)["empuje"] == [5.0, 30.0]


def test_tabla_de_pisos_edita_techo_nieve_y_viento(ventana):
    v = ventana
    t = TablaFisico(v.edificio, "pisos")
    piso = t.id_de_fila(0)
    assert t.setData(t.index(0, _col("pisos", "Lr [kN/m²]")), "0,96")
    assert t.setData(t.index(0, _col("pisos", "S [kN/m²]")), "0.5")
    assert t.setData(t.index(0, _col("pisos", "Wy [kN]")), "7")
    p = v.edificio.modelo().elemento("pisos", piso)
    assert (p["techo"], p["nieve"], p["viento"]) == (0.96, 0.5, [0.0, 7.0])
    assert t.data(t.index(0, _col("pisos", "Wx [kN]"))) == "0"
    assert t.setData(t.index(0, _col("pisos", "Wx [kN]")), "12")
    assert v.edificio.modelo().elemento("pisos", piso)["viento"] == [12.0, 7.0]
    # Sin ninguna de las dos, el piso queda sin viento.
    assert t.setData(t.index(0, _col("pisos", "Wx [kN]")), "")
    assert t.setData(t.index(0, _col("pisos", "Wy [kN]")), "")
    assert "viento" not in v.edificio.modelo().elemento("pisos", piso)
    assert t.data(t.index(0, _col("pisos", "Wx [kN]"))) == ""


def test_losa_toma_techo_y_nieve_del_piso(ventana):
    v = ventana
    piso = v.edificio.piso
    v.edificio.aplicar(lambda mf: mf.editar("pisos", piso, techo=0.96), "techo")
    t = TablaFisico(v.edificio, "losas")
    col = _col("losas", "Lr [kN/m²]")
    fila = next(k for k in range(t.rowCount()) if t._filas[k]["piso"] == piso)
    assert t.data(t.index(fila, col)) == "0,96"  # la del piso, en gris
    assert t.setData(t.index(fila, col), "1.2")
    losa = t.id_de_fila(fila)
    assert v.edificio.modelo().cargas_losa(losa)["techo"] == 1.2


# --- Propiedades en la etapa Cargas -------------------------------------------------------


def test_propiedades_del_piso_con_los_casos_y_sus_articulos(ventana):
    v = ventana
    v.ir_a_etapa(etapas.CARGAS)
    piso = v.edificio.piso
    form = v.prop_edificio.form
    campos = _campos(form)
    assert {"permanente", "sobrecarga", "techo", "nieve", "viento"} <= set(campos)
    assert len(campos["viento"]) == 2
    textos = [w.text() for w in _widgets(form, QLabel)]
    assert "§4.8" in textos and "§7.3" in textos
    assert "VIENTO · ASCE 7-16 CAP. 26 Y 27" in textos  # el título va en mayúsculas
    techo = campos["techo"][0]
    assert "Sobrecarga de techo" in techo.parentWidget().toolTip()
    techo.setText("0,96")
    techo.editingFinished.emit()
    assert v.edificio.modelo().elemento("pisos", piso)["techo"] == 0.96
    wy = _campos(v.prop_edificio.form)["viento"][1]
    wy.setText("8.5")
    wy.editingFinished.emit()
    assert v.edificio.modelo().elemento("pisos", piso)["viento"] == [0.0, 8.5]
    # El selector de caso de la planta ofrece ahora el viento.
    datos = [v.combo_caso.itemData(i) for i in range(v.combo_caso.count())]
    assert "Wy" in datos and "H" not in datos


def test_propiedades_del_muro_con_el_empuje(ventana):
    v = ventana
    v.ir_a_etapa(etapas.CARGAS)
    muro = _muro(v)
    v.edificio.elegir("muros", muro)
    form = v.prop_edificio.form
    assert not _widgets(form, DiagramaEmpuje)
    combo = next(c for c in _widgets(form, QComboBox) if c.count() == 2)
    assert not combo.isEnabled()  # sin presión no hay lado
    _cabeza, base = _campos(form)["empuje"]
    base.setText("30")
    base.editingFinished.emit()
    assert v.edificio.modelo().elemento("muros", muro)["empuje"] == [0.0, 30.0]
    form = v.prop_edificio.form
    assert _widgets(form, DiagramaEmpuje)
    combo = next(c for c in _widgets(form, QComboBox) if c.count() == 2)
    assert combo.isEnabled() and combo.currentText() == "Derecha"
    combo.setCurrentText("Izquierda")
    combo.activated.emit(combo.currentIndex())
    assert v.edificio.modelo().elemento("muros", muro)["empuje"] == [0.0, -30.0]
    # El muro sigue mostrando lo que recibe de las losas.
    textos = [w.text() for w in _widgets(v.prop_edificio.form, QLabel)]
    assert "CARGAS QUE RECIBE" in textos


# --- Planta -------------------------------------------------------------------------------


def test_casos_de_la_planta_solo_los_que_usa_el_edificio(ventana):
    mf = ventana.edificio.modelo()
    assert not set(edificio.LATERALES) & set(casos_vista(mf))
    piso = mf.lista("pisos")[-1]["id"]
    mf.editar("pisos", piso, viento=[10.0, 0.0])
    mf.editar("muros", mf.lista("muros")[0]["id"], empuje=[5.0, 30.0])
    casos = set(casos_vista(mf))
    assert {"Wx", "H"} <= casos and "Wy" not in casos  # sin fuerza en Y no hay Wy


def test_centro_del_diafragma_es_el_maestro_del_modelo(ventana):
    v = ventana
    piso = v.edificio.piso
    mc = v.sesion.modelo_calculo()
    x, y = v.edificio.centro_diafragma(piso)
    nudo = mc.modelo.coordenadas(mc.maestros[piso])
    assert (x, y) == (nudo[0], nudo[1])
    assert v.edificio.centro_diafragma(-1) is None
    with pytest.raises(ValueError):
        mc.modelo.coordenadas(10**6)


@pytest.mark.parametrize("caso", ["Wx", "Wy", "H"])
def test_planta_dibuja_viento_y_empuje(ventana, caso):
    v = ventana
    piso = v.edificio.piso
    muro = _muro(v)
    v.edificio.aplicar(lambda mf: mf.editar("pisos", piso, viento=[12.0, -8.0]), "viento")
    v.edificio.aplicar(lambda mf: mf.editar("muros", muro, empuje=[-5.0, -30.0]), "empuje")
    v.ir_a_etapa(etapas.CARGAS)
    i = v.combo_caso.findData(caso)
    assert i >= 0
    v.combo_caso.setCurrentIndex(i)
    v.combo_caso.activated.emit(i)
    assert v.edificio.caso == caso and v.edificio.cargas_visibles
    imagen = v.planta.grab().toImage()
    assert not imagen.isNull()
    # Un muro elegido con un caso lateral muestra lo que recibe en el total.
    v.edificio.elegir("muros", muro)
    assert "CARGAS QUE RECIBE" in [w.text() for w in _widgets(v.prop_edificio.form, QLabel)]


def test_sin_el_caso_vuelve_al_total(ventana):
    v = ventana
    piso = v.edificio.piso
    v.edificio.aplicar(lambda mf: mf.editar("pisos", piso, viento=[12.0, 0.0]), "viento")
    v.ir_a_etapa(etapas.CARGAS)
    i = v.combo_caso.findData("Wx")
    v.combo_caso.setCurrentIndex(i)
    v.combo_caso.activated.emit(i)
    v.edificio.aplicar(lambda mf: mf.editar("pisos", piso, viento=None), "sin viento")
    assert v.combo_caso.findData("Wx") < 0
    assert v.edificio.caso == "total"
