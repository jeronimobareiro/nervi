# SPDX-License-Identifier: GPL-3.0-or-later
"""Memoria de cálculo del edificio (U10): capítulos, plantas, pórticos, equilibrio,
dimensionamiento y capítulos quitados en ``proyecto.json`` (módulo ``proyecto`` 2)."""

import importlib.util
from pathlib import Path

import numpy as np
import pytest

from nervi import formato
from nervi.fisico import ModeloFisico
from nervi.memoria import Tabla, formatear
from nervi.memoria.edificio import CAPITULOS_EDIFICIO, Normas, _ejes_locales, memoria_edificio
from nervi.proyecto import Proyecto, documento_ejemplo

pytest.importorskip("reportlab")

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


def _proyecto(sobrecarga_l102: float | None = None) -> Proyecto:
    doc = formato.Documento.nuevo("edificio")
    doc.fisico = _edificio(sobrecarga_l102).a_json()
    return Proyecto(doc)


def _texto(ruta: Path) -> str:
    pypdf = pytest.importorskip("pypdf")
    return "\n".join(p.extract_text() for p in pypdf.PdfReader(ruta).pages)


def _tablas(capitulo) -> list[Tabla]:
    salida = []
    for b in capitulo.bloques:
        if isinstance(b, Tabla):
            salida.append(b)
        elif hasattr(b, "bloques"):
            salida += _tablas(b)
    return salida


def _figuras(capitulo) -> list:
    salida = []
    for b in capitulo.bloques:
        if hasattr(b, "trazos"):
            salida.append(b)
        elif hasattr(b, "bloques"):
            salida += _figuras(b)
    return salida


def test_memoria_del_edificio_tiene_todos_los_capitulos():
    p = _proyecto()
    doc = p.memoria()
    titulos = [c.titulo for c in doc.capitulos]
    assert titulos[:-1] == list(CAPITULOS_EDIFICIO.values())[:-1]
    assert titulos[-1].startswith(CAPITULOS_EDIFICIO["dimensionamiento"])
    assert "ACI 318-19" in titulos[-1]
    # La carátula dice que el dimensionamiento es experimental y cita las dos normas.
    assert any("experimental" in a.lower() for a in doc.avisos)
    assert len(doc.normas) == 2


def test_quitar_capitulos():
    p = _proyecto()
    p.excluir_capitulos(["resultados", "dimensionamiento"])
    doc = p.memoria()
    titulos = [c.titulo for c in doc.capitulos]
    assert "Resultados" not in titulos
    assert not any(t.startswith("Dimensionamiento") for t in titulos)
    # Sin dimensionamiento, ni el aviso experimental ni la norma de hormigón.
    assert len(doc.normas) == 1
    assert len(doc.avisos) == 1
    # completa=True arma todo igual.
    assert len(p.memoria(completa=True).capitulos) == len(CAPITULOS_EDIFICIO)
    with pytest.raises(KeyError):
        memoria_edificio(
            ModeloFisico.desde_json(p.fisico),
            p.modelo_calculo(),
            p.resultados_edificio,
            p.combinaciones_edificio(),
            Normas("ASCE 7-16"),
            excluir=["portada"],
        )


def test_una_planta_por_planta_distinta():
    # Los tres pisos del ejemplo tienen la misma planta: se dibuja una sola vez.
    p = _proyecto()
    geo = p.memoria().capitulos[1]
    plantas = [f for f in _figuras(geo) if f.titulo.startswith("Planta")]
    assert len(plantas) == 1
    assert "Piso 1 · Piso 2 · Piso 3" in plantas[0].titulo
    # Con vigas que no cumplen en el Piso 1, su planta se dibuja aparte, con ellas en rojo.
    p = _proyecto(35.0)
    geo = p.memoria().capitulos[1]
    plantas = [f for f in _figuras(geo) if f.titulo.startswith("Planta")]
    assert len(plantas) == 2
    rojas = [t for t in plantas[0].trazos if t.estilo == "no_cumple"]
    assert len(rojas) == 2
    assert not any(t.estilo == "no_cumple" for t in plantas[1].trazos)


def test_equilibrio_de_cada_caso():
    # La suma de las reacciones verticales del caso D es el peso de todo el edificio, y
    # la del caso L la sobrecarga de las losas (memoria = motor, sin redondeos propios).
    p = _proyecto()
    mf = ModeloFisico.desde_json(p.fisico)
    cargas = p.memoria().capitulos[3]
    tabla = next(t for t in _tablas(cargas) if t.titulo.startswith("Control de equilibrio"))
    sobrecarga = sum(
        mf.area_losa(lo["id"]) * mf.cargas_losa(lo["id"])["sobrecarga"] for lo in mf.lista("losas")
    )
    fila_l = next(f for f in tabla.filas if f[0] == "L")
    assert float(fila_l[3].replace(",", ".")) == pytest.approx(sobrecarga, rel=1e-3)
    r = p.resultados_edificio["L"].reacciones
    assert r[:, 2].sum() == pytest.approx(sobrecarga, rel=1e-9)


def test_porticos_dibujan_la_envolvente_del_lado_traccionado():
    p = _proyecto()
    res = p.memoria().capitulos[6]
    porticos = [f for f in _figuras(res) if f.titulo.startswith("Pórtico eje")]
    # Cinco ejes (A, B, C, 1 y 2), todos con vigas.
    assert [f.titulo.split()[2] for f in porticos] == ["A", "B", "C", "1", "2"]
    eje1 = next(f for f in porticos if f.titulo.split()[2] == "1")
    # En las vigas el momento positivo del tramo se dibuja abajo (fibra traccionada)
    # y el negativo de los apoyos arriba, sobre la línea del piso.
    positivos = [t for t in eje1.trazos if t.estilo == "positivo"]
    negativos = [t for t in eje1.trazos if t.estilo == "negativo"]
    assert positivos and negativos
    # El mayor momento positivo de las vigas del eje 1 está rotulado, con su valor
    # exacto de la envolvente del motor formateado con 4 cifras.
    mc, mf = p.modelo_calculo(), ModeloFisico.desde_json(p.fisico)
    maximo = max(
        float(mc.envolvente(p.resultados_edificio, "vigas", v["id"])["Mz_max"].max())
        for v in mf.lista("vigas")
        if v["p1"][1] == 0.0 and v["p2"][1] == 0.0
    )
    assert formatear(maximo, 4, ",") in [r.texto for r in eje1.rotulos]


def test_ejes_locales_de_la_convencion():
    # docs/convenciones.md: columna que sube sin referencia, y = -X, z = -Y; viga
    # sobre X, y = +Z, z = -Y.
    y, z = _ejes_locales(np.array([0.0, 0.0, 1.0]), np.zeros(3))
    np.testing.assert_allclose(y, [-1, 0, 0], atol=1e-15)
    np.testing.assert_allclose(z, [0, -1, 0], atol=1e-15)
    y, z = _ejes_locales(np.array([1.0, 0.0, 0.0]), np.zeros(3))
    np.testing.assert_allclose(y, [0, 0, 1], atol=1e-15)
    np.testing.assert_allclose(z, [0, -1, 0], atol=1e-15)


def test_dimensionamiento_y_verificaciones():
    p = _proyecto(35.0)
    dim = p.memoria().capitulos[-1]
    tablas = _tablas(dim)
    vigas = next(t for t in tablas if t.titulo == "Armadura de las vigas")
    d = p.diseno_edificio
    assert len(vigas.filas) == len(d.vigas)
    estados = {f[0]: f[-1] for f in vigas.filas}
    assert estados["V102"] == estados["V104"] == "<b>NO CUMPLE</b>"
    columnas = next(t for t in tablas if t.titulo.startswith("Armadura de las columnas"))
    assert len(columnas.filas) == sum(len(c.tramos) for c in d.columnas)
    # Verificaciones: las dos vigas que no cumplen y un ejemplo de viga y de columna.
    ver = [t.titulo for t in tablas if t.columnas[0] == "Elemento"]
    assert ver[:2] == ["V102", "V104"]
    assert len(ver) == 4


def test_pdf_del_edificio(tmp_path):
    p = _proyecto()
    ruta = p.memoria({"Proyecto": "Edificio de prueba"}).guardar_pdf(tmp_path / "e.pdf")
    texto = _texto(ruta)
    for frase in (
        "Edificio de prueba",
        "Control de equilibrio",
        "Pórtico eje 1",
        "Armadura de las vigas",
        "Reacciones en la base",
    ):
        assert frase in texto


def test_capitulos_quitados_se_guardan_en_el_nrv(tmp_path):
    p = _proyecto()
    assert p.capitulos_excluidos == []
    eventos = []
    p.suscribir(eventos.append)
    p.excluir_capitulos(["dimensionamiento", "modelo"])
    assert "memoria" in eventos
    # Se guardan en el orden de los capítulos.
    assert p.doc.proyecto == {"datos": {}, "memoria": {"excluir": ["modelo", "dimensionamiento"]}}
    ruta = tmp_path / "e.nrv"
    formato.guardar(p.doc, ruta)
    assert Proyecto(formato.abrir(ruta)).capitulos_excluidos == ["modelo", "dimensionamiento"]
    # Sin capítulos quitados ni datos, el módulo deja de guardarse.
    p.excluir_capitulos([])
    assert p.doc.proyecto is None
    with pytest.raises(formato.FormatoError):
        p.excluir_capitulos(["portada"])


def test_validar_memoria_de_proyecto():
    for malo in (
        {"datos": {}, "memoria": []},
        {"datos": {}, "memoria": {"excluir": "modelo"}},
        {"datos": {}, "memoria": {"excluir": ["modelo", "modelo"]}},
        {"datos": {}, "memoria": {"otra": []}},
    ):
        with pytest.raises(formato.FormatoError):
            formato.proyecto.validar(malo)


def test_portico_plano_tambien_quita_capitulos():
    p = Proyecto(documento_ejemplo())
    assert [k for k, _, _ in p.capitulos_memoria()][-1] == "envolvente"
    p.excluir_capitulos(["envolvente", "cargas"])
    titulos = [c.titulo for c in p.memoria().capitulos]
    assert "Envolventes" not in titulos
    assert "Casos de carga" not in titulos
    assert "Resultados" in titulos
