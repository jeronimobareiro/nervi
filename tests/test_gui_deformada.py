# SPDX-License-Identifier: GPL-3.0-or-later
"""Ventana de deformada del edificio (Idea 13, diseño aprobado el 03/12/2026):
apertura desde la barra de Cálculo, casos, variables, emulación, vistas, pie y
exportar imagen (pytest-qt, sin pantalla). Los números salen del motor y se prueban
en ``tests/test_deformada.py``."""

import os

import numpy as np
import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
pytest.importorskip("PySide6.QtWidgets", exc_type=ImportError)
pytest.importorskip("pytestqt")

from nervi import ejemplos, formato
from nervi.gui import deformada, estilo
from nervi.gui.sesion import Sesion, documento_ejemplo
from nervi.gui.ventana import CALCULO, MODELO, Ventana


@pytest.fixture(autouse=True)
def preferencias_aparte(tmp_path, monkeypatch):
    from nervi.gui import ajustes

    monkeypatch.setattr(ajustes, "ARCHIVO", str(tmp_path / "preferencias.ini"))


@pytest.fixture
def ventana(qtbot):
    doc = formato.Documento.nuevo("edificio")
    doc.fisico = ejemplos.edificio().a_json()
    v = Ventana(Sesion(doc))
    v.show()
    qtbot.waitExposed(v)
    yield v
    if v._ventana_deformada is not None:
        v._ventana_deformada.close()
    v.sesion.modificado = False
    v.close()


def test_escala_de_colores_y_escalas_redondas():
    rgb = deformada.colores_escala(np.array([0.0, 1.0, 0.5, np.nan, 2.0]))
    assert tuple(rgb[0]) == (0x1E, 0x40, 0xFF)  # azul: mínimo
    assert tuple(rgb[1]) == (0xE8, 0x22, 0x1B)  # rojo: máximo
    assert tuple(rgb[2]) == (0x7C, 0xDB, 0x2A)  # el cero de las variables con signo
    assert tuple(rgb[3]) == tuple(rgb[0]) and tuple(rgb[4]) == tuple(rgb[1])
    assert deformada.escala_redonda(47.0) == 50
    assert deformada.escala_redonda(0.0) == 1
    assert deformada.escala_redonda(1e9) == deformada.ESCALAS[-1]


def test_el_boton_esta_solo_en_calculo_y_abre_la_ventana(ventana, qtbot):
    v = ventana
    v.ir_a_etapa(MODELO)
    assert not v.b_deformada.isVisible()
    d = v.abrir_deformada()  # calcula, pasa a Cálculo y abre
    assert d is not None and d.isVisible()
    assert v.etapas.checkedId() == CALCULO and v.b_deformada.isVisible()
    assert v.b_deformada.text() == "" and v.b_deformada.toolTip()
    assert v.abrir_deformada() is d  # ya abierta: la trae al frente
    grupos = [o.grupo for o in d._opciones]
    assert grupos.count("casos") == 2 and "combinaciones" in grupos and "modos" in grupos
    assert d.opcion() is not None and d.estado.deformada is not None
    assert "Resultados del cálculo de las" in d.lbl_hora.text()


def test_variables_emulacion_y_pie(ventana):
    d = ventana.abrir_deformada()
    assert d.elegir("D")
    assert "Caso <b>D · Permanente</b>" in d.lbl_resumen.text()
    assert "Máx |U|" in d.lbl_resumen.text()
    d.elegir_variable("Uz")
    assert d.estado.variable == "Uz" and d.botones_variable["Uz"].isChecked()
    assert d.barra_color.valores[0].startswith("\N{MINUS SIGN}")  # con signo: de -máx a +máx
    assert "Uz [mm]" == d.barra_color.titulo
    d.elegir_variable("D")
    assert "‰" in d.barra_color.titulo
    # Escala automática: el mayor desplazamiento, como una fracción del modelo.
    e = d.estado.deformada.extremo("U")
    assert d.estado.escala == deformada.escala_redonda(deformada.ALTURA * d.datos.tamano / e[1])
    # Emulación: un caso va de 0 a 1 y vuelve; un modo oscila de -1 a +1.
    assert d.fase_en(0.0) == 0.0 and d.fase_en(deformada.CICLO_S / 2) == pytest.approx(1.0)
    d.alternar_emulacion()
    assert d.timer.isActive() and d.b_emular.text() == "Pausa"
    d._cuadro()
    assert 0.0 < d.estado.fase < 1.0
    d.al_extremo()
    assert not d.timer.isActive() and d.estado.fase == 1.0 and d.fase.value() == 100
    assert d.elegir("Modo 1")
    assert d.estado.modo and "Forma modal normalizada" in d.lbl_resumen.text()
    assert d.fase_en(deformada.CICLO_S * 0.75) == pytest.approx(-1.0)
    d.fase.setValue(40)
    assert d.estado.fase == 0.4 and d.lbl_fase.text() == "40 %"


def test_vistas_dibujan_en_los_dos_temas(ventana, tmp_path):
    d = ventana.abrir_deformada()
    d.resize(1300, 820)
    d.elegir(d._opciones[3].nombre)
    assert len(d.planta.barras()) and len(d.elev1.barras()) and len(d.elev2.barras())
    assert d.elev1.companera is d.elev2
    for tema in (estilo.CLARO, estilo.OSCURO):
        estilo.actual = tema
        img = d.imagen()
        assert not img.isNull()
        colores = {
            img.pixel(x, y) for x in range(0, img.width(), 7) for y in range(0, img.height(), 7)
        }
        assert len(colores) > 20  # hay gradiente, no solo fondo
    estilo.actual = estilo.CLARO
    ruta = d.exportar_imagen(str(tmp_path / "deformada.png"))
    assert ruta is not None and os.path.getsize(ruta) > 1000


def test_se_cierra_si_cambian_los_resultados(ventana):
    v = ventana
    d = v.abrir_deformada()
    assert d.vigente()
    assert v.calcular()  # resultados nuevos: la deformada que mostraba venció
    assert not d.isVisible()


def test_en_una_estructura_de_barras_no_se_abre(qtbot):
    v = Ventana(Sesion(documento_ejemplo()))
    v.show()
    assert v.abrir_deformada() is None
    assert "✕" in v.statusBar().currentMessage()
    v.sesion.modificado = False
    v.close()
