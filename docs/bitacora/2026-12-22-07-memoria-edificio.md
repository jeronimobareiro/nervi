# 2026-12-22-07 · Memoria del edificio en PDF y etapa Memoria con vista previa

- **Agente:** Claude (Claude Code, Opus 5.5)
- **Pedido por:** Jerónimo Bareiro
- **Rama / PR / commit:** `claude/project-thread-jmxe6e`
- **Fase de la hoja de ruta:** U10 (adelantada; ítem 1 de la versión 0.0.1), #28

## Qué se pidió

La memoria de cálculo en PDF del edificio (geometría, cargas, combinaciones, esfuerzos y dimensionamiento, marcado como experimental) y encender la etapa *Memoria* de la interfaz, con muestra visual antes. La muestra (`/mnt/project-files/nervi/gui/memoria-edificio/`) se aprobó «con vista previa»: ocho capítulos y las páginas dibujadas en el lienzo.

## Qué se hizo

- `nervi.memoria.edificio.memoria_edificio(mf, mc, resultados, combinaciones, normas, diseno=..., excluir=...)`: memoria del edificio en ocho capítulos sobre el mismo modelo de documento (`Capitulo`, `Tabla`, `Figura`) y el mismo dibujo con ReportLab que la del pórtico.
  - *Alcance*: método, convenciones de ejes locales y unidades.
  - *Geometría*: tabla de pisos; una planta por cada planta distinta (los pisos iguales se agrupan, también por su estado cumple o no cumple) con ejes en trazo y punto y círculo, losas, huecos, muros, vigas (en rojo las que no cumplen) y columnas con su forma y giro; axonometría; tablas de columnas, vigas, losas y muros.
  - *Materiales*, *Cargas* (por losa y piso, con el control de equilibrio ΣR = Σcargas por caso), *Combinaciones* (con la norma de cargas) y *Modelo de cálculo* (barras, nudos, diafragmas, apoyos y avisos).
  - *Resultados*: derivas por combinación, reacciones por combinación con su total, un pórtico por eje con la envolvente de momentos de las vigas y columnas del eje (`ModeloCalculo.envolvente`, en Rust) y los esfuerzos por elemento.
  - *Dimensionamiento* (experimental): resumen, vigas por apoyo y tramo con armadura y estribos, columnas por tramo con la combinación que gobierna, y verificaciones con su artículo de los elementos que no cumplen más un ejemplo de cada tipo.
- `memoria/pdf.py`: estilos de trazo `eje`, `columna`, `viga`, `losa`, `hueco`, `muro` y `no_cumple`, y rótulos `eje` (nombre en círculo) y `elemento`. Textos nuevos en `plantilla.toml` → `[edificio]`.
- `Proyecto.memoria` elige la memoria del edificio o la del pórtico; la del edificio calcula con la envolvente y diseña si no están al día. `capitulos_memoria()`, `capitulos_excluidos` y `excluir_capitulos(lista)` (marca el proyecto como modificado y avisa con el evento nuevo `memoria`; no suma un paso de Ctrl+Z, como los datos de la carátula).
- `.nrv`: módulo `proyecto` versión 2 con `memoria.excluir`; migración `proyecto_1_a_2` sin cambios y archivo de referencia `tests/datos/nrv/proyecto-v2.nrv`.
- Interfaz (`gui.memoria`): `EtapaMemoria` con las páginas dibujadas con pypdfium2 en el lienzo, el árbol de capítulos con casillas, la carátula y el estado en Propiedades, y en la barra *Abrir PDF* (`imprimir`) y *Exportar memoria* (`exportar`, primario). La ventana esconde en esta etapa la barra de dibujo, el selector de vista y el panel inferior, y los repone al salir. Ctrl+5 lleva a la etapa.
- Dependencia nueva `pypdfium2>=4.30` en el extra `gui` (Apache-2.0 o BSD-3), en el CI, en la publicación y en el `.spec` de PyInstaller con sus bibliotecas.

## Cómo se verificó

- `tests/test_memoria_edificio.py` (11 pruebas): todos los capítulos, quitar capítulos, una planta por planta distinta, equilibrio de cada caso, pórticos con la envolvente del lado traccionado, ejes locales, dimensionamiento y verificaciones, PDF, capítulos quitados guardados en el `.nrv`, validación del módulo y capítulos quitados en el pórtico plano.
- `tests/test_gui_memoria.py` (6 pruebas): etapa del edificio con sus páginas, quitar un capítulo desde el árbol (se guarda y la memoria se rehace sola), salir de la etapa reponiendo la ventana, carátula desde Propiedades, exportar y etapa del pórtico. `test_gui.py` ahora espera la etapa *Memoria* encendida.
- `tests/test_formato_compatibilidad.py`: referencia de `proyecto` 2 y migración del 1 sin cambios.
- Suite completa de Python, ruff, `ruff format --check`, mypy y `scripts/verificar_bitacora.py`, en verde. Rust no cambió.
- El edificio de ejemplo da 18 a 19 páginas; armar la memoria tarda 0,23 s y el PDF 0,44 s.

## Decisiones tomadas

- Verificaciones detalladas solo de los elementos que no cumplen y de un ejemplo de cada tipo (viga y tramo de columna), para que la memoria no tenga cientos de páginas; la tabla resumen sigue mostrando todos. Propuesto a Jerónimo en el hilo; se puede cambiar.
- Pórticos por eje con la envolvente, no un diagrama por combinación. También propuesto en el hilo.
- La vista previa dibuja el PDF real (pypdfium2) en lugar de una vista propia, para que lo que se ve sea exactamente lo que se exporta.
- Un error al armar la memoria (falta de cálculo, mecanismo) se muestra en el estado de Propiedades, con el criterio ya registrado de avisos en el lugar; no se agregó ningún mecanismo de aviso nuevo.
- Los apoyos se dibujan con el rayado del terreno, como la variante A de íconos elegida en otro hilo.

- Firma DCO: Jerónimo Bareiro autorizó por escrito en el hilo, el 22/12/2026 a las 19:23 UTC («firmalo por mí»), que el agente firme los commits de este trabajo en su nombre (`AGENTS.md` §5). Se firmó como `Jerónimo Bareiro <345933350+bareirojero@users.noreply.github.com>`.

## Documentación actualizada

- `README.md` y traducciones, `docs/ESTADO.md`, `docs/hoja-de-ruta.md` (U10 en 🧪), `docs/diseno-interfaz.md` (§Etapa Memoria), `docs/interfaz.md` (zonas y registro), `docs/formato-nrv.md` (§4d, tabla de módulos e historial), `docs/iconos.md` y `tests/datos/nrv/README.md`.

## Pendiente y problemas conocidos

- Revisión de formato por un docente o profesional (#28) y revisión de ingeniería del dimensionamiento (experimental hasta C7).
- Comprobar en Windows real que el instalador lleve pypdfium2 y que la vista previa abra.
- La memoria todavía no muestra los armados editados a mano (Idea 12), ni diagramas por elemento, ni la dinámica del edificio.
- Las dos propuestas de arriba quedan abiertas a lo que diga Jerónimo.

## Para quien siga

- Empezar por `python/nervi/memoria/edificio.py` (una clase `_Edificio` con un método por capítulo) y `python/nervi/gui/memoria.py`. Los textos fijos están en `plantilla.toml` → `[edificio]`.
- Para sumar un capítulo: agregarlo a `CAPITULOS_EDIFICIO` y a `formato.proyecto.CAPITULOS` (si es una clave nueva, sube la versión del módulo `proyecto`).
