# SPDX-License-Identifier: GPL-3.0-or-later
"""Riel de menús con nombres, menús por etapa, experiencia guiada o experta y ventanas de
ayuda (aprobado con maqueta el 22/12/2026)."""

import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
pytest.importorskip("PySide6.QtWidgets", exc_type=ImportError)
pytest.importorskip("pytestqt")

from PySide6.QtCore import Qt
from test_gui_edificio import ventana  # noqa: F401  (edificio de ejemplo)

from nervi import normas
from nervi.gui import ajustes
from nervi.gui.ayuda import PASOS_BARRAS, PASOS_EDIFICIO
from nervi.gui.controles import TituloMenu
from nervi.gui.etapas import CALCULO, CARGAS, ETAPAS, MEMORIA, MODELO
from nervi.gui.riel import ANCHO_ICONO, ANCHO_NOMBRE
from nervi.gui.sesion import Sesion, documento_ejemplo
from nervi.gui.ventana import Ventana


@pytest.fixture(autouse=True)
def preferencias_aparte(tmp_path, monkeypatch):
    monkeypatch.setattr(ajustes, "ARCHIVO", str(tmp_path / "preferencias.ini"))


@pytest.fixture
def barras(qtbot):
    v = Ventana(Sesion(documento_ejemplo()))
    qtbot.addWidget(v, before_close_func=lambda w: setattr(w.sesion, "modificado", False))
    v.resize(1400, 900)
    v.show()
    qtbot.waitExposed(v)
    return v


def _textos(v, menu):
    return [
        a.text()
        for a in v.menus_riel[menu].actions()
        if a.isVisible() and not a.isSeparator() and not isinstance(a, TituloMenu)
    ]


def test_los_menus_siguen_al_tipo_de_proyecto(ventana, barras):  # noqa: F811
    assert "Viento por piso" in _textos(ventana, "cargas")
    assert "Grilla de ejes" in _textos(ventana, "modelo")
    assert not any(t.startswith("Cargas en") for t in _textos(ventana, "cargas"))
    assert "Viento por piso" not in _textos(barras, "cargas")
    assert "Combinaciones" in _textos(barras, "cargas")
    assert _textos(barras, "modelo")[0] == "Nudos"
    assert "Mover" not in _textos(barras, "editar")
    # El modal de la ventana es del pórtico plano.
    assert not ventana.a_dinamica.isVisible() and barras.a_dinamica.isVisible()


def test_seleccionar_todo_y_borrar_desde_editar(ventana, qtbot):  # noqa: F811
    est = ventana.edificio
    ventana.ir_a_etapa(MODELO)
    ventana.a_elegir_todo.trigger()
    assert set(est.elegidos) == set(est.del_piso()) and len(est.elegidos) > 1
    ventana._actualizar_editar()
    assert ventana.a_borrar.isEnabled()
    antes = len(est.modelo())
    n = len(est.elegidos)
    ventana.a_borrar.trigger()
    assert len(est.modelo()) == antes - n
    ventana.sesion.deshacer()
    assert len(est.modelo()) == antes


def test_borrar_no_actua_donde_no_se_edita(ventana):  # noqa: F811
    est = ventana.edificio
    ventana.ir_a_etapa(CALCULO)
    est.elegir("vigas", est.modelo().lista("vigas")[0]["id"])
    antes = len(est.modelo())
    assert not ventana.borrar_eleccion() and not ventana.a_borrar.isEnabled()
    assert len(est.modelo()) == antes


def test_ctrl_a_es_de_la_planta_y_no_de_los_campos(ventana, qtbot):  # noqa: F811
    est = ventana.edificio
    ventana.ir_a_etapa(MODELO)
    est.elegir("vigas", est.modelo().lista("vigas")[0]["id"])
    disparos = []
    ventana.a_elegir_todo.triggered.connect(lambda: disparos.append(1))
    ventana.tablas_edificio.editores["pisos"].tabla.setFocus()
    qtbot.keyClick(ventana.tablas_edificio.editores["pisos"].tabla, Qt.Key_A, Qt.ControlModifier)
    assert not disparos


def test_por_filtro_lleva_a_propiedades(ventana, qtbot):  # noqa: F811
    ventana.ir_a_etapa(CALCULO)
    ventana.a_elegir_filtro.trigger()
    assert ventana.etapas.checkedId() == MODELO
    qtbot.waitUntil(lambda: ventana.prop_edificio.combo_filtro.isVisible())


def test_menu_cargas(ventana):  # noqa: F811
    ventana.a_viento.trigger()
    assert ventana.etapas.checkedId() == CARGAS
    tabla = ventana.tablas_edificio.editores["pisos"].tabla
    titulo = tabla.model().headerData(tabla.currentIndex().column(), Qt.Horizontal)
    assert titulo.startswith("Wx") and not tabla.isColumnHidden(tabla.currentIndex().column())
    ventana.menus_riel["cargas"].aboutToShow.emit()
    activa = normas.activas(ventana.sesion.diseno)["cargas"].id
    assert ventana.menu_norma_cargas.title() == f"Norma de cargas: {activa}"
    ventana.menu_norma_cargas.aboutToShow.emit()
    marcadas = [a.text() for a in ventana.menu_norma_cargas.actions() if a.isChecked()]
    assert marcadas == [activa]


def test_menu_memoria(ventana):  # noqa: F811
    ventana.a_ver_memoria.trigger()
    assert ventana.etapas.checkedId() == MEMORIA


def test_desarrolladores_apagado_por_defecto(ventana):  # noqa: F811
    assert "Consola Python" not in _textos(ventana, "ayuda")
    assert "Consola Python" not in {e.texto for e in ventana.entradas_paleta()}
    ajustes.guardar("interfaz/desarrolladores", "si")
    ventana._aplicar_experiencia()
    assert _textos(ventana, "ayuda")[-3:] == [
        "Código fuente y documentación",
        "Consola Python",
        "Configurar en mi IA",
    ]


def test_guiado_y_experto(barras):
    assert barras.riel.con_nombres and barras.riel.width() == ANCHO_NOMBRE
    assert "Buscar" in barras.b_buscar.text() and not barras.b_calcular.compacto
    dialogo = barras.abrir_preferencias()
    dialogo.controles["interfaz/experiencia"].poner("experto")
    assert dialogo.aplicar()
    dialogo.close()
    assert ajustes.leer("interfaz/experiencia") == "experto"
    assert not barras.riel.con_nombres and barras.riel.width() == ANCHO_ICONO
    assert barras.b_buscar.text() == "" and barras.b_calcular.compacto


def test_los_nombres_se_van_si_no_hay_alto(barras, qtbot):
    for _ in range(3):
        barras.resize(1400, 300)
        qtbot.wait(10)
    assert not barras.riel.con_nombres
    barras.resize(1400, 900)
    qtbot.wait(10)
    assert barras.riel.con_nombres


def test_sin_asistente_las_propuestas_avisan_en_la_barra_de_estado(barras):
    barras._actualizar_insignia(2)
    assert not barras.b_propuestas.isVisible()
    ajustes.guardar("interfaz/asistente", "no")
    barras._aplicar_experiencia()
    assert barras.botones_riel["ia"].isHidden() and not barras.b_propuestas.isVisible()
    barras._actualizar_insignia(2)
    assert barras.b_propuestas.isVisible() and barras.b_propuestas.text().startswith("2 prop")
    barras.b_propuestas.click()
    assert barras.paneles["asistente"].isVisible()


def test_primeros_pasos_y_atajos(ventana, barras):  # noqa: F811
    assert len(PASOS_EDIFICIO) == len(PASOS_BARRAS) == len(ETAPAS)
    dialogo = ventana.mostrar_primeros_pasos()
    dialogo.botones[CARGAS].click()
    assert ventana.etapas.checkedId() == CARGAS
    atajos = ventana.mostrar_atajos()
    filas = dict(atajos.filas)
    assert filas["F5"] == "Calcular" and filas["F6"] == "Dimensionar vigas y columnas"
    atajos.close()
    atajos = barras.mostrar_atajos()
    assert "Ctrl+A" not in dict(atajos.filas)  # solo en un edificio
    atajos.close()
