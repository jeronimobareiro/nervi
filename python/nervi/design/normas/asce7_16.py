# SPDX-License-Identifier: GPL-3.0-or-later
"""Combinaciones de carga de ASCE/SEI 7-16 (experimental).

Fuentes:

- Resistencia: ASCE/SEI 7-16 §2.3.1, combinaciones (1) a (5), y §2.3.6,
  combinaciones (6) y (7) con el efecto sísmico ``E = rho·QE ± 0.2 SDS D`` de §12.4.2
  (con las opciones ``sismo_vertical`` y ``redundancia``; sin ellas, ``1.0 E``).
  Son las mismas que ACI 318-19 §5.3.1a a g: (1) = a, (2) = b, (3) = c, (4) = d,
  (6) = e, (5) = f y (7) = g. El factor 0.5 de ``L`` en (3), (4) y (6) que la norma
  permite en algunos destinos es la opción ``reducir_sobrecarga``.
- Servicio: las de las flechas del hormigón (ACI 318-19 §24.2).

Se implementa el método y se cita el artículo; no se transcribe la norma. El
algoritmo es el de :mod:`nervi.design.normas.aci318_19`: solo cambian las citas.
"""

from __future__ import annotations

from collections.abc import Iterator

from ..combinaciones import Combinacion
from .aci318_19 import combinaciones_con

_REF = "ASCE 7-16 "
#: Artículo de cada combinación, con la clave de ACI 318-19 §5.3.1 que le corresponde.
ARTICULOS = {
    "a": "2.3.1(1)",
    "b": "2.3.1(2)",
    "c": "2.3.1(3)",
    "d": "2.3.1(4)",
    "e": "2.3.6(6)",
    "f": "2.3.1(5)",
    "g": "2.3.6(7)",
}


def combinaciones(grupos: dict[str, list[str]], opciones: dict) -> Iterator[Combinacion]:
    """Combinaciones de resistencia de §2.3.1 y §2.3.6 y las de servicio."""
    return combinaciones_con(grupos, opciones, ARTICULOS, _REF)


#: Masa para el análisis modal del edificio, como factores de sus casos: el peso
#: sísmico efectivo de ASCE 7-16 §12.7.2 incluye toda la carga permanente ``D``; la
#: parte de la sobrecarga que se suma (25 % en áreas de depósito, tabiques, equipos)
#: depende del destino y la elige quien proyecta.
FACTORES_MASA = {"D": 1.0}


#: Dónde define la norma cada tipo de carga del edificio, para citarlo al lado de
#: cada campo de la etapa Cargas (:func:`nervi.normas.cita_caso`). Se cita el
#: artículo; los valores los da quien proyecta. ``D``: cargas permanentes (§3.1);
#: ``L``: sobrecargas de uso (§4.3); ``Lr``: sobrecarga de techo (§4.8, donde se
#: define ``Lr`` a partir de la mínima de §4.3); ``S``: nieve sobre cubierta plana
#: (§7.3); ``W``: viento sobre el sistema principal resistente (capítulos 26 y 27);
#: ``H``: empuje lateral del suelo (§3.2); ``E``: efecto sísmico (§12.4.2).
CITAS_CASOS = {
    "D": "§3.1",
    "L": "§4.3",
    "Lr": "§4.8",
    "S": "§7.3",
    "W": "Cap. 26 y 27",
    "H": "§3.2",
    "E": "§12.4.2",
    "combinaciones": "§2.3.1",
}


#: Destinos (usos de los locales) para las cargas por uso (C8, issue #79), como
#: ``(clave, nombre, caso, reducible)``. Se cita la tabla donde la norma da la
#: sobrecarga mínima de cada uso; **no se transcriben sus valores**: quien proyecta
#: carga los kN/m² una vez y quedan en su biblioteca (decisión del 28/12/2026).
#: ``caso`` es ``"sobrecarga"`` (``L``) o ``"techo"`` (``Lr``). ``reducible``: si la
#: sobrecarga se puede reducir por área de influencia; no en lugares de reunión,
#: garajes ni depósitos (ASCE 7-16 §4.7.3 a §4.7.5), y tampoco, cualquiera sea el destino, con
#: más de 4,79 kN/m² (lo controla :mod:`nervi.usos`).
DESTINOS: tuple[tuple[str, str, str, bool], ...] = (
    ("vivienda", "Vivienda", "sobrecarga", True),
    ("hotel", "Hotel: habitaciones", "sobrecarga", True),
    ("oficina", "Oficinas", "sobrecarga", True),
    ("corredor", "Corredores y pasillos", "sobrecarga", True),
    ("escalera", "Escaleras y salidas", "sobrecarga", True),
    ("balcon", "Balcones", "sobrecarga", True),
    ("aula", "Escuelas: aulas", "sobrecarga", True),
    ("hospital", "Hospitales: salas e internación", "sobrecarga", True),
    ("biblioteca", "Bibliotecas: salas de lectura", "sobrecarga", True),
    ("biblioteca_estantes", "Bibliotecas: estanterías", "sobrecarga", False),
    ("comercio", "Comercios", "sobrecarga", True),
    ("reunion_fijos", "Reunión con asientos fijos", "sobrecarga", False),
    ("reunion_moviles", "Reunión con asientos móviles", "sobrecarga", False),
    ("gimnasio", "Gimnasios", "sobrecarga", False),
    ("garaje", "Garajes de autos", "sobrecarga", False),
    ("deposito_liviano", "Depósitos livianos", "sobrecarga", False),
    ("deposito_pesado", "Depósitos pesados", "sobrecarga", False),
    ("cubierta_accesible", "Cubierta accesible", "sobrecarga", True),
    ("cubierta", "Cubierta inaccesible", "techo", False),
)
#: Dónde da la norma la sobrecarga de los destinos: ``caso → artículo``.
CITAS_DESTINOS = {"sobrecarga": "Tabla 4.3-1", "techo": "Tabla 4.3-1 y §4.8", "reduccion": "§4.7.2"}
