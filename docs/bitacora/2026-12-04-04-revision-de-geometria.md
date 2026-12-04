# 2026-12-04-04 · Idea 5, tanda 3: revisión de geometría y fusionar nudos cercanos

- **Agente:** Claude (Claude Code, Opus 5.5)
- **Pedido por:** Jerónimo Bareiro
- **Rama / PR / commit:** `claude/project-thread-ukw9ty` (mismo PR que las tandas 1 y 2, #127)
- **Fase de la hoja de ruta:** tarea U8 (Idea 5, *Modelo esencial*)

## Qué se pidió

Seguir en el mismo PR con las herramientas de la muestra aprobada el 04/12/2026: revisión de geometría (M32) y fusionar nudos cercanos con tolerancia (M33), con el cálculo en Rust.

## Qué se hizo

- **Motor** (`nervi_core::planta`): `nudos_cercanos` y `agrupar` (pares a menos de la tolerancia por celdas y grupos en cadena con unión de conjuntos; manda el índice más bajo), `superpuestos` (segmentos colineales que se pisan, por grupo, con prefiltro de cajas), `lados_sin_apoyo`, `losas_sin_apoyo` (todas las losas de un piso en una llamada) y `puntos_sin_apoyo`. Expuestas en `nervi._core` (`nervi-py/src/enganche.rs`).
- **API** (módulo nuevo `nervi.revision_geometria`, y `ModeloFisico.revisar_geometria` y `fusionar_nudos`): `revisar` da una lista de `Problema` (tipo, elementos, piso, punto y detalle) en cinco tipos: nudos cercanos (un aviso por grupo de puntos que la fusión juntaría, con el elemento que manda y los corridos), elementos superpuestos (vigas del mismo piso o muros sobre la misma recta, y columnas repetidas en la misma altura), elementos muy cortos (menos de 10 cm), columnas sin apoyo (sin columna ni muro debajo, salvo en el piso más bajo) y losas sin cerrar (bordes sin viga ni muro). `fusionar_nudos` junta los puntos en cadena en el primero del grupo con prioridad de columnas, muros, vigas y vértices de losa, quita vigas, muros y losas que quedan sin largo y valida el modelo entero antes de cambiarlo (todo o nada). `nudos_a_fusionar` cuenta sin cambiar nada.
- **Ventana** (módulo nuevo `gui.revision`): pestaña *Revisión de geometría (N)*, la última de las tablas del edificio, solo en Modelo (`etapas.TABLAS_EDIFICIO`). Una fila por problema con el ícono `aviso`, los elementos y el detalle, y *Ver* (`encuadrar`) que va al piso, elige el elemento, marca el punto con un círculo punteado en `aviso_texto` (`EstadoEdificio.marcar`, se borra al cambiar el modelo) y acerca la planta (`Navegable.centrar`). En la esquina de la barra de pestañas, *Tolerancia* y *Fusionar N nudos cercanos* (`fusionar`, ahora en uso), un solo Ctrl+Z. La revisión se hace solo con la pestaña a la vista y si el modelo o la tolerancia cambiaron.

## Cómo se verificó

- `cargo test -p nervi-core`: pruebas nuevas `nudos_cercanos_y_agrupar` y `superpuestos_y_lados_sin_apoyo` en `crates/nervi-core/tests/planta.rs`.
- `tests/test_revision_geometria.py` (8 pruebas): un edificio generado bien no tiene problemas (en m y en cm), cada tipo de problema, columnas apoyadas en muro o en columna larga, tolerancia y unidades, fusión con prioridades y elementos quitados, la fusión de un modelo limpio no cambia nada, tolerancia por omisión en cada unidad.
- `tests/test_gui_revision.py` (5 pruebas): la pestaña se ve solo en Modelo; lista, cuenta y esquina; *Ver* va al piso, elige, marca y acerca; *Fusionar* es un Ctrl+Z que se deshace entero; la tolerancia cambia la revisión.
- Rendimiento (`scripts/medir_generacion.py`, grilla de 40 × 40 vanos, 6561 elementos): revisión 33 ms y fusión 37 ms. La primera versión tardaba 2,4 s por armar en Python los bordes de cada losa; se pasó a una llamada de Rust por piso (`losas_sin_apoyo`). No cambia ningún cálculo existente.
- Capturas de la ventana real en los dos temas: `nervi/gui/modelo-esencial/implementada-*-revision.png` (archivos del proyecto) y `docs/img/revision-geometria.png`.

## Decisiones tomadas

- Los problemas son avisos, no errores: un voladizo o una columna sobre una viga pueden ser a propósito. Por eso la revisión no bloquea el cálculo.
- Nudos cercanos se agrupan como los junta la fusión: un punto corrido 6 mm junto a una columna con cuatro vigas y losas da un aviso, no uno por cada par.
- El mecanismo de aviso (pestaña con la cantidad, *Ver* y el círculo punteado en el dibujo) estaba en la muestra aprobada; se registró en `docs/interfaz.md` §3.1 con esa fecha.
- La tolerancia es la del campo de la pestaña, en la unidad del modelo (1 cm por omisión); no se guarda en el proyecto.

## Documentación actualizada

- `docs/interfaz.md` (§3.1, zona 8 en el cuadro de etapas y registro de la zona 8), `docs/diseno-interfaz.md` (revisión de geometría con captura), `docs/iconos.md` y la lámina (`fusionar` en uso), `docs/glosario.md`, `docs/ESTADO.md`, `docs/hoja-de-ruta.md` (U8), `README.md` y sus traducciones.

## Pendiente y problemas conocidos

- Tandas que siguen: edición (M1 a M5), medición rápida (M26), plantas tipo vinculadas (M36, toca el `.nrv`) y reemplazar sección o material (M37).
- La revisión mira la planta: no revisa todavía muros que no llegan a la losa de arriba ni pisos sin elementos.

## Para quien siga

- Un tipo de problema nuevo se agrega en `revision_geometria.TIPOS` (con su nombre) y en `revisar`; la pestaña lo muestra sin cambios. Lo que recorra elementos va en `nervi_core::planta`.
