# SPDX-License-Identifier: GPL-3.0-or-later
"""Calco del edificio (Idea 5, M30): *Importar DXF* en un edificio deja las capas del
dibujo de calco detrás de una planta, con enganche a sus líneas. Módulo ``calco`` del
``.nrv``, importador (``nervi.importar.dxf.importar_edificio``), proyecto, enganche e
interfaz. Ejes, columnas, vigas y muros llegan con la tarea C13."""

import copy
import doctest
import importlib.util
from pathlib import Path

import numpy as np
import pytest

from nervi import formato
from nervi.enganche import geometria_planta
from nervi.fisico import ModeloFisico
from nervi.formato import calco as fcalco
from nervi.importar import dxf
from nervi.proyecto import Proyecto

RAIZ = Path(__file__).resolve().parents[1]


def _edificio() -> ModeloFisico:
    spec = importlib.util.spec_from_file_location(
        "edificio_fisico", RAIZ / "examples" / "edificio_fisico.py"
    )
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod.armar()


def _doc_edificio():
    doc = formato.Documento.nuevo("edificio")
    doc.fisico = _edificio().a_json()
    return doc


def _linea(capa, xa, ya, xb, yb) -> str:
    return f"0\nLINE\n8\n{capa}\n10\n{xa}\n20\n{ya}\n11\n{xb}\n21\n{yb}\n"


def _dxf(entidades: str, insunits: int | None = 4) -> str:
    cab = "0\nSECTION\n2\nHEADER\n"
    if insunits is not None:
        cab += f"9\n$INSUNITS\n70\n{insunits}\n"
    cab += "0\nENDSEC\n"
    return f"{cab}0\nSECTION\n2\nENTITIES\n{entidades}0\nENDSEC\n0\nEOF\n"


#: Planta de arquitectura en mm: dos muros, un tabique, una puerta (arco de 90°), una
#: capa estructural de columnas, una de cotas (no se usa) y un texto.
PLANO = _dxf(
    _linea("ARQ-MUROS", -200, -200, 12200, -200)
    + _linea("ARQ-MUROS", 12200, -200, 12200, 5200)
    + _linea("ARQ-TABIQUES", 3000, 0, 3000, 5000)
    + "0\nARC\n8\nARQ-ABERTURAS\n10\n3000\n20\n1000\n40\n800\n50\n0\n51\n90\n"
    + _linea("EST-COLUMNAS", 0, 0, 400, 0)
    + _linea("COTAS", 0, -1000, 12000, -1000)
    + "0\nTEXT\n8\nCOTAS\n1\nPlanta\n"
)

CALCO = {
    "calcos": [
        {
            "id": 1,
            "nombre": "arq.dxf",
            "piso": 2,
            "capas": [
                {"nombre": "MUROS", "segmentos": [[0.0, 0.0, 6.0, 0.0], [6.0, 0.0, 6.0, 5.0]]}
            ],
        }
    ]
}


# --- Formato ----------------------------------------------------------------------------
def test_doctest():
    assert doctest.testmod(fcalco).failed == 0


def test_valido_y_se_guarda(tmp_path):
    doc = _doc_edificio()
    doc.calco = copy.deepcopy(CALCO)
    ruta = tmp_path / "p.nrv"
    formato.guardar(doc, ruta)
    otra = formato.abrir(ruta)
    assert otra.calco == CALCO and otra.avisos == []
    assert otra.manifiesto["modulos"]["calco"] == formato.MODULOS["calco"].entrada()
    # Sin calcos no se escribe el módulo.
    doc.calco = None
    formato.guardar(doc, ruta)
    assert "calco" not in formato.abrir(ruta).manifiesto["modulos"]


@pytest.mark.parametrize(
    "cambio, ruta",
    [
        (lambda d: d.update(otra=1), "otra"),
        (lambda d: d["calcos"][0].update(id=0), "calcos[0].id"),
        (lambda d: d["calcos"].append(copy.deepcopy(d["calcos"][0])), "calcos[1].id"),
        (lambda d: d["calcos"][0].update(nombre=""), "calcos[0].nombre"),
        (lambda d: d["calcos"][0].update(piso="Piso 1"), "calcos[0].piso"),
        (lambda d: d["calcos"][0].update(capas=[]), "calcos[0].capas"),
        (
            lambda d: d["calcos"][0]["capas"].append({"nombre": "MUROS", "segmentos": []}),
            "calcos[0].capas[1].nombre",
        ),
        (
            lambda d: d["calcos"][0]["capas"][0]["segmentos"].append([0, 0, 1]),
            "calcos[0].capas[0].segmentos[2]",
        ),
        (
            lambda d: d["calcos"][0]["capas"][0]["segmentos"].append([0, 0, 1, float("nan")]),
            "calcos[0].capas[0].segmentos[2]",
        ),
        (lambda d: d["calcos"][0].pop("piso"), "calcos[0].piso"),
    ],
)
def test_invalido_dice_donde(cambio, ruta):
    d = copy.deepcopy(CALCO)
    cambio(d)
    with pytest.raises(formato.FormatoError) as e:
        fcalco.validar(d)
    assert e.value.ruta == ruta


# --- Proyecto ---------------------------------------------------------------------------
def test_editar_calco_se_deshace_y_no_toca_resultados():
    p = Proyecto(_doc_edificio())
    eventos = []
    p.suscribir(eventos.append)
    p.calcular_edificio()
    assert p.edificio_al_dia
    p.editar_calco(copy.deepcopy(CALCO), "Importar el calco arq.dxf")
    assert p.calco == CALCO and p.doc.calco == CALCO
    assert "calco" in eventos and p.edificio_al_dia  # el calco no es la estructura
    assert p.que_deshacer == "Importar el calco arq.dxf"
    p.deshacer()
    assert p.doc.calco is None and p.calco == {"calcos": []}
    p.rehacer()
    assert p.calco == CALCO
    # Sin calcos, el módulo se quita.
    p.editar_calco({"calcos": []})
    assert p.doc.calco is None
    with pytest.raises(formato.FormatoError):
        p.editar_calco({"calcos": [{"id": 1}]})


# --- Importador ---------------------------------------------------------------------------
def test_capas_y_roles_sugeridos():
    d = dxf.leer_texto(PLANO)
    assert dxf.capas_edificio(d) == {
        "ARQ-ABERTURAS": 9,  # 90° en tramos de 10°
        "ARQ-MUROS": 2,
        "ARQ-TABIQUES": 1,
        "COTAS": 1,
        "EST-COLUMNAS": 1,
    }
    assert dxf.rol_por_nombre("EST-COLUMNAS") == "columnas"
    assert dxf.rol_por_nombre("EJES") == "ejes"
    assert dxf.rol_por_nombre("Vigas planta 1") == "vigas"
    assert dxf.rol_por_nombre("EST-TABIQUES-HA") == "muros"
    assert dxf.rol_por_nombre("ARQ-TABIQUES") == "calco"  # tabiques de arquitectura
    assert dxf.rol_por_nombre("COTAS") == "no_usar"
    # Hasta la tarea C13, lo que sería un elemento se propone como calco.
    assert dxf.rol_sugerido("EST-COLUMNAS") == "calco"
    assert dxf.rol_sugerido("COTAS") == "no_usar"
    assert set(dxf.ROLES_DISPONIBLES) <= set(dxf.ROLES)
    # Las curvas no cambian lo que arma la estructura de barras.
    assert "ARQ-ABERTURAS" not in d.capas and d.ignorados["ARC"] == 1
    assert dxf.no_usado(d) == "1 textos"


def test_importar_calco_en_metros_y_en_su_lugar():
    d = dxf.leer_texto(PLANO)
    roles = {"ARQ-MUROS": "calco", "ARQ-ABERTURAS": "calco", "COTAS": "no_usar"}
    r = dxf.importar_edificio(d, roles, nombre="arq.dxf", piso=2)
    assert r.fisico is None and r.id_calco == 1
    assert r.capas_calco == {"ARQ-ABERTURAS": 9, "ARQ-MUROS": 2}
    fcalco.validar(r.calco)
    (calco,) = r.calco["calcos"]
    assert calco["nombre"] == "arq.dxf" and calco["piso"] == 2
    muros = next(c for c in calco["capas"] if c["nombre"] == "ARQ-MUROS")
    assert muros["segmentos"] == [[-0.2, -0.2, 12.2, -0.2], [12.2, -0.2, 12.2, 5.2]]
    puerta = next(c for c in calco["capas"] if c["nombre"] == "ARQ-ABERTURAS")["segmentos"]
    assert puerta[0][:2] == [3.8, 1.0] and puerta[-1][2:] == pytest.approx([3.0, 1.8], abs=1e-9)
    # Al origen, la esquina de abajo a la izquierda va al (0, 0); en cm, todo x 10.
    r = dxf.importar_edificio(
        d, {"ARQ-MUROS": "calco"}, nombre="a", piso=None, al_origen=True, unidad="cm"
    )
    (calco,) = r.calco["calcos"]
    assert calco["piso"] is None
    assert calco["capas"][0]["segmentos"] == [[0.0, 0.0, 124.0, 0.0], [124.0, 0.0, 124.0, 54.0]]
    # Se suma a los calcos que ya hay, con un id nuevo.
    r2 = dxf.importar_edificio(d, {"ARQ-MUROS": "calco"}, nombre="b", piso=2, base_calco=r.calco)
    assert [c["id"] for c in r2.calco["calcos"]] == [1, 2] and r2.id_calco == 2
    assert r.calco["calcos"][0]["nombre"] == "a" and len(r.calco["calcos"]) == 1  # no la pisa


def test_importar_calco_errores():
    d = dxf.leer_texto(PLANO)
    with pytest.raises(dxf.DXFError, match="tarea C13"):
        dxf.importar_edificio(d, {"EST-COLUMNAS": "columnas"}, nombre="a", piso=1)
    with pytest.raises(dxf.DXFError, match="Rol desconocido"):
        dxf.importar_edificio(d, {"EST-COLUMNAS": "losas"}, nombre="a", piso=1)
    sin_unidad = dxf.leer_texto(_dxf(_linea("A", 0, 0, 1, 0), insunits=None))
    with pytest.raises(dxf.DXFError, match="unidad"):
        dxf.importar_edificio(sin_unidad, {"A": "calco"}, nombre="a", piso=1)
    # Sin capas de calco no hay calco nuevo.
    r = dxf.importar_edificio(d, {"COTAS": "no_usar"}, nombre="a", piso=1)
    assert r.calco is None and r.id_calco is None and r.capas_calco == {}


# --- Enganche ---------------------------------------------------------------------------
def test_se_engancha_al_calco_y_dice_su_capa():
    mf = _edificio()
    piso = mf.pisos_ordenados()[1]["id"]
    sin = geometria_planta(mf, piso)
    capas = [
        ("MUROS", np.array([[20.0, 0.0, 26.0, 0.0]])),
        ("TABIQUES", np.array([[23.0, -2.0, 23.0, 2.0], [24.0, -2.0, 24.0, 2.0]])),
    ]
    con = geometria_planta(mf, piso, calco=capas)
    assert con.indice.cantidad == (sin.indice.cantidad[0], sin.indice.cantidad[1] + 3)
    assert con.capas_calco == ["MUROS", "TABIQUES"]
    e = con.indice.enganchar(23.05, 0.04, radio=0.3)
    assert e.tipo == "cruce" and e.punto == pytest.approx((23.0, 0.0))
    assert con.origen(e) == ("calco", 0)
    e = con.indice.enganchar(24.0, 1.98, radio=0.3)
    assert e.tipo == "extremo" and con.origen(e) == ("calco", 1)
    # Lo del edificio sigue diciendo de qué elemento sale.
    viga = mf.en_piso(piso)["vigas"][0]
    x = (viga["p1"][0] + viga["p2"][0]) / 2
    y = (viga["p1"][1] + viga["p2"][1]) / 2
    assert con.origen(con.indice.enganchar(x, y, radio=0.3)) == sin.origen(
        sin.indice.enganchar(x, y, radio=0.3)
    )


# --- Interfaz -----------------------------------------------------------------------------
@pytest.fixture
def ventana(qtbot):
    pytest.importorskip("PySide6.QtWidgets", exc_type=ImportError)
    pytest.importorskip("pytestqt")
    from nervi.gui.sesion import Sesion
    from nervi.gui.ventana import Ventana

    v = Ventana(Sesion(_doc_edificio()))
    v.show()
    qtbot.waitExposed(v)
    yield v
    v.sesion.modificado = False
    v.close()
    v.deleteLater()


def test_importar_dxf_en_un_edificio_deja_un_calco(ventana, tmp_path, qtbot):
    from nervi.gui.importar import DialogoCalcoDXF

    ruta = tmp_path / "arq.dxf"
    ruta.write_text(PLANO)
    est = ventana.edificio
    est.ir_a_piso(2)
    d = ventana.importar_dxf(ruta)
    assert isinstance(d, DialogoCalcoDXF)
    roles = d.roles_elegidos()
    assert roles["EST-COLUMNAS"] == "calco" and roles["COTAS"] == "no_usar"
    # Ejes, columnas, vigas y muros están, apagados, hasta la tarea C13.
    combo = d.roles["EST-COLUMNAS"]
    modelo = combo.model()
    apagados = [combo.itemData(k) for k in range(combo.count()) if not modelo.item(k).isEnabled()]
    assert apagados == ["ejes", "columnas", "vigas", "muros"]
    assert d.piso.currentData() == 2
    assert "ARQ-MUROS" in d.lbl_resumen.text() and d.b_importar.isEnabled()
    assert d.lbl_no_usado.text() == "No se usan 1 textos."
    # La vista previa muestra el calco; el proyecto todavía no lo tiene.
    assert d.estado.calco_visible() and ventana.sesion.doc.calco is None
    # Todas las capas en "No usar": no hay nada que importar.
    for c in d.roles.values():
        c.setCurrentIndex(c.findData("no_usar"))
    assert not d.b_importar.isEnabled()
    d.roles["ARQ-MUROS"].setCurrentIndex(d.roles["ARQ-MUROS"].findData("calco"))
    d.importar()
    (calco,) = ventana.sesion.calco["calcos"]
    assert calco["piso"] == 2 and [c["nombre"] for c in calco["capas"]] == ["ARQ-MUROS"]
    assert ventana.sesion.que_deshacer == "Importar el calco arq.dxf"
    assert ventana.sesion.fisico == _edificio().a_json()  # la estructura no cambió

    # La planta lo dibuja y engancha en Modelo; la lista Calco está en la barra.
    assert ventana.planta.ver_calco and ventana.b_calco.isVisible()
    assert ventana.b_calco.toolTip() == "Calco: 1 de 1 capas a la vista"
    geo = ventana.planta.dibujo.geometria()
    assert geo.capas_calco == ["ARQ-MUROS"]
    e = geo.indice.enganchar(12.2, 2.0, radio=0.05)
    assert ventana.planta.dibujo._nombre_origen(*geo.origen(e)) == "calco ARQ-MUROS"
    ventana.planta.grab()  # se dibuja sin errores

    # En otra planta no se ve.
    est.ir_a_piso(1)
    assert est.calco_visible() == [] and not ventana.b_calco.isVisible()
    est.ir_a_piso(2)

    # Ocultar la capa desde la lista: no se ve ni se engancha, y no es un Ctrl+Z.
    (opcion,) = [a for a in ventana.b_calco.menu().actions() if a.isCheckable()]
    opcion.trigger()
    assert est.calco_oculto == {(1, "ARQ-MUROS")}
    assert ventana.planta.dibujo.geometria().capas_calco == []
    assert ventana.b_calco.toolTip() == "Calco: 0 de 1 capas a la vista"
    assert ventana.sesion.que_deshacer == "Importar el calco arq.dxf"
    opcion.trigger()
    assert est.calco_oculto == set()

    # En Cálculo no se ve ni está la lista.
    ventana.ir_a_etapa(2)
    assert not ventana.planta.ver_calco and not ventana.b_calco.isVisible()
    ventana.ir_a_etapa(0)

    # Quitar el calco es un paso de Ctrl+Z.
    quitar = [a for a in ventana.b_calco.menu().actions() if a.text().startswith("Quitar")]
    assert [a.text() for a in quitar] == ["Quitar el calco arq.dxf"]
    est.quitar_calco(1)
    assert ventana.sesion.doc.calco is None and not ventana.b_calco.isVisible()
    ventana.sesion.deshacer()
    assert ventana.sesion.calco["calcos"][0]["nombre"] == "arq.dxf"


def test_dialogo_sin_unidad_pide_elegirla(ventana, tmp_path):
    ruta = tmp_path / "sin.dxf"
    ruta.write_text(_dxf(_linea("ARQ", 0, 0, 1000, 0), insunits=None))
    d = ventana.importar_dxf(ruta)
    assert "unidad" in d.lbl_resumen.text() and not d.b_importar.isEnabled()
    d.unidad.setCurrentIndex(d.unidad.findData("mm"))
    assert d.b_importar.isEnabled()
    d.reject()
