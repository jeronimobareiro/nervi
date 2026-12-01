# 2026-12-01-05 · Ventana recortada al achicarla en Windows (error E1)

- **Agente:** Claude (Claude Code)
- **Pedido por:** Jerónimo Bareiro
- **Rama / PR / commit:** `claude/project-thread-py92v1`
- **Fase de la hoja de ruta:** vía paralela de la interfaz, tarea U1 del cronograma (entrada 2026-12-01-02)

## Qué se pidió

Corregir el error E1 de la bitácora de ideas: en Windows, al achicar la ventana, en algunas disposiciones la interfaz se ve recortada (sin el botón de cerrar de la barra de título ni la parte de abajo) y al volver a ajustar el tamaño se arregla.

## Qué se hizo

- **Causa.** El tamaño mínimo de la ventana era de unos 904 × 719 px y subía a 959 px de ancho en *Dimensionamiento*. Lo fijaban la fila superior (el nombre del archivo y el nombre de la etapa activa, sin poder recortarse), la barra de estado (634 px de textos), el mínimo del contenido de cada panel (el formulario de Propiedades pedía 471 px de alto y Tablas y resultados 317) y las vistas de dibujo (320 × 240). Cuando Windows le da a la ventana menos que ese mínimo (una distribución de Snap, media pantalla, una pantalla con escala de 125 a 150 %), Qt acomoda el contenido a su mínimo y lo que sobra queda afuera: a la derecha *Cerrar*, abajo la barra de estado y los paneles. Al arrastrar un borde, Windows vuelve a aplicar el mínimo y la ventana se ve bien, que es lo que se veía en las capturas.
- **Textos recortables** (`nervi.gui.paneles.EtiquetaRecortable`): el nombre del archivo, «Sin guardar», los textos de la barra de estado (incluido el aviso de versión preliminar) y los títulos de los paneles se recortan con «…» y ya no fijan el ancho.
- **Fila superior compacta** (`Ventana._ajustar_etapas`, `_rotular_etapas`): cuando la ventana se acerca al mínimo que tendría con el nombre de la etapa activa, la etapa activa queda solo con su ícono (el nombre sigue en la ayuda emergente), se ocultan los puntos entre etapas y «Sin guardar» y el espacio entre controles baja de 10 a 6 px. Al agrandar la ventana vuelve el nombre.
- **Barra contextual en dos filas**: en el modo compacto, los controles de *Cálculo* (diagrama, combinación y valores) y la norma de *Dimensionamiento* (llegó con la entrada 2026-12-01-04) bajan a una segunda fila. Con el visor 3D instalado, esa barra junto con los controles de la vista 3D y de la planta pedía 955 px (lo encontró el CI, que instala PyVista).
- **Paneles desplazables** (`nervi.gui.paneles.desplazable`): cada panel acoplado va dentro de un `QScrollArea` sin marco (`desplazable_panel`, fondo `panel` del tema) con un mínimo de 160 × 90 px; por debajo del tamaño de su contenido aparecen barras de desplazamiento en vez de agrandar la ventana.
- **Vistas**: `navegacion.MINIMO_VISTA` (240 × 160) para la vista del pórtico y la planta del edificio.
- **Buscar**: en `estilo.py`, `min-width` de 24 px (el ancho que ya tenía) en vez de 0, que lo aplastaba con la ventana angosta.
- `marco.Marco.es_barra`: las etiquetas recortables de la fila superior siguen arrastrando la ventana, como las `QLabel`.
- Resultado: mínimo de unos 620 × 560 px en todas las etapas, en el pórtico y en el edificio (más 10 px de bordes en Linux). No cambió nada del cálculo.

## Cómo se verificó

- `tests/test_gui_ventana_chica.py` (nuevo): en cada etapa y en los dos modos la ventana baja a 640 × 580 px o menos con *Cerrar* adentro; la etapa activa pierde y recupera su nombre según el ancho; con la ventana de tamaño normal los paneles no muestran barras de desplazamiento.
- Toda la suite de interfaz en verde (104 pruebas), `ruff check` y `ruff format --check`.
- Capturas de la ventana en su mínimo en los dos temas (carpeta del proyecto `nervi/gui/ventana-chica/`).
- No se pudo probar en un Windows real desde este entorno: queda para la tarea U1.

## Decisiones tomadas

- Se ataca el mínimo de la ventana y no los mensajes de Windows: con la barra de título propia, Qt sigue respondiendo `WM_GETMINMAXINFO` bien; el recorte aparece cuando el sistema impone un tamaño menor que ese mínimo, y eso pasa con la barra propia y con la del sistema.
- Objetivo de 640 × 580 px: media pantalla de 1280 px de ancho y el alto útil de una pantalla de 1366 × 768 con escala de 125 %. El alto lo fija ahora la barra lateral de menús (408 px) más las tres filas de arriba.
- Los paneles conservan su contenido y su mínimo interno (240 px de Propiedades): con el panel de tamaño normal no cambia nada a la vista; solo cuando no hay lugar aparecen barras de desplazamiento.
- La etapa activa se compacta con un margen de 24 px (`HOLGURA_ETAPAS`) para no ir y venir en el límite. Al cambiar de modo, el mínimo nuevo se aplica en el momento (se activa el diseño de la ventana) y no una capa por vuelta del bucle de eventos.
- Se probó también con PyVista instalado, como en el CI: sin el visor 3D la barra de *Cálculo* del edificio no mostraba el problema.

## Documentación actualizada

- `docs/diseno-interfaz.md`: sección nueva §Ventana angosta o baja, con la regla de que un control nuevo no suba el mínimo.
- `docs/ESTADO.md`: la ventana chica en *Qué funciona* y lo que falta confirmar en Windows en *En curso*.
- `docs/hoja-de-ruta.md`: la tarea U1 dice que E1 está corregido en el código y falta confirmarlo en Windows.
- README, sitio, `CONTRIBUTING.md` y `AGENTS.md` no cambian: no cambia lo que Nervi hace ni las reglas.
- Firma DCO: los commits van con `Signed-off-by` de Jerónimo, que lo autorizó por escrito para este PR ("Firmalo por mi", 01/12/2026; AGENTS.md §3.5).

## Pendiente y problemas conocidos

- Confirmar en Windows 10 y 11 reales (con Snap, Win + flechas y escala de 125 y 150 %) que la ventana ya no se recorta (tarea U1).
- Si Snap le da a la ventana menos que el mínimo con la etapa activa nombrada, la ventana queda en ese mínimo (sin recorte) hasta el próximo cambio de tamaño, cuando ya baja al mínimo compacto.
- La barra lateral de menús fija el alto mínimo; si hiciera falta bajarlo más, tendría que desplazarse.

## Para quien siga

- Leer `docs/diseno-interfaz.md` §Ventana angosta o baja antes de sumar controles a la fila superior o a la barra de estado, y correr `tests/test_gui_ventana_chica.py`.
