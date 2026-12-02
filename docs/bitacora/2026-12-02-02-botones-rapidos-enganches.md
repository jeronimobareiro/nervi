# 2026-12-02-02 · Botones rápidos en la barra de título y más enganches en una lista desplegable

- **Agente:** Claude (Claude Code)
- **Pedido por:** Jerónimo Bareiro
- **Rama / PR / commit:** `claude/project-thread-qhydu7`
- **Fase de la hoja de ruta:** tareas U2 (Idea 3) y U3 (Idea 2) del cronograma, línea Interfaz

## Qué se pidió

Hacer las Ideas 2 y 3 de la bitácora de ideas: botones rápidos Guardar, Abrir, Deshacer y Rehacer junto al logo, y más enganches, cada uno con su ícono, en una lista desplegable. Alcance chico a propósito.

## Qué se hizo

- **Idea 3 (U2)**, `python/nervi/gui/ventana.py`: cuatro `QToolButton#rapido` solo con ícono (`guardar`, `abrir`, `deshacer`, `rehacer`, a 16 px) entre el logo y el nombre del archivo. Disparan las mismas acciones del menú Archivo y las siguen (`_sincronizar_rapido`): habilitado y ayuda con lo que se deshace y el atajo. Con la ventana angosta se ocultan junto con el «Sin guardar» (error E1).
- **Idea 2 (U3)**: los botones sueltos de enganche pasan a una lista desplegable (`QToolButton#enganches` con `MenuEnganches`, que no se cierra al tocar y pinta una tilde en los prendidos). Cuatro enganches nuevos que el motor ya calculaba: *Perpendicular* (antes iba atado a *Extremos*), *Sobre el elemento* (`cerca`), *Polar* (`paso_polar` 90° o 0) y *Prolongaciones y cruce de guías* (`recientes`). Orto F8 queda afuera como botón. Lo mismo en la planta del edificio (`dibujo.ENGANCHES`) y en la vista de frente del pórtico (`dibujo_calculo.ENGANCHES_CALCULO`).
- Catálogo de íconos: cinco nuevos (`enganches`, `enganche_perpendicular`, `enganche_sobre`, `enganche_polar`, `enganche_guias`) y `guardar`, `abrir`, `deshacer` y `rehacer` pasan a en uso; lámina regenerada.

## Cómo se verificó

- Pruebas nuevas: `test_botones_rapidos_de_la_barra_de_titulo` (`tests/test_gui.py`), `test_lista_desplegable_de_enganches` y `test_enganches_nuevos_llegan_al_motor` (`tests/test_gui_dibujo.py`, que comprueba que con todo prendido se le pide al motor lo mismo que antes); `tests/test_iconos.py` actualizado. `pytest` completo, `ruff check` y `ruff format --check` en verde.
- No se tocó Rust ni ningún cálculo: el motor de enganche es el mismo y con los enganches de por omisión (todos prendidos) los argumentos que recibe son los de antes, así que no corresponde banco de tiempos.
- Muestra visual en los dos temas, aprobada por Jerónimo el 02/12/2026 (capturas de la ventana real en la carpeta del proyecto `nervi/gui/botones-enganches/`).

## Decisiones tomadas

- Orto queda fuera de la lista porque se prende y apaga mientras se dibuja (F8).
- Orto usa las líneas polares del motor: si Orto está prendido se siguen pidiendo aunque *Polar* esté apagado, para no cambiar el Rust.
- *Cruce de guías* no tiene un interruptor propio en el motor (sale de las guías polares y las prolongaciones), así que va junto con las prolongaciones en una sola opción.
- Orden de los botones rápidos: el que escribió Jerónimo (Guardar, Abrir, Deshacer, Rehacer).
- Firma DCO: el commit va con `Signed-off-by` de Jerónimo, que lo autorizó por escrito para este PR ("Firmalo por mi", 02/12/2026; AGENTS.md §3.5). Se firmó con su nombre y su correo `noreply` de GitHub.

## Documentación actualizada

- `README.md` (enganches del dibujo), `docs/ESTADO.md`, `docs/hoja-de-ruta.md` (U2 y U3 hechas), `docs/diseno-interfaz.md` (lista *Enganches* y botones rápidos de la barra de título), `docs/iconos.md` y su lámina, `docs/glosario.md`. Las traducciones del README hablan de "object snaps" en general y no cambian. El sitio no detalla los enganches.

## Pendiente y problemas conocidos

- Centro, paralelo, rastreo desde un punto y paso polar configurable siguen en la Idea 5 (M22 y M23).
- El botón de la lista muestra solo el ícono; los prendidos se leen en la ayuda emergente o al abrirla.

## Para quien siga

- `ventana._barra_dibujo` arma la lista; un enganche nuevo se suma a `ENGANCHES` (y `ENGANCHES_CALCULO`), a `ICONOS_ENGANCHE` y a los argumentos de `Dibujo.enganchar`.
