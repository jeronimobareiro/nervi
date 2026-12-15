# SPDX-License-Identifier: GPL-3.0-or-later
"""Estado de las brechas de un caso de modelado (docs/casos/).

Un *caso* es un proyecto real o de curso que se intentó cargar entero en Nervi. Su
``brechas.json`` lista cada requisito del enunciado, cómo se cargó (``completo``,
``aproximado``, ``no_cargado`` o ``no_aplica``), qué le falta a Nervi y, cuando se
puede, una **sonda**: una prueba chica que le pregunta al código de hoy si esa
capacidad ya existe (por ejemplo, si una losa acepta la clave ``huecos`` o si el
edificio tiene el caso ``H``).

El script arma ``estado.md`` al lado del catálogo con la tabla de brechas y lo que
responde cada sonda. Así, cuando Nervi gana una capacidad, la tabla cambia, la prueba
``tests/test_informe_brechas.py`` avisa que ``estado.md`` quedó viejo y quien lo
regenera ve qué brecha se puede cerrar volviendo a cargar el caso.

Uso:
    python scripts/informe_brechas.py [CASO ...]              muestra la tabla
    python scripts/informe_brechas.py --escribir [CASO ...]   escribe estado.md
    python scripts/informe_brechas.py --verificar [CASO ...]  sale con 1 si está viejo

``CASO`` es la carpeta del caso (por omisión, todas las de ``docs/casos/``).
"""

from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

RAIZ = Path(__file__).resolve().parent.parent
CASOS = RAIZ / "docs" / "casos"
CATALOGO = "brechas.json"
SALIDA = "estado.md"

ESTADOS = {
    "completo": "Completo",
    "aproximado": "Aproximado",
    "no_cargado": "No cargado",
    "no_aplica": "No aplica",
}
IMPACTOS = ("alto", "medio", "bajo")
CLAVES_BRECHA = (
    "id",
    "area",
    "requisito",
    "como_se_cargo",
    "estado",
    "impacto",
    "que_falta",
    "issues",
    "sonda",
)


# --- Sondas -------------------------------------------------------------------------
# Cada sonda devuelve True si el código de hoy ya tiene la capacidad. Solo usan la API
# pública y los validadores del formato .nrv: no cambian nada ni calculan.


def _rechaza_clave(error: Exception, clave: str) -> bool:
    """Si el error del validador dice que ``clave`` no se conoce."""
    texto = str(error)
    return "clave desconocida" in texto and f".{clave}" in texto


def _fisico_minimo() -> dict[str, Any]:
    """Un fisico.json válido con un elemento de cada lista, para probar claves."""
    from nervi.fisico import ModeloFisico

    mf = ModeloFisico()
    p1 = mf.agregar_piso("P1", 0.0)
    p2 = mf.agregar_piso("P2", 3.0)
    h = mf.agregar_material("H", "hormigon", fc=25.0)
    s = mf.agregar_seccion("S", "rectangular", b=300.0, h=300.0)
    mf.agregar_columna((0.0, 0.0), p1, p2, s, h)
    mf.agregar_columna((4.0, 0.0), p1, p2, s, h)
    mf.agregar_viga(p2, (0.0, 0.0), (4.0, 0.0), s, h)
    mf.agregar_losa(p2, [(0.0, 0.0), (4.0, 0.0), (4.0, 4.0), (0.0, 4.0)], 150.0, h)
    mf.agregar_muro((0.0, 4.0), (4.0, 4.0), p1, p2, 200.0, h)
    return mf.a_json()


def sonda_clave(lista: str, clave: str) -> bool:
    """El elemento de ``lista`` del modelo físico acepta ``clave``."""
    from nervi.formato import FormatoError
    from nervi.formato import fisico as formato_fisico

    datos = _fisico_minimo()
    datos[lista][0][clave] = 1
    try:
        formato_fisico.validar(datos)
    except FormatoError as e:
        return not _rechaza_clave(e, clave)
    return True


def sonda_lista_fisico(nombre: str) -> bool:
    """El modelo físico tiene la lista ``nombre`` (por ejemplo ``cargas``)."""
    from nervi.formato import fisico as formato_fisico

    return nombre in formato_fisico.LISTAS


def sonda_tipo_losa(valores: list[str]) -> bool:
    """Alguno de ``valores`` es un tipo de losa válido."""
    from nervi.formato import fisico as formato_fisico

    return any(v in formato_fisico.TIPOS_LOSA for v in valores)


def sonda_caso_edificio(nombre: str) -> bool:
    """El modelo generado desde el edificio tiene el caso ``nombre``."""
    from nervi import idealizacion

    return nombre in idealizacion.CASOS


def sonda_norma(familia: str, prefijo: str) -> bool:
    """Hay una norma de ``familia`` registrada cuyo id empieza con ``prefijo``."""
    from nervi import normas

    return any(n.id.startswith(prefijo) for n in normas.disponibles(familia))


def sonda_material_peso_cero() -> bool:
    """Un material puede tener peso específico nulo."""
    from nervi.formato import FormatoError
    from nervi.formato import fisico as formato_fisico

    datos = _fisico_minimo()
    datos["materiales"][0]["peso"] = 0.0
    try:
        formato_fisico.validar(datos)
    except FormatoError:
        return False
    return True


def sonda_diametro_estribo(valor: float) -> bool:
    """Los criterios de diseño aceptan un estribo de ``valor`` mm."""
    from nervi.formato import diseno as formato_diseno

    return valor in formato_diseno.DIAMETROS_ESTRIBO


def sonda_criterio_diseno(clave: str) -> bool:
    """Los criterios de diseño aceptan ``clave``."""
    from nervi.formato import FormatoError
    from nervi.formato import diseno as formato_diseno

    datos = formato_diseno.nuevo()
    datos["criterios"][clave] = []
    try:
        formato_diseno.validar(datos)
    except FormatoError as e:
        return not _rechaza_clave(e, clave)
    return True


def sonda_herramienta_mcp(nombre: str) -> bool:
    """El servidor MCP tiene la herramienta ``nombre``."""
    from nervi.ia import herramientas

    todas = (
        *herramientas.NOMBRES,
        *herramientas.NOMBRES_VENTANA,
        *herramientas.NOMBRES_EDICION,
        *herramientas.NOMBRES_TRABAJO,
    )
    return nombre in todas


SONDAS: dict[str, Callable[..., bool]] = {
    "clave": sonda_clave,
    "lista_fisico": sonda_lista_fisico,
    "tipo_losa": sonda_tipo_losa,
    "caso_edificio": sonda_caso_edificio,
    "norma": sonda_norma,
    "material_peso_cero": sonda_material_peso_cero,
    "diametro_estribo": sonda_diametro_estribo,
    "criterio_diseno": sonda_criterio_diseno,
    "herramienta_mcp": sonda_herramienta_mcp,
}


def describir_sonda(sonda: dict[str, Any]) -> str:
    """Texto corto de lo que pregunta la sonda."""
    tipo = sonda["tipo"]
    if tipo == "clave":
        return f"`{sonda['lista']}` acepta `{sonda['clave']}`"
    if tipo == "lista_fisico":
        return f"lista `{sonda['nombre']}` en el modelo físico"
    if tipo == "tipo_losa":
        return "tipo de losa " + " o ".join(f"`{v}`" for v in sonda["valores"])
    if tipo == "caso_edificio":
        return f"caso `{sonda['nombre']}` del edificio"
    if tipo == "norma":
        return f"norma de {sonda['familia']} `{sonda['prefijo']}`"
    if tipo == "material_peso_cero":
        return "material con peso nulo"
    if tipo == "diametro_estribo":
        return f"estribo de {sonda['valor']} mm"
    if tipo == "criterio_diseno":
        return f"criterio de diseño `{sonda['clave']}`"
    if tipo == "herramienta_mcp":
        return f"herramienta MCP `{sonda['nombre']}`"
    raise ValueError(f"sonda desconocida: {tipo}")


def correr_sonda(sonda: dict[str, Any]) -> bool:
    """Corre la sonda con sus argumentos."""
    argumentos = {k: v for k, v in sonda.items() if k != "tipo"}
    return SONDAS[sonda["tipo"]](**argumentos)


# --- Catálogo -----------------------------------------------------------------------


@dataclass(frozen=True)
class Resultado:
    """Una brecha con lo que respondió su sonda (``None`` si no tiene)."""

    brecha: dict[str, Any]
    disponible: bool | None


def validar_catalogo(datos: dict[str, Any]) -> list[str]:
    """Errores del catálogo (vacío si está bien)."""
    errores: list[str] = []
    areas = datos.get("areas", {})
    vistos: set[str] = set()
    for i, b in enumerate(datos.get("brechas", [])):
        ruta = f"brechas[{i}]"
        faltan = [c for c in CLAVES_BRECHA if c not in b]
        if faltan:
            errores.append(f"{ruta}: faltan {faltan}")
            continue
        if b["id"] in vistos:
            errores.append(f"{ruta}: id repetido {b['id']}")
        vistos.add(b["id"])
        if b["area"] not in areas:
            errores.append(f"{ruta}: área desconocida {b['area']}")
        if b["estado"] not in ESTADOS:
            errores.append(f"{ruta}: estado desconocido {b['estado']}")
        if b["impacto"] not in IMPACTOS:
            errores.append(f"{ruta}: impacto desconocido {b['impacto']}")
        if not all(isinstance(n, int) for n in b["issues"]):
            errores.append(f"{ruta}: los issues son números")
        sonda = b["sonda"]
        if sonda is not None and sonda.get("tipo") not in SONDAS:
            errores.append(f"{ruta}: sonda desconocida {sonda.get('tipo')}")
    return errores


def evaluar(datos: dict[str, Any]) -> list[Resultado]:
    """Corre las sondas del catálogo."""
    return [
        Resultado(b, None if b["sonda"] is None else correr_sonda(b["sonda"]))
        for b in datos["brechas"]
    ]


def _celda(texto: str) -> str:
    return texto.replace("|", "\\|").replace("\n", " ")


def _issues(numeros: list[int]) -> str:
    url = "https://github.com/jeronimobareiro/nervi/issues/"
    return ", ".join(f"[#{n}]({url}{n})" for n in numeros) or "—"


def _hoy(r: Resultado) -> str:
    if r.disponible is None:
        return "— (a mano)"
    return "✅ ya está" if r.disponible else "⬜ falta"


def generar(datos: dict[str, Any]) -> str:
    """Texto de ``estado.md``."""
    resultados = evaluar(datos)
    lineas = [
        f"# Estado de las brechas · {datos['titulo']}",
        "",
        "<!-- Archivo generado por scripts/informe_brechas.py desde brechas.json: "
        "no editar a mano. -->",
        "",
        f"Informe completo: [{datos['informe']}]({datos['informe']}). "
        f"Modelado el {datos['fecha_modelado']} con Nervi {datos['version_nervi']}.",
        "",
        "La columna **Hoy** es lo que responde el código actual a la sonda de cada "
        "brecha: ✅ quiere decir que Nervi ya tiene esa capacidad y que conviene volver "
        "a cargar ese punto del caso sin el recurso provisorio.",
        "",
        "## Resumen",
        "",
        "| Estado en el caso | Cantidad |",
        "|---|---|",
    ]
    for clave, nombre in ESTADOS.items():
        n = sum(1 for r in resultados if r.brecha["estado"] == clave)
        lineas.append(f"| {nombre} | {n} |")
    cerrables = [
        r for r in resultados if r.disponible and r.brecha["estado"] in ("aproximado", "no_cargado")
    ]
    lineas += ["", "## Para volver a cargar", ""]
    if cerrables:
        lineas.append(
            "Estas brechas tienen la sonda en ✅: Nervi ya lo soporta y el caso "
            "todavía usa el recurso provisorio. Hay que volver a cargarlas y pasar su "
            "estado a `completo` en `brechas.json`."
        )
        lineas.append("")
        lineas += [f"- **{r.brecha['id']}**: {_celda(r.brecha['requisito'])}" for r in cerrables]
    else:
        lineas.append("Ninguna: todas las sondas de brechas abiertas siguen en ⬜.")
    for area, nombre in datos["areas"].items():
        del_area = [r for r in resultados if r.brecha["area"] == area]
        if not del_area:
            continue
        lineas += [
            "",
            f"## {nombre}",
            "",
            "| Id | Requisito | Estado | Impacto | Sonda | Hoy | Issues |",
            "|---|---|---|---|---|---|---|",
        ]
        for r in del_area:
            b = r.brecha
            sonda = "—" if b["sonda"] is None else describir_sonda(b["sonda"])
            lineas.append(
                f"| {b['id']} | {_celda(b['requisito'])} | {ESTADOS[b['estado']]} | "
                f"{b['impacto']} | {sonda} | {_hoy(r)} | {_issues(b['issues'])} |"
            )
    return "\n".join(lineas) + "\n"


def cargar(carpeta: Path) -> dict[str, Any]:
    """Lee y valida el catálogo de una carpeta de caso."""
    datos: dict[str, Any] = json.loads((carpeta / CATALOGO).read_text("utf-8"))
    errores = validar_catalogo(datos)
    if errores:
        raise ValueError(f"{carpeta / CATALOGO}:\n  " + "\n  ".join(errores))
    return datos


def carpetas(nombres: list[str]) -> list[Path]:
    """Carpetas de caso pedidas, o todas las que tienen catálogo."""
    if nombres:
        return [Path(n) if Path(n).is_dir() else CASOS / n for n in nombres]
    return sorted(p.parent for p in CASOS.glob(f"*/{CATALOGO}"))


def _mostrar(ruta: Path) -> str:
    """Ruta relativa al repositorio si está adentro."""
    try:
        return str(ruta.resolve().relative_to(RAIZ))
    except ValueError:
        return str(ruta)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    modo = parser.add_mutually_exclusive_group()
    modo.add_argument("--escribir", action="store_true", help="escribe estado.md")
    modo.add_argument("--verificar", action="store_true", help="falla si estado.md está viejo")
    parser.add_argument("casos", nargs="*", help="carpetas de caso (por omisión, todas)")
    args = parser.parse_args(argv)
    viejos: list[Path] = []
    for carpeta in carpetas(args.casos):
        texto = generar(cargar(carpeta))
        destino = carpeta / SALIDA
        if args.escribir:
            destino.write_text(texto, "utf-8")
            print(f"escrito {_mostrar(destino)}")
        elif args.verificar:
            actual = destino.read_text("utf-8") if destino.exists() else ""
            if actual != texto:
                viejos.append(destino)
        else:
            print(texto)
    for destino in viejos:
        print(
            f"{_mostrar(destino)} está desactualizado: corré "
            "`python scripts/informe_brechas.py --escribir` y revisá qué brechas "
            "se pueden volver a cargar.",
            file=sys.stderr,
        )
    return 1 if viejos else 0


if __name__ == "__main__":
    sys.exit(main())
