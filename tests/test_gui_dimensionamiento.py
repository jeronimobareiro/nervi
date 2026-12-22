# SPDX-License-Identifier: GPL-3.0-or-later
"""Etapa Dimensionamiento del edificio (U7, pasos 3 a 5): panel por elemento,
colores de estado en la planta, el 3D y el árbol, Propiedades y la ventana
*Resolver no cumplimientos* (pytest-qt, sin pantalla)."""

import importlib.util
import os
from pathlib import Path

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
pytest.importorskip("PySide6.QtWidgets", exc_type=ImportError)
pytest.importorskip("pytestqt")

from nervi import formato
from nervi.fisico import ModeloFisico
from nervi.gui import diseno_edificio as de_gui
from nervi.gui import escena3d, etapas
from nervi.gui.sesion import Sesion
from nervi.gui.ventana import Ventana

RAIZ = Path(__file__).resolve().parents[1]

pytestmark = pytest.mark.filterwarnings(
    "ignore::nervi.design.aci318.materiales.ModuloExperimentalWarning"
)


def _edificio(sobrecarga_l102: float | None = None) -> ModeloFisico:
    spec = importlib.util.spec_from_file_location(
        "edificio_fisico", RAIZ / "examples" / "edificio_fisico.py"
    )
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    mf = mod.armar()
    if sobrecarga_l102 is not None:
        losa = next(x for x in mf.lista("losas") if x["nombre"] == "L102")
        mf.editar("losas", losa["id"], sobrecarga=sobrecarga_l102)
    return mf


@pytest.fixture(autouse=True)
def preferencias_aparte(tmp_path, monkeypatch):
    from nervi.gui import ajustes

    monkeypatch.setattr(ajustes, "ARCHIVO", str(tmp_path / "preferencias.ini"))


def _ventana(qtbot, mf: ModeloFisico) -> Ventana:
    doc = formato.Documento.nuevo("edificio")
    doc.fisico = mf.a_json()
    v = Ventana(Sesion(doc))
    v.show()
    qtbot.waitExposed(v)
    piso = next(p["id"] for p in mf.lista("pisos") if p["nombre"] == "Piso 1")
    v.edificio.ir_a_piso(piso)
    return v


@pytest.fixture
def ventana(qtbot):
    v = _ventana(qtbot, _edificio(35.0))
    yield v
    v.sesion.modificado = False
    v.close()
    v.deleteLater()


def test_panel_por_elemento_y_colores(ventana):
    s = ventana.sesion
    assert not ventana.b_resolver.isVisible()
    assert ventana.planta.estados is None
    assert ventana.disenar()
    r = s.diseno_edificio
    assert r.no_cumplen == [("vigas", 2), ("vigas", 4)]
    # Panel: una fila por viga y columna de la planta que se ve.
    panel = ventana.diseno_edificio
    mf = ModeloFisico.desde_json(s.fisico)
    piso = ventana.edificio.piso
    vigas = [v for v in mf.lista("vigas") if v["piso"] == piso]
    assert panel.tabla.rowCount() == len(panel._orden) >= len(vigas)
    k = panel._orden.index(("vigas", 2))
    assert panel.tabla.item(k, 4).text() == "✕ no cumple"
    assert "2 no cumplen" in panel.lbl_estado.text()
    # Elegir en el panel elige en la planta, y al revés.
    panel.tabla.selectRow(k)
    assert ventana.edificio.eleccion == ("vigas", 2)
    ventana.edificio.elegir("vigas", 1)
    assert panel.tabla.selectionModel().selectedRows()[0].row() == panel._orden.index(("vigas", 1))
    # Doble clic: las verificaciones con su artículo.
    d = panel.ver_verificaciones(k)
    assert d is not None and d.tabla.rowCount() > 0
    d.close()
    # Planta y 3D pintan por estado; el botón Resolver muestra cuántos.
    assert ventana.planta.estados is not None
    assert ventana.planta.estados("vigas", 2, None)[0] == "no cumple"
    assert ventana.planta.estados("vigas", 1, None)[0] == "cumple"
    assert ventana.b_resolver.isVisible() and ventana.b_resolver.text().strip() == "2"
    # Propiedades: el diseño del elemento elegido.
    titulo, filas = ventana._esfuerzos_edificio("vigas", 1)
    assert titulo == "DISEÑO · experimental"
    assert filas[0][0] == "Estado" and "cumple" in filas[0][1]
    # Un cambio del edificio deja el diseño desactualizado: sin colores ni botón.
    fisico = s.fisico
    fisico["pisos"][1]["sobrecarga"] = 3.0
    s.editar_fisico(fisico)
    assert not ventana.b_resolver.isVisible()
    assert ventana.planta.estados is None
    assert "desactualizado" in panel.lbl_estado.text()


def test_arbol_dimensionamiento():
    p_mf = _edificio(35.0)
    doc = formato.Documento.nuevo("edificio")
    doc.fisico = p_mf.a_json()
    s = Sesion(doc)
    assert [f.codigo for f in de_gui.filas_arbol(p_mf, None, None, False)] == [
        "Estado",
        "Sin dimensionar",
    ]
    r = s.disenar_edificio()
    piso = next(p["id"] for p in p_mf.lista("pisos") if p["nombre"] == "Piso 1")
    filas = de_gui.filas_arbol(p_mf, r, piso, True)
    grupos = [f.clave for f in filas if f.grupo]
    assert grupos == ["ok", "no_cumplen", "dim_vigas", "dim_columnas"]
    no = [f for f in filas if f.clave == "vigas" and f.dato == "✕"]
    assert [f.ref for f in no] == [2, 4]
    assert [f.codigo for f in de_gui.filas_arbol(p_mf, r, piso, False)][1] == "Desactualizado"


def test_orden_de_las_piezas_del_3d():
    mf = _edificio()
    cajas, _losas = escena3d.piezas_edificio(mf)
    assert len(escena3d.orden_piezas(mf)) == len(cajas)


def test_resolver_aplica_y_se_deshace(ventana):
    s = ventana.sesion
    assert ventana.disenar()
    antes = s.fisico
    d = ventana.resolver_no_cumplimientos()
    assert d.lista.count() == 2
    assert d.elegido() == ("vigas", 2)
    assert not d.juntos.isHidden() and d.juntos.isChecked()
    assert "V104" in d.juntos.text()
    assert d.opciones and d.opciones[0].isChecked()
    assert all(sol.cumple for sol in d.soluciones)
    assert d.soluciones[0].elementos == [("vigas", 2), ("vigas", 4)]
    assert d.aplicar()
    assert s.diseno_edificio_al_dia and s.diseno_edificio.no_cumplen == []
    assert d.lista.count() == 0 and not d.b_aplicar.isEnabled()
    assert not ventana.b_resolver.isVisible()
    assert "todo cumple" in ventana.statusBar().currentMessage()
    d.close()
    # Un solo Ctrl+Z vuelve a la sección anterior.
    s.deshacer()
    assert s.fisico == antes
    assert not s.diseno_edificio_al_dia


def test_resolver_a_mano_abre_el_elemento_en_modelo(ventana):
    assert ventana.disenar()
    d = ventana.resolver_no_cumplimientos()
    d.lista.setCurrentRow(1)
    assert d.elegido() == ("vigas", 4)
    d.a_mano.setChecked(True)
    assert d.aplicar()
    assert ventana.etapas.checkedId() == etapas.MODELO
    assert ventana.edificio.eleccion == ("vigas", 4)


def test_sin_no_cumplimientos_no_hay_boton(qtbot):
    v = _ventana(qtbot, _edificio())
    assert v.disenar()
    assert v.sesion.diseno_edificio.no_cumplen == []
    assert not v.b_resolver.isVisible()
    assert v.etapas.checkedId() == etapas.DIMENSIONAMIENTO
    v.sesion.modificado = False
    v.close()
