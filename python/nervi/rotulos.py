# SPDX-License-Identifier: GPL-3.0-or-later
"""Cómo se nombra en la interfaz lo que en el cálculo tiene un nombre largo: las
combinaciones del edificio (``ELU 1`` · ``1,4 D``) y los casos de carga. Sin Qt.

El nombre interno no cambia: es el que usan los resultados, el ``.nrv`` y la memoria."""

from __future__ import annotations

import re
from collections.abc import Iterable, Mapping
from dataclasses import dataclass

#: Sigla de cada estado límite de ``edificio.json``.
SIGLAS = {"resistencia": "ELU", "servicio": "ELS"}
#: Nombre de la envolvente de las combinaciones de cada estado límite.
ENVOLVENTES = {estado: f"Envolvente {sigla}" for estado, sigla in SIGLAS.items()}
#: Nombre de los casos del modelo de cálculo generado desde el edificio.
NOMBRES_CASO = {
    "D": "Permanente",
    "L": "Sobrecarga",
    "Lr": "Sobrecarga de techo",
    "S": "Nieve",
    "H": "Empuje de suelo",
    "Wx": "Viento en X",
    "Wy": "Viento en Y",
}
#: Nombre que arma ``nervi.idealizacion``: el artículo de la norma y la expresión.
_DE_NORMA = re.compile(r"^(?P<articulo>[\d.]+\([^)]*\)): ")
#: Sufijo de los dos estados de una combinación con sismo (``nervi.idealizacion.
#: expandir_sismo``): cada uno tiene el estado límite de la combinación.
_ESTADO_SISMO = re.compile(r" \([+-]E\)$")


def coma(v: float, decimales: int) -> str:
    """``v`` con ``decimales`` fijos, coma decimal y el signo menos tipográfico.

    >>> coma(-1.5, 2)
    '−1,50'
    """
    return f"{v:.{decimales}f}".replace(".", ",").replace("-", "−")


def nivel(v: float) -> str:
    """Nivel de un piso con su signo, como en los planos: ``+3,00``, ``±0,00``.

    >>> nivel(3.0), nivel(0.0), nivel(-2.5)
    ('+3,00', '±0,00', '−2,50')
    """
    return "±0,00" if round(v, 2) == 0 else ("+" if v > 0 else "") + coma(v, 2)


def cantidad(n: int) -> str:
    """Cuántas combinaciones junta una envolvente.

    >>> cantidad(1), cantidad(7)
    ('1 combinación', '7 combinaciones')
    """
    return f"{n} combinación" if n == 1 else f"{n} combinaciones"


def expresion(factores: Mapping[str, float]) -> str:
    """Suma de casos con sus factores; un factor 1 no se escribe.

    >>> expresion({"D": 1.2, "L": 1.6, "Wx": -1.0})
    '1,2 D + 1,6 L − Wx'
    """
    texto = ""
    for caso, f in factores.items():
        if f == 0:
            continue
        signo = ("−" if f < 0 else "") if not texto else (" − " if f < 0 else " + ")
        numero = "" if abs(f) == 1 else f"{abs(f):g}".replace(".", ",") + " "
        texto += f"{signo}{numero}{caso}"
    return texto


@dataclass(frozen=True)
class RotuloCombinacion:
    """``corto`` («ELU 2»), ``nombre`` (la expresión o el que le puso la persona),
    ``estado`` (``"resistencia"`` o ``"servicio"``) y la ayuda emergente."""

    corto: str
    nombre: str
    estado: str
    ayuda: str


def combinaciones(
    factores: Mapping[str, Mapping[str, float]], propias: Iterable[Mapping] = ()
) -> dict[str, RotuloCombinacion]:
    """Rótulo de cada combinación, por su nombre interno y en su orden. ``propias`` son
    las de ``edificio.json``, que dicen su estado límite; sin él, son de resistencia.

    >>> r = combinaciones({"2.3.1(1): 1.4·D": {"D": 1.4}})["2.3.1(1): 1.4·D"]
    >>> r.corto, r.nombre, r.ayuda
    ('ELU 1', '1,4 D', 'ELU 1 · artículo 2.3.1(1)')
    """
    estados = {c["nombre"]: c.get("estado", "resistencia") for c in propias}
    cuenta = dict.fromkeys(SIGLAS, 0)
    salida: dict[str, RotuloCombinacion] = {}
    for interno, f in factores.items():
        estado = estados.get(interno) or estados.get(_ESTADO_SISMO.sub("", interno), "resistencia")
        cuenta[estado] += 1
        corto = f"{SIGLAS[estado]} {cuenta[estado]}"
        de_norma = _DE_NORMA.match(interno)
        if de_norma:
            nombre, ayuda = expresion(f), f"{corto} · artículo {de_norma['articulo']}"
        else:
            nombre, ayuda = interno, f"{corto} · {expresion(f)}"
        salida[interno] = RotuloCombinacion(corto, nombre, estado, ayuda)
    return salida
