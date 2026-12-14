# SPDX-License-Identifier: GPL-3.0-or-later
"""Saca las capturas del visor de la portada del sitio (sitio/img/visor/).

Abre la ventana de Nervi sin pantalla, arma cada vista con modelos de ejemplo
(un edificio de hormigón armado y un pórtico plano de cuatro niveles) y la guarda en
WebP, en el tema claro y en el oscuro. La memoria se exporta a PDF y se muestran dos
páginas. Son capturas propias de Nervi: nunca se usan capturas de otros programas.

Uso (el visor 3D necesita OpenGL; sin pantalla, con Xvfb y Mesa)::

    QT_QPA_PLATFORM=xcb xvfb-run -a -s "-screen 0 1920x1200x24" \
        python scripts/capturas_sitio.py [vista ...]

Sin argumentos saca todas. Necesita ``nervi[gui,visor3d]``, Pillow y pypdfium2 (para
la memoria); ninguno es dependencia del paquete.
"""

from __future__ import annotations

import argparse
import os
import subprocess
import sys
from itertools import pairwise
from pathlib import Path
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from nervi.fisico import ModeloFisico
    from nervi.formato import Documento
    from nervi.gui.ventana import Ventana

RAIZ = Path(__file__).resolve().parent.parent
DESTINO = RAIZ / "sitio" / "img" / "visor"
ANCHO, ALTO = 1440, 900
TEMAS = ("claro", "oscuro")
#: Vistas del carrusel, en el orden de las etapas (el texto de cada lámina está en
#: sitio/index.md y sus traducciones).
VISTAS = (
    "modelo",
    "modelo3d",
    "columna",
    "cargas",
    "calculo3d",
    "deformada3d",
    "portico",
    "dinamica",
    "dimensionamiento",
    "memoria",
)
#: Pisos del edificio de ejemplo en cada vista (las que no están usan el pórtico plano).
PISOS = {"modelo": 8, "cargas": 8, "modelo3d": 5, "columna": 5, "calculo3d": 5, "deformada3d": 5}
#: Fondo de la lámina de la memoria en cada tema (``fondo`` de estilo.py).
FONDO_MEMORIA = {"claro": "#E9EEF5", "oscuro": "#0B132B"}


def edificio(pisos: int) -> ModeloFisico:
    """Edificio de 3 por 2 vanos con columnas en cada cruce de ejes y vigas y losas
    automáticas en cada piso."""
    from nervi.fisico import ModeloFisico

    mf = ModeloFisico("m")
    xs = [0.0, 6.0, 13.0, 19.0]
    ys = [0.0, 6.0, 12.0]
    niveles = [mf.agregar_piso("Planta baja", 0.0)]
    niveles += [
        mf.agregar_piso(f"Piso {k}", 3.0 * k, permanente=1.5, sobrecarga=1.0 if k == pisos else 2.0)
        for k in range(1, pisos + 1)
    ]
    for nombre, x in zip("ABCD", xs, strict=True):
        mf.agregar_eje(nombre, (x, ys[0] - 1.5), (x, ys[-1] + 1.5))
    for nombre, y in zip("123", ys, strict=True):
        mf.agregar_eje(nombre, (xs[0] - 1.5, y), (xs[-1] + 1.5, y))
    h25 = mf.agregar_material("H-25", "hormigon", fc=25.0)
    col = mf.agregar_seccion("C 40x40", "rectangular", b=400.0, h=400.0)
    vig = mf.agregar_seccion("V 25x50", "rectangular", b=250.0, h=500.0)
    for abajo, arriba in pairwise(niveles):
        for x in xs:
            for y in ys:
                mf.agregar_columna((x, y), abajo, arriba, col, h25)
        mf.vigas_automaticas(arriba, vig, h25)
        mf.losas_automaticas(arriba, 120.0, h25)
    return mf


def portico() -> Documento:
    """Pórtico plano de tres vanos y cuatro niveles (kN, m) con cargas D, L y W."""
    from nervi import formato
    from nervi.modelo import Modelo

    e = 2.5e7
    col = dict(E=e, A=0.35 * 0.35, I=0.35 * 0.35**3 / 12)
    vig = dict(E=e, A=0.25 * 0.50, I=0.25 * 0.50**3 / 12)
    m = Modelo()
    xs = [0.0, 6.0, 11.0, 17.0]
    niveles = 4
    nudo = {
        (i, k): m.agregar_nudo(x, 3.0 * k) for k in range(niveles + 1) for i, x in enumerate(xs)
    }
    for i in range(len(xs)):
        m.apoyar(nudo[i, 0])
        for k in range(niveles):
            m.agregar_barra(nudo[i, k], nudo[i, k + 1], **col)
    for k in range(1, niveles + 1):
        techo = k == niveles
        for i in range(len(xs) - 1):
            b = m.agregar_barra(nudo[i, k], nudo[i + 1, k], **vig)
            m.carga_uniforme("D", b, qy=-15.0 if techo else -22.0)
            m.carga_uniforme("L", b, qy=-5.0 if techo else -10.0)
        m.carga_nodal("W", nudo[0, k], fx=6.0 * k)
    return formato.Documento.desde_modelo(
        m,
        {
            "1.4D": {"D": 1.4},
            "1.2D+1.6L": {"D": 1.2, "L": 1.6},
            "1.2D+1.0L+1.0W": {"D": 1.2, "L": 1.0, "W": 1.0},
        },
    )


def capturar(vista: str, tema: str, carpeta: Path) -> None:
    """Saca la captura ``vista`` en ``tema`` a ``carpeta/<vista>-<tema>.png``."""
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication

    app = QApplication.instance() or QApplication([])
    from nervi.gui import ajustes, etapas
    from nervi.gui.sesion import Sesion, documento_ejemplo
    from nervi.gui.ventana import Ventana
    from nervi.proyecto import Seleccion

    # Preferencias aparte, para no tocar las de quien corre el script.
    ajustes.ARCHIVO = str(carpeta / f"preferencias-{tema}.ini")

    def esperar(veces: int = 30) -> None:
        for _ in range(veces):
            app.processEvents()

    def ventana(pisos: int = 0) -> Ventana:
        sesion = Sesion(documento_ejemplo() if pisos else portico())
        if pisos:
            sesion.editar_fisico(edificio(pisos).a_json(), "Edificio de ejemplo")
        v = Ventana(sesion)
        v.elegir_tema(tema)
        v.resize(ANCHO, ALTO)
        v.show()
        if pisos:
            v.elegir_modo("edificio")
        esperar()
        return v

    def planta(v: Ventana) -> None:
        v.planta.encuadrar()
        v.planta.zoom(1.2)

    def en_3d(v: Ventana, diagrama: str | None, zoom: float) -> None:
        v.mostrar_vista("3d", animar=False)
        esperar()
        if diagrama is not None:
            v.elegir_diagrama(diagrama)
            v.vista3d.mostrar_valores = False
        v.vista3d.actualizar()
        esperar()
        v.vista3d.encuadrar()
        esperar()
        v.vista3d.zoom(zoom)

    salida = carpeta / f"{vista}-{tema}.png"
    v = ventana(PISOS.get(vista, 0))
    if vista == "modelo":
        planta(v)
    elif vista == "modelo3d":
        en_3d(v, None, 9.0)
    elif vista == "cargas":
        v.ir_a_etapa(etapas.CARGAS)
        esperar()
        planta(v)
    elif vista in ("calculo3d", "deformada3d"):
        if not v.calcular():
            raise RuntimeError("no se pudo calcular el edificio de ejemplo")
        v.ir_a_etapa(etapas.CALCULO)
        en_3d(v, "M" if vista == "calculo3d" else "D", 1.5)
    elif vista == "portico":
        if not v.calcular():
            raise RuntimeError("no se pudo calcular el pórtico de ejemplo")
        v.ir_a_etapa(etapas.CALCULO)
        v.elegir_diagrama("M")
    elif vista == "dinamica":
        panel = v.panel_dinamica
        filas = {panel.t_masas.item(k, 0).text(): k for k in range(panel.t_masas.rowCount())}
        panel.t_masas.item(filas["D"], 1).setText("1")
        panel.t_masas.item(filas["L"], 1).setText("0,25")
        panel.n_modos.setValue(4)
        panel.agregar_espectro()
        if not v.analizar_dinamica():
            raise RuntimeError("no se pudo hacer el análisis dinámico del ejemplo")
        panel.t_modos.selectRow(1)
    elif vista == "dimensionamiento":
        if not v.disenar():
            raise RuntimeError("no se pudo diseñar el pórtico de ejemplo")
        v.ir_a_etapa(etapas.DIMENSIONAMIENTO)
        v.sesion.seleccionar(Seleccion("barra", 22))
    elif vista == "columna":
        from nervi.gui.columna import DialogoColumna

        id_columna = v.edificio.modelo().lista("columnas")[5]["id"]
        dialogo = DialogoColumna(v.edificio, id_columna, v)
        dialogo.show()
        esperar(60)
        dialogo.grab().save(str(salida))
        dialogo.reject()
        v.sesion.modificado = False
        v.close()
        return
    elif vista == "memoria":
        memoria(v, tema, carpeta, salida)
        v.sesion.modificado = False
        v.close()
        return
    esperar(60)
    v.grab().save(str(salida))
    v.sesion.modificado = False
    v.close()


def memoria(v: Ventana, tema: str, carpeta: Path, salida: Path) -> None:
    """Carátula y una página de resultados de la memoria en PDF, lado a lado."""
    import pypdfium2
    from PIL import Image, ImageDraw, ImageFilter

    v.sesion.editar_proyecto(
        {"datos": {"nombre": "Pórtico de ejemplo de cuatro niveles", "revision": "A"}}
    )
    if not (v.calcular() and v.disenar()):
        raise RuntimeError("no se pudo calcular y diseñar el pórtico de ejemplo")
    pdf_ruta = carpeta / "memoria.pdf"
    if not v.exportar_memoria(pdf_ruta):
        raise RuntimeError("no se pudo exportar la memoria")
    pdf = pypdfium2.PdfDocument(str(pdf_ruta))
    lienzo = Image.new("RGB", (ANCHO, ALTO), FONDO_MEMORIA[tema])
    x = 150
    for k in (0, 7):
        pagina = pdf[k].render(scale=2).to_pil().convert("RGB")
        pagina.thumbnail((540, 800))
        sombra = Image.new("RGBA", (pagina.width + 40, pagina.height + 40), (0, 0, 0, 0))
        alfa = 70 if tema == "claro" else 140
        ImageDraw.Draw(sombra).rectangle(
            (20, 24, pagina.width + 20, pagina.height + 24), fill=(0, 0, 0, alfa)
        )
        sombra = sombra.filter(ImageFilter.GaussianBlur(10))
        y = (ALTO - pagina.height) // 2
        lienzo.paste(sombra, (x - 20, y - 20), sombra)
        lienzo.paste(pagina, (x, y))
        x += pagina.width + 90
    pdf.close()
    lienzo.save(salida)


def a_webp(png: Path, destino: Path) -> None:
    from PIL import Image

    Image.open(png).convert("RGB").save(destino, "WEBP", quality=82, method=6)


def main(argv: list[str] | None = None) -> int:
    argumentos = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    argumentos.add_argument("vistas", nargs="*", help="una o más de: " + ", ".join(VISTAS))
    argumentos.add_argument("--tema", choices=TEMAS, help="un solo tema (por omisión, los dos)")
    argumentos.add_argument(
        "--temporal", type=Path, default=RAIZ / "build" / "capturas-sitio", help=argparse.SUPPRESS
    )
    args = argumentos.parse_args(argv)
    desconocidas = [v for v in args.vistas if v not in VISTAS]
    if desconocidas:
        argumentos.error("vista desconocida: " + ", ".join(desconocidas))
    vistas = args.vistas or list(VISTAS)
    temas = [args.tema] if args.tema else list(TEMAS)
    args.temporal.mkdir(parents=True, exist_ok=True)
    DESTINO.mkdir(parents=True, exist_ok=True)
    if len(vistas) * len(temas) > 1:
        # Una ventana por proceso: el estado de Qt y de VTK no se arrastra de una
        # captura a la otra.
        for vista in vistas:
            for tema in temas:
                orden = [
                    sys.executable,
                    __file__,
                    vista,
                    "--tema",
                    tema,
                    "--temporal",
                    str(args.temporal),
                ]
                subprocess.run(orden, check=True)
        return 0
    vista, tema = vistas[0], temas[0]
    capturar(vista, tema, args.temporal)
    a_webp(args.temporal / f"{vista}-{tema}.png", DESTINO / f"{vista}-{tema}.webp")
    print(f"{vista}-{tema}.webp")
    return 0


if __name__ == "__main__":
    sys.exit(main())
