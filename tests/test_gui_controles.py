# SPDX-License-Identifier: GPL-3.0-or-later
"""Fila superior y barra de estado (aprobado con maqueta el 22/12/2026): flechas entre
etapas, *Calcular* con su estado, unidades y normas en la barra de estado."""

import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
pytest.importorskip("PySide6.QtWidgets", exc_type=ImportError)
pytest.importorskip("pytestqt")

from PySide6.QtCore import QPoint, Qt

from nervi import normas
from nervi.fisico import ModeloFisico
from nervi.formato import Documento
from nervi.gui import ajustes, estilo
from nervi.gui.controles import EstadoCalculo
from nervi.gui.etapas import CALCULO, ETAPAS, MODELO
from nervi.gui.sesion import Sesion, documento_ejemplo
from nervi.gui.ventana import Ventana


@pytest.fixture(autouse=True)
def preferencias_aparte(tmp_path, monkeypatch):
    monkeypatch.setattr(ajustes, "ARCHIVO", str(tmp_path / "preferencias.ini"))


def _abrir(qtbot, documento) -> Ventana:
    v = Ventana(Sesion(documento))
    # Al cerrarla no pregunta por los cambios sin guardar.
    qtbot.addWidget(v, before_close_func=lambda w: setattr(w.sesion, "modificado", False))
    v.resize(1400, 900)
    v.show()
    qtbot.waitExposed(v)
    return v


@pytest.fixture
def ventana(qtbot):
    return _abrir(qtbot, documento_ejemplo())


def _color_en(control, x: int, y: int) -> str:
    imagen = control.grab().toImage()
    escala = imagen.devicePixelRatio()
    return imagen.pixelColor(QPoint(int(x * escala), int(y * escala))).name().upper()


def test_flechas_en_el_acento_hasta_la_etapa_activa(ventana):
    assert len(ventana.flechas_etapa) == len(ETAPAS) - 1
    for etapa in (MODELO, CALCULO):
        ventana.ir_a_etapa(etapa)
        recorridas = [f.recorrida for f in ventana.flechas_etapa]
        assert recorridas == [n < etapa for n in range(len(ETAPAS) - 1)]
    # El vértice del ángulo se pinta con el color del tema.
    assert _color_en(ventana.flechas_etapa[0], 6, 7) == estilo.actual.acento
    assert _color_en(ventana.flechas_etapa[-1], 6, 7) == estilo.actual.borde_fuerte


def test_calcular_dice_su_estado(ventana, qtbot):
    b = ventana.b_calcular
    assert b.estado is EstadoCalculo.SIN_CALCULAR and "Sin calcular" in b.toolTip()
    ancho = b.width()
    qtbot.mouseClick(b, Qt.LeftButton)
    assert ventana.sesion.al_dia
    assert b.estado is ventana.punto_estado.estado is EstadoCalculo.AL_DIA
    tabla = ventana.tabs_modelo.widget(0).modelo
    tabla.setData(tabla.index(1, 2), "3.5")
    assert b.estado is EstadoCalculo.DESACTUALIZADO
    assert "desactualizados" in ventana.lbl_estado.text() and "F5" in ventana.lbl_estado.text()
    assert b.width() == ancho  # el punto no mueve la fila


def test_modelo_vacio_sin_punto(ventana):
    ventana.sesion.nuevo()
    assert ventana.b_calcular.estado is EstadoCalculo.VACIO
    assert not ventana.punto_estado.isVisible()


def test_calcular_se_achica_con_la_ventana(ventana, qtbot):
    b = ventana.b_calcular
    ancho = b.width()
    for _ in range(3):
        ventana.resize(400, 300)
        qtbot.wait(10)
    assert b.compacto and b.width() == b.ANCHO_COMPACTO < ancho
    assert b.accessibleName() == "Calcular"
    ventana.resize(1400, 900)
    qtbot.wait(10)
    assert not b.compacto and b.width() == ancho


def test_unidades_y_normas_abren_su_apartado(ventana, monkeypatch):
    pedidos = []
    monkeypatch.setattr(ventana, "configurar_proyecto", pedidos.append)
    ventana.b_unidades.click()
    ventana.b_normas.click()
    assert pedidos == ["Unidades", "Normas"]


def test_normas_siguen_al_proyecto(ventana):
    activas = normas.activas(ventana.sesion.diseno)
    assert ventana.b_normas.text() == f"{activas['cargas'].id} · {activas['hormigon'].id}"


def test_unidades_del_edificio_no_se_cambian(qtbot):
    documento = Documento.nuevo("edificio")
    documento.fisico = ModeloFisico().a_json()
    v = _abrir(qtbot, documento)
    assert v.b_unidades.text() == "Unidades: m · kN · MPa ▾"
    antes = dict(v.sesion.modelo["unidades"])
    dialogo = v.configurar_proyecto("Unidades")
    assert not dialogo.fuerza.isEnabled() and not dialogo.longitud.isEnabled()
    assert (dialogo.fuerza.currentData(), dialogo.longitud.currentData()) == ("kN", "m")
    assert dialogo.aplicar()
    assert v.sesion.modelo["unidades"] == antes
    dialogo.close()


def test_un_mensaje_no_se_encima_con_los_botones(ventana):
    barra = ventana.statusBar()
    barra.showMessage("Elegí el elemento a editar · Esc cancela")
    ventana.ir_a_etapa(CALCULO)  # reacomoda la fila superior y la barra de estado
    piezas = (ventana.lbl_estado, ventana.b_unidades, ventana.b_normas, ventana.lbl_tamano)
    assert barra.currentMessage() and not any(w.isVisible() for w in piezas)
    barra.clearMessage()
    assert all(w.isVisible() for w in piezas)
