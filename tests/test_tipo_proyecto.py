# SPDX-License-Identifier: GPL-3.0-or-later
"""Tipo de proyecto (Idea 10): *Edificio* o *Estructura de barras*. El tipo se deduce
de los módulos del ``.nrv`` (con ``fisico.json``, edificio), así que los archivos
guardados antes lo tienen sin migrar nada; la interfaz muestra el tipo y no mezcla las
herramientas de uno con las del otro."""

import importlib.util
import os
from pathlib import Path

import pytest

from nervi import formato
from nervi.proyecto import Proyecto, documento_ejemplo

RAIZ = Path(__file__).resolve().parents[1]
DATOS = RAIZ / "tests" / "datos" / "nrv"


def _edificio():
    spec = importlib.util.spec_from_file_location(
        "edificio_fisico", RAIZ / "examples" / "edificio_fisico.py"
    )
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod.armar()


# --- Formato y API ---------------------------------------------------------------------
def test_documento_nuevo_de_cada_tipo():
    barras = formato.Documento.nuevo()
    assert barras.tipo == "barras" and barras.fisico is None
    edificio = formato.Documento.nuevo("edificio")
    assert edificio.tipo == "edificio"
    assert edificio.fisico == formato.fisico.nuevo()
    assert formato.Documento.nuevo("barras").tipo == "barras"
    with pytest.raises(ValueError, match="tipo de proyecto"):
        formato.Documento.nuevo("cercha")
    assert formato.TIPOS == {"edificio": "Edificio", "barras": "Estructura de barras"}


@pytest.mark.parametrize(
    "archivo, tipo",
    [
        ("modelo-v1.nrv", "barras"),
        ("modelo-v1-sin-modulos.nrv", "barras"),
        ("diseno-v3.nrv", "barras"),
        ("fisico-v1.nrv", "edificio"),
        ("fisico-v3.nrv", "edificio"),
        ("edificio-v1.nrv", "edificio"),
    ],
)
def test_los_archivos_de_referencia_tienen_su_tipo(archivo, tipo):
    """Sin migración: un proyecto guardado antes de la Idea 10 se abre con su tipo."""
    doc = formato.abrir(DATOS / archivo)
    assert doc.tipo == tipo
    assert not doc.migrado_desde or "proyecto" not in doc.migrado_desde


@pytest.mark.parametrize("tipo", ["barras", "edificio"])
def test_el_tipo_se_conserva_al_guardar(tmp_path, tipo):
    ruta = tmp_path / f"{tipo}.nrv"
    formato.guardar(formato.Documento.nuevo(tipo), ruta)
    assert formato.abrir(ruta).tipo == tipo


def test_proyecto_tipo_y_nombre():
    p = Proyecto(documento_ejemplo())
    assert (p.tipo, p.nombre_tipo, p.es_edificio) == ("barras", "Estructura de barras", False)
    p = Proyecto(formato.Documento.nuevo("edificio"))
    assert (p.tipo, p.nombre_tipo, p.es_edificio) == ("edificio", "Edificio", True)


def test_un_agente_no_propone_barras_en_un_edificio():
    """En un edificio el modelo de cálculo se genera: no se aceptan propuestas de nudos
    y barras (vendrían de un agente o de un importador)."""
    p = Proyecto(formato.Documento.nuevo("edificio"))
    with pytest.raises(ValueError, match="edificio"):
        p.proponer(documento_ejemplo().modelo, "ia: prueba")
    assert p.propuestas == []
    # En una estructura de barras sí.
    q = Proyecto(formato.Documento.nuevo())
    assert q.proponer(documento_ejemplo().modelo, "ia: prueba").id == 1


# --- Interfaz ----------------------------------------------------------------------------
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")


@pytest.fixture(autouse=True)
def preferencias_aparte(tmp_path, monkeypatch):
    try:
        from nervi.gui import ajustes
    except ImportError:
        return
    monkeypatch.setattr(ajustes, "ARCHIVO", str(tmp_path / "preferencias.ini"))


def _ventana(qtbot, doc):
    pytest.importorskip("PySide6.QtWidgets", exc_type=ImportError)
    pytest.importorskip("pytestqt")
    from nervi.gui.sesion import Sesion
    from nervi.gui.ventana import Ventana

    v = Ventana(Sesion(doc))
    v.show()
    qtbot.waitExposed(v)
    return v


def _cerrar(v):
    v.sesion.modificado = False
    v.close()
    v.deleteLater()


def _doc_edificio():
    doc = formato.Documento.nuevo("edificio")
    doc.fisico = _edificio().a_json()
    return doc


def test_la_barra_de_titulo_muestra_el_tipo(qtbot):
    v = _ventana(qtbot, _doc_edificio())
    assert v.lbl_tipo.text() == "Edificio"
    assert v.tipo_proyecto.isVisible()
    assert "Edificio" in v.tipo_proyecto.accessibleName()
    v.sesion.modificado = False
    v.nuevo(edificio=False)
    assert v.lbl_tipo.text() == "Estructura de barras"
    assert v.modo == "calculo"
    v.nuevo()
    assert v.lbl_tipo.text() == "Edificio"
    assert v.modo == "edificio"
    _cerrar(v)


def test_nuevo_tiene_los_dos_tipos(qtbot):
    v = _ventana(qtbot, documento_ejemplo())
    assert v.a_nuevo.text() == "Nuevo proyecto"
    p = v.mostrar_inicio()
    assert [t.text() for t in p.tipos.values()] == ["Edificio", "Estructura de barras"]
    _cerrar(v)


def test_un_edificio_no_tiene_herramientas_de_barras(qtbot):
    v = _ventana(qtbot, _doc_edificio())
    assert v.a_plantas.isVisible()
    # Importar DXF sí está: en un edificio deja las capas de calco (test_calco.py).
    assert v.a_importar_dxf.isEnabled()
    assert not any(a.isVisible() for a in v._acciones_tablas)
    # Ni con una herramienta del modelo de cálculo ni con sus tablas se pasa al pórtico.
    v.elegir_herramienta("barra", calculo=True)
    assert v.modo == "edificio"
    v.mostrar_tabla("barras")
    assert v.modo == "edificio"
    textos = {e.texto for e in v.entradas_paleta()}
    assert "Gestor de plantas" in textos
    assert "Importar DXF" in textos
    assert not any(t.startswith("Editar ") and "nudos" in t for t in textos)
    _cerrar(v)


def test_una_estructura_de_barras_no_tiene_plantas(qtbot):
    v = _ventana(qtbot, documento_ejemplo())
    assert v.modo == "calculo"
    assert not v.a_plantas.isVisible()
    assert v.a_importar_dxf.isEnabled()
    assert all(a.isVisible() for a in v._acciones_tablas)
    v.elegir_herramienta("columna")
    assert v.modo == "calculo"
    assert v.gestionar_plantas() is None
    textos = {e.texto for e in v.entradas_paleta()}
    assert "Gestor de plantas" not in textos and "Importar DXF" in textos
    _cerrar(v)


def test_selector_fisico_analitico_ambos():
    pytest.importorskip("PySide6.QtWidgets", exc_type=ImportError)
    from nervi.gui import escena3d

    assert escena3d.MOSTRAR == {"edificio": "Físico", "calculo": "Analítico", "ambos": "Ambos"}
