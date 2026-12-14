# SPDX-License-Identifier: GPL-3.0-or-later
"""«Configurar en mi IA»: registrar ``nervi-mcp`` en la app de IA de la persona sin
romper su configuración (``nervi.ia.clientes`` y su ventana)."""

import json
from pathlib import Path

import pytest

from nervi.ia import clientes


def test_rutas_por_sistema(tmp_path):
    casa = tmp_path
    desktop = clientes.cliente("claude_desktop")
    assert desktop.ruta("win32", casa, {"APPDATA": "C:/AppData"}) == Path(
        "C:/AppData/Claude/claude_desktop_config.json"
    )
    assert desktop.ruta("darwin", casa, {}) == (
        casa / "Library" / "Application Support" / "Claude" / "claude_desktop_config.json"
    )
    assert desktop.ruta("linux", casa, {}) == casa / ".config/Claude/claude_desktop_config.json"
    assert clientes.cliente("gemini").ruta("linux", casa, {}) == casa / ".gemini/settings.json"
    assert clientes.cliente("vscode").ruta("linux", casa, {"XDG_CONFIG_HOME": "/x"}) == Path(
        "/x/Code/User/mcp.json"
    )
    assert clientes.cliente("otra").ruta("linux", casa, {}) is None
    with pytest.raises(clientes.ErrorConfiguracion, match="No conozco"):
        clientes.cliente("chatgpt")


def test_entrada_por_modo_y_cliente(monkeypatch):
    monkeypatch.delenv("APPIMAGE", raising=False)
    programa, argumentos = clientes.comando()
    editar = clientes.entrada(clientes.cliente("cursor"), "editar")
    assert editar == {"command": programa, "args": [*argumentos, "--editar"]}
    vscode = clientes.entrada(clientes.cliente("vscode"))
    assert vscode["type"] == "stdio" and vscode["args"] == argumentos
    texto = json.loads(clientes.texto_configuracion(clientes.cliente("vscode")))
    assert list(texto) == ["servers"] and "nervi" in texto["servers"]
    monkeypatch.setenv("APPIMAGE", "/apps/Nervi.AppImage")
    assert clientes.comando() == ("/apps/Nervi.AppImage", ["mcp"])


def test_configurar_conserva_lo_demas_y_deja_bak(tmp_path):
    ruta = tmp_path / "claude_desktop_config.json"
    original = {"tema": "oscuro", "mcpServers": {"otro": {"command": "otro"}}}
    ruta.write_text(json.dumps(original), encoding="utf-8")
    c = clientes.cliente("claude_desktop")
    destino, copia = clientes.configurar(c, "ventana", ruta)
    datos = json.loads(destino.read_text(encoding="utf-8"))
    assert datos["tema"] == "oscuro" and datos["mcpServers"]["otro"] == {"command": "otro"}
    assert datos["mcpServers"]["nervi"] == clientes.entrada(c)
    assert copia is not None and json.loads(copia.read_text(encoding="utf-8")) == original
    # Volver a configurar reemplaza solo la entrada de Nervi.
    clientes.configurar(c, "editar", ruta)
    datos = json.loads(ruta.read_text(encoding="utf-8"))
    assert datos["mcpServers"]["nervi"]["args"][-1] == "--editar"
    assert len(datos["mcpServers"]) == 2


def test_archivo_nuevo_y_archivo_roto(tmp_path):
    c = clientes.cliente("lmstudio")
    nuevo = tmp_path / "carpeta" / "mcp.json"
    _destino, copia = clientes.configurar(c, ruta=nuevo)
    assert copia is None and "nervi" in json.loads(nuevo.read_text())["mcpServers"]
    roto = tmp_path / "roto.json"
    roto.write_text("{ esto no es json", encoding="utf-8")
    with pytest.raises(clientes.ErrorConfiguracion, match="No se cambió nada"):
        clientes.configurar(c, ruta=roto)
    assert roto.read_text(encoding="utf-8") == "{ esto no es json"
    assert not roto.with_name("roto.json.bak").exists()
    with pytest.raises(clientes.ErrorConfiguracion, match="copiá la configuración"):
        clientes.configurar(clientes.cliente("otra"))


def test_ventana_configurar_en_mi_ia(qtbot, tmp_path, monkeypatch):
    pytest.importorskip("PySide6")
    from nervi.gui.asistente import PanelAsistente
    from nervi.gui.canal import CanalVentana
    from nervi.gui.sesion import Sesion
    from nervi.proyecto import documento_ejemplo

    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / ".config"))
    monkeypatch.setenv("APPDATA", str(tmp_path / "AppData"))
    sesion = Sesion(documento_ejemplo())
    panel = PanelAsistente(sesion, CanalVentana(sesion))
    qtbot.addWidget(panel)
    mensajes: list[str] = []
    panel.mensaje.connect(mensajes.append)
    dialogo = panel.configurar()
    dialogo.app.setCurrentIndex(dialogo.app.findData("gemini"))
    dialogo.modos.button(1).click()
    assert '"--editar"' in dialogo.texto.toPlainText()
    assert dialogo.configurar()
    ruta = tmp_path / ".gemini" / "settings.json"
    assert json.loads(ruta.read_text())["mcpServers"]["nervi"]["args"][-1] == "--editar"
    assert mensajes == ["Nervi quedó configurado en Gemini CLI. Reiniciá la app para que lo vea."]
    otra = panel.configurar()
    otra.app.setCurrentIndex(otra.app.findData("otra"))
    assert not otra.b_configurar.isEnabled()
    otra.copiar()
    assert mensajes[-1].startswith("Configuración de Nervi copiada")
    otra.reject()
