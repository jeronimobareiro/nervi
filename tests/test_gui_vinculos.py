# SPDX-License-Identifier: GPL-3.0-or-later
"""Vínculos con la fundación, articulaciones y combinaciones del edificio desde la
ventana (tarea U5): Propiedades, tablas, herramienta Articulación, ventana Columna y
ventana Combinaciones, cada cambio con un Ctrl+Z (pytest-qt, sin pantalla)."""

import importlib.util
import os
from pathlib import Path

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
pytest.importorskip("PySide6.QtWidgets", exc_type=ImportError)
pytest.importorskip("pytestqt")

from PySide6.QtCore import QCoreApplication, QEvent
from PySide6.QtWidgets import QComboBox, QLineEdit, QPushButton

from nervi.gui import etapas
from nervi.gui.columna import DialogoColumna
from nervi.gui.combinaciones import DialogoCombinaciones, leer_filas
from nervi.gui.dibujo import punto_rotula
from nervi.gui.edificio import TablaFisico, apoyo_de_extremo, en_base
from nervi.gui.sesion import Sesion, documento_ejemplo
from nervi.gui.ventana import Ventana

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
def ventana(qtbot):
    s = Sesion(documento_ejemplo())
    s.editar_fisico(_edificio().a_json(), "Edificio de ejemplo")
    v = Ventana(s)
    v.show()
    qtbot.waitExposed(v)
    v.elegir_modo("edificio")
    v.piso1 = next(p["id"] for p in v.edificio.modelo().lista("pisos") if p["nombre"] == "Piso 1")
    v.edificio.ir_a_piso(v.piso1)
    yield v
    v.sesion.modificado = False
    v.close()
    v.deleteLater()


def _vigentes(prop, tipo) -> list:
    """Los controles ``tipo`` que Propiedades muestra ahora: antes se borran los que
    quedaron de la vez anterior (``deleteLater``)."""
    QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
    return prop.findChildren(tipo)


def _boton(prop, texto: str, n: int = 0) -> QPushButton:
    """El ``n``-ésimo botón segmentado de Propiedades con ese texto."""
    return [b for b in _vigentes(prop, QPushButton) if b.accessibleName() == texto][n]


def _elemento(v, lista, nombre):
    return next(e for e in v.edificio.modelo().lista(lista) if e.get("nombre") == nombre)


# -- Propiedades: extremos de vigas y columnas ---------------------------------------
def test_extremos_de_una_viga_con_su_columna(ventana):
    v = ventana
    viga = _elemento(v, "vigas", "V101")
    mf = v.edificio.modelo()
    assert apoyo_de_extremo(mf, viga, 1) == "CA1"
    assert apoyo_de_extremo(mf, viga, 2) == "CB1"
    v.edificio.elegir("vigas", viga["id"])
    prop = v.prop_edificio
    assert _boton(prop, "Continuo", 0).isChecked() and _boton(prop, "Continuo", 1).isChecked()
    _boton(prop, "Articulado", 1).click()  # extremo 2
    assert v.edificio.modelo().elemento("vigas", viga["id"]).get("articulada_p2") is True
    assert "articulada_p1" not in v.edificio.modelo().elemento("vigas", viga["id"])
    assert _boton(prop, "Articulado", 1).isChecked()
    v.deshacer()
    assert "articulada_p2" not in v.edificio.modelo().elemento("vigas", viga["id"])


def test_extremos_de_una_columna(ventana):
    v = ventana
    col = _elemento(v, "columnas", "CA1")
    v.edificio.elegir("columnas", col["id"])
    prop = v.prop_edificio
    # El 0 es el vínculo con la fundación, el 1 la base y el 2 la cabeza.
    _boton(prop, "Articulado", 2).click()
    assert v.edificio.modelo().elemento("columnas", col["id"]).get("articulada_cabeza") is True
    _boton(prop, "Continuo", 1).click()
    assert "articulada_cabeza" not in v.edificio.modelo().elemento("columnas", col["id"])


# -- Propiedades: vínculo con la fundación ------------------------------------------
def test_vinculo_solo_en_lo_que_arranca_en_la_base(ventana):
    v = ventana
    mf = v.edificio.modelo()
    abajo = _elemento(v, "columnas", "CA1")
    piso2 = next(p["id"] for p in mf.lista("pisos") if p["nombre"] == "Piso 2")
    arriba = next(c for c in mf.lista("columnas") if c["desde"] == v.piso1)
    assert en_base(mf, abajo) and not en_base(mf, arriba)
    v.edificio.ir_a_piso(piso2)
    v.edificio.elegir("columnas", arriba["id"])
    assert not [b for b in v.prop_edificio.findChildren(QPushButton) if b.text() == "Empotrado"]
    v.edificio.ir_a_piso(v.piso1)
    v.edificio.elegir("columnas", abajo["id"])
    assert _boton(v.prop_edificio, "Empotrado").isChecked()


def test_vinculo_articulado_y_elastico_con_resortes(ventana):
    v = ventana
    col = _elemento(v, "columnas", "CA1")
    v.edificio.elegir("columnas", col["id"])
    prop = v.prop_edificio
    _boton(prop, "Articulado", 0).click()
    assert v.edificio.modelo().elemento("columnas", col["id"])["apoyo"] == "articulado"
    # Elástico: primero se escriben los resortes; hasta entonces no cambia nada.
    _boton(prop, "Elástico").click()
    assert v.edificio.modelo().elemento("columnas", col["id"])["apoyo"] == "articulado"
    campos = [c for c in _vigentes(prop, QLineEdit) if c.accessibleName().startswith("Resorte")]
    assert len(campos) == 6
    campos[2].setText("2,5e6")
    campos[2].editingFinished.emit()
    el = v.edificio.modelo().elemento("columnas", col["id"])
    assert el["apoyo"] == "elastico" and el["resortes"] == [0.0, 0.0, 2.5e6, 0.0, 0.0, 0.0]
    # Cambiar un resorte: un Ctrl+Z por cambio.
    campos = [c for c in _vigentes(prop, QLineEdit) if c.accessibleName().startswith("Resorte")]
    campos[0].setText("1000")
    campos[0].editingFinished.emit()
    assert v.edificio.modelo().elemento("columnas", col["id"])["resortes"][0] == 1000.0
    v.deshacer()
    assert v.edificio.modelo().elemento("columnas", col["id"])["resortes"][0] == 0.0
    # Todos en cero no vale: queda el motivo y no cambia.
    campos = [c for c in _vigentes(prop, QLineEdit) if c.accessibleName().startswith("Resorte")]
    for c in campos:
        c.setText("0")
    campos[-1].editingFinished.emit()
    assert "mayor que cero" in prop.lbl_error.text()
    assert v.edificio.modelo().elemento("columnas", col["id"])["resortes"][2] == 2.5e6
    # Empotrado quita el vínculo y los resortes.
    _boton(prop, "Empotrado").click()
    el = v.edificio.modelo().elemento("columnas", col["id"])
    assert "apoyo" not in el and "resortes" not in el


def test_vinculo_de_un_muro(ventana):
    v = ventana
    muro = v.edificio.modelo().lista("muros")[0]
    v.edificio.elegir("muros", muro["id"])
    _boton(v.prop_edificio, "Articulado").click()
    assert v.edificio.modelo().elemento("muros", muro["id"])["apoyo"] == "articulado"


# -- Tablas ---------------------------------------------------------------------------
def test_tablas_con_vinculo_y_articulaciones(ventana):
    v = ventana
    t = TablaFisico(v.edificio, "vigas")
    titulos = [c.titulo for c in t.columnas]
    assert {"Art. 1", "Art. 2"} <= set(titulos)
    j = titulos.index("Art. 1")
    i = t.index(0, j)
    assert t.data(i) == "Continuo"
    assert t.opciones(t.columnas[j]) == ["Continuo", "Articulado"]
    assert t.setData(i, "Articulado")
    assert t.data(t.index(0, j)) == "Articulado"
    assert t.setData(t.index(0, j), "Continuo")
    assert "articulada_p1" not in v.edificio.modelo().elemento("vigas", t.id_de_fila(0))

    c = TablaFisico(v.edificio, "columnas")
    titulos = [x.titulo for x in c.columnas]
    k = titulos.index("Vínculo")
    assert c.data(c.index(0, k)) == "Empotrado"
    assert c.setData(c.index(0, k), "Articulado")
    assert v.edificio.modelo().elemento("columnas", c.id_de_fila(0))["apoyo"] == "articulado"
    # Elástico sin resortes: se piden en Propiedades y no cambia nada.
    mensajes = []
    v.edificio.mensaje.connect(mensajes.append)
    assert not c.setData(c.index(0, k), "Elástico")
    assert "resortes" in mensajes[-1]


def test_columnas_de_carga_no_muestran_vinculos(ventana):
    # En Cargas se ven solo las cargas: el vínculo y las articulaciones son del Modelo.
    assert "apoyo" not in etapas.COLUMNAS_EN_CARGAS
    assert not {"articulada_p1", "articulada_base"} & set(etapas.COLUMNAS_EN_CARGAS)


# -- Herramienta Articulación y planta -------------------------------------------------
def test_herramienta_articulacion(ventana):
    v = ventana
    planta = v.planta
    dib = planta.dibujo
    v.elegir_herramienta("articular")
    assert dib.herramienta == "articular"
    viga = _elemento(v, "vigas", "V101")  # de (0, 0) a (6, 0)
    t = planta.transformacion()
    cerca_p1 = t.a_pantalla(0.8, 0.0)
    assert dib.extremo_en(cerca_p1)[1] == 1
    assert dib.extremo_en(t.a_pantalla(5.0, 0.0))[1] == 2
    assert dib.extremo_en(t.a_pantalla(3.0, 2.5)) is None  # en el medio de la losa
    dib.presionar(cerca_p1)
    assert v.edificio.modelo().elemento("vigas", viga["id"]).get("articulada_p1") is True
    dib.presionar(cerca_p1)
    assert "articulada_p1" not in v.edificio.modelo().elemento("vigas", viga["id"])
    v.deshacer()
    assert v.edificio.modelo().elemento("vigas", viga["id"]).get("articulada_p1") is True
    planta.grab()  # dibuja la rótula y la vista previa sin errores


def test_rotula_en_la_cara_de_la_columna(ventana):
    v = ventana
    mf = v.edificio.modelo()
    viga = _elemento(v, "vigas", "V101")
    # Columna de 40 cm: la cara está a 0,20 m del eje, y el círculo a su radio de ella.
    assert punto_rotula(mf, v.piso1, viga, 1, 0.1) == pytest.approx((0.3, 0.0))
    assert punto_rotula(mf, v.piso1, viga, 2, 0.1) == pytest.approx((5.7, 0.0))


def test_planta_con_vinculos(ventana):
    v = ventana
    col = _elemento(v, "columnas", "CA1")
    v.edificio.aplicar(lambda m: m.editar("columnas", col["id"], apoyo="articulado"), "x")
    v.edificio.aplicar(
        lambda m: m.editar("columnas", col["id"], articulada_base=True, articulada_cabeza=True),
        "y",
    )
    v.planta.grab()


# -- Ventana Columna ---------------------------------------------------------------------
def test_ventana_columna_con_extremos(ventana, qtbot):
    v = ventana
    col = _elemento(v, "columnas", "CA1")
    d = DialogoColumna(v.edificio, col["id"], v)
    qtbot.addWidget(d)
    d.extremos["articulada_base"][True].click()
    d.aplicar()
    el = v.edificio.modelo().elemento("columnas", col["id"])
    assert el.get("articulada_base") is True and "articulada_cabeza" not in el
    v.deshacer()
    assert "articulada_base" not in v.edificio.modelo().elemento("columnas", col["id"])


# -- Combinaciones ------------------------------------------------------------------------
def test_leer_filas():
    assert leer_filas([("A", "servicio", {"D": "1", "L": " "})]) == [
        {"nombre": "A", "factores": {"D": 1.0}, "estado": "servicio"}
    ]
    for filas, motivo in (
        ([(" ", "resistencia", {"D": "1"})], "falta el nombre"),
        ([("A", "resistencia", {"D": "1"}), ("A", "resistencia", {"D": "1"})], "repetido"),
        ([("D", "resistencia", {"D": "1"})], "como un caso"),
        ([("A", "resistencia", {"D": "x"})], "no es un número"),
        ([("A", "resistencia", {"D": ""})], "al menos un factor"),
    ):
        with pytest.raises(ValueError, match=motivo):
            leer_filas(filas)


def test_boton_combinaciones_solo_en_cargas(ventana):
    v = ventana
    assert not v.b_combinaciones.isVisible()
    v.ir_a_etapa(etapas.CARGAS)
    assert v.b_combinaciones.isVisible()
    v.ir_a_etapa(etapas.CALCULO)
    assert not v.b_combinaciones.isVisible()


def test_combinaciones_propias_y_de_la_norma(ventana, qtbot):
    v = ventana
    s = v.sesion
    s.editar_edificio({"modal": {"n_modos": 6}}, "masa propia")
    de_norma = s.combinaciones_edificio()
    d = v.editar_combinaciones()
    qtbot.addWidget(d)
    assert v.etapas.checkedId() == etapas.CARGAS
    assert d.origen == "norma" and d.tabla.rowCount() == len(de_norma)
    assert not d.b_agregar.isEnabled()
    # Propias: se parte de las de la norma.
    d.b_propias.click()
    assert d.origen == "propias" and d.tabla.rowCount() == len(de_norma)
    d.tabla.item(0, 0).setText("Mi 1,4 D")
    d.agregar()
    fila = d.tabla.rowCount() - 1
    d.tabla.item(fila, 0).setText("Servicio")
    estado = d.tabla.cellWidget(fila, 1)
    assert isinstance(estado, QComboBox)
    estado.setCurrentIndex(estado.findData("servicio"))
    col_d, col_l = 2 + d.casos.index("D"), 2 + d.casos.index("L")
    d.tabla.item(fila, col_d).setText("1")
    d.tabla.item(fila, col_l).setText("1")
    assert d.aplicar()
    combs = s.edificio["combinaciones"]
    assert combs[0]["nombre"] == "Mi 1,4 D"
    assert combs[-1] == {
        "nombre": "Servicio",
        "factores": {"D": 1.0, "L": 1.0},
        "estado": "servicio",
    }
    assert s.edificio["modal"] == {"n_modos": 6}  # la masa modal no se toca
    assert list(s.combinaciones_edificio())[-1] == "Servicio"
    # Un valor inválido no cambia nada y deja el motivo en el pie.
    d.tabla.item(fila, col_d).setText("")
    d.tabla.item(fila, col_l).setText("")
    assert not d.aplicar()
    assert "al menos un factor" in d.lbl_error.text()
    assert s.edificio["combinaciones"][-1]["factores"] == {"D": 1.0, "L": 1.0}
    d.reject()
    # Volver a las de la norma: un Ctrl+Z las recupera.
    d = v.editar_combinaciones()
    qtbot.addWidget(d)
    assert d.origen == "propias"
    d.b_norma.click()
    d.aceptar()
    assert "combinaciones" not in s.edificio and s.edificio["modal"] == {"n_modos": 6}
    assert s.combinaciones_edificio() == de_norma
    v.deshacer()
    assert s.edificio["combinaciones"][-1]["nombre"] == "Servicio"


def test_combinaciones_mover_duplicar_quitar_y_traer(ventana, qtbot):
    v = ventana
    d = DialogoCombinaciones(v.sesion, v)
    qtbot.addWidget(d)
    d.poner_origen("propias")
    n = d.tabla.rowCount()
    primera, segunda = d.tabla.item(0, 0).text(), d.tabla.item(1, 0).text()
    d.tabla.selectRow(0)
    d.mover(1)
    assert d.tabla.item(1, 0).text() == primera and d.tabla.item(0, 0).text() == segunda
    d.duplicar()
    assert d.tabla.rowCount() == n + 1 and d.tabla.item(2, 0).text() == f"{primera} (copia)"
    d.quitar()
    assert d.tabla.rowCount() == n
    d.traer_norma()
    assert d.tabla.rowCount() == 2 * n
    assert d.tabla.item(n, 0).text().endswith("(2)")  # nombre libre
    assert d.aplicar()
    assert len(v.sesion.edificio["combinaciones"]) == 2 * n


def test_arbol_dice_si_las_combinaciones_son_propias():
    from nervi.idealizacion import combinaciones

    mf = _edificio()
    filas = etapas.filas_cargas(mf, None, combinaciones(), "ASCE 7-16", propias=True)
    assert {f.detalle for f in filas if f.clave == "combinaciones" and not f.grupo} == {"propia"}
