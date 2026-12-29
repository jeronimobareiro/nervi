# SPDX-License-Identifier: GPL-3.0-or-later
"""Destinos de las losas en la ventana (C8, U11): herramienta *Asignar destino* de la
etapa Cargas, biblioteca de valores, rayado en la planta, árbol y tabla *Destinos*."""

import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
pytest.importorskip("PySide6.QtWidgets", exc_type=ImportError)
pytest.importorskip("pytestqt")

from PySide6.QtCore import QPointF, Qt

from nervi.fisico import ModeloFisico
from nervi.gui import destinos, edificio, etapas
from nervi.gui.sesion import Sesion, documento_ejemplo
from nervi.gui.ventana import Ventana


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


@pytest.fixture(autouse=True)
def preferencias_aparte(tmp_path, monkeypatch):
    from nervi.gui import ajustes

    monkeypatch.setattr(ajustes, "ARCHIVO", str(tmp_path / "preferencias.ini"))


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


def _pantalla(v, x: float, y: float) -> QPointF:
    return v.planta.transformacion().a_pantalla(x, y)


def test_asignar_destino_con_clic_ventana_y_mayus(ventana, qtbot):
    v = ventana
    v.elegir_herramienta("asignar_destino")
    assert v.etapas.checkedId() == etapas.CARGAS
    panel = v.panel_herramienta
    assert panel.lbl_tipo.text() == "ASIGNAR DESTINO"
    assert panel.lista_destinos.isVisible() and not panel.material.isVisible()
    # Sumar Oficinas del catálogo de la norma: sin valor en la biblioteca, queda sin él.
    combo = panel.agregar_destino
    k = combo.findData("oficina")
    combo.setCurrentIndex(k)
    combo.activated.emit(k)
    mf = v.edificio.modelo()
    (of,) = mf.lista("destinos")
    assert of["nombre"] and "valor" not in of and v.planta.dibujo.destino == of["id"]
    # Clic dentro de la primera losa: solo esa toma el destino (un Ctrl+Z).
    dib = v.planta.dibujo
    a = _pantalla(v, 3.0, 2.5)
    dib.presionar(a)
    dib.soltar(a)
    losas = v.edificio.modelo().lista("losas")
    assert [l.get("destino") for l in losas] == [of["id"], None]
    v.sesion.deshacer()
    assert all("destino" not in l for l in v.edificio.modelo().lista("losas"))
    # Ventana que toca las dos.
    dib.presionar(_pantalla(v, 4.0, 2.0))
    dib.soltar(_pantalla(v, 8.0, 3.0))
    assert [l.get("destino") for l in v.edificio.modelo().lista("losas")] == [of["id"]] * 2
    # «Sin destino» con Mayús: todo el piso vuelve a tomar el del piso.
    panel.lista_destinos.setCurrentRow(panel.lista_destinos.count() - 1)
    assert dib.destino is None
    dib.asignar_en(a, a, todo_el_piso=True)
    assert all(l.get("destino") is None for l in v.edificio.modelo().lista("losas"))


def test_valor_en_la_tabla_va_a_la_biblioteca_y_a_las_cargas(ventana):
    v = ventana
    v.elegir_herramienta("asignar_destino")
    panel = v.panel_herramienta
    k = panel.agregar_destino.findData("oficina")
    panel.agregar_destino.activated.emit(k)
    of = v.edificio.modelo().lista("destinos")[0]["id"]
    dib = v.planta.dibujo
    dib.asignar_destino([l["id"] for l in v.edificio.modelo().lista("losas")], of)
    # La tabla Destinos se ve en Cargas; escribir el valor lo guarda en la biblioteca.
    tablas = v.tablas_edificio
    assert tablas.isTabVisible(tablas.indexOf(tablas.editores["destinos"]))
    modelo = tablas.editores["destinos"].modelo
    col = next(k for k, c in enumerate(modelo.columnas) if c.clave == "valor")
    assert modelo.setData(modelo.index(0, col), "2,4")
    assert destinos.biblioteca() == {"oficina": 2.4}
    mf = v.edificio.modelo()
    assert mf.cargas_losa(mf.lista("losas")[0]["id"])["sobrecarga"] == 2.4
    # La columna Norma cita la tabla, sin valores; Losas cuenta las que lo usan.
    fila = {c.clave: modelo.data(modelo.index(0, k)) for k, c in enumerate(modelo.columnas)}
    assert fila["norma"].endswith("Tabla 4.3-1") and fila["losas"] == "2"
    # El árbol de Cargas muestra el destino con su valor.
    filas = etapas.filas_cargas(mf, v.edificio.piso)
    (d,) = [f for f in filas if f.clave == "destinos" and not f.grupo]
    assert d.detalle == "L 2,40 kN/m²" and d.dato == "2 losas"
    # Un proyecto nuevo toma el valor de la biblioteca.
    from nervi.fisico import ModeloFisico

    otro = ModeloFisico()
    i = destinos.agregar_del_catalogo(otro, "oficina", "ASCE 7-16")
    assert otro.elemento("destinos", i)["valor"] == 2.4


def test_columna_destino_en_tablas_de_cargas(ventana):
    v = ventana
    v.ir_a_etapa(etapas.CARGAS)
    editor = v.tablas_edificio.editores["losas"]
    cols = edificio.COLUMNAS["losas"]
    k = next(i for i, c in enumerate(cols) if c.clave == "destino")
    assert not editor.tabla.isColumnHidden(k)
    v.ir_a_etapa(etapas.MODELO)
    assert editor.tabla.isColumnHidden(k)
    assert edificio.TablaFisico(v.edificio, "losas").opciones(cols[k])[0] == destinos.SIN_DESTINO


def test_planta_se_pinta_con_destinos(ventana, qtbot):
    v = ventana
    mf = v.edificio.modelo()
    v.elegir_herramienta("asignar_destino")
    v.panel_herramienta.agregar_destino.activated.emit(
        v.panel_herramienta.agregar_destino.findData("oficina")
    )
    v.planta.dibujo.mover(_pantalla(v, 3.0, 2.5))
    assert v.planta.dibujo.losa_bajo == mf.lista("losas")[0]["id"]
    v.planta.grab()  # pinta sin errores con el rayado y el resaltado
    qtbot.keyClick(v.planta, Qt.Key_Escape)
    assert v.planta.dibujo.herramienta == "seleccionar"


def test_predimensionado_capa_pestana_y_aplicar(ventana, qtbot):
    """Modelo: el botón prende la capa de predimensionado y abre su pestaña; las losas
    de 120 mm de 6 x 5 m quedan debajo de la mínima y se aplican en un Ctrl+Z."""
    from nervi.gui import predimensionado as gp

    v = ventana
    v.ir_a_etapa(etapas.MODELO)
    assert v.b_predim.isVisible() and not v.b_aplicar_predim.isVisible()
    v.b_predim.setChecked(True)
    assert v.edificio.ver_predim and v.b_aplicar_predim.isVisible()
    tablas = v.tablas_edificio
    panel = tablas.predim
    assert tablas.currentWidget() is panel
    assert tablas.tabText(tablas.indexOf(panel)) == gp.titulo(len(panel.filas))
    faltan = [f for f in panel.filas if f.falta]
    assert faltan and all(f.lista for f in faltan)
    assert set(panel.marcadas()) == {(f.lista, f.id) for f in faltan}
    assert v.b_aplicar_predim.text() == f"Aplicar propuestas ({len(faltan)})"
    # La planta pinta la capa (sin errores) y marca en rojo lo que falta.
    v.planta.grab()
    assert v.planta._marcas_predim
    # Desmarcar una deja fuera ese elemento.
    primera = faltan[0]
    panel.marcar(primera.lista, primera.id, False)
    assert v.b_aplicar_predim.text() == f"Aplicar propuestas ({len(faltan) - 1})"
    antes = v.edificio.modelo().a_json()
    v.b_aplicar_predim.click()
    mf = v.edificio.modelo()
    for f in faltan[1:]:
        if f.lista == "losas":
            assert mf.elemento("losas", f.id)["espesor"] == float(f.propuesta)
    if primera.lista == "losas":
        assert mf.elemento("losas", primera.id)["espesor"] == float(primera.actual)
    v.sesion.deshacer()
    assert v.edificio.modelo().a_json() == antes
    # Ver va al elemento.
    k = next(i for i, f in enumerate(panel.filas) if f.lista)
    panel.ver_fila(k)
    assert v.edificio.eleccion == (panel.filas[k].lista, panel.filas[k].id)
    # En Cargas no se ve: la capa se apaga.
    v.ir_a_etapa(etapas.CARGAS)
    assert not v.b_predim.isVisible() and not v.edificio.ver_predim
    v.ir_a_etapa(etapas.MODELO)
    assert v.edificio.ver_predim
