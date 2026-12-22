# SPDX-License-Identifier: GPL-3.0-or-later
"""Etapa Memoria (U10): capítulos con casilla, páginas del PDF, carátula y exportar
(pytest-qt, sin pantalla)."""

import importlib.util
import os
from pathlib import Path

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
pytest.importorskip("PySide6.QtWidgets", exc_type=ImportError)
pytest.importorskip("pytestqt")
pytest.importorskip("pypdfium2")
pytest.importorskip("reportlab")

from PySide6.QtCore import Qt

from nervi import formato
from nervi.gui import etapas
from nervi.gui.sesion import Sesion
from nervi.gui.ventana import Ventana
from nervi.proyecto import documento_ejemplo

RAIZ = Path(__file__).resolve().parents[1]
pytestmark = pytest.mark.filterwarnings(
    "ignore::nervi.design.aci318.materiales.ModuloExperimentalWarning"
)


@pytest.fixture(autouse=True)
def preferencias_aparte(tmp_path, monkeypatch):
    from nervi.gui import ajustes

    monkeypatch.setattr(ajustes, "ARCHIVO", str(tmp_path / "preferencias.ini"))


def _edificio_doc() -> formato.Documento:
    spec = importlib.util.spec_from_file_location(
        "edificio_fisico", RAIZ / "examples" / "edificio_fisico.py"
    )
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    doc = formato.Documento.nuevo("edificio")
    doc.fisico = mod.armar().a_json()
    return doc


def _ventana(qtbot, doc) -> Ventana:
    v = Ventana(Sesion(doc))
    v.show()
    qtbot.waitExposed(v)
    return v


def test_etapa_memoria_del_edificio(qtbot):
    v = _ventana(qtbot, _edificio_doc())
    assert v.botones_etapa[etapas.MEMORIA].isEnabled()
    v.ir_a_etapa(etapas.MEMORIA)
    em = v.etapa_memoria
    assert em.al_dia and em.generada is not None
    # El lienzo, el árbol y Propiedades son los de la etapa; sin tablas ni dibujo.
    assert v.vistas.currentWidget() is em.paginas
    assert v.pila_arbol.currentWidget() is em.arbol
    assert v.pila_prop.currentWidget() is em.panel
    assert not v.paneles["inferior"].isVisible()
    assert not v.barra_dibujo.isVisible()
    assert v.ctx_memoria.isVisible()
    assert em.paginas.cantidad == em.generada.paginas > 10
    # Un capítulo por fila, más la carátula; los de Resultados tienen subcapítulos.
    arbol = em.arbol.arbol
    assert arbol.topLevelItemCount() == 9
    assert arbol.topLevelItem(7).childCount() == 4
    # Calcular y dimensionar quedaron hechos para armar la memoria.
    assert v.sesion.diseno_edificio_al_dia
    # Ir a un subcapítulo marca su página.
    em.ir_a("Diagramas por pórtico")
    assert "Diagramas por pórtico" in em.generada.capitulos


def test_quitar_un_capitulo_desde_el_arbol(qtbot):
    v = _ventana(qtbot, _edificio_doc())
    v.ir_a_etapa(etapas.MEMORIA)
    em = v.etapa_memoria
    antes = em.generada.paginas
    resultados = em.arbol.arbol.topLevelItem(7)
    assert resultados.data(0, Qt.UserRole) == "resultados"
    resultados.setCheckState(0, Qt.Unchecked)
    assert v.sesion.capitulos_excluidos == ["resultados"]
    assert v.sesion.modificado
    # La memoria se vuelve a armar sola, sin el capítulo.
    qtbot.waitUntil(lambda: em.al_dia, timeout=10000)
    assert em.generada.paginas < antes
    assert "Resultados" not in em.generada.capitulos


def test_salir_de_memoria_restaura_la_ventana(qtbot):
    v = _ventana(qtbot, _edificio_doc())
    v.ir_a_etapa(etapas.MEMORIA)
    v.ir_a_etapa(etapas.MODELO)
    assert v.vistas.currentWidget() is v.planta
    assert v.pila_arbol.currentWidget() is v.arbol_edificio
    assert v.paneles["inferior"].isVisible()
    assert not v.ctx_memoria.isVisible()
    assert v.selector_vista.isVisible()


def test_carátula_desde_propiedades(qtbot):
    v = _ventana(qtbot, _edificio_doc())
    v.ir_a_etapa(etapas.MEMORIA)
    campo = v.etapa_memoria.panel.campos["autor"]
    campo.setText("Ing. de prueba")
    campo.editingFinished.emit()
    assert v.sesion.proyecto["datos"]["autor"] == "Ing. de prueba"
    qtbot.waitUntil(lambda: v.etapa_memoria.al_dia, timeout=10000)


def test_exportar_memoria_del_edificio(qtbot, tmp_path):
    v = _ventana(qtbot, _edificio_doc())
    ruta = tmp_path / "memoria.pdf"
    assert v.exportar_memoria(ruta)
    assert ruta.stat().st_size > 10000


def test_etapa_memoria_del_portico(qtbot):
    v = _ventana(qtbot, documento_ejemplo())
    v.ir_a_etapa(etapas.MEMORIA)
    em = v.etapa_memoria
    assert em.generada is not None
    assert "Envolventes" in em.generada.capitulos
    assert v.vistas.currentWidget() is em.paginas
    v.ir_a_etapa(etapas.MODELO)
    assert v.vistas.currentWidget() is v.vista
