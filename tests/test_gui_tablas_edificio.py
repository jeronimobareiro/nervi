# SPDX-License-Identifier: GPL-3.0-or-later
"""Propiedades con unidades y cruces de ejes, tablas que siguen a la elección y exportar a
planilla (aprobado con maqueta el 22/12/2026)."""

import math
import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
pytest.importorskip("PySide6.QtWidgets", exc_type=ImportError)
pytest.importorskip("pytestqt")

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QLabel, QLineEdit
from test_gui_edificio import ventana  # noqa: F401  (edificio de ejemplo)
from test_planilla import _leer

from nervi.gui import ajustes
from nervi.gui.cruces import CrucesDeEjes
from nervi.gui.edificio import COLUMNAS, leer_punto, texto_punto
from nervi.gui.etapas import CALCULO, CARGAS, MODELO


@pytest.fixture(autouse=True)
def preferencias_aparte(tmp_path, monkeypatch):
    monkeypatch.setattr(ajustes, "ARCHIVO", str(tmp_path / "preferencias.ini"))


EJES = [
    {"nombre": "1", "p1": [0.0, 0.0], "p2": [12.0, 0.0]},
    {"nombre": "A", "p1": [0.0, -1.0], "p2": [0.0, 6.0]},
    {"nombre": "B", "p1": [6.0, -1.0], "p2": [6.0, 6.0]},
]


def test_cruces_de_ejes():
    c = CrucesDeEjes(EJES, 0.001)
    assert c.nombre((0.0, 0.0)) == "A-1" and c.nombre((6.0, 0.0005)) == "B-1"
    # Corrido del cruce, o sobre un solo eje, no se nombra.
    assert c.nombre((6.0, 0.01)) == "" and c.nombre((3.0, 0.0)) == ""
    assert c.punto("b-1") == (6.0, 0.0) == c.punto("1-B")
    assert c.punto("A-B") is None and c.punto("Z-9") is None


@pytest.mark.parametrize("p", [[6.0, 0.0], [-1.25, 3.3333333333333335], [0.1 + 0.2, 1e-9]])
def test_un_punto_sin_tocar_no_cambia(p):
    assert leer_punto(texto_punto(p)) == p


def _col(lista, clave):
    return next(k for k, c in enumerate(COLUMNAS[lista]) if c.clave == clave)


def test_tabla_de_vigas_en_ejes_y_con_unidades(ventana):  # noqa: F811
    v = ventana
    editor = v.tablas_edificio.editores["vigas"]
    t = editor.modelo
    titulos = [t.headerData(k, Qt.Horizontal) for k in range(t.columnCount())]
    assert titulos[1:7] == ["Nombre", "Inicio [m]", "Fin [m]", "Largo [m]", "Sección", "b × h [cm]"]
    assert editor.tabla.isColumnHidden(0)
    fila = next(k for k in range(t.rowCount()) if t.data(t.index(k, 1)) == "V101")
    textos = [t.data(t.index(fila, k)) for k in range(2, 7)]
    assert textos[:3] == ["A-1", "B-1", "6,00"] and textos[4] == "25 × 50"
    assert "6,00 ; 0,00" in t.data(t.index(fila, 3), Qt.ToolTipRole)
    # Se edita con otro cruce, que es el punto exacto.
    assert t.setData(t.index(fila, 3), "C-1")
    id = t.id_de_fila(fila)
    assert v.edificio.modelo().elemento("vigas", id)["p2"] == [12.0, 0.0]
    assert not t.setData(t.index(fila, 3), "Z-9")
    # Lo que se calcula no se edita.
    assert not t.flags(t.index(fila, _col("vigas", "largo"))) & Qt.ItemIsEditable


def test_propiedades_de_una_viga(ventana, qtbot):  # noqa: F811
    v = ventana
    viga = v.edificio.modelo().en_piso(v.edificio.piso)["vigas"][0]
    v.edificio.elegir("vigas", viga["id"])
    qtbot.wait(20)
    p = v.prop_edificio
    textos = [w.text() for w in p.findChildren(QLabel) if w.isVisibleTo(p)]
    assert "A-1" in textos and "B-1" in textos and "6,00 m" in textos and "25 × 50 cm" in textos
    assert any(t.startswith("Extremo A-1 · ") for t in textos)
    # Tocar el campo sin escribir nada no cambia el modelo.
    antes = v.edificio.modelo().a_json()
    for campo in p.findChildren(QLineEdit):
        campo.editingFinished.emit()
    assert v.edificio.modelo().a_json() == antes


def test_la_pestana_sigue_a_lo_elegido(ventana):  # noqa: F811
    v = ventana
    t = v.tablas_edificio
    losa = v.edificio.modelo().en_piso(v.edificio.piso)["losas"][0]["id"]
    v.edificio.elegir("losas", losa)
    assert t.currentWidget() is t.editores["losas"]
    # Elegir desde la revisión no saca de la revisión.
    t.mostrar("revision")
    v.edificio.elegir("vigas", v.edificio.modelo().lista("vigas")[0]["id"])
    assert t.currentWidget() is t.revision


def test_mas_guarda_las_tablas_menos_usadas(ventana, qtbot):  # noqa: F811
    v = ventana
    v.ir_a_etapa(CARGAS)
    v.ir_a_etapa(MODELO)
    t = v.tablas_edificio
    secciones = t.indexOf(t.editores["secciones"])
    assert not t.isTabVisible(secciones)
    t.menu_mas.aboutToShow.emit()
    opciones = {a.text().split("\t")[0]: a for a in t.menu_mas.actions()}
    assert list(opciones) == ["Ejes", "Huecos", "Materiales", "Secciones"]
    opciones["Secciones"].trigger()
    assert t.currentWidget() is t.editores["secciones"] and t.isTabVisible(secciones)
    t.mostrar("vigas")
    assert not t.isTabVisible(secciones)
    # «Más» no tiene página: nunca queda elegida.
    t.setCurrentWidget(t.mas)
    assert t.currentWidget() is not t.mas
    v.ir_a_etapa(CARGAS)
    assert not t.isTabVisible(t.indexOf(t.mas))


def test_resultados_en_pestanas_de_primer_nivel(ventana):  # noqa: F811
    v = ventana
    assert v.calcular()
    r = v.res_edificio
    assert [r.tabText(k) for k in range(3)] == ["Vigas", "Columnas", "Muros"]
    r.setCurrentIndex(1)
    assert r.lista == "columnas" and r.tabla_elementos.isVisible()
    assert r.por_elemento.titulos[0] == "Columna"


def test_exportar_todas_las_tablas(ventana, tmp_path):  # noqa: F811
    v = ventana
    ruta = tmp_path / "edificio.xlsx"
    assert v.exportar_tablas(ruta)
    sin_resultados = len(v.tablas_edificio.planillas())
    hojas = [h.nombre for h in v.tablas_edificio.planillas()]
    vigas = _leer(ruta, hojas.index("Vigas") + 1)
    # Las de todos los pisos, con el cruce y las coordenadas.
    assert vigas["A2"] == "V101" and vigas["B2"] == "A-1" and vigas["C2"] == 0.0
    assert f"A{len(v.edificio.modelo().lista('vigas')) + 1}" in vigas
    assert v.calcular()
    v.ir_a_etapa(CALCULO)
    assert v.exportar_tablas(ruta)
    esfuerzos = _leer(ruta, sin_resultados + 1)
    assert esfuerzos["B1"] == "Viga" and isinstance(esfuerzos["D2"], float)


def test_cargas_en_planta_sin_redondear_y_en_la_planilla(ventana):  # noqa: F811
    """Las cargas en planta (U19) siguen la misma regla: se leen cortas, se editan
    completas y confirmar una celda sin cambiarla no toca el modelo."""
    v = ventana
    v.ir_a_etapa(CARGAS)
    piso = v.edificio.piso
    p1, p2 = [1.23456789, 1.0], [4.0, 1.00000012]
    v.edificio.aplicar(
        lambda mf: mf.agregar_carga(piso, "permanente", 3.14159265, valor_fin=6.0, p1=p1, p2=p2),
        "Lineal",
    )
    antes = dict(v.edificio.modelo().lista("cargas")[0])
    v.edificio.elegir("cargas", antes["id"])
    t = v.tablas_edificio
    assert t.currentWidget() is t.editores["cargas"]
    tabla = t.editores["cargas"].modelo
    claves = [c.clave for c in COLUMNAS["cargas"]]
    for clave in ("valor", "valor_fin", "puntos"):
        i = tabla.index(0, claves.index(clave))
        assert not tabla.setData(i, i.data(Qt.EditRole))
    assert v.edificio.modelo().lista("cargas")[0] == antes
    assert tabla.index(0, claves.index("valor")).data() == "3,14159"
    hoja = next(h for h in t.planillas() if h.nombre == "Cargas en planta")
    fila = dict(zip(hoja.titulos, hoja.filas[0], strict=True))
    assert fila["Valor"] == 3.14159265 and fila["Valor fin"] == 6.0
    assert fila["Resultante [kN]"] == pytest.approx((3.14159265 + 6) / 2 * math.dist(p1, p2))
    v.sesion.modificado = False
