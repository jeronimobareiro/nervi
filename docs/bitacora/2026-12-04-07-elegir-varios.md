# 2026-12-04-07 · Idea 5, tanda 4: elegir con ventana y cruce y editar varios a la vez

- **Agente:** Claude (Claude Code, Opus 5.5)
- **Pedido por:** Jerónimo Bareiro
- **Rama / PR / commit:** `claude/project-thread-ukw9ty` (PR nuevo después del #127)
- **Fase de la hoja de ruta:** tarea U8 (Idea 5, *Modelo esencial*)

## Qué se pidió

Seguir con las tandas de la Idea 5 que quedaban después del #127, según la muestra aprobada el 04/12/2026 (carpeta `nervi/gui/modelo-esencial/` de los archivos del proyecto): elegir varios elementos con ventana y cruce (M1) y editar en Propiedades varios a la vez (M3).

## Qué se hizo

- **Motor** (`nervi_core::planta::en_rectangulo`): da las formas que elige un rectángulo. Cada forma es abierta (el eje de una viga o un muro) o cerrada (el contorno de una columna o una losa). En modo ventana elige las que tienen todos sus puntos dentro. En modo cruce elige las que lo tocan: un punto dentro, un lado que corta el borde, o el rectángulo dentro de la forma cerrada. Se expone en `nervi._core`.
- **API**: módulo nuevo `nervi.seleccion` con `en_rectangulo(mf, piso, esquina1, esquina2, cruce)`, que arma las formas del piso con las columnas por su contorno, y `combinar` (reemplazar, sumar o quitar). En `ModeloFisico` se suman `editar_varios(lista, ids, **cambios)` y `quitar_varios(elementos)`. Las dos validan una sola vez y cambian todo o nada.
- **Ventana**:
  - `EstadoEdificio.elegidos` guarda todos los elegidos; `eleccion` sigue siendo el último, así que con uno solo todo queda como antes. Lo cambia `elegir_varios(elementos, modo)`.
  - En la planta, con *Seleccionar*, arrastrar dibuja el rectángulo: ventana con borde continuo y cruce a trazos, con la pista arriba. Shift suma y Ctrl quita, con clic o con rectángulo.
  - Lo elegido se pinta en el acento en la planta y queda marcado en el árbol (`ArbolModelo.marcar_varias`) y en la tabla, que ahora acepta varias filas con Shift o Ctrl.
  - Propiedades edita juntos lo que comparten los elementos de un tipo, con «(varios)» donde difieren, en un Ctrl+Z (`editar_varios`). Con tipos mezclados muestra cuántos hay de cada tipo.
  - Supr borra todos los elegidos en un Ctrl+Z (`quitar_varios`).

## Cómo se verificó

- `cargo test -p nervi-core`: prueba nueva `en_rectangulo_ventana_y_cruce`. Cubre la ventana, el cruce, una viga que atraviesa el rectángulo sin extremos dentro, una losa que lo envuelve y las esquinas dadas en cualquier orden.
- `tests/test_seleccion.py` (5 pruebas): ventana, cruce, columna por su contorno, `combinar`, y `editar_varios` y `quitar_varios` con todo o nada.
- `tests/test_gui_seleccion.py` (6 pruebas):
  - arrastre con el mouse en ventana y en cruce, con Shift y Ctrl;
  - clic con Shift y Ctrl;
  - Propiedades de dos vigas y un Ctrl+Z que las devuelve;
  - «(varios)» que no cambia nada;
  - tipos mezclados y Supr que borra todos;
  - tabla y planta con la misma elección.
- Rendimiento (`scripts/medir_generacion.py`, 6561 elementos): ventana sobre toda la planta en 40 ms y cruce sobre la mitad en 30 ms. No cambia ningún cálculo existente.
- Capturas de la ventana real en los dos temas: `nervi/gui/modelo-esencial/implementada-*-seleccion.png` (archivos del proyecto) y `docs/img/elegir-varios.png`.

## Decisiones tomadas

- La elección de varios no reemplaza a P2 sino que lo extiende: sigue siendo una sola elección, compartida entre la planta, el árbol y la tabla. `eleccion` queda como el último elegido para que el resto del código siga igual.
- Propiedades de varios no muestra coordenadas, contorno ni nombre, que son de cada uno. Elegir «(varios)» o dejar un campo vacío no cambia nada.
- La pista del rectángulo («Cruce · Shift suma, Ctrl quita») estaba en la muestra aprobada. No se agregó ningún mecanismo de aviso nuevo.
- Las vigas y los muros se eligen por su eje y las columnas por su contorno, como se dibujan.
- Firma DCO: Jerónimo autorizó por escrito en el hilo del proyecto, el 04/12/2026, que se agregara su firma a los commits del #127 («Firmalo porfa por mi»), y se usó su correo `noreply` de GitHub. Para este PR (#129) lo autorizó de nuevo por escrito el mismo día («Firmalo»), con el mismo correo.

## Documentación actualizada

- `docs/interfaz.md` (P2 y registro de la zona 3), `docs/diseno-interfaz.md` (elegir varios, con captura), `docs/glosario.md`, `docs/ESTADO.md`, `docs/hoja-de-ruta.md` (U8), `README.md` y sus traducciones.

## Pendiente y problemas conocidos

- Tandas que siguen: elegir por filtro (M2), mover (M4), copiar (M5), medición rápida (M26), reemplazar sección o material (M37) y plantas tipo vinculadas (M36, que toca el `.nrv`).
- La elección de varios es por planta: al cambiar de piso se suelta, como la de uno.

## Para quien siga

- Mover y copiar (M4, M5) actúan sobre `EstadoEdificio.elegidos`.
