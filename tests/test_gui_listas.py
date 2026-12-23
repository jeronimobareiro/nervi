# SPDX-License-Identifier: GPL-3.0-or-later
"""Listas desplegables agrupadas y densidad de las filas (aprobado con maqueta el
22/12/2026)."""

import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
pytest.importorskip("PySide6.QtWidgets", exc_type=ImportError)
pytest.importorskip("pytestqt")

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QMenu, QToolButton
from test_gui_edificio import ventana  # noqa: F401  (edificio de ejemplo)

from nervi import rotulos
from nervi.gui import ajustes, estilo
from nervi.gui.controles import TituloMenu
from nervi.gui.dibujo import ENGANCHES
from nervi.gui.edificio import filas_casos
from nervi.gui.etapas import CARGAS
from nervi.gui.listas import (
    ANCHO_MAXIMO,
    ROL_DATO,
    ROL_NOMBRE,
    ROL_SIMBOLO,
    ROL_TENUE,
    ROL_TIPO,
    TITULO,
    Lista,
)
from nervi.gui.ventana import GRUPOS_ENGANCHE


@pytest.fixture(autouse=True)
def preferencias_aparte(tmp_path, monkeypatch):
    monkeypatch.setattr(ajustes, "ARCHIVO", str(tmp_path / "preferencias.ini"))


@pytest.fixture
def lista(qtbot):
    c = Lista()
    qtbot.addWidget(c)
    c.titulo("Grupo")
    c.agregar("interno a", 1, simbolo="A", nombre="Opción A", dato="1,0 kN")
    c.agregar("interno b", 2, simbolo="B", nombre="Opción B")
    c.separar()
    return c


def _titulos(combo):
    return [
        combo.itemData(i, ROL_NOMBRE)
        for i in range(combo.count())
        if combo.itemData(i, ROL_TIPO) == TITULO
    ]


def test_los_titulos_no_se_eligen_y_el_nombre_interno_no_cambia(lista):
    assert lista.textos() == ["interno a", "interno b"] and lista.valores() == [1, 2]
    for i in (0, 3):
        assert not lista.model().item(i).isEnabled()
    lista.setCurrentText("interno b")
    assert lista.currentData() == 2 and lista.rotulo() == "B  Opción B"
    assert lista.itemData(1, Qt.ItemDataRole.AccessibleTextRole) == "A Opción A 1,0 kN"


def test_la_accion_no_cambia_lo_elegido_ni_salta_con_el_teclado(lista, qtbot):
    veces = []
    lista.accion("Gestor", lambda: veces.append(1))
    lista.setCurrentIndex(2)
    lista.show()
    # Con la lista cerrada, la flecha llega a la fila de la acción y vuelve sin lanzarla.
    qtbot.keyClick(lista, Qt.Key.Key_Down)
    assert lista.currentIndex() == 2 and not veces
    lista.showPopup()
    lista.hidePopup()
    lista.setCurrentIndex(4)
    lista.activated.emit(4)
    assert lista.currentIndex() == 2 and veces == [1]


def test_el_ancho_sigue_al_contenido_hasta_el_maximo(lista):
    antes = lista.ancho_contenido()
    lista.agregar("largo", 3, nombre="Una combinación con un nombre larguísimo " * 3)
    assert lista.ancho_contenido() > ANCHO_MAXIMO > antes
    # El nombre que no entra se lee entero en la ayuda emergente.
    assert "larguísimo" in lista.itemData(lista.count() - 1, Qt.ItemDataRole.ToolTipRole)
    lista.resize(200, 28)
    lista.showPopup()
    assert lista.view().minimumWidth() == ANCHO_MAXIMO
    lista.hidePopup()


def test_lista_de_pisos(ventana):  # noqa: F811
    c = ventana.combo_planta
    datos = [c.itemData(i, ROL_DATO) for i in c.opciones()]
    assert datos == ["+9,00 m", "+6,00 m", "+3,00 m", "±0,00 m"]
    assert c.itemData(c.count() - 1, ROL_NOMBRE) == "Gestor de plantas"


def test_lista_de_casos_con_el_valor_del_piso(ventana):  # noqa: F811
    v = ventana
    v.ir_a_etapa(CARGAS)
    c = v.combo_caso
    assert _titulos(c) == ["Gravitatorias"]
    filas = {c.itemData(i, ROL_SIMBOLO): i for i in c.opciones()}
    assert list(filas) == ["Σ", "PP", "D", "L", "Lr", "S"]
    piso = v.edificio.modelo().elemento("pisos", v.edificio.piso)
    assert c.itemData(filas["D"], ROL_DATO) == rotulos.coma(piso["permanente"], 1) + " kN/m²"
    assert c.itemData(filas["S"], ROL_DATO) == "sin cargar" and c.itemData(filas["S"], ROL_TENUE)


def test_casos_con_losas_de_carga_propia_y_viento(ventana):  # noqa: F811
    v = ventana
    datos = v.edificio.modelo().a_json()
    piso = v.edificio.piso
    losa = next(x for x in datos["losas"] if x["piso"] == piso)
    losa["sobrecarga"] = 7.5
    next(p for p in datos["pisos"] if p["id"] == piso)["viento"] = [12.0, 0.0]
    v.sesion.editar_fisico(datos)
    filas = {f.caso: f for f in filas_casos(v.edificio.modelo(), piso)}
    # Si las losas no tienen todas el mismo valor, la lista no muestra uno que no es.
    assert filas["sobrecarga"].dato == "según la losa" and not filas["sobrecarga"].vacio
    assert filas["Wx"].grupo == "Laterales" and filas["Wx"].dato == "12,0 kN"
    assert "Wy" not in filas


def test_lista_de_combinaciones_con_nombre_corto(ventana):  # noqa: F811
    v = ventana
    assert v.calcular()
    c = v.combo
    assert _titulos(c) == ["Resistencia (ELU)", "Casos solos"]
    # La envolvente va primera y es lo que se ve al calcular.
    assert c.currentText() == c.itemText(0) == "Envolvente ELU"
    c.setCurrentText("2.3.1(1): 1.4·D")
    assert c.rotulo() == "ELU 1 · 1,4 D"
    c.setCurrentText("D")
    assert v.sesion.combinacion == "D" and c.rotulo() == "D  Permanente"


def test_rotulos_de_combinaciones_propias():
    r = rotulos.combinaciones(
        {"Rara": {"D": 1.0, "L": 0.5}, "2.3.1(4a): 1.2·D + 1.0·Wx": {"D": 1.2, "Wx": -1.0}},
        [{"nombre": "Rara", "estado": "servicio"}],
    )
    rara, viento = r.values()
    assert (rara.corto, rara.nombre, rara.ayuda) == ("ELS 1", "Rara", "ELS 1 · D + 0,5 L")
    assert (viento.corto, viento.nombre) == ("ELU 1", "1,2 D − Wx")  # noqa: RUF001


def test_enganches_agrupados_sin_perder_ninguno(ventana):  # noqa: F811
    agrupados = [c for _, claves in GRUPOS_ENGANCHE for c in claves]
    assert sorted([*agrupados, "orto"]) == sorted(ENGANCHES)
    for lista in ventana.findChildren(QToolButton, "enganches"):
        assert [a.text() for a in lista.menu().actions() if isinstance(a, TituloMenu)]
        assert "\t" not in lista.toolTip()


def test_densidad_cambia_el_alto_de_las_filas(ventana):  # noqa: F811
    v = ventana
    c = v.combo_planta
    for densidad, alto in (("compacta", 24), ("comoda", 28)):
        ajustes.guardar("interfaz/densidad", densidad)
        v.elegir_tema("claro")
        assert estilo.actual.fila == alto and c.view().sizeHintForRow(0) == alto
        menu = QMenu(v)
        accion = menu.addAction("Fila")
        assert menu.actionGeometry(accion).height() == alto


@pytest.mark.parametrize("letra", ["Inter", "DejaVu Sans", "Liberation Sans"])
@pytest.mark.parametrize("tamano", [9.0, 10.0, 12.0])
def test_alto_de_las_filas_no_depende_de_la_letra(qtbot, letra, tamano):
    """El alto de un menú sale de ``Tema.fila`` y no de lo que mida cada letra."""
    for alto in (24, 28):
        menu = QMenu()
        qtbot.addWidget(menu)
        tema = estilo.con_tamano(estilo.CLARO, tamano, alto)
        menu.setStyleSheet(f'{estilo.qss(tema)}\n* {{ font-family: "{letra}"; }}')
        accion = menu.addAction("Fila")
        assert menu.actionGeometry(accion).height() == alto
