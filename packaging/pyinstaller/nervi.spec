# SPDX-License-Identifier: GPL-3.0-or-later
# Receta de PyInstaller para los instaladores: dos ejecutables en una misma carpeta.
#
# - Nervi (ventana): la interfaz de escritorio, con el visor 3D si PyVista está instalado.
# - nervi-mcp (consola): el servidor MCP para la app de IA de la persona
#   (docs/agentes-ia.md). Comparte bibliotecas con Nervi, así que suma poco.
#
# Uso: pyinstaller --noconfirm packaging/pyinstaller/nervi.spec
# Variable opcional NERVI_ICONO: ruta del .ico (Windows).
import importlib.util
import os

from PyInstaller.utils.hooks import collect_data_files, collect_dynamic_libs, collect_submodules

AQUI = os.path.dirname(os.path.abspath(SPEC))  # noqa: F821 (lo define PyInstaller)
# Ruta absoluta: PyInstaller resuelve las rutas relativas contra la carpeta de la
# receta, no contra la carpeta desde donde se lo llama.
ICONO = os.path.abspath(os.environ["NERVI_ICONO"]) if os.environ.get("NERVI_ICONO") else None

datos = collect_data_files("nervi")
if importlib.util.find_spec("pyvista") is not None:
    datos += collect_data_files("pyvista")
# Páginas de la memoria en la etapa Memoria (U10): pypdfium2 carga la biblioteca de
# PDFium y su version.json desde su carpeta.
binarios = []
if importlib.util.find_spec("pypdfium2_raw") is not None:
    datos += collect_data_files("pypdfium2_raw") + collect_data_files("pypdfium2")
    binarios += collect_dynamic_libs("pypdfium2_raw")
# Paquetes de Nervi que se importan por nombre (importlib) y que PyInstaller no ve
# al seguir los import: las normas del registro de nervi/normas.py. Se incluyen
# enteros, así una norma nueva entra sola. tests/test_empaquetado.py lo controla.
PAQUETES_POR_NOMBRE = ["nervi.design.normas"]
ocultos_nervi = [m for p in PAQUETES_POR_NOMBRE for m in collect_submodules(p)]
ocultos = ["nervi.memoria.pdf", *ocultos_nervi]
# El SDK de MCP carga partes de sí mismo por nombre; se incluye entero salvo su
# línea de comandos (necesita typer, que no se usa).
ocultos_mcp = [
    *collect_submodules("mcp", filter=lambda n: not n.startswith("mcp.cli")),
    "nervi.ia.servidor",
    *ocultos_nervi,
]

ventana = Analysis(  # noqa: F821
    [os.path.join(AQUI, "nervi_gui.py")], datas=datos, binaries=binarios, hiddenimports=ocultos
)
consola = Analysis(  # noqa: F821
    [os.path.join(AQUI, "nervi_mcp.py")],
    datas=collect_data_files("mcp"),
    hiddenimports=ocultos_mcp,
)

exe_ventana = EXE(  # noqa: F821
    PYZ(ventana.pure),  # noqa: F821
    ventana.scripts,
    [],
    exclude_binaries=True,
    name="Nervi",
    console=False,
    icon=ICONO,
)
exe_consola = EXE(  # noqa: F821
    PYZ(consola.pure),  # noqa: F821
    consola.scripts,
    [],
    exclude_binaries=True,
    name="nervi-mcp",
    console=True,
    icon=ICONO,
)
COLLECT(  # noqa: F821
    exe_ventana,
    ventana.binaries,
    ventana.datas,
    exe_consola,
    consola.binaries,
    consola.datas,
    name="Nervi",
)
