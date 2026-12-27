# SPDX-License-Identifier: GPL-3.0-or-later
"""Vista sólida del edificio por material, predeterminada, y vista alámbrica como
opción (pedido del 26/12/2026, muestra ``gui/volumenes-material/``)."""

import os

import numpy as np
import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
pytest.importorskip("PySide6.QtWidgets", exc_type=ImportError)
pytest.importorskip("pytestqt")

from PySide6.QtCore import QPointF, Qt
from PySide6.QtGui import QColor, QPolygonF
from test_gui_edificio import _edificio, ventana  # noqa: F401  (edificio de ejemplo)
from test_vista3d import _hex, pv  # noqa: F401  (PyVista con OpenGL, o se omite)

from nervi.fisico import ModeloFisico
from nervi.gui import ajustes, escena3d, estilo
from nervi.gui.edificio import _lugar_rotulo, mezcla


@pytest.fixture(autouse=True)
def preferencias_aparte(tmp_path, monkeypatch):
    monkeypatch.setattr(ajustes, "ARCHIVO", str(tmp_path / "preferencias.ini"))


def _con_acero() -> ModeloFisico:
    """El edificio de ejemplo con una columna de acero y un hueco en una losa."""
    mf = _edificio()
    acero = mf.agregar_material("Acero F-24", "acero", fy=235.0, fu=370.0)
    datos = mf.a_json()
    datos["columnas"][0]["material"] = acero
    return ModeloFisico.desde_json(datos)


def test_las_piezas_dicen_su_material_y_su_elemento():
    mf = _con_acero()
    todo = escena3d.piezas(mf)
    cajas, losas = escena3d.piezas_edificio(mf)
    np.testing.assert_array_equal(todo.cajas, cajas)
    assert len(todo.losas) == len(losas)
    n, m = len(todo.cajas), len(todo.losas)
    assert len(todo.material_cajas) == len(todo.elemento_cajas) == n
    assert len(todo.material_losas) == len(todo.espesor_losas) == len(todo.elemento_losas) == m
    # El mismo orden que orden_piezas: cada caja sabe de qué elemento sale.
    orden = escena3d.orden_piezas(mf)
    assert todo.elemento_cajas == [(lista, i) for lista, i, _ in orden]
    columna = mf.lista("columnas")[0]["id"]
    assert todo.material_cajas[0] == "acero"
    assert todo.elemento_cajas[0] == ("columnas", columna)
    assert set(todo.material_cajas[1:]) == {"hormigon"}
    # El espesor de cada pieza de losa, en m (la losa del ejemplo es de mm).
    esp = {lo["id"]: lo["espesor"] * 1e-3 for lo in mf.lista("losas")}
    for (lista, i), e in zip(todo.elemento_losas, todo.espesor_losas, strict=True):
        assert lista == "losas" and e == pytest.approx(esp[i])
    # Tres aristas por vértice de cada losa: arriba, abajo y el lado vertical.
    vertices = sum(len(lo["contorno"]) for lo in mf.lista("losas"))
    assert len(todo.aristas_losas) == 3 * vertices


def test_colores_de_material_iguales_en_los_dos_temas():
    assert estilo.color_material("hormigon") == estilo.COLORES_MATERIAL["hormigon"]
    assert estilo.color_material("acero") == estilo.COLORES_MATERIAL["acero"]
    assert estilo.color_material("otro") == estilo.COLORES_MATERIAL["hormigon"]


def test_mezcla_sobre_el_fondo():
    assert mezcla("#000000", 0.0).name() == QColor(estilo.PANEL).name()
    assert mezcla("#4F7398", 1.0).name() == "#4f7398"


def test_rotulo_de_una_losa_recortada_cae_adentro():
    # Losa en U con el recorte en el medio del lado izquierdo (escalera, como en el
    # edificio del pedido): el centro del recuadro cae en el recorte.
    poli = QPolygonF(
        [
            QPointF(*q)
            for q in ((0, 0), (100, 0), (100, 100), (0, 100), (0, 80), (70, 80), (70, 20), (0, 20))
        ]
    )
    punto, ancho = _lugar_rotulo(poli)
    assert poli.containsPoint(punto, Qt.FillRule.OddEvenFill)
    assert ancho == pytest.approx(100.0)
    cuadrado = QPolygonF([QPointF(*q) for q in ((0, 0), (60, 0), (60, 40), (0, 40))])
    punto, ancho = _lugar_rotulo(cuadrado)
    assert (punto.x(), punto.y(), ancho) == pytest.approx((30.0, 20.0, 60.0))


def test_vista_solida_por_defecto_y_alambrica_como_opcion(ventana):  # noqa: F811
    planta = ventana.planta
    assert planta.vista_solida
    assert not ventana.a_alambrica.isChecked() and not planta.b_alambrica.isChecked()
    assert ventana.a_alambrica in ventana.menus_riel["ver"].actions()
    planta.grab()  # pinta rellenos por material y rótulos cortos sin errores
    ventana.a_alambrica.trigger()
    assert not planta.vista_solida and planta.b_alambrica.isChecked()
    assert ajustes.leer("interfaz/alambrica") == "si"
    planta.grab()
    # El botón del lienzo es el mismo ajuste.
    planta.b_alambrica.click()
    assert planta.vista_solida and not ventana.a_alambrica.isChecked()
    assert ajustes.leer("interfaz/alambrica") == "no"


def test_la_vista_solida_no_rehace_el_modelo_por_elemento(ventana, monkeypatch):  # noqa: F811
    """El color por material sale del modelo que ya tiene el dibujo: rehacer el modelo
    de la sesión por cada columna, viga y losa trababa la planta (27/12/2026)."""
    planta = ventana.planta
    assert planta.vista_solida
    clase = type(planta.estado)
    original = clase.modelo
    llamadas = []

    def contar(self: object) -> ModeloFisico:
        llamadas.append(1)
        return original(self)

    monkeypatch.setattr(clase, "modelo", contar)
    planta.grab()
    solida = len(llamadas)
    elementos = sum(len(original(planta.estado).lista(k)) for k in ("columnas", "vigas", "losas"))
    assert 0 < solida < elementos
    ventana.a_alambrica.trigger()
    llamadas.clear()
    planta.grab()
    # La sólida pide el modelo las mismas veces que la alámbrica.
    assert len(llamadas) == solida


def test_las_preferencias_eligen_la_vista(ventana):  # noqa: F811
    ajustes.guardar("interfaz/alambrica", "si")
    ventana._aplicar_experiencia()
    assert not ventana.planta.vista_solida and ventana.a_alambrica.isChecked()


def test_3d_solido_con_el_color_del_material(pv, tmp_path):  # noqa: F811
    from PIL import Image

    from nervi.gui import vista3d

    mf = _edificio()
    mc = mf.modelo_calculo()
    imagenes = {}
    for solida in (True, False):
        e = escena3d.edificio(mc, mf, None, "edificio")
        e.solida = solida
        p = pv.Plotter(off_screen=True, window_size=[500, 400])
        try:
            vista3d.dibujar(p, e, None, "", ejes=False)
            vista3d.encuadrar(p, e, "isometrica")
            ruta = tmp_path / f"{solida}.png"
            p.screenshot(str(ruta))
        finally:
            p.close()
        imagenes[solida] = np.asarray(Image.open(ruta).convert("RGB")).astype(int)
    # Sólida: muchos píxeles del gris del hormigón, que con su luz se separan bien del
    # fondo; alámbrica: las piezas al 12 % apenas tiñen el fondo.
    fondo = _hex(estilo.PANEL)

    def hormigon(img) -> int:
        lejos = np.abs(img - fondo).max(axis=2) > 50
        neutro = img.max(axis=2) - img.min(axis=2) < 25
        return int((lejos & neutro).sum())

    assert hormigon(imagenes[True]) > 0.05 * 500 * 400
    assert hormigon(imagenes[True]) > 3 * hormigon(imagenes[False])
