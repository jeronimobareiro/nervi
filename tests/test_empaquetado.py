# SPDX-License-Identifier: GPL-3.0-or-later
"""La receta de PyInstaller incluye los módulos que Nervi importa por nombre.

PyInstaller arma el ejecutable siguiendo las sentencias ``import``. Lo que se
carga con ``importlib.import_module`` (las normas del registro) no lo ve, y si
falta en la receta el instalador falla al usarlo aunque desde el código fuente
ande bien: así se rompió el visor 3D con "No module named 'nervi.design.normas'".
"""

from __future__ import annotations

import ast
import re
from pathlib import Path

from nervi import normas
from nervi.design import combinaciones

_RAIZ = Path(__file__).resolve().parents[1]
_RECETA = _RAIZ / "packaging" / "pyinstaller" / "nervi.spec"


def _paquetes_por_nombre() -> list[str]:
    """El valor de ``PAQUETES_POR_NOMBRE`` en la receta."""
    arbol = ast.parse(_RECETA.read_text(encoding="utf-8"))
    for nodo in arbol.body:
        if (
            isinstance(nodo, ast.Assign)
            and len(nodo.targets) == 1
            and isinstance(nodo.targets[0], ast.Name)
            and nodo.targets[0].id == "PAQUETES_POR_NOMBRE"
        ):
            valor = ast.literal_eval(nodo.value)
            assert isinstance(valor, list)
            return [str(p) for p in valor]
    raise AssertionError("la receta no define PAQUETES_POR_NOMBRE")


def _modulos_por_nombre() -> set[str]:
    """Todos los módulos que Nervi importa por nombre."""
    registradas = {
        n.modulo
        for familia in normas.FAMILIAS
        for n in normas.disponibles(familia)
        if n.modulo is not None
    }
    return registradas | set(combinaciones._LEGADO.values())


def test_receta_incluye_las_normas_que_se_importan_por_nombre() -> None:
    paquetes = _paquetes_por_nombre()
    receta = _RECETA.read_text(encoding="utf-8")
    faltan = []
    for modulo in sorted(_modulos_por_nombre()):
        en_paquete = any(modulo == p or modulo.startswith(p + ".") for p in paquetes)
        # Un módulo que alguna sentencia import ya trae (nervi.design.aci318) no
        # necesita estar en la receta; se comprueba que lo importe el paquete nervi.
        importado = _importado_estaticamente(modulo)
        if not (en_paquete or importado or f'"{modulo}"' in receta):
            faltan.append(modulo)
    assert not faltan, f"agregar a PAQUETES_POR_NOMBRE de {_RECETA.name}: {faltan}"


def test_ventana_y_nervi_mcp_llevan_los_paquetes_por_nombre() -> None:
    receta = _RECETA.read_text(encoding="utf-8")
    assert re.search(r"ocultos\s*=\s*\[[^\]]*\*ocultos_nervi", receta)
    assert re.search(r"ocultos_mcp\s*=\s*\[[^\]]*\*ocultos_nervi", receta, re.S)


def test_no_hay_otras_importaciones_por_nombre() -> None:
    """Un ``import_module`` nuevo obliga a revisar la receta (y esta prueba)."""
    conocidos = {"normas.py", "combinaciones.py"}
    encontrados = {
        ruta.name
        for ruta in (_RAIZ / "python" / "nervi").rglob("*.py")
        if "import_module(" in ruta.read_text(encoding="utf-8")
    }
    assert encontrados <= conocidos, (
        f"{sorted(encontrados - conocidos)} importan módulos por nombre: sumalos a "
        "PAQUETES_POR_NOMBRE de la receta de PyInstaller y a esta prueba"
    )


def _importado_estaticamente(modulo: str) -> bool:
    """Si algún archivo de ``python/nervi`` lo importa con una sentencia ``import``."""
    for ruta in (_RAIZ / "python" / "nervi").rglob("*.py"):
        arbol = ast.parse(ruta.read_text(encoding="utf-8"))
        paquete = ".".join(ruta.relative_to(_RAIZ / "python").with_suffix("").parts)
        if ruta.name != "__init__.py":
            paquete = paquete.rsplit(".", 1)[0]
        for nodo in ast.walk(arbol):
            if isinstance(nodo, ast.Import) and any(a.name == modulo for a in nodo.names):
                return True
            if isinstance(nodo, ast.ImportFrom):
                base = nodo.module or ""
                if nodo.level:
                    partes = paquete.split(".")
                    raiz = ".".join(partes[: len(partes) - nodo.level + 1])
                    base = f"{raiz}.{base}" if base else raiz
                nombres = {base} | {f"{base}.{a.name}" for a in nodo.names}
                if modulo in nombres:
                    return True
    return False
