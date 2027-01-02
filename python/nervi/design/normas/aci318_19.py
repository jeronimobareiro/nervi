# SPDX-License-Identifier: GPL-3.0-or-later
"""Combinaciones de carga de ACI 318-19, capítulo 5 (experimental).

Fuentes:

- Resistencia: ACI 318-19 §5.3.1 (combinaciones 5.3.1a a 5.3.1g, coincidentes
  con ASCE/SEI 7-16 §2.3.1) y §5.3.3 (reducción del factor de ``L``).
- Servicio: ACI 318-19 §24.2 (flechas inmediatas con cargas de servicio, sin
  mayorar): ``D``, ``D + L`` y ``D + L`` más una carga de cubierta.

- Empuje de suelos ``H``: ACI 318-19 §5.3.8 (y ASCE/SEI 7-16 §2.3.1): con factor
  1.6 si suma al efecto de las demás cargas y 0.9 si se opone y es permanente (0 si
  no es permanente). Como el signo del efecto cambia de un esfuerzo a otro, cada
  combinación de resistencia se genera con las dos variantes y la envolvente toma la
  que manda. En servicio ``H`` entra con 1.0.

Se implementa el método y se cita el artículo; no se transcribe la tabla. Las
combinaciones con ``F`` y ``T`` (fluidos y efectos diferidos) no están incluidas
todavía.
"""

from __future__ import annotations

from collections.abc import Iterator
from itertools import combinations as subconjuntos

from ..combinaciones import Combinacion, nombre_de

_REF = "ACI 318-19 "
#: Artículo de cada combinación de resistencia (ACI 318-19, Tabla 5.3.1).
ARTICULOS = {k: f"5.3.1{k}" for k in "abcdefg"}


def _sobrecargas(casos_l: list[str], alternar: bool) -> list[list[str]]:
    """Juegos de casos de sobrecarga presentes a la vez."""
    if not casos_l:
        return [[]]
    if not alternar:
        return [list(casos_l)]
    return [list(s) for n in range(len(casos_l), -1, -1) for s in subconjuntos(casos_l, n)]


def _laterales(casos: list[str], invertir: bool) -> list[tuple[str, float]]:
    return [(c, s) for c in casos for s in ((1.0, -1.0) if invertir else (1.0,))]


def combinaciones(grupos: dict[str, list[str]], opciones: dict) -> Iterator[Combinacion]:
    """Combinaciones de §5.3.1 y de servicio. Los términos "Lr o S o R" se generan
    con cada caso de cubierta y también sin ninguno, porque una carga de cubierta
    puede aliviar algún esfuerzo (por ejemplo en un voladizo)."""
    return combinaciones_con(grupos, opciones, ARTICULOS, _REF)


def combinaciones_con(
    grupos: dict[str, list[str]], opciones: dict, articulos: dict[str, str], ref: str
) -> Iterator[Combinacion]:
    """Las mismas combinaciones con otra cita: ``articulos`` da el artículo de cada
    una (claves ``"a"`` a ``"g"``, en el orden de ACI 318-19 §5.3.1) y ``ref`` el
    prefijo de la norma (por ejemplo ``"ASCE 7-16 "``). Las de servicio citan
    siempre ACI 318-19 §24.2, porque son las de las flechas del hormigón."""
    d = grupos["D"]
    juegos_l = _sobrecargas(grupos["L"], opciones["alternar_sobrecarga"])
    cubierta = grupos["Lr"] + grupos["S"] + grupos["R"]
    nieve = grupos["S"]
    viento = _laterales(grupos["W"], opciones["invertir_laterales"])
    sismo = _laterales(grupos["E"], opciones["invertir_laterales"])
    # Efecto sísmico de ASCE 7-16 §12.4.2: E = Eh ± Ev con Eh = rho·QE (§12.4.2.1) y
    # Ev = 0.2 SDS D (§12.4.2.2). Con ``sismo_vertical`` (0.2 SDS) el factor de D de la
    # combinación sísmica sube en 5.3.1e (2.3.6(6)) y baja en 5.3.1g (2.3.6(7)), y
    # ``redundancia`` (rho) multiplica a E. Sin esas opciones, E entra con 1.0.
    ev = float(opciones.get("sismo_vertical", 0.0))
    rho = float(opciones.get("redundancia", 1.0))
    # §5.3.3: el factor 1.0 de L en 5.3.1c, d y e puede bajar a 0.5 en algunos destinos.
    f_l = 0.5 if opciones["reducir_sobrecarga"] else 1.0
    # §5.3.8 (ASCE 7-16 §2.3.1): H con 1.6 si suma y con 0.9 si se opone y es
    # permanente, o sin H si no lo es. Sin casos H, una sola variante sin H.
    empuje = grupos["H"]
    if empuje:
        variantes_h: list[list[tuple[list[str], float]]] = [[(empuje, 1.6)]]
        variantes_h.append([(empuje, 0.9)] if opciones["empuje_permanente"] else [])
        servicio_h: list[list[tuple[list[str], float]]] = (
            [[(empuje, 1.0)]] if opciones["empuje_permanente"] else [[(empuje, 1.0)], []]
        )
    else:
        variantes_h = servicio_h = [[]]

    def comb(clave: str, *partes: tuple[list[str] | str, float]) -> Combinacion:
        factores: dict[str, float] = {}
        for casos, f in partes:
            for c in [casos] if isinstance(casos, str) else casos:
                factores[c] = factores.get(c, 0.0) + f
        if clave == "servicio":
            articulo, prefijo = "24.2", _REF
        else:
            articulo, prefijo = articulos[clave], ref
        return Combinacion(
            nombre_de(articulo, factores), factores, "resistencia", prefijo + articulo
        )

    def res(clave: str, *partes: tuple[list[str] | str, float]) -> Iterator[Combinacion]:
        for h in variantes_h:
            yield comb(clave, *partes, *h)

    if "resistencia" in opciones["estados"]:
        yield from res("a", (d, 1.4))
        for jl in juegos_l:
            # 5.3.1b: 1.2D + 1.6L + 0.5(Lr o S o R)
            for x in [None, *cubierta]:
                yield from res("b", (d, 1.2), (jl, 1.6), *([(x, 0.5)] if x else []))
            # 5.3.1c: 1.2D + 1.6(Lr o S o R) + (1.0L o 0.5W)
            for x in cubierta:
                yield from res("c", (d, 1.2), (x, 1.6), (jl, f_l))
                for w, s in viento:
                    yield from res("c", (d, 1.2), (x, 1.6), (w, 0.5 * s))
            # 5.3.1d: 1.2D + 1.0W + 1.0L + 0.5(Lr o S o R)
            for w, s in viento:
                for x in [None, *cubierta]:
                    yield from res("d", (d, 1.2), (w, s), (jl, f_l), *([(x, 0.5)] if x else []))
            # 5.3.1e: 1.2D + 1.0E + 1.0L + 0.2S (con Ev: (1.2 + 0.2 SDS) D + rho·E)
            for e, s in sismo:
                for x in [None, *nieve]:
                    yield from res(
                        "e",
                        (d, 1.2 + ev if ev else 1.2),
                        (e, rho * s),
                        (jl, f_l),
                        *([(x, 0.2)] if x else []),
                    )
        # 5.3.1f: 0.9D + 1.0W ; 5.3.1g: 0.9D + 1.0E
        for w, s in viento:
            yield from res("f", (d, 0.9), (w, s))
        for e, s in sismo:
            yield from res("g", (d, 0.9 - ev if ev else 0.9), (e, rho * s))

    if "servicio" in opciones["estados"]:

        def serv(*partes: tuple[list[str] | str, float]) -> Iterator[Combinacion]:
            for h in servicio_h:
                c = comb("servicio", *partes, *h)
                yield Combinacion("Servicio " + c.nombre, c.factores, "servicio", c.referencia)

        yield from serv((d, 1.0))
        for jl in juegos_l:
            if jl:
                yield from serv((d, 1.0), (jl, 1.0))
            for x in cubierta:
                yield from serv((d, 1.0), (jl, 1.0), (x, 1.0))
