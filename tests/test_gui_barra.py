# SPDX-License-Identifier: GPL-3.0-or-later
"""Barra de dibujo en grupos, en la fila de la contextual (aprobada con maqueta el
22/12/2026)."""

import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
pytest.importorskip("PySide6.QtWidgets", exc_type=ImportError)
pytest.importorskip("pytestqt")

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QToolButton
from test_gui_edificio import ventana  # noqa: F401  (edificio de ejemplo)

from nervi.gui import ajustes, paneles
from nervi.gui.barra import NIVELES
from nervi.gui.dibujo import HERRAMIENTAS
from nervi.gui.dibujo_calculo import HERRAMIENTAS_CALCULO
from nervi.gui.etapas import CALCULO, CARGAS, MODELO
from nervi.gui.sesion import Sesion, documento_ejemplo
from nervi.gui.ventana import GRUPOS_BARRAS, GRUPOS_EDIFICIO, Ventana


@pytest.fixture(autouse=True)
def preferencias_aparte(tmp_path, monkeypatch):
    monkeypatch.setattr(ajustes, "ARCHIVO", str(tmp_path / "preferencias.ini"))


def _opciones(grupo):
    grupo.desplegable.menu().aboutToShow.emit()
    return {a.text(): a for a in grupo.desplegable.menu().actions()}


def test_los_grupos_tienen_todas_las_herramientas():
    for grupos, herramientas in (
        (GRUPOS_EDIFICIO, HERRAMIENTAS),
        (GRUPOS_BARRAS, HERRAMIENTAS_CALCULO),
    ):
        en_grupos = [c for _, claves in grupos.values() for c in claves]
        assert sorted([*en_grupos, "seleccionar"]) == sorted(herramientas)


def test_comparte_la_fila_y_se_pliega_segun_el_ancho(ventana, qtbot):  # noqa: F811
    v = ventana
    v.ir_a_etapa(MODELO)
    niveles = []
    for ancho in (1500, 900, 760):
        v.resize(ancho, 900)
        qtbot.wait(20)
        niveles.append(v.dibujo_edificio.nivel)
        assert not v.toolBarBreak(v.barra_dibujo)
        # Nada queda cortado: la barra pide menos que el lugar que tiene.
        assert v.dibujo_edificio.ancho(niveles[-1]) <= v.dibujo_edificio.width()
    assert niveles == sorted(niveles) and niveles[0] == 0 and niveles[-1] == len(NIVELES) - 1
    v.resize(400, 900)
    qtbot.wait(20)
    v.resize(400, 900)
    qtbot.wait(20)
    # En media pantalla chica baja a una fila propia, y vuelve al agrandar.
    assert v.toolBarBreak(v.barra_dibujo)
    v.resize(1500, 900)
    qtbot.wait(20)
    assert not v.toolBarBreak(v.barra_dibujo) and v.dibujo_edificio.nivel == 0


def test_grupo_plegado_elige_y_muestra_la_herramienta(ventana):  # noqa: F811
    v = ventana
    v.ir_a_etapa(MODELO)
    v.dibujo_edificio.poner_nivel(len(NIVELES) - 1)
    grupo = v.dibujo_edificio.grupos["Elementos"]
    assert grupo.desplegable.isVisible() and not v.botones_herramienta["vigas"].isVisible()
    opciones = _opciones(grupo)
    assert list(opciones) == ["Eje", "Columna", "Viga", "Losa", "Muro", "Hueco"]
    opciones["Viga"].trigger()
    assert v.planta.dibujo.herramienta == "vigas"
    assert grupo.desplegable.isChecked() and grupo.desplegable.property("icono") == "vigas"
    assert grupo.desplegable.toolTip() == "Elementos: Viga"
    v.elegir_herramienta("seleccionar")
    assert not grupo.desplegable.isChecked()


def test_generar_va_siempre_plegado(ventana):  # noqa: F811
    v = ventana
    v.ir_a_etapa(MODELO)
    grupo = v.dibujo_edificio.grupos["Generar"]
    assert v.dibujo_edificio.nivel == 0 and grupo.desplegable.isVisible()
    _opciones(grupo)["Vigas automáticas"].trigger()
    assert v.planta.dibujo.herramienta == "vigas_auto"


def test_tocar_la_herramienta_marcada_no_la_desmarca(ventana):  # noqa: F811
    v = ventana
    v.ir_a_etapa(MODELO)
    b = v.botones_herramienta["columnas"]
    b.click()
    b.click()
    assert b.isChecked() and v.planta.dibujo.herramienta == "columnas"
    assert sum(x.isChecked() for x in v.botones_herramienta.values()) == 1


def test_borrar_desde_la_barra(ventana):  # noqa: F811
    v = ventana
    v.ir_a_etapa(MODELO)
    antes = len(v.edificio.modelo().lista("vigas"))
    v.b_borrar.click()  # sin nada elegido no hace nada
    assert len(v.edificio.modelo().lista("vigas")) == antes
    v.edificio.elegir("vigas", v.edificio.modelo().lista("vigas")[0]["id"])
    v.b_borrar.click()
    assert len(v.edificio.modelo().lista("vigas")) == antes - 1


def test_resumen_de_los_enganches(ventana):  # noqa: F811
    v = ventana
    v.ir_a_etapa(MODELO)
    lista = v.dibujo_edificio.enganches
    assert lista.toolButtonStyle() == Qt.ToolButtonStyle.ToolButtonTextBesideIcon
    for a in lista.property("acciones"):
        a.setChecked(False)
    assert lista.text() == "Sin enganches"
    for a in lista.property("acciones")[:3]:
        a.setChecked(True)
    assert lista.text() == "Extremos, Medio +1"


def test_piso_y_flechas_en_un_solo_control(ventana):  # noqa: F811
    v = ventana
    piso = v.combo_planta.parentWidget()
    assert piso.objectName() == "piso"
    assert v.b_subir.parentWidget() is piso and v.b_bajar.parentWidget() is piso


def test_la_barra_se_ve_al_abrir_aunque_se_haya_cerrado_en_calculo(ventana, qtbot):  # noqa: F811
    v = ventana
    v.ir_a_etapa(CALCULO)
    assert not v.barra_dibujo.isVisible()
    paneles.guardar_al_cerrar(v)
    otra = Ventana(Sesion(documento_ejemplo()))
    qtbot.addWidget(otra, before_close_func=lambda w: setattr(w.sesion, "modificado", False))
    otra.show()
    qtbot.waitExposed(otra)
    assert otra.barra_dibujo.isVisible()


def test_estructura_de_barras_muestra_las_de_su_etapa(qtbot):
    v = Ventana(Sesion(documento_ejemplo()))
    qtbot.addWidget(v, before_close_func=lambda w: setattr(w.sesion, "modificado", False))
    v.resize(1400, 900)
    v.show()
    qtbot.waitExposed(v)
    grupo = v.dibujo_calculo.grupos["Elementos"]
    assert list(_opciones(grupo)) == ["Nudo", "Barra", "Apoyo"]
    v.ir_a_etapa(CARGAS)
    v.dibujo_calculo.poner_nivel(len(NIVELES) - 1)
    # Plegar no muestra las herramientas de la otra etapa.
    assert list(_opciones(grupo)) == ["Puntual", "Repartida"]
    v.dibujo_calculo.poner_nivel(0)
    assert not v.botones_herramienta_calculo["nudo"].isVisible()
    assert v.botones_herramienta_calculo["puntual"].isVisible()
    assert all(isinstance(b, QToolButton) for b in grupo.botones)
