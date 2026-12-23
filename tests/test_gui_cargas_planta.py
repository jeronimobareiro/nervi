# SPDX-License-Identifier: GPL-3.0-or-later
"""Cargas en planta en la ventana (U19, #78): herramientas de la etapa Cargas, dibujo
en la planta, elección, Propiedades, árbol y tabla *Cargas en planta*."""

import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
pytest.importorskip("PySide6.QtWidgets", exc_type=ImportError)
pytest.importorskip("pytestqt")

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QLabel

from nervi.fisico import ModeloFisico
from nervi.gui import arbol, edificio, etapas
from nervi.gui.sesion import Sesion, documento_ejemplo
from nervi.gui.ventana import Ventana


@pytest.fixture(autouse=True)
def preferencias_aparte(tmp_path, monkeypatch):
    from nervi.gui import ajustes

    monkeypatch.setattr(ajustes, "ARCHIVO", str(tmp_path / "preferencias.ini"))


def _edificio() -> tuple[ModeloFisico, int]:
    """Dos losas de 6 x 5 m entre vigas, con la del medio compartida."""
    mf = ModeloFisico()
    pb = mf.agregar_piso("Planta baja", 0.0)
    p1 = mf.agregar_piso("Piso 1", 3.0, permanente=1.5, sobrecarga=2.0)
    h = mf.agregar_material("H-25", "hormigon", fc=25.0)
    c = mf.agregar_seccion("C 30x30", "rectangular", b=300.0, h=300.0)
    v = mf.agregar_seccion("V 20x50", "rectangular", b=200.0, h=500.0)
    for x in (0, 6, 12):
        for y in (0, 5):
            mf.agregar_columna((x, y), pb, p1, c, h)
    for a, b in [
        ((0, 0), (6, 0)),
        ((6, 0), (12, 0)),
        ((12, 0), (12, 5)),
        ((12, 5), (6, 5)),
        ((6, 5), (0, 5)),
        ((0, 5), (0, 0)),
        ((6, 0), (6, 5)),
    ]:
        mf.agregar_viga(p1, a, b, v, h)
    mf.agregar_losa(p1, [(0, 0), (6, 0), (6, 5), (0, 5)], 120.0, h)
    mf.agregar_losa(p1, [(6, 0), (12, 0), (12, 5), (6, 5)], 120.0, h)
    return mf, p1


@pytest.fixture
def ventana(qtbot):
    mf, p1 = _edificio()
    s = Sesion(documento_ejemplo())
    s.editar_fisico(mf.a_json(), "Edificio")
    v = Ventana(s)
    v.resize(1400, 900)
    v.show()
    qtbot.waitExposed(v)
    v.elegir_modo("edificio")
    v.edificio.ir_a_piso(p1)
    yield v
    v.sesion.modificado = False
    v.close()
    v.deleteLater()


def _cargas(v) -> list[dict]:
    return v.edificio.modelo().lista("cargas")


def _textos(prop) -> list[str]:
    """Textos del panel de propiedades: título, nombre y etiquetas de sus filas."""
    textos = [prop.lbl_tipo.text(), prop.lbl_nombre.text()]
    for k in range(prop.form.count()):
        w = prop.form.itemAt(k).widget()
        if w is not None:
            textos += [e.text() for e in [w, *w.findChildren(QLabel)] if isinstance(e, QLabel)]
    return textos


def test_herramientas_solo_en_la_etapa_cargas(ventana):
    v = ventana
    visibles = {c for c, b in v.botones_herramienta.items() if b.isVisible()}
    assert "vigas" in visibles and not visibles & set(etapas.HERRAMIENTAS_CARGAS_EDIFICIO)
    # Elegir una herramienta de cargas pasa a la etapa Cargas.
    v.elegir_herramienta("carga_zona")
    assert v.etapas.checkedId() == etapas.CARGAS
    assert v.planta.dibujo.herramienta == "carga_zona"
    visibles = {c for c, b in v.botones_herramienta.items() if b.isVisible()}
    assert visibles == {"seleccionar", *etapas.HERRAMIENTAS_CARGAS_EDIFICIO}
    boton = v.botones_herramienta["carga_lineal"]
    assert boton.toolTip() == "Carga lineal" and boton.text() == ""
    # De vuelta en Modelo la herramienta de cargas se suelta.
    v.ir_a_etapa(etapas.MODELO)
    assert v.planta.dibujo.herramienta == "seleccionar"


def test_dibujar_cargas_con_un_ctrl_z_cada_una(ventana, qtbot):
    v = ventana
    dib = v.planta.dibujo
    v.elegir_herramienta("carga_puntual")
    assert v.pila_prop.currentWidget() is v.panel_herramienta
    assert v.panel_herramienta.lbl_tipo.text() == "CARGA PUNTUAL"
    dib.fijar((6.0, 2.0))
    (c,) = _cargas(v)
    assert c["punto"] == [6.0, 2.0] and c["valor"] == 10.0 and c["caso"] == "permanente"
    # Lineal: tramos encadenados, con el caso y los valores del panel.
    v.elegir_herramienta("carga_lineal")
    panel = v.panel_herramienta
    panel.caso.setCurrentIndex(panel.caso.findData("sobrecarga"))
    panel.caso.activated.emit(panel.caso.currentIndex())
    panel.valor.setText("4,5")
    panel.valor.editingFinished.emit()
    panel.valor_fin.setText("9")
    panel.valor_fin.editingFinished.emit()
    for q in [(1.0, 3.0), (5.0, 3.0), (5.0, 1.0)]:
        dib.fijar(q)
    qtbot.keyClick(v.planta, Qt.Key_Escape)
    lineales = [x for x in _cargas(v) if x.get("p1") is not None]
    assert [(x["p1"], x["p2"]) for x in lineales] == [
        ([1.0, 3.0], [5.0, 3.0]),
        ([5.0, 3.0], [5.0, 1.0]),
    ]
    assert all(x["caso"] == "sobrecarga" and x["valor"] == 4.5 for x in lineales)
    assert all(x["valor_fin"] == 9.0 for x in lineales)
    # Zona: un clic dentro del paño lo carga entero.
    v.elegir_herramienta("carga_zona")
    dib.fijar((9.0, 2.5))
    zona = _cargas(v)[-1]
    assert sorted(map(tuple, zona["contorno"])) == [(6, 0), (6, 5), (12, 0), (12, 5)]
    assert "valor_fin" not in zona or zona["valor_fin"] is None
    assert len(_cargas(v)) == 4
    v.sesion.deshacer()
    assert len(_cargas(v)) == 3
    v.planta.grab()  # se dibuja sin errores


def test_carga_elegida_en_planta_propiedades_arbol_y_tabla(ventana):
    v = ventana
    v.ir_a_etapa(etapas.CARGAS)
    zona = [(8, 1), (11, 1), (11, 4), (8, 4)]
    v.edificio.aplicar(lambda mf: mf.agregar_carga(2, "permanente", 3.0, contorno=zona), "Zona")
    t = v.planta.transformacion()
    assert v.planta.elemento_en(t.a_pantalla(9.0, 2.0)) == ("cargas", 1)
    assert v.planta.elemento_en(t.a_pantalla(7.0, 2.0)) == ("losas", 2)
    v.edificio.elegir("cargas", 1)
    prop = v.prop_edificio
    textos = _textos(prop)
    assert "CARGA EN ZONA" in textos and "CZ1" in textos
    assert "SE REPARTE A" in textos and "27,0 kN" in textos and "L2" in textos
    # Lo que reciben las vigas suma la resultante (equilibrio exacto).
    reparto = v.edificio.reparto()
    assert sum(reparto.de_carga(1).values()) == pytest.approx(27.0)
    # Árbol: sección Cargas en planta, y un clic elige la carga.
    filas = etapas.filas_cargas(v.edificio.modelo(), 2)
    fila = next(f for f in filas if f.clave == "cargas_planta" and not f.grupo)
    assert fila.codigo == "CZ1" and fila.dato == "3,00 kN/m²"
    assert arbol.LISTA_DE_SECCION[fila.clave] == "cargas"
    # Tabla: la pestaña se ve en Cargas, con lo calculado.
    v.mostrar_tabla_edificio("cargas")
    tabla = v.tablas_edificio.editores["cargas"].modelo
    assert tabla.rowCount() == 1
    columnas = [c.clave for c in edificio.COLUMNAS["cargas"]]
    celda = {c: tabla.index(0, k).data() for k, c in enumerate(columnas)}
    assert celda["forma"] == "En zona" and celda["caso"] == "D" and celda["sobre"] == "L2"
    assert celda["medida"] == "9,00 m²" and celda["resultante"] == "27,0"
    # Se edita el caso y los puntos; lo calculado no.
    assert not tabla.flags(tabla.index(0, columnas.index("resultante"))) & Qt.ItemIsEditable
    assert tabla.setData(tabla.index(0, columnas.index("caso")), "L")
    assert v.edificio.modelo().elemento("cargas", 1)["caso"] == "sobrecarga"
    assert tabla.setData(tabla.index(0, columnas.index("puntos")), "8, 1; 10, 1; 10, 4; 8, 4")
    assert v.edificio.modelo().elemento("cargas", 1)["contorno"][1] == [10.0, 1.0]
    assert not tabla.setData(tabla.index(0, columnas.index("puntos")), "8, 1; 10, 1")


def test_supr_en_cargas_borra_solo_cargas(ventana):
    v = ventana
    v.ir_a_etapa(etapas.CARGAS)
    v.edificio.aplicar(
        lambda mf: mf.agregar_carga(2, "permanente", 20.0, punto=(6.0, 2.5)), "Puntual"
    )
    t = v.planta.transformacion()
    # Sobre la viga, la carga se elige primero.
    assert v.planta.elemento_en(t.a_pantalla(6.0, 2.5)) == ("cargas", 1)
    v.edificio.elegir_varios([("vigas", 7), ("cargas", 1)])
    assert v.planta.borrar_eleccion()
    mf = v.edificio.modelo()
    assert mf.lista("cargas") == [] and len(mf.lista("vigas")) == 7
    # En Modelo las cargas no se ven ni se eligen.
    v.edificio.aplicar(lambda m: m.agregar_carga(2, "permanente", 1.0, punto=(3, 3)), "P")
    v.ir_a_etapa(etapas.MODELO)
    assert v.planta.elemento_en(t.a_pantalla(3.0, 3.0)) == ("losas", 1)


def test_viga_muestra_la_fuerza_que_recibe(ventana):
    v = ventana
    v.ir_a_etapa(etapas.CARGAS)
    v.edificio.aplicar(
        lambda mf: mf.agregar_carga(2, "permanente", 20.0, punto=(6.0, 2.5)), "Puntual"
    )
    v.edificio.elegir("vigas", 7)
    textos = _textos(v.prop_edificio)
    assert "CARGAS QUE RECIBE" in textos
    diagrama = v.prop_edificio.findChild(edificio.DiagramaCarga)
    assert diagrama.fuerzas == [(pytest.approx(2.5), pytest.approx(20.0))]
    diagrama.grab()


def test_lo_que_no_llega_a_ningun_apoyo_se_ve(ventana):
    v = ventana
    v.ir_a_etapa(etapas.CARGAS)
    # Medio tabique sale de la planta: 3 m x 4 kN/m sin apoyo.
    v.edificio.aplicar(
        lambda mf: mf.agregar_carga(2, "permanente", 4.0, p1=(-3.0, 2.0), p2=(3.0, 2.0)), "L"
    )
    v.edificio.elegir("cargas", 1)
    textos = _textos(v.prop_edificio)
    assert "Sin apoyo" in textos and "12,0 kN" in textos
    v.planta.grab()
