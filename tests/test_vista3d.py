# SPDX-License-Identifier: GPL-3.0-or-later
"""Visor 3D de resultados (issue #30).

La geometría (``escena3d``) se prueba sin VTK. El dibujo con PyVista se prueba
renderizando a imagen sin pantalla; si en el equipo no hay PyVista u OpenGL
esas pruebas se omiten, salvo con ``NERVI_EXIGIR_3D=1`` (así corre el CI).
"""

import os
import subprocess
import sys

import numpy as np
import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
pytest.importorskip("PySide6.QtWidgets", exc_type=ImportError)

from nervi import formato
from nervi.gui import escena3d, etapas
from nervi.gui.sesion import Seleccion, Sesion, documento_ejemplo


@pytest.fixture(scope="module")
def sesion():
    s = Sesion(documento_ejemplo())
    s.calcular()
    s.elegir_combinacion("1.2D+1.0L+1.0W")
    return s


# --- Geometría, sin VTK --------------------------------------------------------------
def test_portico_plano_en_el_plano_xz(sesion):
    e = escena3d.geometria(sesion.modelo)
    assert e.es_plano
    np.testing.assert_allclose(e.nudos[3], [6.0, 0.0, 3.0])
    assert e.tamano == pytest.approx(6.0)
    assert {a.tipo for a in e.apoyos} == {"empotrado"}


def test_ejes_locales_como_en_el_motor():
    # Barra horizontal: y local hacia arriba (+Z del visor), como +y del modelo.
    ejes = escena3d.ejes_locales(np.zeros(3), np.array([2.0, 0.0, 0.0]))
    np.testing.assert_allclose(ejes, [[1, 0, 0], [0, 0, 1], [0, -1, 0]], atol=1e-15)
    # Columna hacia arriba: y local hacia -X (giro antihorario de +Z).
    columna = escena3d.ejes_locales(np.zeros(3), np.array([0.0, 0.0, 3.0]))
    np.testing.assert_allclose(columna[1], [-1, 0, 0], atol=1e-15)
    espacial = escena3d.ejes_locales(np.zeros(3), np.array([1.0, 2.0, 3.0]), False)
    for e in (ejes, columna, espacial):
        np.testing.assert_allclose(e @ e.T, np.eye(3), atol=1e-12)
        assert np.linalg.det(e) == pytest.approx(1.0)


def test_nudos_con_z_quedan_en_el_espacio():
    """El visor ya acepta nudos con ``z`` (modelos espaciales de la Fase 2a)."""
    modelo = {
        "nudos": [{"id": 1, "x": 0, "y": 0, "z": 0}, {"id": 2, "x": 0, "y": 4, "z": 3}],
        "barras": [{"id": 7, "i": 1, "j": 2}],
        "apoyos": [{"nudo": 1, "ux": True, "uy": True}],
    }
    e = escena3d.geometria(modelo)
    assert not e.es_plano
    np.testing.assert_allclose(e.nudos[2], [0.0, 4.0, 3.0])
    assert e.barras[0].largo == pytest.approx(5.0)
    assert e.apoyos[0].tipo == "articulado"


def test_cargas_con_factores_de_la_combinacion(sesion):
    e = escena3d.geometria(sesion.modelo)
    flechas = escena3d.cargas(e, sesion.modelo, "1.2D+1.0L+1.0W")
    viga = [f for f in flechas if f.distribuida]
    assert len(viga) == 10
    for f in viga:
        # qy local -20 (D) y -10 (L) sobre la viga: hacia abajo (-Z), 1.2·20 + 1.0·10
        np.testing.assert_allclose(f.direccion, [0, 0, -1], atol=1e-12)
        assert f.punta[2] == pytest.approx(3.0)
        assert f.valor == pytest.approx(34.0)
    (viento,) = [f for f in flechas if not f.distribuida]
    np.testing.assert_allclose(viento.direccion, [1, 0, 0])
    assert viento.valor == pytest.approx(15.0)
    np.testing.assert_allclose(viento.punta, [0.0, 0.0, 3.0])
    assert escena3d.cargas(e, sesion.modelo, "1.4D")[0].valor == pytest.approx(28.0)
    assert escena3d.cargas(e, sesion.modelo, "no existe") == []


def test_carga_trapezoidal_parcial_y_global():
    doc = documento_ejemplo()
    m = doc.modelo
    m["cargas_barra"] = [
        {"caso": 1, "barra": 2, "tipo": "trapezoidal", "ejes": "global",
         "a": 1.0, "b": 4.0, "qx1": 0.0, "qy1": -5.0, "qx2": 0.0, "qy2": -20.0},
        {"caso": 1, "barra": 2, "tipo": "termica", "ejes": "local", "alfa": 1e-5, "dt": 10.0},
    ]  # fmt: skip
    e = escena3d.geometria(m)
    flechas = escena3d.cargas(e, m, "D")
    assert flechas[0].punta[0] == pytest.approx(1.0)
    assert flechas[-1].punta[0] == pytest.approx(4.0)
    assert flechas[0].valor == pytest.approx(5.0)
    assert flechas[-1].valor == pytest.approx(20.0)


def test_diagrama_de_momento_a_escala(sesion):
    res = sesion.resultado()
    e = escena3d.armar(sesion.modelo, res, sesion.indices, "M", sesion.combinacion)
    d = res.diagrama(sesion.indices.barras[2])
    maximo = max(float(np.abs(res.diagrama(k)["M"]).max()) for k in sesion.indices.barras.values())
    assert e.escala_diagrama == pytest.approx(escena3d.ALTURA_DIAGRAMA * 6.0 / maximo)
    # En la viga, M positivo se dibuja del lado -y local (abajo): el borde baja M·escala.
    (positivo,) = [r for r in e.rellenos if r.barra == 2 and r.signo == 1]
    caida = positivo.eje[:, 2] - positivo.borde[:, 2]
    assert caida.max() == pytest.approx(d["M"].max() * e.escala_diagrama)
    valores = [round(t.valor, 6) for t in e.etiquetas]
    assert round(float(d["M"].max()), 6) in valores


def test_deformada_pasa_por_los_desplazamientos_de_los_nudos(sesion):
    res = sesion.resultado()
    e = escena3d.armar(sesion.modelo, res, sesion.indices, "D", sesion.combinacion)
    assert e.amplificacion > 0
    nudos = {n["id"]: n for n in sesion.modelo["nudos"]}
    for b, curva in zip(e.barras, e.deformada, strict=True):
        for extremo, punto in ((b.j, curva[-1]), (b.i, curva[0])):
            ux, uy, _ = res.desplazamientos[sesion.indices.nudos[extremo]]
            n = nudos[extremo]
            esperado = [n["x"] + ux * e.amplificacion, 0.0, n["y"] + uy * e.amplificacion]
            np.testing.assert_allclose(punto, esperado, atol=1e-9)


def test_sin_resultados_solo_geometria_y_cargas(sesion):
    e = escena3d.armar(sesion.modelo, None, None, "M", "D")
    assert e.cargas and not e.rellenos and not e.deformada
    assert all(b.indice is None for b in e.barras)


# --- Dibujo con PyVista, sin pantalla ---------------------------------------------------
def _hay_opengl() -> str | None:
    try:
        import pyvista  # noqa: F401
    except ImportError:
        return "falta PyVista (pip install nervi[visor3d])"
    prueba = (
        "import pyvista as pv; p = pv.Plotter(off_screen=True, window_size=[64, 64]);"
        "p.add_mesh(pv.Sphere()); p.screenshot(); p.close()"
    )
    r = subprocess.run([sys.executable, "-c", prueba], capture_output=True, timeout=120)
    return None if r.returncode == 0 else "VTK no puede renderizar sin pantalla (falta OpenGL)"


@pytest.fixture(scope="module")
def pv():
    motivo = _hay_opengl()
    if motivo is not None:
        if os.environ.get("NERVI_EXIGIR_3D"):
            pytest.fail(motivo)
        pytest.skip(motivo)
    import pyvista

    return pyvista


def _hex(color: str) -> np.ndarray:
    return np.array([int(color[k : k + 2], 16) for k in (1, 3, 5)])


def test_capturar_portico_con_diagrama(pv, sesion, tmp_path):
    from PIL import Image

    from nervi.gui import estilo, vista3d

    ruta = vista3d.capturar(
        sesion.modelo,
        tmp_path / "momento.png",
        sesion.resultado(),
        sesion.indices,
        "M",
        sesion.combinacion,
        tamano=(600, 400),
    )
    img = np.asarray(Image.open(ruta).convert("RGB")).astype(int)
    assert img.shape == (400, 600, 3)

    def pixeles(color: str) -> int:
        return int((np.abs(img - _hex(color)).sum(axis=2) < 40).sum())

    assert pixeles(estilo.PANEL) > 0.5 * 600 * 400  # fondo
    assert pixeles(estilo.POSITIVO) > 20  # borde del diagrama positivo
    assert pixeles(estilo.NEGATIVO) > 20
    assert pixeles(vista3d.color_carga()) > 20  # flechas de carga


def test_clic_sobre_una_barra_la_elige(pv, sesion):
    from nervi.gui import vista3d

    e = escena3d.armar(sesion.modelo, sesion.resultado(), sesion.indices, "M")
    p = pv.Plotter(off_screen=True, window_size=[600, 400])
    try:
        actores = vista3d.dibujar(p, e, Seleccion("barra", 2))
        vista3d.encuadrar(p, e, "frente")
        p.render()
        assert vista3d.barra_en(p, actores, *vista3d.a_pantalla(p, (3.0, 0.0, 3.0))) == 2
        assert vista3d.barra_en(p, actores, *vista3d.a_pantalla(p, (0.0, 0.0, 1.5))) == 1
        assert vista3d.barra_en(p, actores, *vista3d.a_pantalla(p, (3.0, 0.0, 1.0))) is None
    finally:
        p.close()


# --- Ventana --------------------------------------------------------------------------
def test_ventana_sin_visor_3d_avisa(qtbot, monkeypatch):
    from nervi.gui import vista3d
    from nervi.gui.ventana import Ventana

    monkeypatch.setenv("NERVI_SIN_3D", "1")
    v = Ventana(Sesion(documento_ejemplo()))
    qtbot.addWidget(v)
    v.mostrar_vista("3D")
    assert isinstance(v.vista3d, vista3d.SinVisor3D)
    assert v.vistas.currentWidget() is v.vista3d
    v.mostrar_vista("2D")
    assert v.vistas.currentWidget() is v.vista
    v.sesion.modificado = False


def test_ventana_con_visor_3d(pv, qtbot):
    from nervi.gui.ventana import Ventana
    from nervi.gui.vista3d import Vista3D

    v = Ventana(Sesion(documento_ejemplo()))
    qtbot.addWidget(v)
    v.calcular()
    v.mostrar_vista("3D")
    w = v.vista3d
    assert isinstance(w, Vista3D)
    assert w.escena.escala_diagrama > 0
    v.elegir_diagrama("D")
    assert v.vista.diagrama == w.diagrama == "D"
    assert w.escena.amplificacion > 0
    w.b_cargas.setChecked(False)
    assert not w.escena.cargas
    # Editar el modelo actualiza la escena: los resultados quedan desactualizados.
    m = v.sesion.copia_modelo()
    m["nudos"][1]["y"] = 3.5
    v.sesion.editar(m)
    assert w.escena.nudos[2][2] == pytest.approx(3.5)
    assert not w.escena.deformada
    v.sesion.modificado = False
    v.close()


def test_documento_de_ejemplo_valido():
    formato.validar(documento_ejemplo().modelo)


def test_comprobacion_del_ejecutable(pv, tmp_path):
    """``nervi-gui --comprobar-visor3d img.png``: la prueba que corre el workflow de
    publicación sobre el ejecutable empaquetado."""
    from nervi.gui.app import main

    ruta = tmp_path / "visor.png"
    assert main(["nervi-gui", "--comprobar-visor3d", str(ruta)]) == 0
    assert ruta.stat().st_size > 0


# --- Visor único: navegación propia, brújula y paso entre Frente y 3D -----------------
def test_la_camara_de_nervi_llega_a_vtk(pv, sesion):
    from nervi.gui import camara3d, vista3d

    e = escena3d.armar(sesion.modelo, sesion.resultado(), sesion.indices, "M")
    p = pv.Plotter(off_screen=True, window_size=[800, 500])
    try:
        vista3d.dibujar(p, e, paso_grilla=1.0, ejes=False)
        c = camara3d.Camara3D(-30.0, 25.0, (3.0, 0.0, 1.5), 50.0)
        vista3d.poner_camara(p, c, 500)
        p.render()
        for punto in ((0.0, 0.0, 0.0), (6.0, 0.0, 3.0)):
            x, y = vista3d.a_pantalla(p, punto)
            esperado = c.a_pantalla(punto, 800, 500)
            assert (x, 500 - y) == pytest.approx(esperado, abs=1.0)
    finally:
        p.close()


def test_encuadre_incluye_diagramas_y_cargas(sesion):
    from nervi.gui import vista3d

    e = escena3d.armar(sesion.modelo, sesion.resultado(), sesion.indices, "M", "1.4D")
    puntos = vista3d.puntos_visibles(e)
    assert len(puntos) > len(e.nudos)
    assert puntos[:, 2].max() > max(n[2] for n in e.nudos.values())  # colas de las flechas


@pytest.fixture
def ventana_3d(pv, qtbot, monkeypatch):
    from nervi.gui import ajustes
    from nervi.gui.ventana import Ventana
    from nervi.gui.vista3d import Vista3D

    monkeypatch.setattr(ajustes, "ARCHIVO", os.devnull)
    monkeypatch.setattr(Vista3D, "DURACION_MS", 0)
    # Sin preguntar por los cambios al cerrar: qtbot cierra antes que el fixture.
    monkeypatch.setattr(Ventana, "_seguir_si_hay_cambios", lambda self: True)
    v = Ventana(Sesion(documento_ejemplo()))
    qtbot.addWidget(v)
    v.resize(1400, 900)
    v.show()
    v.calcular()
    yield v
    v.close()


def test_frente_y_3d_son_un_mismo_visor(ventana_3d):
    from nervi.gui.vista3d import Vista3D

    v = ventana_3d
    assert v.vista_visible() == "frente" and v.vista.brujula.isVisible()
    assert not v.grupo_proyeccion.isVisible()
    v.mostrar_vista("3d")
    w = v.vista3d
    assert isinstance(w, Vista3D) and v.vistas.currentWidget() is w
    assert v.vista_visible() == "3d" and v.grupo_proyeccion.isVisible()
    assert w.camara.acimut == pytest.approx(-32.0)  # isométrica
    v.mostrar_vista("frente")
    assert v.vistas.currentWidget() is v.vista
    # La cámara 3D terminó exactamente donde mira la vista de frente.
    vf = v.vista.vista_actual()
    assert w.camara.es_frente()
    assert w.camara.escala == pytest.approx(vf.escala)
    assert w.camara.centro == pytest.approx((vf.cx, 0.0, vf.cy))
    # Los nombres de antes siguen andando.
    v.mostrar_vista("3D")
    assert v.vista_visible() == "3d"
    v.mostrar_vista("2D")
    assert v.vista_visible() == "frente"


def test_arrastre_derecho_en_frente_pasa_a_3d_y_gira(ventana_3d, qtbot):
    from PySide6.QtCore import QPointF

    v = ventana_3d
    t = v.vista.transformacion()
    inicio = t.a_pantalla(3.0, 3.0)
    v.vista.giro_pedido.emit(inicio, 3.0, 3.0)
    w = v.vista3d
    assert v.vistas.currentWidget() is w
    assert w.camara.es_frente()
    antes = w.camara.a_pantalla((3.0, 0.0, 3.0), *w._tamano())
    v.vista.giro_arrastre.emit(30.0, 10.0)
    assert w.camara.acimut == pytest.approx(-12.0)
    assert w.camara.elevacion == pytest.approx(4.0)
    # El punto donde empezó el arrastre (sobre la viga) es el centro de giro.
    assert w.camara.a_pantalla((3.0, 0.0, 3.0), *w._tamano()) == pytest.approx(antes)
    assert w._pivote is not None
    v.vista.giro_terminado.emit()
    assert w._pivote is None and w._arrastre is None
    assert isinstance(inicio, QPointF)


def test_vista2d_arrastre_derecho_emite_giro_y_clic_cancela(qtbot):
    from PySide6.QtCore import QPoint, Qt

    from nervi.gui.vista2d import Vista2D

    s = Sesion(documento_ejemplo())
    w = Vista2D(s)
    qtbot.addWidget(w)
    w.resize(800, 500)
    w.show()
    pedidos, arrastres, fines = [], [], []
    w.giro_pedido.connect(lambda p, x, y: pedidos.append((x, y)))
    w.giro_arrastre.connect(lambda dx, dy: arrastres.append((dx, dy)))
    w.giro_terminado.connect(lambda: fines.append(True))
    q = w.transformacion().a_pantalla(3.0, 3.0).toPoint()
    # Clic derecho sin mover: no gira y termina el trazo de la herramienta.
    w.dibujo.elegir("barra")
    a = w.transformacion().a_pantalla(0.0, 0.0)
    w.dibujo.mover(a)
    w.dibujo.presionar(a)
    w.dibujo.soltar(a)
    assert w.dibujo.puntos
    qtbot.mouseClick(w, Qt.RightButton, pos=q)
    assert not pedidos and not fines
    assert not w.dibujo.puntos
    # Arrastre: pide el giro una vez, con el punto del modelo donde empezó.
    qtbot.mousePress(w, Qt.RightButton, pos=q)
    qtbot.mouseMove(w, q + QPoint(20, 5))
    qtbot.mouseMove(w, q + QPoint(30, 5))
    qtbot.mouseRelease(w, Qt.RightButton, pos=q + QPoint(30, 5))
    assert len(pedidos) == 1 and pedidos[0] == pytest.approx((3.0, 3.0), abs=0.05)
    assert sum(d[0] for d in arrastres) == pytest.approx(30.0)
    assert fines == [True]


def test_cubo_de_vistas_pide_la_vista_de_la_zona(ventana_3d):
    from PySide6.QtCore import QPointF

    from nervi.gui import brujula

    v = ventana_3d
    b = v.vista.brujula
    # De frente solo se ve la cara Frente: su centro es la zona (0, -1, 0).
    assert brujula.zona_actual(b.camara) == (0, -1, 0)
    assert b.elemento_en(b.centro()) == ("zona", (0, -1, 0))
    arriba = b.centro() - QPointF(0, b.mitad * 0.8)
    assert b.elemento_en(arriba) == ("zona", (0, -1, 1))  # arista Arriba · Frente
    b._accion(("flecha", "arriba"))  # cara vecina de arriba: la planta, en 3D
    w = v.vista3d
    assert v.vista_visible() == "3d"
    assert w.camara.elevacion == pytest.approx(90.0)
    w.brujula.ir_a_zona((0, -1, 0))  # de frente: vuelve a la vista plana
    assert v.vista_visible() == "frente" and v.vistas.currentWidget() is v.vista


def test_cubo_de_vistas_orbita_y_gira_en_planta(ventana_3d, qtbot, monkeypatch):
    from PySide6.QtCore import QPointF, Qt

    from nervi.gui import brujula

    v = ventana_3d
    v.mostrar_vista("3d")
    w = v.vista3d
    b = w.brujula
    monkeypatch.setattr(w, "DURACION_MS", 0)
    b._accion(("boton", "inicio"))
    a0, e0 = brujula.Brujula.vista_inicial()
    assert (w.camara.acimut, w.camara.elevacion) == pytest.approx((a0, e0))
    assert brujula.nombre_zona(brujula.zona_actual(w.camara)) == (
        "Esquina Arriba · Frente · Derecha"
    )
    escala = w.camara.escala
    # Arrastrar el cubo gira sin cambiar el zoom.
    c = b.centro()
    qtbot.mousePress(b, Qt.LeftButton, pos=c.toPoint())
    qtbot.mouseMove(b, pos=(c + QPointF(20, 10)).toPoint())
    qtbot.mouseRelease(b, Qt.LeftButton, pos=(c + QPointF(20, 10)).toPoint())
    assert w.camara.acimut == pytest.approx(a0 - 20 * brujula.GRADOS_POR_PIXEL)
    assert w.camara.elevacion == pytest.approx(e0 + 10 * brujula.GRADOS_POR_PIXEL)
    assert w.camara.escala == pytest.approx(escala)
    # ↺ gira 90° en planta con la misma elevación; el Este arriba deja el acimut en -90°.
    e = w.camara.elevacion
    b._accion(("boton", "girar_izq"))
    assert w.camara.elevacion == pytest.approx(e)
    b._accion(("cardinal", "E"))
    assert w.camara.acimut == pytest.approx(-90.0)
    assert b._cardinales()["E"].y() < b.centro().y() - b.radio + 1


def test_rueda_acerca_hacia_el_cursor_y_f_encuadra(ventana_3d, qtbot):
    from PySide6.QtCore import QPointF

    v = ventana_3d
    v.mostrar_vista("3d")
    w = v.vista3d
    tam = w._tamano()
    cursor = QPointF(tam[0] * 0.7, tam[1] * 0.3)
    p = w.camara.en_plano(cursor.x(), cursor.y(), *tam)
    escala = w.camara.escala
    w.zoom(1.2, cursor)
    assert w.camara.escala == pytest.approx(escala * 1.2)
    assert w.camara.a_pantalla(p, *tam) == pytest.approx((cursor.x(), cursor.y()))
    w.encuadrar()
    assert w.camara.escala == pytest.approx(escala)
    v.elegir_proyeccion("perspectiva")
    assert w.camara.perspectiva and w.perspectiva
    assert not w.plotter.renderer.GetActiveCamera().GetParallelProjection()


def _arrastrar_con_el_medio(w, dx=40.0, dy=25.0):
    """Aprieta el botón del medio en el centro del lienzo, mueve y suelta."""
    from PySide6.QtCore import QEvent, QPointF, Qt
    from PySide6.QtGui import QMouseEvent
    from PySide6.QtWidgets import QApplication

    inicio = QPointF(w.lienzo.width() / 2, w.lienzo.height() / 2)
    fin = inicio + QPointF(dx, dy)
    for tipo, pos, boton, botones in (
        (QEvent.MouseButtonPress, inicio, Qt.MiddleButton, Qt.MiddleButton),
        (QEvent.MouseMove, fin, Qt.NoButton, Qt.MiddleButton),
        (QEvent.MouseButtonRelease, fin, Qt.MiddleButton, Qt.NoButton),
    ):
        evento = QMouseEvent(tipo, pos, w.lienzo.mapToGlobal(pos), boton, botones, Qt.NoModifier)
        QApplication.sendEvent(w.lienzo, evento)


# --- Edificio: modelo de cálculo generado (#74) ----------------------------------------
def _edificio():
    from pathlib import Path

    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "examples"))
    from edificio_fisico import armar

    return armar()


@pytest.fixture(scope="module")
def edificio():
    mf = _edificio()
    mc = mf.modelo_calculo()
    res = mc.modelo.resolver()
    return mf, mc, res, res.combinar("1.2D+1.6L", {"D": 1.2, "L": 1.6})


def test_escena_del_edificio_segun_mostrar(edificio):
    mf, mc, res, c = edificio
    ambos = escena3d.armar_edificio(mc, mf, res, c, "M", "ambos")
    assert len(ambos.barras) == mc.n_barras and len(ambos.nudos) == len(mc.nudos)
    n_piezas = sum(len(mf.lista(k)) for k in ("columnas", "vigas", "muros"))
    assert ambos.cajas.shape == (n_piezas, 8, 3) and len(ambos.losas) == len(mf.lista("losas"))
    assert len(ambos.maestros) == 3 and ambos.diafragmas and ambos.brazos
    assert len(ambos.apoyos) == len(mc.apoyos) and not ambos.rotulos_nudos
    calculo = escena3d.armar_edificio(mc, mf, res, c, "M", "calculo")
    assert len(calculo.cajas) == 0 and calculo.ver_nudos
    piezas = escena3d.armar_edificio(mc, mf, res, c, "M", "edificio")
    assert len(piezas.cajas) == n_piezas and not piezas.ver_nudos and not piezas.diafragmas
    # Las barras se dibujan siempre: con ellas se elige con el mouse.
    assert len(piezas.barras) == mc.n_barras


def test_columna_de_pie_y_viga_colgada_de_su_nivel(edificio):
    mf, *_ = edificio
    cajas, _losas = escena3d.piezas_edificio(mf)
    c = mf.lista("columnas")[0]
    caja = cajas[0]
    nivel = {p["id"]: p["nivel"] for p in mf.lista("pisos")}
    assert caja[:4, 2] == pytest.approx([nivel[c["desde"]]] * 4)
    assert caja[4:, 2] == pytest.approx([nivel[c["hasta"]]] * 4)
    # 40 x 40 cm alrededor del punto.
    assert np.ptp(caja[:, 0]) == pytest.approx(0.4) and np.ptp(caja[:, 1]) == pytest.approx(0.4)
    v = mf.lista("vigas")[0]
    caja = cajas[len(mf.lista("columnas"))]
    assert caja[:, 2].max() == pytest.approx(nivel[v["piso"]])
    assert caja[:, 2].min() == pytest.approx(nivel[v["piso"]] - 0.5)


def test_diagrama_del_edificio_es_el_de_cada_barra(edificio):
    """Las estaciones del diagrama en bloque caen donde las pone el motor: sobre la
    parte flexible, corridas el brazo rígido, del lado del valor."""
    mf, mc, res, c = edificio
    e = escena3d.armar_edificio(mc, mf, res, c, "M", "calculo")
    viga = mc.barras_de("vigas", mf.lista("vigas")[0]["id"])[0]
    o = mc.origenes[viga]
    d = c.diagrama(viga)
    b = e.barras[viga]
    positivos = [r for r in e.rellenos if r.barra == viga and r.signo == 1]
    assert len(positivos) == 1
    r = positivos[0]
    np.testing.assert_allclose(r.eje[0], b.p_i + (o.brazo_i + d["x"][0]) * b.ejes[0])
    k = int(np.argmax(d["Mz"]))
    altura = (r.borde[k] - r.eje[k]) @ b.ejes[1]
    assert altura == pytest.approx(escena3d.LADO["M"] * d["Mz"][k] * e.escala_diagrama)
    # Rótulos solo en las vigas para el momento.
    assert e.etiquetas
    deformada = escena3d.armar_edificio(mc, mf, res, c, "D", "calculo")
    assert len(deformada.deformada) == mc.n_barras and deformada.amplificacion > 0


def test_diagramas_del_edificio_en_el_plano_x_z(edificio):
    """U6: con el plano x-z se dibujan My y Vz sobre el eje z local, del lado de la
    fibra traccionada (My positivo tracciona +z)."""
    mf, mc, res, c = edificio
    col = mc.barras_de("columnas", mf.lista("columnas")[0]["id"])[0]
    d = c.diagrama(col)
    for clave, esfuerzo in (("M", "My"), ("V", "Vz")):
        e = escena3d.armar_edificio(mc, mf, res, c, clave, "calculo", plano="xz")
        b = e.barras[col]
        k = int(np.argmax(np.abs(d[esfuerzo])))
        signo = 1 if d[esfuerzo][k] > 0 else -1
        r = next(r for r in e.rellenos if r.barra == col and r.signo == signo)
        np.testing.assert_allclose(r.eje[0], b.p_i + d["x"][0] * b.ejes[0], atol=1e-12)
        desvio = r.borde[k] - r.eje[k]
        assert desvio @ b.ejes[2] == pytest.approx(d[esfuerzo][k] * e.escala_diagrama)
        assert abs(desvio @ b.ejes[1]) < 1e-12
    # Las columnas llevan rótulos en x-z.
    assert any(
        abs(t.valor - d["My"][int(np.argmax(np.abs(d["My"])))]) < 1e-12
        for t in escena3d.armar_edificio(mc, mf, res, c, "M", "calculo", plano="xz").etiquetas
    )


def test_portico_de_un_eje_con_la_flexion_en_su_plano(edificio):
    """U6: el pórtico del eje 1 tiene solo sus barras; en las vigas el momento del
    plano del pórtico es Mz y en las columnas el de su eje local más cercano a la
    normal, con su signo, dibujado del lado traccionado y dentro del plano."""
    mf, mc, res, c = edificio
    normales = escena3d.ejes_portico(mf)
    assert set(normales) == {str(e["nombre"]) for e in mf.lista("ejes")}
    e = escena3d.armar_edificio(mc, mf, res, c, "M", "ambos", eje="1")
    n = normales["1"]
    eje = next(x for x in mf.lista("ejes") if x["nombre"] == "1")
    origen = np.array([*eje["p1"], 0.0])
    assert e.barras and e.visibles == {b.id for b in e.barras}
    assert len(e.barras) < mc.n_barras
    for b in e.barras:
        assert abs((b.p_i - origen) @ n) < 1e-9 and abs((b.p_j - origen) @ n) < 1e-9
    assert not e.losas and not e.diafragmas and len(e.ejes_proyecto) == 1
    assert {r.barra for r in e.rellenos} <= e.visibles
    for b in e.barras:
        d = c.diagrama(b.id)
        ny, nz = b.ejes[1] @ n, b.ejes[2] @ n
        esperado = d["Mz"] if abs(nz) >= abs(ny) else d["My"]
        k = int(np.argmax(np.abs(esperado)))
        if abs(esperado[k]) < 1e-9:
            continue
        r = next(r for r in e.rellenos if r.barra == b.id and r.signo == np.sign(esperado[k]))
        desvio = r.borde[k] - r.eje[k]
        assert abs(desvio @ n) < 1e-12  # en el plano del pórtico
        assert np.linalg.norm(desvio) == pytest.approx(abs(esperado[k]) * e.escala_diagrama)
    # Vista de frente: eje 1 sobre X, eje A sobre Y.
    assert escena3d.acimut_portico(n) == pytest.approx(0.0)
    assert abs(escena3d.acimut_portico(normales["A"])) == pytest.approx(90.0)
    deformada = escena3d.armar_edificio(mc, mf, res, c, "D", "calculo", eje="1")
    assert len(deformada.deformada) == len(deformada.barras)
    # Un eje que no está deja el edificio entero.
    assert len(escena3d.armar_edificio(mc, mf, res, c, "M", "calculo", eje="Z").barras) == (
        mc.n_barras
    )


def test_dibujar_el_edificio(pv, edificio):
    mf, mc, res, c = edificio
    from nervi.gui import vista3d

    p = pv.Plotter(off_screen=True, window_size=(400, 300))
    e = escena3d.armar_edificio(mc, mf, res, c, "M", "ambos")
    e.resaltadas = {0}
    actores = vista3d.dibujar(p, e, None, "Momento", paso_grilla=1.0, ejes=False)
    assert "barras" in actores
    p.close()


@pytest.fixture
def ventana_edificio(pv, qtbot, monkeypatch):
    from nervi.gui import ajustes
    from nervi.gui.ventana import Ventana
    from nervi.gui.vista3d import Vista3D

    monkeypatch.setattr(ajustes, "ARCHIVO", os.devnull)
    monkeypatch.setattr(Vista3D, "DURACION_MS", 0)
    # Sin preguntar por los cambios al cerrar: qtbot cierra antes que el fixture.
    monkeypatch.setattr(Ventana, "_seguir_si_hay_cambios", lambda self: True)
    s = Sesion(formato.Documento.nuevo())
    s.editar_fisico(_edificio().a_json())
    v = Ventana(s)
    qtbot.addWidget(v)
    v.resize(1400, 900)
    v.show()
    yield v
    v.close()


def test_edificio_en_3d_con_mostrar_y_resultados(ventana_edificio):
    from nervi.gui.vista3d import Vista3D

    v = ventana_edificio
    assert v.modo == "edificio" and v.vista_visible() == "planta"
    assert not v.ctx_calculo.isVisible()
    v.mostrar_vista("3d")
    w = v.vista3d
    assert isinstance(w, Vista3D) and w.edificio and v.vistas.currentWidget() is w
    # Mostrar Físico · Analítico · Ambos va en Cálculo (Idea 10): en Modelo se ve el
    # edificio que se dibuja.
    assert not w.grupo_mostrar.isVisible() and not w.b_cargas.isVisible()
    # Diagrama y Combinación: en la etapa Cálculo, que abre en la planta.
    assert not v.ctx_calculo.isVisible()
    v.ir_a_etapa(etapas.CALCULO)
    assert v.vista_visible() == "planta" and v.ctx_calculo.isVisible()
    v.mostrar_vista("3d")
    assert w.grupo_mostrar.isVisible()
    assert len(w.escena.cajas) and not w.escena.rellenos  # sin calcular todavía
    assert v.calcular()
    assert w.escena.rellenos and w.escena.escala_diagrama > 0
    w.elegir_mostrar("calculo")
    assert len(w.escena.cajas) == 0 and w.escena.ver_nudos
    w.elegir_mostrar("edificio")
    assert len(w.escena.cajas) and not w.escena.ver_nudos
    # Un clic en una barra elige el elemento del edificio del que sale.
    mc = v.sesion.modelo_calculo()
    k = mc.barras_de("vigas", v.edificio.modelo().lista("vigas")[0]["id"])[0]
    w.barra_pulsada.emit(k)
    assert v.edificio.eleccion == ("vigas", mc.origenes[k].id)
    assert w.escena.resaltadas == {k}
    w.barra_pulsada.emit(None)
    assert v.edificio.eleccion is None
    # U6: plano x-z y pórtico de un eje.
    assert v.grupo_plano.isVisible() and v.combo_portico.isVisible()
    w.elegir_mostrar("calculo")
    v.elegir_plano("xz")
    assert w.plano == "xz" and "Momento My" in w.etiqueta.text()
    assert v.combo_portico.count() == 1 + len(v.edificio.modelo().lista("ejes"))
    v.elegir_portico("1")
    assert w.eje == "1" and len(w.escena.barras) < mc.n_barras
    assert not v.grupo_plano.isEnabled() and w.etiqueta.text().startswith("Pórtico 1")
    v.elegir_portico("")
    assert len(w.escena.barras) == mc.n_barras and v.grupo_plano.isEnabled()
    v.elegir_plano("xy")
    # La brújula, en un edificio, siempre mira en 3D.
    v._vista_desde_brujula("-Y")
    assert v.vista_visible() == "3d"
    v.mostrar_vista("planta")
    assert v.vistas.currentWidget() is v.planta and v.ctx_calculo.isVisible()


# --- Idea 9: estilo A · Técnico lineal ---------------------------------------------------
def test_ordenadas_cada_medio_metro_con_su_signo(sesion):
    res = sesion.resultado()
    e = escena3d.armar(sesion.modelo, res, sesion.indices, "M", sesion.combinacion)
    o, signos = e.ordenadas, e.signo_ordenadas
    assert len(o) and len(o) == len(signos) and set(np.unique(signos)) <= {-1, 1}
    # Cada ordenada va del eje de una barra a su borde: en la viga (z = 3), vertical,
    # hacia abajo con M positivo (se dibuja del lado -y local) y hacia arriba si es negativo.
    viga = np.isclose(o[:, 0, 2], 3.0) & (o[:, 0, 0] > 1e-9) & (o[:, 0, 0] < 6.0 - 1e-9)
    caida = o[viga, 0, 2] - o[viga, 1, 2]
    assert np.all(np.sign(caida) == signos[viga])
    np.testing.assert_allclose(o[viga, 0, :2], o[viga, 1, :2], atol=1e-12)
    # Separadas al menos medio metro a lo largo de la viga (6 m).
    xs = np.unique(np.round(o[viga, 0, 0], 9))
    assert np.diff(xs).min() >= escena3d.PASO_ORDENADAS - 1e-9
    assert len(xs) >= 6


def test_ordenadas_del_edificio_sin_bucle_por_barra(edificio):
    mf, mc, res, c = edificio
    e = escena3d.armar_edificio(mc, mf, res, c, "M", "calculo")
    assert len(e.ordenadas) and len(e.ordenadas) == len(e.signo_ordenadas)
    largo = np.linalg.norm(e.ordenadas[:, 1] - e.ordenadas[:, 0], axis=1)
    assert largo.max() <= escena3d.ALTURA_DIAGRAMA * e.tamano * (1 + 1e-9)
    # Ejes de proyecto a la altura del terreno, con sus nombres.
    assert [n for n, _ in e.ejes_proyecto] == [x["nombre"] for x in mf.lista("ejes")]
    z = min(p[2] for p in e.nudos.values())
    assert all(np.allclose(p[:, 2], z) for _, p in e.ejes_proyecto)
    assert e.unidades == {"f": "kN", "l": mc.longitud}


def test_distribuidas_de_cada_barra_no_se_suman_en_el_nudo():
    doc = documento_ejemplo()
    m = doc.modelo
    m["cargas_barra"] = [
        {"caso": 1, "barra": 1, "tipo": "uniforme", "ejes": "global", "qx": 0.0, "qy": -5.0},
        {"caso": 1, "barra": 2, "tipo": "uniforme", "ejes": "global", "qx": 0.0, "qy": -5.0},
    ]
    e = escena3d.geometria(m)
    flechas = escena3d.cargas(e, m, "D")
    assert {f.barra for f in flechas} == {1, 2}
    assert all(f.valor == pytest.approx(5.0) for f in flechas)


def test_trazos_cortan_la_linea_en_rayas():
    from nervi.gui import vista3d

    linea = [np.array([[0.0, 0.0, 0.0], [10.0, 0.0, 0.0]])]
    a, b = vista3d.trazos(linea, (0.6, 0.4))
    largo = np.linalg.norm(b - a, axis=1).sum()
    assert largo == pytest.approx(6.0, rel=0.05)
    # Ningún pedazo cae en un hueco del patrón.
    medio = ((a + b) / 2)[:, 0] % 1.0
    assert np.all(medio < 0.6)


def test_flechas_finas_con_su_rotulo(sesion):
    from nervi.gui import vista3d

    e = escena3d.armar(sesion.modelo, None, None, "M", sesion.combinacion)
    cuerpos, puntas, rotulos = vista3d._flechas(e.cargas, e.tamano)
    # Una flecha por carga más la línea que une las colas de la distribuida.
    distribuidas = [f for f in e.cargas if f.distribuida]
    assert cuerpos.n_cells == len(e.cargas) + len(distribuidas) - 1
    assert puntas.n_points > 0
    assert sorted((round(v, 6), d) for _, v, d in rotulos) == [(15.0, False), (34.0, True)]


def test_dibujar_sin_luces_ni_esferas(pv, sesion):
    from nervi.gui import vista3d

    e = escena3d.armar(sesion.modelo, sesion.resultado(), sesion.indices, "M", sesion.combinacion)
    p = pv.Plotter(off_screen=True, window_size=[600, 400])
    try:
        actores = vista3d.dibujar(p, e, Seleccion("nudo", 1), "Momento", paso_grilla=1.0)
        barras = actores["barras"]
        assert barras.prop.line_width == pytest.approx(vista3d.ANCHO_BARRA)
        assert not barras.prop.render_lines_as_tubes and not barras.prop.lighting
        for actor in p.renderer.actors.values():
            prop = getattr(actor, "prop", None)
            if prop is not None and hasattr(prop, "render_points_as_spheres"):
                assert not prop.render_points_as_spheres
    finally:
        p.close()


def test_etiqueta_chica_como_la_vista_de_frente(ventana_3d):
    v = ventana_3d
    v.ir_a_etapa(etapas.CALCULO)
    v.mostrar_vista("3d")
    w = v.vista3d
    assert v.statusBar().currentMessage() == w.AYUDA
    e = w.etiqueta
    assert e.isVisible() and e.objectName() == "etiqueta_lienzo"
    # La misma notación de unidades que la vista de frente: corchetes.
    assert e.text().startswith(("Momento [", "Cortante [", "Axil [", "Deformada"))
    assert e.x() == 10 and e.geometry().bottom() == w.height() - 11
    assert e.font().pointSizeF() == pytest.approx(8.0)


def test_guardar_o_disenar_no_pierde_la_camara_del_edificio(ventana_edificio, tmp_path):
    """Guardar, dimensionar o cambiar la carátula avisan ``archivo_cambiado`` sin tocar
    la geometría: la vista queda donde está y el botón del medio sigue desplazando
    (antes: ``AttributeError: 'NoneType' object has no attribute 'desplazar'``)."""
    v = ventana_edificio
    v.mostrar_vista("3d")
    w, s = v.vista3d, v.sesion
    w.orientar(8.0, 34.0)
    camara = w.camara
    s.guardar(tmp_path / "edificio.nrv")
    assert w.camara == camara
    _arrastrar_con_el_medio(w)
    movida = w.camara
    assert movida is not None and movida != camara
    assert (movida.acimut, movida.elevacion) == (camara.acimut, camara.elevacion)
    s.calcular_edificio()
    s.disenar_edificio()
    datos = s.proyecto
    datos["datos"]["nombre"] = "Prueba"
    s.editar_proyecto(datos)
    assert w.camara == movida


def test_editar_el_edificio_mirandolo_no_mueve_la_vista(ventana_edificio):
    v = ventana_edificio
    v.mostrar_vista("3d")
    w, s = v.vista3d, v.sesion
    w.orientar(8.0, 34.0)
    camara = w.camara
    nuevo = _edificio()
    nuevo.agregar_piso("Tanque", 30.0)
    s.editar_fisico(nuevo.a_json())
    assert w.camara == camara
    # Con el 3D tapado, al volver se encuadra lo que se dibujó.
    v.mostrar_vista("planta")
    s.editar_fisico(_edificio().a_json())
    v.mostrar_vista("3d")
    assert w.camara == w.encuadre("isometrica")
    # Otro proyecto se encuadra de nuevo.
    w.orientar(8.0, 34.0)
    otro = formato.Documento.nuevo()
    otro.fisico = _edificio().a_json()
    s.nuevo(otro)
    assert w.camara is not None and w.camara.acimut != 8.0


def test_botones_del_mouse_sin_nada_dibujado(ventana_3d):
    v = ventana_3d
    v.mostrar_vista("3d")
    v.sesion.nuevo()
    w = v.vista3d
    assert w.camara is None
    _arrastrar_con_el_medio(w)
    assert w.camara is None and w._arrastre is None
