# SPDX-License-Identifier: GPL-3.0-or-later
"""Resultados en la planta y envolvente primero (etapa Cálculo, 22/12/2026)."""

import os

import numpy as np
import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
pytest.importorskip("PySide6.QtWidgets", exc_type=ImportError)
pytest.importorskip("pytestqt")

from PySide6.QtCore import QModelIndex, QPointF, Qt
from PySide6.QtGui import QFont, QImage, QPainter
from test_gui_edificio import preferencias_aparte, ventana  # noqa: F401

from nervi.gui import edificio, escena3d, etapas
from nervi.gui.diagramas_planta import CurvaViga, al_reves, armar, rotulos


def _viga(v, nombre):
    return next(x["id"] for x in v.edificio.modelo().lista("vigas") if x["nombre"] == nombre)


def _imagen(v) -> QImage:
    return v.planta.grab().toImage()


def test_calcular_abre_la_planta_con_la_envolvente(ventana):  # noqa: F811
    v = ventana
    base = v.edificio.modelo().pisos_ordenados()[0]["id"]
    v.edificio.ir_a_piso(base)
    assert v.calcular()
    assert v.vista_visible() == "planta" and v.ctx_calculo.isVisible()
    assert v.sesion.combinacion == "Envolvente ELU"
    # La base no tiene vigas: se ve el piso más bajo que tiene.
    assert v.edificio.piso != base
    d, rotulo = v.planta.resultados(v.edificio.piso)
    assert rotulo == "Mz · Envolvente ELU · kN·m"
    v101 = next(c for c in d.vigas if c.id == _viga(v, "V101"))
    # Los valores verificados de la maqueta: apoyo izquierdo, tramo y apoyo derecho.
    valores = [round(x, 2) for _, x in rotulos(v101, d.maximo)]
    assert valores == [-40.44, 33.01, -56.97]
    assert v101.lado == -1.0  # M+ abajo, M- arriba: del lado traccionado
    # Con y sin valores se ve distinto; en Modelo no hay diagrama.
    con = _imagen(v)
    v.b_valores.setChecked(False)
    assert _imagen(v) != con
    v.ir_a_etapa(etapas.MODELO)
    assert v.planta.resultados is None


def test_el_diagrama_se_guarda_y_sigue_a_lo_elegido(ventana):  # noqa: F811
    v = ventana
    v.calcular()
    piso = v.edificio.piso
    d, _ = v.planta.resultados(piso)
    assert v.planta.resultados(piso)[0] is d
    v.elegir_diagrama("V")
    d, rotulo = v.planta.resultados(piso)
    assert d.clave == "V" and rotulo.startswith("Vy ·")
    v.elegir_plano("xz")
    assert v.planta.resultados(piso)[1].startswith("Vz ·")
    v.elegir_plano("xy")
    # Axil: en las columnas y los muros del piso, con la mayor compresión de la envolvente.
    v.elegir_diagrama("N")
    d, _ = v.planta.resultados(piso)
    en = v.edificio.modelo().en_piso(piso)
    assert not d.vigas and len(d.axiles) == len(en["columnas"]) + len(en["muros"])
    assert all(n < 0 for _, _, n in d.axiles)


def test_deformada_por_combinacion(ventana):  # noqa: F811
    v = ventana
    v.calcular()
    b = v.botones_diagrama["D"]
    assert b.text() == "δ" and not b.isEnabled() and "envolvente" in b.toolTip()
    v.combo.setCurrentText("2.3.1(2): 1.2·D + 1.6·L")
    assert b.isEnabled()
    b.click()
    d, rotulo = v.planta.resultados(v.edificio.piso)
    assert rotulo == "δ · ELU 2 · 1,2 D + 1,6 L · mm"
    mc, i = v.sesion.modelo_calculo(), _viga(v, "V101")
    flecha = mc.diagrama(v.sesion.resultado_edificio(), "vigas", i)["v"] * 1000
    np.testing.assert_allclose(next(c for c in d.vigas if c.id == i).curvas[0], flecha)
    # Al volver a la envolvente se pasa al momento.
    v.combo.setCurrentText("Envolvente ELU")
    assert v.vista.diagrama == "M" and v.botones_diagrama["M"].isChecked()


def test_portico_desde_la_planta(ventana):  # noqa: F811
    v = ventana
    v.calcular()
    v.elegir_portico("1")
    assert v.vista_visible() == "3d"
    v.mostrar_vista("planta")
    assert v.combo_portico.currentData() == "" and v.vista_visible() == "planta"
    v.elegir_portico("")
    assert v.vista_visible() == "planta"


def test_tabla_y_propiedades_dicen_que_combinacion_gobierna(ventana):  # noqa: F811
    v = ventana
    v.calcular()
    t = v.res_edificio.por_elemento
    assert t.titulos == [
        "Viga",
        "Piso",
        "M izq. [kN·m]",
        "M⁺ máx. [kN·m]",
        "M⁻ máx. [kN·m]",
        "M der. [kN·m]",
        "|V| máx. [kN]",
        "Gobierna",
    ]
    fila = next(k for k in range(t.rowCount()) if t.textos[k][0] == "V101")
    textos = [t.data(t.index(fila, c)) for c in range(t.columnCount())]
    assert textos == ["V101", "Piso 1", "−40,44", "33,01", "−56,97", "−56,97", "50,90", "ELU 2"]  # noqa: RUF001
    ayuda = t.data(t.index(fila, 5), Qt.ItemDataRole.ToolTipRole)
    assert ayuda == "ELU 2 · 1,2 D + 1,6 L"
    # |V| es un valor absoluto: sin el color de un signo.
    assert t.data(t.index(fila, 6), Qt.ItemDataRole.ForegroundRole) is None
    esfuerzos, gobierna = v._esfuerzos_edificio("vigas", _viga(v, "V101"))
    assert esfuerzos[0] == "Esfuerzos · Envolvente ELU"
    assert ("M der.", "−56,97 kN·m") in esfuerzos[1]  # noqa: RUF001
    assert gobierna == ("Gobierna", [("M⁻, M⁺, |V|", "ELU 2 · 1,2 D + 1,6 L")])
    # Reacciones y derivas: una fila con el máximo y otra con el mínimo.
    r = v.res_edificio.reacciones
    assert r.rowCount(QModelIndex()) == 2 * len(v.sesion.modelo_calculo().apoyos)
    assert [f[1] for f in r.textos[:2]] == ["máx.", "mín."]
    assert v.res_edificio.derivas.titulos[:2] == ["Piso", "Extremo"]


def test_arbol_con_nombres_cortos(ventana):  # noqa: F811
    v = ventana
    v.calcular()
    a = v.arbol_edificio
    assert a.activo == ("combinaciones", "Envolvente ELU")
    filas = [f for f in etapas.filas_calculo(v.sesion) if f.clave == "combinaciones"]
    assert [(f.codigo, f.detalle) for f in filas[1:]] == [
        ("Env.", "Envolvente ELU"),
        ("ELU 1", "1,4 D"),
        ("ELU 2", "1,2 D + 1,6 L"),
    ]
    assert "artículo 2.3.1(1)" in a._ayuda(filas[2])
    v._item_explorador("resultado", filas[2].nombre)
    assert v.sesion.combinacion == "2.3.1(1): 1.4·D"


def test_lectura_de_las_vigas_y_rotulos_de_una_envolvente():
    assert not al_reves((0, 0), (5, 0)) and al_reves((5, 0), (0, 0))
    assert not al_reves((0, 0), (0, 5)) and al_reves((0, 5), (0, 0))
    s = np.array([0.0, 1.0, 2.0])
    # Con viento, un apoyo tiene momento de los dos signos: se escriben los dos.
    c = CurvaViga(1, (0, 0), (2, 0), s, (np.array([5.0, 9.0, 0.0]), np.array([-8.0, 0, -4])), -1)
    assert rotulos(c, 9.0) == [(0, -8.0), (0, 5.0), (1, 9.0), (2, -4.0)]
    # Un máximo pegado al apoyo no se escribe dos veces.
    c = CurvaViga(1, (0, 0), (2, 0), s, (np.array([45.0, -45.000001, -45.0]),), 1)
    assert rotulos(c, 45.0) == [(0, 45.0), (2, -45.0)]


def test_flexion_horizontal_del_lado_que_tiene_en_planta(ventana):  # noqa: F811
    v = ventana
    v.calcular()
    s, mf = v.sesion, v.edificio.modelo()
    mc, ejes = s.modelo_calculo(), s.resultados_edificio.ejes
    d = armar(mc, mf, v.edificio.piso, s.envolvente_edificio(), ejes, "M", "xz")
    for c in d.vigas:
        z = ejes[mc.barras_de("vigas", c.id)[0]][2]
        t = np.subtract(c.p2, c.p1) * (-1 if al_reves(c.p1, c.p2) else 1)
        assert c.lado * (z[:2] @ np.array([-t[1], t[0]])) > 0


def test_escena_de_la_envolvente(ventana):  # noqa: F811
    v = ventana
    v.calcular()
    s, mf, mc = v.sesion, v.edificio.modelo(), v.sesion.modelo_calculo()
    env = s.envolvente_edificio()
    e = escena3d.armar_edificio(mc, mf, s.resultados_edificio, env, "M", eje="1")
    valores = [round(x.valor, 2) for x in e.etiquetas]
    assert {-40.44, 33.01, -56.97} <= set(valores)
    assert {r.signo for r in e.rellenos} == {1, -1} and len(e.ordenadas)
    assert not escena3d.armar_edificio(mc, mf, s.resultados_edificio, env, "D").deformada
    # De una sola combinación, la envolvente dibuja lo mismo que la combinación.
    s.editar_edificio({"combinaciones": [{"nombre": "U", "factores": {"D": 1.2, "L": 1.6}}]}, "x")
    s.calcular()
    una = escena3d.armar_edificio(mc, mf, s.resultados_edificio, s.envolvente_edificio(), "M")
    sola = escena3d.armar_edificio(mc, mf, s.resultados_edificio, s.resultados_edificio["U"], "M")
    assert sorted(x.valor for x in una.etiquetas) == sorted(x.valor for x in sola.etiquetas)
    assert len(una.rellenos) == len(sola.rellenos)


def test_el_rotulo_no_cambia_la_letra_de_lo_que_sigue():
    """Con una carga en planta a la vista, las cotas y la leyenda quedaban en negrita."""
    imagen = QImage(200, 60, QImage.Format_ARGB32)
    p = QPainter(imagen)
    letra = QFont(p.font().family(), 8)
    p.setFont(letra)
    negrita = QFont(letra)
    negrita.setBold(True)
    edificio._rotulo(p, QPointF(100, 30), "CP1", negrita)
    assert not p.font().bold()
    p.end()
