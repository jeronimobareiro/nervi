# SPDX-License-Identifier: GPL-3.0-or-later
"""Registrar ``nervi-mcp`` en la app de IA de la persona («Configurar en mi IA»).

Cada app de IA que habla MCP guarda sus servidores locales en un archivo JSON propio.
Este módulo sabe dónde está ese archivo en cada sistema y con qué forma, y agrega (o
reemplaza) solo la entrada ``"nervi"``: todo lo demás del archivo queda igual y la
versión anterior se guarda como ``<archivo>.bak``. Para una app que no está en la
lista, :func:`texto_configuracion` da el bloque para pegar a mano.

No depende de Qt: la ventana *Configurar en mi IA* (:mod:`nervi.gui.asistente`) lo
usa, y también se puede usar desde un script.

Dónde guarda cada app sus servidores (documentación de cada una, diciembre de 2026):

* Claude Desktop: ``claude_desktop_config.json`` en la carpeta de la app.
* Claude Code: ``~/.claude.json``, alcance de usuario.
* Gemini CLI: ``~/.gemini/settings.json``.
* Cursor: ``~/.cursor/mcp.json``.
* VS Code: ``mcp.json`` en la carpeta de usuario, con la clave ``servers``.
* LM Studio: ``~/.lmstudio/mcp.json``.
"""

from __future__ import annotations

import json
import os
import shutil
import sys
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path

#: Nombre de la entrada que se agrega a la app de IA.
NOMBRE = "nervi"

#: Modos de trabajo: con la ventana abierta (propuestas) o en su propio proyecto.
MODOS = ("ventana", "editar")


class ErrorConfiguracion(Exception):
    """No se pudo configurar la app de IA. El mensaje dice por qué, en palabras."""


@dataclass(frozen=True)
class Cliente:
    """Una app de IA que habla MCP y dónde guarda sus servidores."""

    id: str
    nombre: str
    #: Clave del JSON donde van los servidores (``mcpServers`` o ``servers``).
    clave: str
    #: Si la entrada lleva ``"type": "stdio"`` (VS Code).
    con_tipo: bool = False

    def ruta(
        self,
        sistema: str | None = None,
        casa: Path | None = None,
        entorno: Mapping[str, str] | None = None,
    ) -> Path | None:
        """Archivo de configuración en este sistema (``None`` si no se escribe un
        archivo, como en *Otra app*). ``sistema``, ``casa`` y ``entorno`` sirven para
        pruebas; por omisión, los de esta computadora."""
        sistema = sistema or sys.platform
        casa = casa if casa is not None else Path.home()
        entorno = os.environ if entorno is None else entorno
        if sistema == "win32":
            appdata = Path(entorno.get("APPDATA") or casa / "AppData" / "Roaming")
        elif sistema == "darwin":
            appdata = casa / "Library" / "Application Support"
        else:
            appdata = Path(entorno.get("XDG_CONFIG_HOME") or casa / ".config")
        rutas = {
            "claude_desktop": appdata / "Claude" / "claude_desktop_config.json",
            "claude_code": casa / ".claude.json",
            "gemini": casa / ".gemini" / "settings.json",
            "cursor": casa / ".cursor" / "mcp.json",
            "vscode": appdata / "Code" / "User" / "mcp.json",
            "lmstudio": casa / ".lmstudio" / "mcp.json",
        }
        return rutas.get(self.id)


#: Las apps que Nervi sabe configurar, en el orden de la lista.
CLIENTES: tuple[Cliente, ...] = (
    Cliente("claude_desktop", "Claude Desktop", "mcpServers"),
    Cliente("claude_code", "Claude Code", "mcpServers"),
    Cliente("gemini", "Gemini CLI", "mcpServers"),
    Cliente("cursor", "Cursor", "mcpServers"),
    Cliente("vscode", "VS Code (Copilot)", "servers", con_tipo=True),
    Cliente("lmstudio", "LM Studio · IA local gratuita", "mcpServers"),
    Cliente("otra", "Otra app MCP · copiar configuración", "mcpServers"),
)


def cliente(id: str) -> Cliente:
    for c in CLIENTES:
        if c.id == id:
            return c
    raise ErrorConfiguracion(f"No conozco la app {id!r}.")


def comando() -> tuple[str, list[str]]:
    """Cómo se lanza ``nervi-mcp`` en esta instalación: el ejecutable de al lado en
    los instaladores (Windows, ``.rpm``), el AppImage con ``mcp``, el comando del
    ``PATH`` o, si no está, el intérprete con ``-m nervi.ia.servidor``."""
    if os.environ.get("APPIMAGE"):
        return os.environ["APPIMAGE"], ["mcp"]
    if getattr(sys, "frozen", False):
        nombre = "nervi-mcp.exe" if sys.platform == "win32" else "nervi-mcp"
        return str(Path(sys.executable).with_name(nombre)), []
    encontrado = shutil.which("nervi-mcp")
    if encontrado:
        return encontrado, []
    return sys.executable, ["-m", "nervi.ia.servidor"]


def entrada(c: Cliente, modo: str = "ventana") -> dict[str, object]:
    """La entrada ``"nervi"`` para la app ``c``. ``modo`` ``"editar"`` suma
    ``--editar`` (el agente trabaja en su propio proyecto)."""
    if modo not in MODOS:
        raise ErrorConfiguracion(f"Modo desconocido: {modo!r}.")
    programa, argumentos = comando()
    if modo == "editar":
        argumentos = [*argumentos, "--editar"]
    datos: dict[str, object] = {"command": programa, "args": argumentos}
    if c.con_tipo:
        datos = {"type": "stdio", **datos}
    return datos


def texto_configuracion(c: Cliente, modo: str = "ventana") -> str:
    """El bloque JSON para pegar en la configuración de la app."""
    return json.dumps({c.clave: {NOMBRE: entrada(c, modo)}}, indent=2, ensure_ascii=False)


def configurar(
    c: Cliente, modo: str = "ventana", ruta: Path | None = None
) -> tuple[Path, Path | None]:
    """Agrega o reemplaza la entrada ``"nervi"`` en el archivo de la app ``c`` (o en
    ``ruta``). Devuelve el archivo y su copia ``.bak`` (``None`` si el archivo no
    existía). Si el archivo no es JSON válido no se toca: lanza
    :class:`ErrorConfiguracion` con el motivo."""
    destino = ruta if ruta is not None else c.ruta()
    if destino is None:
        raise ErrorConfiguracion(
            f"{c.nombre} no tiene un archivo que Nervi sepa escribir: copiá la "
            "configuración y pegala en la app."
        )
    datos: dict[str, object] = {}
    copia: Path | None = None
    if destino.exists():
        try:
            leido = json.loads(destino.read_text(encoding="utf-8") or "{}")
        except (OSError, ValueError) as e:
            raise ErrorConfiguracion(
                f"No se pudo leer {destino}: {e}. No se cambió nada; revisá el archivo o "
                "copiá la configuración a mano."
            ) from None
        if not isinstance(leido, dict):
            raise ErrorConfiguracion(f"{destino} no tiene un objeto JSON. No se cambió nada.")
        datos = leido
        copia = destino.with_name(destino.name + ".bak")
    servidores = datos.get(c.clave, {})
    if not isinstance(servidores, dict):
        raise ErrorConfiguracion(f"En {destino}, {c.clave!r} no es un objeto. No se cambió nada.")
    datos[c.clave] = {**servidores, NOMBRE: entrada(c, modo)}
    try:
        destino.parent.mkdir(parents=True, exist_ok=True)
        if copia is not None:
            shutil.copy2(destino, copia)
        temporal = destino.with_name(destino.name + ".tmp")
        temporal.write_text(json.dumps(datos, indent=2, ensure_ascii=False) + "\n", "utf-8")
        os.replace(temporal, destino)
    except OSError as e:
        raise ErrorConfiguracion(f"No se pudo escribir {destino}: {e.strerror or e}.") from None
    return destino, copia
