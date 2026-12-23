# SPDX-License-Identifier: GPL-3.0-or-later
"""P-Δ desde la ventana (#19, muestra aprobada el 23/12/2026): el botón de la barra de
Cálculo, el estado en el árbol, la columna de amplificación, la pestaña *Segundo
orden* y Propiedades (pytest-qt, sin pantalla)."""

import importlib.util
import os
from pathlib import Path

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
pytest.importorskip("PySide6.QtWidgets", exc_type=ImportError)
pytest.importorskip("pytestqt")

from nervi import formato
from nervi.gui import etapas
from nervi.gui.sesion import Sesion, documento_ejemplo
from nervi.gui.ventana import CALCULO, Ventana

RAIZ = Path(__file__).resolve().parents[1]


def _edificio() -> dict:
    spec = importlib.util.spec_from_file_location(
        "edificio_fisico", RAIZ / "examples" / "edificio_fisico.py"
    )
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    j = mod.armar().a_json()
    for p in j["pisos"][1:]:
        p["viento"] = [60.0, 0.0]
    return j


@pytest.fixture(autouse=True)
def preferencias_aparte(tmp_path, monkeypatch):
    from nervi.gui import ajustes

    monkeypatch.setattr(ajustes, "ARCHIVO", str(tmp_path / "preferencias.ini"))


@pytest.fixture
def ventana(qtbot):
    doc = formato.Documento.nuevo("edificio")
    doc.fisico = _edificio()
    v = Ventana(Sesion(doc))
    v.show()
    qtbot.waitExposed(v)
    yield v
    v.sesion.modificado = False
    v.close()


def test_el_boton_prende_p_delta_calcula_y_se_deshace(ventana):
    v, s = ventana, ventana.sesion
    assert v.calcular()
    v.ir_a_etapa(CALCULO)
    assert v.b_pdelta.isVisible() and not v.b_pdelta.isChecked()
    assert v.b_pdelta.toolTip().startswith("Segundo orden P-Δ")
    v.b_pdelta.click()
    assert s.segundo_orden and s.edificio_al_dia
    assert s.resultados_edificio is not None and s.resultados_edificio.segundo_orden
    filas = etapas.filas_calculo(s)
    pdelta = next(f for f in filas if f.codigo == "P-Δ")
    assert pdelta.detalle.startswith("deriva \u00d71,0") and pdelta.detalle.endswith("máx.")
    # Deshacer apaga P-Δ y el botón lo sigue; los resultados quedan vencidos.
    s.deshacer()
    assert not s.segundo_orden and not v.b_pdelta.isChecked() and not s.edificio_al_dia


def test_tablas_y_propiedades_comparan_con_el_primer_orden(ventana):
    v, s = ventana, ventana.sesion
    v.b_pdelta.setChecked(True)
    assert v.calcular()
    con_viento = next(n for n in s.nombres_resultado() if "+ 1·Wx" in n)
    s.elegir_combinacion(con_viento)
    panel = v.res_edificio
    k = panel.indexOf(panel.pagina_segundo_orden)
    assert panel.isTabVisible(k)
    assert panel.por_elemento.titulos[-1] == "Ampl. |M| P-Δ"
    fila = panel.segundo_orden
    assert fila.rowCount() == 3 and fila.titulos[:2] == ["Piso", "ΣP [kN]"]
    assert "iteraciones" in panel.nota_segundo_orden.text()
    viga = next(x for x in v.edificio.modelo().lista("vigas"))
    secciones = panel.esfuerzos("vigas", viga["id"])
    assert secciones[0][0].endswith(" · P-Δ")
    titulo, filas = secciones[-1]
    assert titulo == "Segundo orden · 1.er orden → P-Δ" and filas[-1][1].startswith("\u00d71,")
    # Un caso suelto es lineal: la pestaña lo dice y no hay columna de amplificación.
    s.elegir_combinacion("D")
    assert panel.segundo_orden.rowCount() == 0
    assert panel.por_elemento.titulos[-1] != "Ampl. |M| P-Δ"


def test_sin_p_delta_la_pestana_no_se_ve_y_en_barras_tampoco_el_boton(qtbot, ventana):
    panel = ventana.res_edificio
    assert ventana.calcular()
    assert not panel.isTabVisible(panel.indexOf(panel.pagina_segundo_orden))
    assert not any(f.codigo == "P-Δ" for f in etapas.filas_calculo(ventana.sesion))
    barras = Ventana(Sesion(documento_ejemplo()))
    barras.show()
    qtbot.waitExposed(barras)
    barras.ir_a_etapa(CALCULO)
    assert not barras.b_pdelta.isVisible()
    barras.close()


def test_pasar_la_carga_critica_avisa_en_la_barra_de_estado(ventana):
    s = ventana.sesion
    s.editar_edificio(
        {
            "combinaciones": [{"nombre": "Enorme", "factores": {"D": 400.0, "Wx": 1.0}}],
            "analisis": {"segundo_orden": True},
        }
    )
    assert not ventana.calcular()
    assert "carga crítica" in ventana.statusBar().currentMessage()
