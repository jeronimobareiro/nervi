# SPDX-License-Identifier: GPL-3.0-or-later
"""Planilla ``.xlsx`` propia: que abra, que los números sean números exactos y que un
texto no pueda pasar por fórmula."""

import zipfile
from xml.etree import ElementTree

import pytest

from nervi import planilla
from nervi.planilla import Hoja

NS = {"m": "http://schemas.openxmlformats.org/spreadsheetml/2006/main"}


def _leer(ruta, n=1):
    with zipfile.ZipFile(ruta) as z:
        raiz = ElementTree.fromstring(z.read(f"xl/worksheets/sheet{n}.xml"))
    celdas = {}
    for c in raiz.iterfind(".//m:c", NS):
        if c.get("t") == "inlineStr":
            celdas[c.get("r")] = c.find(".//m:t", NS).text
        else:
            celdas[c.get("r")] = float(c.find("m:v", NS).text)
        assert c.find("m:f", NS) is None
    return celdas


def test_numeros_exactos_y_texto_como_texto(tmp_path):
    ruta = tmp_path / "t.xlsx"
    v = 0.1 + 0.2
    planilla.escribir(
        ruta, [Hoja("Vigas", ["Viga", "L [m]"], [["=1+1", v], ["<V&2>", None], ["a\x00b", 5]])]
    )
    c = _leer(ruta)
    assert c == {
        "A1": "Viga",
        "B1": "L [m]",
        "A2": "=1+1",
        "B2": v,
        "A3": "<V&2>",
        "A4": "ab",
        "B4": 5,
    }


def test_nombres_de_hoja_validos_y_distintos(tmp_path):
    ruta = tmp_path / "t.xlsx"
    planilla.escribir(ruta, [Hoja(n, ["x"], []) for n in ("a/b", "A?B", "n" * 40, "n" * 40, "")])
    with zipfile.ZipFile(ruta) as z:
        assert z.testzip() is None
        libro = ElementTree.fromstring(z.read("xl/workbook.xml"))
    nombres = [h.get("name") for h in libro.iterfind(".//m:sheet", NS)]
    assert nombres == ["a b", "A B (2)", "n" * 31, "n" * 27 + " (2)", "Hoja"]


def test_sin_tablas_no_escribe(tmp_path):
    with pytest.raises(ValueError):
        planilla.escribir(tmp_path / "t.xlsx", [])
    assert not (tmp_path / "t.xlsx").exists()
