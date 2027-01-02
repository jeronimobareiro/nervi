# 2027-01-02-01 · Tipado de la interfaz, menos la ventana y el edificio

- **Agente:** Claude (Opus 5.5)
- **Pedido por:** Jerónimo Bareiro
- **Rama / PR / commit:** `claude/project-thread-nfzqez`
- **Fase de la hoja de ruta:** C1 (cerrar la Fase 1: `mypy`, issue #8) y deuda de la regla de uso seguro de Python (14/12/2026)
- **Firma DCO:** la agrega Claude en nombre de Jerónimo Bareiro, con su correo `noreply` de GitHub, por su autorización escrita en el hilo del pedido ("firmalo por mi", 30/12/2026, para este trabajo de tipado), según AGENTS.md §3.5.

## Qué se pidió

Tercer PR del tipado pedido en [2026-12-29-02](2026-12-29-02-tipado-del-motor-y-la-memoria.md), después de [2026-12-30-01](2026-12-30-01-tipado-de-modulos-chicos-de-la-interfaz.md): sacar de las listas de `mypy` y de `ANN` el resto de la interfaz salvo `ventana` y `edificio`, sin cambiar nada de lo que se ve ni se calcula.

## Qué se hizo

- **Fuera de las dos listas (17 módulos):** `nervi.gui.ajustes`, `arbol`, `brujula`, `columna`, `dibujo`, `dibujo_calculo`, `dinamica`, `diseno`, `escena3d`, `importar`, `marco`, `navegacion`, `pantalla_carga`, `resultados_edificio`, `tablas`, `vista2d` y `vista3d`. Quedan `gui/edificio` y `gui/ventana` (unos 370 errores de `mypy`).
- Funciones anotadas (unas 240): manejadores de eventos de Qt, modelos de tabla con las firmas de `QAbstractItemModel` (`QModelIndex | QPersistentModelIndex`), los resultados que dibujan las vistas (`ResultadoCaso`, `ResultadoCaso3D`, `EnvolventeEdificio`), el modelo físico y el de cálculo, y los lienzos y mallas de PyVista (`pv.BasePlotter`, `pv.PolyData`). Alias nuevos donde ayudan a leer: `Etiqueta` y `Grupo` (ajustes), `_Proyeccion` y `BarraEnPantalla` (vista 2D), `_Luz` y `_Lineal` (opciones de `add_mesh` como `TypedDict`).
- Lo que mypy encontró se corrigió sin cambiar el comportamiento:
  - Enumerados de Qt con su nombre completo y `objectName=` en constructores pasado a `estilo.nombrado`, como en el PR anterior. Los `checkable=True` del constructor pasan a `setCheckable(True)`.
  - `Navegable` hereda de `QWidget` (antes era una mezcla sin base): las clases que la usan (`Vista2D`, `PlantaEdificio`) tienen el mismo orden de herencia que antes (comprobado).
  - Ayudantes nuevos: `estilo.opcion` (la opción de una lista desplegable, para deshabilitarla), `estilo.celda` (la celda de una tabla, `LookupError` si falta) y `Proyecto.modelo_fisico()` (copia del modelo físico; `ValueError` si el proyecto es un pórtico plano).
  - `escena3d.diagrama` y `deformada` piden los diagramas de cada barra una sola vez (`_diagramas`) en vez de dos o tres: es la misma función pura con los mismos argumentos, así que los arreglos son los mismos.
  - Variables reusadas con otro tipo (`curva`, `bid`, `centros`, `d`, `p`, `f`, `n`) se renombraron; `lambda` con argumentos por omisión pasaron a `functools.partial` (comprobado que Qt los llama igual) o a un método.
  - `DibujoEdificio._crear_*` leen el piso dentro del cambio (`_piso()`, `KeyError` como `en_piso` si no hay piso), así el error lo sigue atrapando `EstadoEdificio.aplicar`.
  - Los eventos que se filtran se separan por su clase (`isinstance(evento, QMouseEvent)`, etc.) antes de leer botones o teclas.
  - `marco._Windows` declara sus atributos y comprueba `sys.platform`: en Linux mypy ya no revisa las llamadas a `ctypes.windll`.
- Tres `# type: ignore` con motivo en `vista3d`: `set_background`, `add_axes` y `remove_actor` de PyVista están envueltos con `functools.wraps` y su anotación pide un `self` de más; es un error de las anotaciones de PyVista, no del llamado.
- Solo cambian errores de casos que antes fallaban por otro lado: una lista desplegable o una tabla sin la opción o la celda pedida, un proyecto plano en una vista del edificio o un arrastre sin punto de partida dan un error con mensaje claro en vez de un `AttributeError`.

## Cómo se verificó

- `mypy` (2.3.1, la de la CI): sin errores en los 132 módulos.
- `ruff check` y `ruff format --check`: en verde.
- `pytest`: 1266 pruebas en verde, las mismas que en `main`.
- El banco de tiempos no hace falta: no se tocó ningún camino de cálculo; lo único de `escena3d` es pedir una vez los mismos diagramas.

## Decisiones tomadas

- `Navegable(QWidget)` en vez de un truco de tipos (`if TYPE_CHECKING`): es lo que la clase ya era en la práctica y no cambia el orden de herencia.
- Los ayudantes de Qt quedan en `estilo.py` junto a `nombrado`, para no sumar un módulo nuevo.
- No cambia nada visible, así que no hizo falta muestra visual.

## Documentación actualizada

- `docs/ESTADO.md`: §Deuda de Rust y Python seguros con lo que queda en cada lista.
- No cambian reglas ni controles, así que `README`, `CONTRIBUTING.md`, `AGENTS.md`, la hoja de ruta y el sitio no hacían falta.

## Pendiente y problemas conocidos

- Quedan `gui/edificio` (unos 200 errores) y `gui/ventana` (unos 170) en las dos listas.

## Para quien siga

- Los errores que quedan son del mismo tipo que los de este PR (enumerados, `objectName=`, `None` de Qt y variables reusadas); conviene hacer `edificio` y `ventana` en PR separados.
