# SPDX-License-Identifier: GPL-3.0-or-later
"""Ventana *Armado de viga* y botón *Editar armado* de la etapa Dimensionamiento
(Idea 12), con pytest-qt y sin pantalla."""

import importlib.util
import os
from pathlib import Path

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
pytest.importorskip("PySide6.QtWidgets", exc_type=ImportError)
pytest.importorskip("pytestqt")

from test_armado import viga_simple

from nervi.gui import armado as gui_armado
from nervi.gui import etapas
from nervi.gui.armado import DialogoArmado, EditorArmado
from nervi.gui.sesion import Sesion, documento_ejemplo
from nervi.gui.ventana import Ventana

pytestmark = pytest.mark.filterwarnings("ignore::nervi.design.ModuloExperimentalWarning")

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
def sesion():
    s = Sesion(documento_ejemplo())
    s.editar_fisico(_edificio().a_json(), "Edificio de ejemplo")
    s.disenar_edificio()
    return s


@pytest.fixture
def ventana(qtbot, sesion):
    v = Ventana(sesion)
    v.show()
    qtbot.waitExposed(v)
    v.elegir_modo("edificio")
    yield v
    v.sesion.modificado = False
    v.close()
    v.deleteLater()


def _viga(sesion) -> int:
    return next(d.id for d in sesion.diseno_edificio.vigas if d.estado != "pendiente")


def test_el_editor_deshace_y_rehace():
    viga_id = 1
    arm = {
        "barras": [
            {
                "marca": "P1",
                "tipo": "positiva",
                "cantidad": 3,
                "diametro": 16,
                "desde": 0.0,
                "hasta": 5.0,
                "capa": 1,
                "extremos": ["gancho", "gancho"],
            }
        ],
        "estribos": [],
    }
    e = EditorArmado(viga_simple(5.0, id=viga_id), arm, arm)
    e.agregar_barra("refuerzo_inferior", 1.0, 4.0)
    assert len(e.armado["barras"]) == 2
    assert e.cambiado
    e.agregar_estribos(0.0, 5.0)
    assert len(e.armado["estribos"]) == 1
    assert e.deshacer() and e.deshacer()
    assert e.armado == arm and not e.cambiado
    assert e.rehacer()
    assert e.armado["barras"][1]["tipo"] == "refuerzo_inferior"


def test_la_ventana_edita_y_aplica_con_un_ctrl_z(qtbot, sesion):
    vid = _viga(sesion)
    d = DialogoArmado(sesion, vid)
    qtbot.addWidget(d)
    d.show()
    e = d.editor
    assert e.armado == sesion.armado_propuesto(vid)
    assert d.tabla.rowCount() == len(e.armado["barras"]) + len(e.armado["estribos"])
    # Cambiar la separación de la primera zona de estribos desde la tabla.
    fila = len(e.armado["barras"])
    d.tabla.item(fila, 8).setText("c/12,5 · 2 ramas")
    assert e.armado["estribos"][0]["s"] == pytest.approx(125.0)
    assert d.lbl_acero.text()
    assert d.aplicar()
    assert sesion.armado_viga(vid)["estribos"][0]["s"] == pytest.approx(125.0)
    sesion.deshacer()
    assert sesion.armado_viga(vid) is None
    # Volver a la propuesta guarda «sin armado propio».
    sesion.rehacer()
    d2 = DialogoArmado(sesion, vid)
    qtbot.addWidget(d2)
    d2.proponer()
    d2.aplicar()
    assert sesion.armado_viga(vid) is None


def test_optimizar_desde_la_ventana(qtbot, sesion):
    vid = _viga(sesion)
    d = DialogoArmado(sesion, vid)
    qtbot.addWidget(d)
    e = d.editor
    if not e.resultado.cumple:
        d.optimizar()
        assert "no cumple" in d.lbl_error.text()
        return
    antes = e.resultado.peso
    d.optimizar()
    assert e.resultado.cumple
    assert e.resultado.peso <= antes


def test_el_boton_esta_solo_en_el_edificio_y_espera_la_viga(qtbot, ventana):
    v = ventana
    v.ir_a_etapa(etapas.DIMENSIONAMIENTO)
    assert v.b_editar_armado.isVisibleTo(v)
    v.edificio.elegir(None)
    v.b_editar_armado.click()
    elegir = v._elegir_armado
    assert elegir.esperando
    assert v.statusBar().currentMessage() == gui_armado.ElegirArmado.TEXTO_ESPERA
    elegir.cancelar()
    assert not elegir.esperando
    assert v.statusBar().currentMessage() == ""
    # Esperando, elegir una viga abre la ventana con esa viga.
    v.b_editar_armado.click()
    vid = _viga(v.sesion)
    v.edificio.elegir("vigas", vid)
    assert not elegir.esperando
    assert elegir.dialogo is not None and elegir.dialogo.id == vid
    elegir.dialogo.reject()
    # Con la viga elegida, abre directo.
    v.b_editar_armado.click()
    assert not elegir.esperando and elegir.dialogo.id == vid
    elegir.dialogo.reject()
    v.elegir_modo("plano")
    assert not v.b_editar_armado.isVisibleTo(v)


def test_doble_clic_en_una_viga_del_panel_abre_su_armado(qtbot, ventana):
    v = ventana
    v.ir_a_etapa(etapas.DIMENSIONAMIENTO)
    panel = v.diseno_edificio
    panel.actualizar()
    k = next(i for i, (lista, _id) in enumerate(panel._orden) if lista == "vigas")
    vid = panel._orden[k][1]
    with qtbot.waitSignal(panel.armado_pedido):
        panel._doble_clic(k)
    d = v._elegir_armado.dialogo
    assert d is not None and d.id == vid
    d.reject()
