# 2026-12-22-08 · Vínculos, articulaciones y combinaciones del edificio en la ventana

- **Agente:** Claude (Opus 5.5), Claude Code
- **Pedido por:** Jerónimo Bareiro
- **Rama / PR / commit:** `claude/project-thread-cop5sf`
- **Fase de la hoja de ruta:** U5 (punto 2 del hito 0.0.1)

## Qué se pidió

El punto 2 del hito 0.0.1 («Hacelos, con las muestras visuales»): editar desde la ventana las combinaciones del edificio, los vínculos con la fundación y las articulaciones, que el motor ya resuelve desde C4. Primero una muestra visual; después, más trabajo en los íconos de cada estado («Perfectos, consideralos e incorporalos») y la aclaración «nuestros planos van con A».

## Qué se hizo

- **Íconos** (`python/nervi/gui/iconos.py`, [`iconos.md`](../iconos.md), lámina regenerada): variante A en uso (`vinculo_empotrado`, `vinculo_articulado`, `vinculo_elastico`, `extremo_continuo`, `extremo_articulado`, `base_continua`, `base_articulada`, `cabeza_continua`, `cabeza_articulada`) y variante B maciza reservada para el árbol (`*_macizo`). `empotramiento`, `apoyo_articulado` y `resorte` vuelven a reservados (el pórtico de barras todavía no los usa); `articulacion`, `tabla`, `agregar` y `borrar` pasan a en uso. Catálogo: 189 íconos, 118 en uso (con los de la memoria, unida antes).
- **Propiedades** (`gui/edificio.py`, Modelo): *Vínculo con la fundación* para columnas y muros que arrancan en la base, con Empotrado, Articulado y Elástico; Elástico queda pendiente hasta que se escribe algún resorte mayor que cero en los seis campos (kN/m y kN·m/rad), y Empotrado quita también los resortes. *Extremos* para vigas (Extremo 1 y 2 con la columna que apoya cada uno, `apoyo_de_extremo`) y columnas (Base y Cabeza). Cada cambio, un Ctrl+Z.
- **Tablas:** columnas *Vínculo* (columnas y muros), *Art. 1* y *Art. 2* (vigas), *Art. base* y *Art. cabeza* (columnas). Elegir Elástico en la tabla no cambia nada y pide los resortes en Propiedades. Propiedades de varios elementos suma los extremos a los campos comunes.
- **Herramienta Articulación** (`gui/dibujo.py`): clic sobre una viga cerca de su punta, un Ctrl+Z por extremo (`DibujoEdificio.extremo_en`, `articular`); el extremo bajo el mouse se resalta.
- **Planta** (`PlantaEdificio._rotulas`, `_vinculos`): círculo hueco en la cara del apoyo para cada extremo articulado (`dibujo.punto_rotula`); base y cabeza de columnas, desplazadas en diagonal; el símbolo del vínculo junto a columnas y muros que no están empotrados.
- **Ventana Columna** (`gui/columna.py`): íconos nuevos del vínculo y caja *Extremos* con Base y Cabeza; el alzado dibuja la rótula; *Copiar de…* copia los extremos.
- **Ventana Combinaciones del edificio** (`gui/combinaciones.py`, nueva, Cargas): *Origen* De la norma (lectura) o Propias (parte de las de la norma), tabla con nombre, estado límite y un factor por caso, *Agregar*, *Duplicar*, *Subir*, *Bajar*, *Quitar* y *Traer las de la norma*. Patrón P3: *Aplicar* o *Aceptar* guardan en un Ctrl+Z con `Proyecto.editar_edificio`, sin tocar `modal`; volver a De la norma borra `combinaciones`. Se abre con el botón nuevo de la barra contextual de Cargas o con *Combinaciones del edificio* en el buscador. El árbol de Cargas marca las propias con *propia*.
- `Proyecto.combinaciones_norma_edificio()` devuelve las de la norma aunque haya propias.

## Cómo se verificó

- `tests/test_gui_vinculos.py` (nuevo, 16 pruebas): extremos de vigas y columnas con deshacer, vínculo solo en lo que arranca en la base, Articulado, Elástico pendiente con resortes, resortes en cero rechazados, Empotrado que quita los resortes, muro, tablas con el error de Elástico, herramienta Articulación, posición de la rótula en la cara de la columna, planta dibujada, ventana Columna, validación de las filas, botón solo en Cargas, combinaciones propias y vuelta a la norma con un Ctrl+Z, y mover, duplicar, quitar y traer.
- Ajustadas `tests/test_iconos.py` (íconos en uso) y `tests/test_gui_seleccion.py` (campos comunes de varias vigas).
- `test_gui_ventana_chica` sigue pasando: la ventana entra en 650 px en todas las etapas.
- Suite completa, `ruff`, `mypy` (el módulo nuevo no entra a la lista de deuda), `cargo fmt`, `clippy`, `cargo test` y `verificar_bitacora.py`.

## Decisiones tomadas

- **Íconos A y B** (Jerónimo Bareiro, 22/12/2026): A, con la convención de los planos (terreno rayado, resorte, círculo hueco), en botones, Propiedades, la planta y los dibujos; B maciza solo para el árbol a 16 px, reservada.
- **Elástico pendiente:** elegirlo no cambia el modelo hasta que hay un resorte mayor que cero, para que nunca quede un vínculo elástico sin rigidez (P7). Es el mecanismo de aviso ya registrado (mensaje en `aviso` con «✕»), sin uno nuevo.
- **Las combinaciones propias reemplazan a las de la norma** (como en el motor desde C4). Al pasar a Propias se parte de las de la norma para no empezar de cero.
- **Firma DCO:** Jerónimo Bareiro autorizó por escrito, en el hilo del proyecto el 22/12/2026 («firmalo por mi»), que el agente agregue su firma `Signed-off-by` a los commits de este trabajo, con su correo `noreply` de GitHub (AGENTS.md §3.5).
- Sin cambios de formato: `fisico` 3 y `edificio` 1 ya tenían los datos. Sin cambios en Rust.

## Documentación actualizada

- [`interfaz.md`](../interfaz.md): zonas 2, 3, 7, 8 y 10 (Combinaciones del edificio, Articulación, vínculo y extremos, columnas de las tablas y la ventana nueva).
- [`iconos.md`](../iconos.md) y su lámina; [`diseno-interfaz.md`](../diseno-interfaz.md) §Columna (íconos nuevos y *Extremos*).
- [`ESTADO.md`](../ESTADO.md) y [`hoja-de-ruta.md`](../hoja-de-ruta.md): U5 y el punto 2 del hito 0.0.1 hechos.
- README, CONTRIBUTING y AGENTS.md no cambian: no hay reglas nuevas.

## Pendiente y problemas conocidos

- **Revisión de un ingeniero estructural:** el modelo con articulaciones y vínculos elásticos es preliminar, como lo era en C4.
- El árbol del edificio todavía no muestra el vínculo de cada elemento (variante B reservada para eso).
- Muros: solo el vínculo; las articulaciones de muros no existen en el modelo.

## Para quien siga

- Las funciones `edificio.en_base`, `cambios_de` y `apoyo_de_extremo` reúnen las reglas de qué se muestra y qué se borra junto con cada cambio.
- La muestra aprobada está en `gui/vinculos-combinaciones/` de los archivos del proyecto.
