# 2027-01-02-04 · Tipado del edificio en la interfaz

- **Agente:** Claude (Opus 5.5)
- **Pedido por:** Jerónimo Bareiro
- **Rama / PR / commit:** `claude/project-thread-nfzqez`
- **Fase de la hoja de ruta:** C1 (cerrar la Fase 1: `mypy`, issue #8) y deuda de la regla de uso seguro de Python (14/12/2026)
- **Firma DCO:** la agrega Claude en nombre de Jerónimo Bareiro, con su correo `noreply` de GitHub, por su autorización escrita en el hilo del pedido ("firmalo por mi", 30/12/2026, para este trabajo de tipado), según AGENTS.md §3.5.

## Qué se pidió

Cuarto PR del tipado pedido en [2026-12-29-02](2026-12-29-02-tipado-del-motor-y-la-memoria.md), después de [2027-01-02-01](2027-01-02-01-tipado-de-la-interfaz-menos-ventana-y-edificio.md): sacar `nervi.gui.edificio` de las listas de `mypy` y de `ANN`, sin cambiar nada de lo que se ve ni se calcula.

## Qué se hizo

- `nervi.gui.edificio` sale de las dos listas. Queda solo `gui/ventana` (unos 170 errores de `mypy`).
- Funciones anotadas (unas 115): el dibujo de la planta (`QPainter`, `Transformacion`, `ModeloFisico`, `RepartoCargas`), los manejadores de eventos de Qt, el modelo de tabla `TablaFisico` y su delegado con las firmas de Qt, el gestor de plantas y los ayudantes de geometría. Alias nuevo `_Elegidos` (el conjunto de `(lista, id)` elegidos).
- Lo que mypy encontró se corrigió sin cambiar el comportamiento:
  - Enumerados de Qt con su nombre completo, `objectName=` pasado a `estilo.nombrado` y `checkable=True` a `setCheckable(True)`, como en los PR anteriores.
  - `_segmentado` y `GestorPlantas._probar` son genéricos (`TypeVar`): el valor de cada botón y lo que devuelve el cambio conservan su tipo.
  - El gestor de plantas lee `self.elegida` una vez en una variable local antes de usarla (los cambios se aplican en el acto, así que es el mismo valor).
  - `_cargas_planta` recibe el piso que ya comprobó `paintEvent` en vez de volver a leerlo.
  - Un `lambda` con argumentos por omisión pasa a `functools.partial`, y otro que usaba `and` para llamar a una función pasa a una función con `if`.
  - Los ítems de los formularios y de la caja de destinos se comprueban contra `None` antes de pedir su widget.
- Solo cambian errores de casos que no se dan: el delegado sobre un modelo que no es `TablaFisico`, `confirmar` sin planta elegida y `nuevo_elemento` con una lista desconocida dan un error con mensaje claro en vez de un `AttributeError` o `KeyError`. Si la pestaña visible no es una tabla ni un panel (la pestaña *Más ▾* no se puede elegir), `poner_etapa` muestra la primera tabla de la etapa en vez de fallar.
- Ningún `# type: ignore`.

## Cómo se verificó

- `mypy` (2.3.1, la de la CI): sin errores en los 132 módulos.
- `ruff check` y `ruff format --check`: en verde.
- `pytest`: 1266 pruebas en verde, las mismas que en `main`.
- El banco de tiempos no hace falta: no se tocó ningún camino de cálculo.

## Decisiones tomadas

- No cambia nada visible, así que no hizo falta muestra visual.

## Documentación actualizada

- `docs/ESTADO.md`: §Deuda de Rust y Python seguros con lo que queda en cada lista.
- No cambian reglas ni controles, así que `README`, `CONTRIBUTING.md`, `AGENTS.md`, la hoja de ruta y el sitio no hacían falta.

## Pendiente y problemas conocidos

- Queda `gui/ventana` en las dos listas. Va en su propio PR (bitácora 2027-01-02-05).

## Para quien siga

- Los errores que quedan en `ventana` son del mismo tipo que los de este PR (enumerados, `objectName=`, `None` de Qt y variables reusadas).
