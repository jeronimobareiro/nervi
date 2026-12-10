# 2026-12-08-03 · Importar DXF en un edificio: calco detrás de la planta

- **Agente:** Claude (Claude Code, Opus 5.5)
- **Pedido por:** Jerónimo Bareiro
- **Rama / PR / commit:** `claude/project-thread-r6waj6`, PR 133 (sobre la Idea 10, ya unida)
- **Fase de la hoja de ruta:** U15, primera parte (Idea 5, M30); prepara C13
- **Firma DCO:** Jerónimo Bareiro autorizó por escrito en el proyecto (09/12/2026, «Firmalos a mi nombre y pushealos») que el agente agregue su `Signed-off-by` a los commits de este PR, con su correo `noreply` de GitHub (AGENTS.md §3.5).

## Qué se pidió

Con la Idea 10, *Importar DXF* había quedado apagado en los edificios porque arma nudos y barras. Jerónimo pidió reformularlo, porque el DXF sirve para copiar los elementos estructurales que ya están dibujados en los planos. Sobre la muestra de los dos caminos (elementos o calco) eligió la opción B: **primero solo el calco**, dejando todo preparado para recibir el reconocimiento de la tarea C13.

## Qué se hizo

- **Módulo `calco` del `.nrv`, versión 1** (`python/nervi/formato/calco.py`, `contenedor.py`, `migraciones.py`): una lista de calcos, cada uno con su `id`, su `nombre` (el del archivo), la planta donde se ve (`piso`, o `null` para todas) y sus capas con segmentos `[x1, y1, x2, y2]` en la unidad del modelo físico. Va en un módulo propio porque lo suma una fase nueva, y no cambia la estructura. Archivo de referencia `tests/datos/nrv/calco-v1.nrv`.
- **Proyecto** (`nervi.proyecto`): `Proyecto.calco`, `editar_calco` (con deshacer y sin tocar los resultados) y el evento `calco` (señal `Sesion.calco_cambiado`).
- **Importador** (`nervi.importar.dxf`): `importar_edificio(dibujo, roles, …)` lleva cada capa a un rol de `ROLES` (*Calco*, *Ejes*, *Columnas*, *Vigas*, *Muros*, *No usar*). Hoy funcionan *Calco* y *No usar* (`ROLES_DISPONIBLES`). Los demás lanzan `DXFError` con un mensaje que manda a C13, y el resultado ya trae `fisico` para que C13 lo llene sin cambiar la API. `rol_por_nombre` y `rol_sugerido` proponen un rol por el nombre de la capa, `capas_edificio` lista las capas y `no_usado` dice lo que no se usa. El lector suma arcos y círculos en tramos de 10° (`Dibujo.curvas`), solo para el calco: la estructura de barras no cambia.
- **Enganche** (`nervi.enganche`): `geometria_planta(…, calco=…)` suma las capas del calco al índice de Rust sin recorrerlas en Python (`IndiceEnganche.desde_arreglos`), y `GeometriaPlanta.origen` dice de qué capa sale el punto («Extremo · calco ARQ-MUROS»).
- **Interfaz** (el calco se declara en `etapas.CONTROLES_BARRA` de Modelo):
  - En un edificio, *Archivo › Importar DXF* abre `gui.importar.DialogoCalcoDXF`, con capas y su rol, la planta donde se ve, la unidad, *Llevar el dibujo al origen*, la planta real como vista previa y *Avisos (N)*. *Ejes*, *Columnas*, *Vigas* y *Muros* están en la lista, apagados.
  - `PlantaEdificio` dibuja el calco detrás de todo, solo en Modelo (`ver_calco`), con un camino armado una vez por capa.
  - La lista *Calco* de la barra contextual (`Ventana.b_calco`) muestra u oculta cada capa y quita un calco entero.

## Cómo se verificó

- Nuevo `tests/test_calco.py` (19 pruebas): validación del módulo con la ruta de cada error, guardar y abrir, deshacer y rehacer, roles sugeridos, unidades, origen, arcos, errores del importador, enganche a las capas y su origen, y el recorrido completo en la ventana. Ese recorrido cubre el diálogo, importar, el dibujo y el enganche en la planta, otra planta, ocultar una capa, la etapa Cálculo, y quitar y deshacer.
- `tests/test_formato_compatibilidad.py`: `calco-v1.nrv` se abre y da lo mismo (prueba nueva `test_referencia_del_modulo_calco`).
- `tests/test_tipo_proyecto.py`: en un edificio, *Importar DXF* ahora está prendido y en el buscador.
- `pytest` completo, `ruff check` y `ruff format --check` en verde. No hay cambios en Rust.
- Medido con 50 000 segmentos de calco: el índice de enganche se arma en 15 ms y cada enganche tarda 0,014 ms. El camino del calco se arma una vez (56 ms) y dibujarlo lleva 16 ms por cuadro.

## Decisiones tomadas

- **CI:** el trabajo *Python* queda fijo en `ubuntu-24.04`. Cuando `ubuntu-latest` empezó a dar `ubuntu-26.04` (10/12/2026), `apt-get` dejó de encontrar `libegl1` y `libosmesa6` y el trabajo falló antes de correr las pruebas.

- **Calco primero** (decisión de Jerónimo, 08/12/2026): sale sin esperar a C13 porque no reconoce nada; solo transforma y dibuja. El reconocimiento recorre y cruza la geometría, así que por la regla de rendimiento irá en Rust con C13.
- **Qué capas se ven es un estado de la vista**: no se guarda ni se deshace. Importar y quitar un calco sí son pasos de Ctrl+Z.
- **El calco solo se ve en Modelo**, que es donde se dibuja encima. En Cargas, Cálculo y Dimensionamiento la planta queda limpia.
- **Avisos** (pregunta de Jerónimo sobre la muestra): se usan los mecanismos de §3.1 que ya existen. La lista *Avisos (N)* usa el ícono de aviso, como la revisión de geometría, y la ayuda va en el ícono «?». No hace falta un mecanismo nuevo.
- **Color del calco**: líneas finas grises, como un plano de fondo en dibujo técnico (P10).
- **Ícono**: `capas`, que estaba reservado para las capas del plano DXF (#75).

## Documentación actualizada

- `docs/formato-nrv.md` (§2, §3.1, §4h nuevo, §8 y §9), `tests/datos/nrv/README.md`.
- `docs/interfaz.md` (zona 2, *Calco*; zona 6; zona 10, Importar DXF), `docs/diseno-interfaz.md` (§Importar DXF, *En un edificio: calco*, y §Un solo modelo), `docs/glosario.md` (calco).
- `docs/hoja-de-ruta.md` (U8, U15 e Idea 10), `docs/ESTADO.md`.
- `README.md` y sus traducciones (`README.en.md`, `README.pt.md`, `README.ru.md`).
- El sitio no cambia: no detalla Importar DXF.

## Pendiente y problemas conocidos

- **Reconocer** ejes, columnas, vigas y muros (tarea C13, en Rust), y después prender esos roles en `ROLES_DISPONIBLES` y llenar `ImportacionEdificio.fisico`.
- El calco no se puede mover ni girar una vez importado: se ubica al importar, en sus coordenadas o con *Llevar el dibujo al origen*.
- Los bloques (`INSERT`), los sombreados y las elipses no se ven en el calco: se cuentan en *No se usan*.

## Para quien siga

- Para C13, el punto de entrada es `nervi.importar.dxf.importar_edificio`. Los roles ya llegan desde la ventana, y el diálogo solo necesita mostrar en la vista previa el modelo físico que devuelva.
- La muestra aprobada y su generador están en la carpeta del proyecto `importar-dxf/edificio/`.
