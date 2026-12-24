# SPDX-License-Identifier: GPL-3.0-or-later
"""Pantalla de inicio (propuesta K, 22/12/2026)."""

import datetime as dt

import pytest

pytest.importorskip("PySide6")
pytest.importorskip("pytestqt")

from PySide6.QtCore import QPoint, Qt
from PySide6.QtGui import QImage, QPainter

from nervi import formato
from nervi.gui import ajustes, estilo, fondo_inicio, inicio
from nervi.gui import ventana as modulo
from nervi.gui.app import crear_ventana
from nervi.gui.sesion import Sesion, documento_ejemplo


@pytest.fixture(autouse=True)
def _preparar(monkeypatch, tmp_path):
    monkeypatch.setattr(ajustes, "ARCHIVO", str(tmp_path / "ajustes.ini"))
    monkeypatch.setattr(inicio, "movimiento_reducido", lambda: False)


def _cerrable(v):
    v.sesion.modificado = False


@pytest.fixture
def abierta(qtbot):
    """Nervi recién abierto, sin archivo."""
    v = crear_ventana([])
    qtbot.addWidget(v, before_close_func=_cerrable)
    v.resize(1300, 860)
    v.show()
    qtbot.waitUntil(lambda: v.inicio is not None and v.inicio.fondo is not None)
    return v


@pytest.fixture
def ventana(qtbot):
    v = modulo.Ventana(Sesion(documento_ejemplo()))
    qtbot.addWidget(v, before_close_func=_cerrable)
    v.resize(1300, 860)
    v.show()
    return v


def _esperar_salida(qtbot, v):
    qtbot.waitUntil(lambda: v.inicio is None, timeout=5000)


def test_se_abre_siempre_y_tapa_la_ventana(abierta, qtbot):
    p = abierta.inicio
    assert p.isVisible() and p.geometry() == abierta.contentsRect()
    assert p.b_volver.isHidden()  # todavía no hay un proyecto al que volver
    # Ni Esc ni un clic afuera la cierran.
    qtbot.keyClick(p, Qt.Key_Escape)
    qtbot.mouseClick(p, Qt.LeftButton, pos=QPoint(30, 400))
    qtbot.wait(20)
    assert abierta.inicio is p and p.isVisible()


def test_crear_un_edificio_con_sus_normas_y_unidades(abierta, qtbot):
    p = abierta.inicio
    p.unidades.setCurrentIndex(1)
    assert p.unidades.currentText() == "cm · kN · MPa"
    p.b_crear.click()
    s = abierta.sesion
    assert s.es_edificio and not s.fisico["pisos"]
    assert s.fisico["unidades"]["longitud"] == "cm"
    assert not s.modificado and not s.puede_deshacer
    _esperar_salida(qtbot, abierta)
    assert abierta.etapas.checkedId() == 0


def test_crear_una_estructura_de_barras_en_tf_y_cm(abierta, qtbot):
    p = abierta.inicio
    p.tipos["barras"].click()
    p.unidades.setCurrentIndex(p.unidades.findText("cm · tf"))
    p.b_crear.click()
    assert not abierta.sesion.es_edificio
    assert abierta.sesion.modelo["unidades"] == {"fuerza": "tf", "longitud": "cm"}
    _esperar_salida(qtbot, abierta)


def test_las_normas_elegidas_quedan_en_el_proyecto():
    nuevo = inicio.ProyectoNuevo("edificio", "OTRA 1", "ACI 318-19", "m")
    assert nuevo.documento().diseno["normas"]["cargas"] == "OTRA 1"
    # Con las de siempre el proyecto no guarda datos de diseño de más.
    igual = inicio.ProyectoNuevo("edificio", "ASCE 7-16", "ACI 318-19", "m")
    assert igual.documento().diseno is None


def test_abrir_con_un_archivo_no_la_muestra(qtbot, tmp_path):
    ruta = tmp_path / "a.nrv"
    formato.guardar(documento_ejemplo(), ruta)
    v = crear_ventana([str(ruta)])
    qtbot.addWidget(v)
    assert v.inicio is None and v.sesion.ruta == ruta


def test_un_archivo_que_no_se_lee_deja_el_inicio(qtbot, tmp_path, monkeypatch):
    monkeypatch.setattr(modulo.avisos, "aviso", lambda *a, **k: None)
    v = crear_ventana([str(tmp_path / "no-existe.nrv")])
    qtbot.addWidget(v)
    assert v.inicio is not None


def test_nuevo_proyecto_vuelve_sin_tocar_el_que_estaba(ventana, qtbot):
    antes = ventana.sesion.modelo
    ventana.a_nuevo.trigger()
    p = ventana.inicio
    assert p is not None and p.b_volver.isVisible()
    assert ventana.mostrar_inicio() is p  # una sola
    qtbot.waitUntil(lambda: p.fondo is not None)
    p.b_volver.click()
    _esperar_salida(qtbot, ventana)
    assert ventana.sesion.modelo == antes


def test_con_cambios_sin_guardar_pregunta_y_se_puede_cancelar(ventana, monkeypatch):
    ventana.sesion.modificado = True
    monkeypatch.setattr(modulo.avisos, "pregunta", lambda *a: modulo.QMessageBox.Cancel)
    p = ventana.mostrar_inicio()
    p.b_crear.click()
    assert ventana.inicio is p and p._salida is None
    assert not ventana.sesion.es_edificio


def test_los_atajos_de_atras_no_andan_y_vuelven(ventana, qtbot):
    contexto = ventana.a_calcular.shortcutContext()
    p = ventana.mostrar_inicio()
    qtbot.waitUntil(lambda: p.fondo is not None)
    ventana.activateWindow()
    p.b_crear.setFocus()
    qtbot.keyClick(p.b_crear, Qt.Key_F5)
    assert ventana.sesion.resultados is None
    p.cerrar()
    assert ventana.a_calcular.shortcutContext() == contexto


def test_tab_no_sale_de_la_tarjeta(abierta):
    p = abierta.inicio
    p.b_crear.setFocus()
    vistos = set()
    for _ in range(30):
        p.focusNextPrevChild(True)
        w = abierta.focusWidget()
        assert p.isAncestorOf(w)
        vistos.add(w)
    assert {p.b_abrir, p.b_dxf, p.unidades, *p.filas_ejemplos} <= vistos


def test_recientes_y_ejemplos(qtbot, tmp_path):
    barras, edificio, roto = (tmp_path / f"{n}.nrv" for n in ("galpon", "torre", "roto"))
    formato.guardar(documento_ejemplo(), barras)
    formato.guardar(formato.Documento.nuevo("edificio"), edificio)
    roto.write_bytes(b"no es un proyecto")
    assert formato.tipo_de_archivo(edificio) == "edificio"
    with pytest.raises(formato.FormatoError):
        formato.tipo_de_archivo(roto)
    for ruta in (barras, roto, edificio):
        ajustes.agregar_reciente(ruta)
    v = crear_ventana([])
    qtbot.addWidget(v, before_close_func=_cerrable)
    v.show()
    p = v.inicio
    assert [(f.text(), f.icono) for f in p.filas_recientes] == [
        ("torre.nrv", "plantas"),
        ("galpon.nrv", "barras"),
    ]
    assert p.filas_recientes[0].dato.text().startswith("hoy ")
    qtbot.waitUntil(lambda: p.fondo is not None)
    p.filas_recientes[1].click()
    assert v.sesion.ruta == barras.resolve()
    _esperar_salida(qtbot, v)
    p = v.mostrar_inicio()
    p.filas_ejemplos[0].click()
    assert v.sesion.es_edificio and len(v.sesion.fisico["pisos"]) == 5


def test_desde_un_dxf_primero_se_elige_el_dibujo(ventana, qtbot, monkeypatch):
    importados = []
    monkeypatch.setattr(ventana, "importar_dxf", importados.append)
    elegido = [""]
    monkeypatch.setattr(modulo.QFileDialog, "getOpenFileName", lambda *a, **k: (elegido[0], ""))
    p = ventana.mostrar_inicio()
    p.b_dxf.click()
    assert ventana.inicio is p and not ventana.sesion.es_edificio
    elegido[0] = "planta.dxf"
    p.b_dxf.click()
    _esperar_salida(qtbot, ventana)
    assert ventana.sesion.es_edificio and importados == ["planta.dxf"]


def test_cuando():
    ahora = dt.datetime(2026, 12, 22, 18, 0)
    assert inicio.cuando(dt.datetime(2026, 12, 22, 15, 10), ahora) == "hoy 15:10"
    assert inicio.cuando(dt.datetime(2026, 12, 21, 23, 0), ahora) == "ayer"
    assert inicio.cuando(dt.datetime(2026, 12, 15, 9, 0), ahora) == "15/12"
    assert inicio.cuando(dt.datetime(2025, 3, 2, 9, 0), ahora) == "02/03/2025"


def _cuadro(fondo, fase):
    imagen = QImage(fondo.base.size(), QImage.Format.Format_RGB32)
    p = QPainter(imagen)
    fondo.pintar(p, fase)
    p.end()
    return imagen


def test_el_fondo_cierra_el_ciclo_y_la_interfaz_no_se_mueve(abierta):
    fondo = abierta.inicio.fondo
    assert _cuadro(fondo, 0.0) == _cuadro(fondo, 1.0)
    assert _cuadro(fondo, 0.0) != _cuadro(fondo, 0.3)
    base = fondo.base.toImage()
    _cuadro(fondo, 0.5)
    assert fondo.base.toImage() == base
    # Las luces vuelven a su lugar y no se van lejos de la ventana.
    for luz in fondo_inicio.LUCES:
        assert fondo_inicio.lugar_luz(luz, 0.0) == fondo_inicio.lugar_luz(luz, 1.0) == (0, 0)


def test_se_detiene_con_movimiento_reducido(qtbot, monkeypatch):
    monkeypatch.setattr(inicio, "movimiento_reducido", lambda: True)
    v = crear_ventana([])
    qtbot.addWidget(v, before_close_func=_cerrable)
    v.show()
    p = v.inicio
    qtbot.waitUntil(lambda: p.fondo is not None)
    assert not p._reloj.isActive() and p.duracion() == inicio.SALIDA_REDUCIDA
    p.b_crear.click()
    _esperar_salida(qtbot, v)


def test_el_reloj_se_apaga_al_cerrar_y_no_avanza_en_segundo_plano(abierta, monkeypatch):
    p = abierta.inicio
    assert p._reloj.isActive()
    monkeypatch.setattr(p, "_se_ve", lambda: False)
    fase = p.fase
    p._mover()
    assert p.fase == fase
    p.cerrar()
    assert not p._reloj.isActive() and p.fondo is None


def test_la_n_llega_a_su_lugar_en_la_barra(abierta, qtbot):
    p = abierta.inicio
    p.b_crear.click()
    qtbot.waitUntil(lambda: p._salida is not None)
    boton = abierta.boton_menu
    centro = boton.mapTo(abierta, boton.rect().center()) - p.pos()
    assert (p._logo_hasta.center() - centro).manhattanLength() < 3
    assert p._logo_desde.width() == inicio.LOGO.width()
    _esperar_salida(qtbot, abierta)


def test_en_una_ventana_chica_la_tarjeta_entra(abierta, qtbot):
    abierta.resize(640, 560)
    qtbot.wait(200)
    p = abierta.inicio
    assert p.rect().contains(p.tarjeta.geometry())


def test_cambia_de_tema(abierta, qtbot):
    antes = abierta.inicio.fondo
    abierta.elegir_tema("oscuro")
    qtbot.waitUntil(lambda: abierta.inicio.fondo is not antes)
    assert abierta.inicio.fondo.colores is fondo_inicio.OSCURO and estilo.actual.oscuro


def test_el_visor_3d_no_la_tapa_y_vuelve(ventana, qtbot):
    from PySide6.QtWidgets import QWidget

    visor = QWidget()
    ventana.vista3d = visor
    ventana.vistas.addWidget(visor)
    ventana.vistas.setCurrentWidget(visor)
    p = ventana.mostrar_inicio()
    assert ventana.vistas.currentWidget() is ventana.vista
    p.cerrar()
    assert ventana.vistas.currentWidget() is visor
