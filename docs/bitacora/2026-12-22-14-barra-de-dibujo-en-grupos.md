# 2026-12-22-14 · Barra de dibujo en grupos, en una sola fila

- **Agente:** Claude (Opus 5.6)
- **Pedido por:** Jerónimo Bareiro
- **Rama / PR / commit:** `claude/project-thread-cvdtix`
- **Fase de la hoja de ruta:** línea Interfaz; cuarta de siete tandas de la revisión de usabilidad del 22/12/2026

## Qué se pidió

La propuesta D de la maqueta aprobada: la barra contextual y la de dibujo en una fila, agrupada, que se pliegue en una ventana angosta.

## Qué se hizo

- `gui/barra.py` (nuevo): `BarraDibujo` y `GrupoPlegable`.
- `gui/ventana.py`: grupos *Elementos*, *Generar* y *Editar*, con *Borrar*; `_ajustar_dibujo` elige cuánto se pliega y si la barra baja a su fila; el piso y sus flechas en un solo control; los enganches con su resumen.
- `gui/estilo.py`: `dibujo`, `linea_barra`, `plegable`, `piso` y `paso`.
- **Corregido:** si el programa se cerraba en una etapa sin barra de dibujo, al abrirlo en *Modelo* la barra no se veía hasta cambiar de etapa. La distribución guardada la traía oculta (`_ver_barra_dibujo`).

## Cómo se verificó

- `tests/test_gui_barra.py` (nuevo): todas las herramientas están en un grupo, la barra no queda cortada en ningún ancho, plegado y vuelta, elegir desde un grupo plegado, *Borrar*, resumen de enganches, herramientas por etapa en una estructura de barras y el arreglo de arriba.
- `tests/test_gui_ventana_chica.py`: el mínimo de la ventana no sube.
- Suite completa, `ruff` y `mypy`. No cambia ningún cálculo.

## Decisiones tomadas

- La barra no fija el ancho mínimo de la ventana: usa el lugar que queda (error E1).
- *Hueco* va después de *Muro*, como en la maqueta.
- Tocar la herramienta que ya está marcada la deja marcada.
- Firma DCO: el 23/12/2026 a las 13:22 UTC, Jerónimo Bareiro autorizó por escrito, en la tarjeta del hilo, que el agente firme en su nombre las tandas 2 a 7 («Firmá esta y las cinco que faltan») (`AGENTS.md` §3.5). Se firmó como `Jerónimo Bareiro <345933350+bareirojero@users.noreply.github.com>`.

## Documentación actualizada

- `docs/interfaz.md` (zona 3), `docs/diseno-interfaz.md` (§Barra de dibujo en grupos, nuevo), `docs/ESTADO.md`. README, sitio y hoja de ruta no cambian.

## Pendiente y problemas conocidos

- Los íconos nuevos de columna, viga y losa (propuesta M), aprobados por Jerónimo el 23/12/2026, entran con la última tanda.
- Faltan tres tandas: Propiedades y tablas; resultados en planta y envolvente; pantalla de inicio.

## Para quien siga

- Una herramienta nueva se suma a un grupo de `ventana.GRUPOS_EDIFICIO`; `tests/test_gui_barra.py` falla si queda afuera.
