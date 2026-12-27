# 2026-12-27-01 · La planta del edificio vuelve a ir fluida con la vista sólida

- **Agente:** Claude (Opus 5.5)
- **Pedido por:** Jerónimo Bareiro
- **Rama / PR / commit:** `claude/project-thread-lsd3oc`, PR #197
- **Firma DCO:** la agrega Claude en nombre de Jerónimo Bareiro, con su correo `noreply` de GitHub, por su autorización escrita en el hilo del pedido ("firmalo por mi", 27/12/2026), según AGENTS.md §3.5.
- **Fase de la hoja de ruta:** Fase 7 (#73), interfaz del edificio; corrección de la entrada [2026-12-26-02](2026-12-26-02-vista-solida-por-material.md).

## Qué se pidió

"Va lentísima la app, se traba todo": en el 3D anda bien, pero la planta 2D del edificio va muy lenta.

## Qué se hizo

- La vista sólida (entrada 2026-12-26-02) averiguaba el material de cada columna, viga, muro y losa con `PlantaEdificio._tipo_material`, que pedía `self.estado.modelo()` en cada llamada. Ese método rehace el modelo físico entero desde el JSON de la sesión (copia profunda y validación de todo el edificio), así que cada repintado de la planta lo hacía una vez por elemento: el costo crecía con el cuadrado del tamaño del edificio, y la planta se repinta con cada movimiento del mouse.
- Ahora `_tipo_material(mf, el)` es una función del módulo (`python/nervi/gui/edificio.py`) que lee el material del modelo que el dibujo ya tiene en la mano, y `_color` lo recibe. El dibujo es el mismo: mismos colores, mismos rellenos y mismos rótulos.

## Cómo se verificó

- Planta de un edificio de 4 pisos con 32 columnas, 52 vigas y 21 losas por piso (parecido al del video del pedido), ventana de 1600 × 1000 sin pantalla, promedio de 20 repintados de la planta:
  - antes de la vista sólida (commit 38bb07f): 30,8 ms;
  - con la vista sólida (main, 63b8c0b): **572 ms**;
  - con esta corrección: **33 ms**.
- Prueba nueva `test_la_vista_solida_no_rehace_el_modelo_por_elemento` (`tests/test_vista_solida.py`): la planta sólida pide el modelo menos veces que elementos tiene y las mismas veces que la alámbrica. Falla con el código anterior y pasa con este.
- `pytest` completo en verde salvo `test_vista3d.py::test_flechas_finas_con_su_rotulo`, que en el entorno de prueba falla por no tener PyVista instalado (no toca este cambio); `ruff check`, `ruff format --check` y `mypy` en verde. No toca cálculo ni Rust: el banco de tiempos del diseño no aplica.

## Decisiones tomadas

- Se pasa el modelo que ya tiene el dibujo en vez de guardar una tabla de materiales en la planta: no queda estado que se pueda desactualizar.

## Documentación actualizada

- `docs/ESTADO.md` (cabecera y nota de la vista sólida). README y traducciones, CONTRIBUTING, AGENTS.md, hoja de ruta, sitio e `interfaz.md` no cambian: no cambia lo que la interfaz hace ni cómo se ve.

## Pendiente y problemas conocidos

- Cada repintado de la planta todavía rehace el modelo unas cuatro veces (encuadre, tiradores, cargas y el propio dibujo), unos 30 ms en el edificio de prueba. Es lo mismo que antes de la vista sólida; si se quiere bajar, va a un issue aparte.
- `test_flechas_finas_con_su_rotulo` no se omite cuando falta PyVista, como sí hacen las demás pruebas del 3D.

## Para quien siga

- `EstadoEdificio.modelo()` es caro (copia y valida todo el edificio): no lo llames dentro de un bucle por elemento ni en cada evento del mouse; pasá el `mf` que ya tenés.
