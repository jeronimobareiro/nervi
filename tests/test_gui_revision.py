# SPDX-License-Identifier: GPL-3.0-or-later
"""Pestaña Revisión de geometría en la ventana (Idea 5, Modelo esencial: M32, M33)."""

import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
pytest.importorskip("PySide6.QtWidgets", exc_type=ImportError)
pytest.importorskip("pytestqt")

from nervi.fisico import ModeloFisico
from nervi.gui import etapas as et
from nervi.gui.sesion import Sesion, documento_ejemplo
from nervi.gui.ventana import Ventana


@pytest.fixture(autouse=True)
def preferencias_aparte(tmp_path, monkeypatch):
    from nervi.gui import ajustes

    monkeypatch.setattr(ajustes, "ARCHIVO", str(tmp_path / "preferencias.ini"))


def _modelo_con_problemas() -> ModeloFisico:
    """Dos vigas cuyos extremos quedan a 4 mm (nudos cercanos) y una columna sin apoyo."""
    mf = ModeloFisico()
    pb = mf.agregar_piso("Planta baja", 0.0)
    p1 = mf.agregar_piso("Piso 1", 3.0)
    p2 = mf.agregar_piso("Piso 2", 6.0)
    h = mf.agregar_material("H-25", "hormigon", fc=25.0)
    s = mf.agregar_seccion("30x30", "rectangular", b=300.0, h=300.0)
    for x in (0.0, 5.0):
        mf.agregar_columna((x, 0.0), pb, p1, s, h)
    mf.agregar_viga(p1, (0.0, 0.0), (2.5, 0.0), s, h)
    mf.agregar_viga(p1, (2.504, 0.0), (5.0, 0.0), s, h)
    mf.agregar_columna((2.5, 0.0), p1, p2, s, h)  # nace en la viga: sin apoyo
    return mf


@pytest.fixture
def ventana(qtbot):
    s = Sesion(documento_ejemplo())
    s.editar_fisico(_modelo_con_problemas().a_json(), "Modelo")
    v = Ventana(s)
    v.resize(1400, 900)
    v.show()
    qtbot.waitExposed(v)
    v.elegir_modo("edificio")
    v.ir_a_etapa(et.MODELO)
    yield v
    v.sesion.modificado = False
    v.close()
    v.deleteLater()


def test_pestana_solo_en_modelo(ventana):
    t = ventana.tablas_edificio
    k = t.indexOf(t.revision)
    assert t.isTabVisible(k)
    ventana.ir_a_etapa(et.CARGAS)
    assert not t.isTabVisible(k)


def test_revision_lista_problemas_y_cuenta(ventana):
    t = ventana.tablas_edificio
    ventana.mostrar_tabla_edificio("revision")
    panel = t.revision
    tipos = [p.tipo for p in panel.problemas]
    assert "nudos_cercanos" in tipos and "sin_apoyo" in tipos
    assert panel.tabla.rowCount() == len(panel.problemas)
    assert t.tabText(t.indexOf(panel)) == f"Revisión de geometría ({len(panel.problemas)})"
    assert panel.esquina.isVisible()
    assert panel.esquina.fusionar.isEnabled()
    assert "Fusionar" in panel.esquina.fusionar.text()
    # En otra pestaña, la esquina no se ve.
    ventana.mostrar_tabla_edificio("vigas")
    assert not panel.esquina.isVisible()


def test_ver_va_al_piso_elige_marca_y_acerca(ventana):
    ventana.mostrar_tabla_edificio("revision")
    panel = ventana.tablas_edificio.revision
    fila = next(k for k, p in enumerate(panel.problemas) if p.tipo == "sin_apoyo")
    pr = panel.problemas[fila]
    ajuste = ventana.planta.ajuste()
    panel.tabla.cellWidget(fila, 3).click()
    e = ventana.edificio
    assert e.piso == pr.piso
    assert e.eleccion == pr.elementos[0]
    assert e.marca == (pr.piso, pr.punto)
    vista = ventana.planta.vista_actual()
    assert (vista.cx, vista.cy) == pr.punto
    assert vista.escala > ajuste.escala
    assert ventana.vistas.currentWidget() is ventana.planta


def test_fusionar_es_un_solo_cambio(ventana):
    ventana.mostrar_tabla_edificio("revision")
    panel = ventana.tablas_edificio.revision
    antes = ventana.edificio.modelo().a_json()
    panel.esquina.fusionar.click()
    vigas = ventana.edificio.modelo().lista("vigas")
    assert vigas[0]["p2"] == vigas[1]["p1"]
    assert "nudos_cercanos" not in [p.tipo for p in panel.problemas]
    assert not panel.esquina.fusionar.isEnabled()
    assert ventana.edificio.marca is None
    ventana.sesion.deshacer()
    assert ventana.edificio.modelo().a_json() == antes


def test_tolerancia_cambia_la_revision(ventana):
    ventana.mostrar_tabla_edificio("revision")
    panel = ventana.tablas_edificio.revision
    panel.esquina.tolerancia.setValue(0.001)
    assert "nudos_cercanos" not in [p.tipo for p in panel.problemas]
    assert not panel.esquina.fusionar.isEnabled()
