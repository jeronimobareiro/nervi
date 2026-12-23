# SPDX-License-Identifier: GPL-3.0-or-later
"""Escribe tablas en una planilla ``.xlsx`` (Office Open XML), sin dependencias.

Los números van como números y sin redondear; el resto, como texto. Un valor ``None`` deja
la celda vacía. El texto nunca se escribe como fórmula, venga de donde venga."""

from __future__ import annotations

import math
import re
import zipfile
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from xml.sax.saxutils import escape

Valor = str | float | int | None
_CABECERA = '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
_MAIN = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
_REL = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
_PAQUETE = "http://schemas.openxmlformats.org/package/2006"
_TIPO = "application/vnd.openxmlformats-officedocument.spreadsheetml"
#: Caracteres que XML 1.0 no admite ni escapados.
_INVALIDOS = re.compile("[\x00-\x08\x0b\x0c\x0e-\x1f\ufffe\uffff]")


@dataclass(frozen=True)
class Hoja:
    """Una tabla: su nombre, los títulos de las columnas y las filas."""

    nombre: str
    titulos: Sequence[str]
    filas: Sequence[Sequence[Valor]]


def letra_columna(k: int) -> str:
    """Letra de la columna ``k`` (desde 0).

    >>> letra_columna(0), letra_columna(25), letra_columna(26)
    ('A', 'Z', 'AA')
    """
    texto = ""
    k += 1
    while k:
        k, resto = divmod(k - 1, 26)
        texto = chr(65 + resto) + texto
    return texto


def _celda(referencia: str, v: Valor, estilo: int) -> str:
    if v is None or v == "" or (isinstance(v, float) and not math.isfinite(v)):
        return ""
    if isinstance(v, str):
        texto = escape(_INVALIDOS.sub("", v))
        return (
            f'<c r="{referencia}" s="{estilo}" t="inlineStr">'
            f'<is><t xml:space="preserve">{texto}</t></is></c>'
        )
    return f'<c r="{referencia}" s="{estilo}"><v>{float(v)!r}</v></c>'


def _hoja(h: Hoja) -> str:
    filas = []
    for n, valores in enumerate((h.titulos, *h.filas), start=1):
        celdas = "".join(
            _celda(f"{letra_columna(k)}{n}", v, 1 if n == 1 else 0) for k, v in enumerate(valores)
        )
        filas.append(f'<row r="{n}">{celdas}</row>')
    # La fila de títulos queda fija al desplazarse.
    return (
        f'{_CABECERA}<worksheet xmlns="{_MAIN}"><sheetViews><sheetView workbookViewId="0">'
        '<pane ySplit="1" topLeftCell="A2" activePane="bottomLeft" state="frozen"/>'
        f'</sheetView></sheetViews><sheetFormatPr defaultRowHeight="15" defaultColWidth="14"/>'
        f"<sheetData>{''.join(filas)}</sheetData></worksheet>"
    )


def _nombres(hojas: Sequence[Hoja]) -> list[str]:
    """Nombres válidos y distintos: hasta 31 caracteres y sin ``[]:*?/\\``."""
    usados: list[str] = []
    for h in hojas:
        base = re.sub(r"[\[\]:*?/\\]", " ", _INVALIDOS.sub("", h.nombre)).strip("' ") or "Hoja"
        nombre, k = base[:31], 2
        while nombre.casefold() in (u.casefold() for u in usados):
            cola = f" ({k})"
            nombre, k = base[: 31 - len(cola)] + cola, k + 1
        usados.append(nombre)
    return usados


def escribir(ruta: str | Path, hojas: Sequence[Hoja]) -> None:
    """Escribe ``hojas`` en ``ruta``. Falla con ``ValueError`` si no hay ninguna."""
    if not hojas:
        raise ValueError("No hay tablas para exportar")
    numeros = range(1, len(hojas) + 1)
    tipos = "".join(
        f'<Override PartName="/xl/worksheets/sheet{n}.xml" ContentType="{_TIPO}.worksheet+xml"/>'
        for n in numeros
    )
    lista = "".join(
        f'<sheet name="{escape(nombre, {chr(34): "&quot;"})}" sheetId="{n}" r:id="rId{n}"/>'
        for n, nombre in zip(numeros, _nombres(hojas), strict=True)
    )
    enlaces = "".join(
        f'<Relationship Id="rId{n}" Type="{_REL}/worksheet" Target="worksheets/sheet{n}.xml"/>'
        for n in numeros
    )
    partes = {
        "[Content_Types].xml": (
            f'<Types xmlns="{_PAQUETE}/content-types"><Default Extension="rels" '
            'ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
            '<Default Extension="xml" ContentType="application/xml"/>'
            f'<Override PartName="/xl/workbook.xml" ContentType="{_TIPO}.sheet.main+xml"/>'
            f'<Override PartName="/xl/styles.xml" ContentType="{_TIPO}.styles+xml"/>{tipos}</Types>'
        ),
        "_rels/.rels": (
            f'<Relationships xmlns="{_PAQUETE}/relationships"><Relationship Id="rId1" '
            f'Type="{_REL}/officeDocument" Target="xl/workbook.xml"/></Relationships>'
        ),
        "xl/workbook.xml": (
            f'<workbook xmlns="{_MAIN}" xmlns:r="{_REL}"><sheets>{lista}</sheets></workbook>'
        ),
        "xl/_rels/workbook.xml.rels": (
            f'<Relationships xmlns="{_PAQUETE}/relationships">{enlaces}'
            f'<Relationship Id="rId{len(hojas) + 1}" Type="{_REL}/styles" Target="styles.xml"/>'
            "</Relationships>"
        ),
        "xl/styles.xml": (
            f'<styleSheet xmlns="{_MAIN}"><fonts count="2"><font><sz val="11"/>'
            '<name val="Calibri"/></font><font><b/><sz val="11"/><name val="Calibri"/></font>'
            '</fonts><fills count="2"><fill><patternFill patternType="none"/></fill><fill>'
            '<patternFill patternType="gray125"/></fill></fills><borders count="1"><border/>'
            '</borders><cellStyleXfs count="1"><xf/></cellStyleXfs><cellXfs count="2">'
            '<xf fontId="0"/><xf fontId="1" applyFont="1"/></cellXfs></styleSheet>'
        ),
    }
    with zipfile.ZipFile(ruta, "w", zipfile.ZIP_DEFLATED) as z:
        for nombre, texto in partes.items():
            z.writestr(nombre, texto if texto.startswith("<?xml") else _CABECERA + texto)
        for n, h in zip(numeros, hojas, strict=True):
            z.writestr(f"xl/worksheets/sheet{n}.xml", _hoja(h))
