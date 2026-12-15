# SPDX-License-Identifier: GPL-3.0-or-later
"""Huecos en las losas en la ventana (#148): herramienta Hueco de la etapa Modelo,
dibujo en la planta, elección, tablas, árbol y vista 3D."""

import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
pytest.importorskip("PySide6.QtWidgets", exc_type=ImportError)
pytest.importorskip("pytestqt")

from PySide6.QtCore import Qt

from nervi.fisico import ModeloFisico
from nervi.gui import escena3d
from nervi.gui.edificio import filas_arbol
from nervi.gui.sesion import Sesion, documento_ejemplo
from nervi.gui.ventana import Ventana


@pytest.fixture(autouse=True)
def preferencias_aparte(tmp_path, monkeypatch):
    from nervi.gui import ajustes

    monkeypatch.setattr(ajustes, "ARCHIVO", str(tmp_path / "preferencias.ini"))


def _edificio() -> tuple[ModeloFisico, int]:
    """Dos paños de 6 x 5 cerrados por vigas: el de la izquierda con losa, el de la
    derecha sin losa (la caja de una escalera)."""
    mf = ModeloFisico()
    mf.agregar_piso("Planta baja", 0.0)
    p1 = mf.agregar_piso("Piso 1", 3.0)
    h = mf.agregar_material("H-25", "hormigon", fc=25.0)
    v = mf.agregar_seccion("V 20x50", "rectangular", b=200.0, h=500.0)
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


def _modelo(v):
    return v.edificio.modelo()


def test_herramienta_hueco_en_un_pano_y_dentro_de_una_losa(ventana, qtbot):
    v = ventana
    dib = v.planta.dibujo
    v.elegir_herramienta("huecos")
    assert dib.herramienta == "huecos"
    boton = v.botones_herramienta["huecos"]
    assert boton.toolTip().startswith("Hueco") and boton.text() == ""
    # Clic en el paño sin losa: el paño entero es un hueco.
    dib.fijar((9.0, 2.5))
    huecos = _modelo(v).lista("huecos")
    assert len(huecos) == 1
    assert _modelo(v).area_losa(1) == pytest.approx(30.0)
    # Dentro de la losa, vértice por vértice: no llena el paño.
    for q in [(1.0, 1.0), (2.5, 1.0), (2.5, 2.0), (1.0, 2.0)]:
        dib.fijar(q)
    qtbot.keyClick(v.planta, Qt.Key_Return)
    assert len(_modelo(v).lista("huecos")) == 2
    assert _modelo(v).area_losa(1) == pytest.approx(30.0 - 1.5)
    # Un Ctrl+Z por hueco.
    v.sesion.deshacer()
    assert len(_modelo(v).lista("huecos")) == 1


def test_hueco_se_elige_se_ve_y_se_borra(ventana, qtbot):
    v = ventana
    v.edificio.aplicar(
        lambda mf: mf.agregar_hueco(2, [(1, 1), (3, 1), (3, 2), (1, 2)], nombre="Escalera"),
        "Hueco",
    )
    t = v.planta.transformacion()
    assert v.planta.elemento_en(t.a_pantalla(2.0, 1.5)) == ("huecos", 1)
    assert v.planta.elemento_en(t.a_pantalla(4.0, 4.0)) == ("losas", 1)
    v.planta.grab()  # se dibuja sin errores
    filas = filas_arbol(_modelo(v), 2)
    assert any(f.clave == "huecos" and f.codigo == "Escalera" for f in filas)
    assert "huecos" in v.tablas_edificio.editores
    v.edificio.elegir("huecos", 1)
    assert v.planta.borrar_eleccion()
    assert _modelo(v).lista("huecos") == []


def test_losa_con_hueco_en_3d():
    mf, p1 = _edificio()
    mf.agregar_hueco(p1, [(1, 1), (3, 1), (3, 2), (1, 2)])
    _cajas, losas = escena3d.piezas_edificio(mf)
    area = 0.0
    for c in losas:
        x, y = c[:, 0], c[:, 1]
        area += 0.5 * abs(sum(x[k] * y[k - 1] - x[k - 1] * y[k] for k in range(len(x))))
    assert area == pytest.approx(30.0 - 2.0)
    assert len(escena3d.contornos_huecos(mf)) == 1
