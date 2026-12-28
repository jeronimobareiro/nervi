# SPDX-License-Identifier: GPL-3.0-or-later
"""Lo que cambia entre normas de hormigón en el diseño de los elementos.

El diseño de vigas y columnas (del pórtico, :mod:`nervi.design.proyecto`, y del
edificio, :mod:`nervi.design.edificio`) es el mismo método para ACI 318-19 y para
CIRSOC 201-2005: los números que dependen de la norma (``β1``, ``φ``, cortante,
separaciones) los calcula el motor en Rust con la norma que llevan los materiales
(:attr:`nervi.design.aci318.Materiales.NORMA`). Este módulo da los materiales de
cada norma y pasa los artículos citados en los mensajes y verificaciones, escritos
con los de ACI 318-19, a los de la norma con que se diseñó.

>>> from nervi.design import hormigon
>>> hormigon.materiales("CIRSOC 201-2005", fc=25.0, fy=420.0).NORMA
'CIRSOC 201-2005'
>>> hormigon.citar("ACI 318-19 §9.6.1.2, §9.6.1.3", "CIRSOC 201-2005")
'CIRSOC 201-2005 §10.5.1, §10.5.3'
>>> hormigon.citar("Esbelta (§6.2.5.1).", "ACI 318-19")
'Esbelta (§6.2.5.1).'
"""

from __future__ import annotations

import re

from . import cirsoc201
from .aci318 import materiales as _aci

#: Normas de hormigón con diseño de elementos y la clase de sus materiales.
MATERIALES: dict[str, type[_aci.Materiales]] = {
    _aci.Materiales.NORMA: _aci.Materiales,
    cirsoc201.Materiales.NORMA: cirsoc201.Materiales,
}
#: Equivalencias de los artículos de ACI 318-19 en cada norma (sin entrada: los
#: textos ya están en esa norma).
_EQUIVALENCIAS: dict[str, dict[str, str]] = {
    cirsoc201.NORMA: cirsoc201.EQUIVALENCIAS_ACI318_19,
}
_ACI = "ACI 318-19"
_ARTICULO = re.compile(r"§(\d+(?:\.\d+)*)")


def materiales(
    norma: str, *, fc: float, fy: float, fyt: float | None = None, lam: float = 1.0
) -> _aci.Materiales:
    """Los materiales con que se calcula con ``norma``. ``ValueError`` si la norma no
    tiene diseño de elementos o si los valores no son válidos para ella."""
    try:
        clase = MATERIALES[norma]
    except KeyError:
        raise ValueError(
            f"la norma {norma} todavía no tiene diseño de elementos en Nervi"
        ) from None
    return clase(fc=fc, fy=fy, fyt=fyt, lam=lam)


def equivalente(articulo: str, norma: str) -> str:
    """El artículo de ``norma`` que corresponde al ``articulo`` de ACI 318-19 (sin
    ``§``). ``KeyError`` si la tabla no lo tiene."""
    tabla = _EQUIVALENCIAS.get(norma)
    return articulo if tabla is None else tabla[articulo]


def citar(texto: str, norma: str) -> str:
    """``texto`` con los artículos de ACI 318-19 pasados a los de ``norma``.

    Cambia el nombre de la norma y cada ``§x.y`` por su equivalente. Con ACI
    318-19 (o una norma sin tabla) devuelve el texto igual. ``KeyError`` si cita un
    artículo sin equivalente: la tabla tiene que tenerlos todos.
    """
    tabla = _EQUIVALENCIAS.get(norma)
    if tabla is None:
        return texto
    texto = texto.replace(_ACI, norma)

    def cambiar(m: re.Match[str]) -> str:
        nuevo = tabla[m.group(1)]
        return f"§{nuevo}" if nuevo[:1].isdigit() else nuevo

    return _ARTICULO.sub(cambiar, texto)
