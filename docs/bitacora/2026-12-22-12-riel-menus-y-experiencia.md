# 2026-12-22-12 · Riel con nombres, menús por etapa y experiencia guiada o experta

- **Agente:** Claude (Opus 5.6)
- **Pedido por:** Jerónimo Bareiro
- **Rama / PR / commit:** `claude/project-thread-cvdtix`
- **Fase de la hoja de ruta:** línea Interfaz; segunda de siete tandas de la revisión de usabilidad del 22/12/2026

## Qué se pidió

Las propuestas C (riel con nombre bajo cada ícono), J (menús reorganizados) y L (*Preferencias › Interfaz*) de la maqueta aprobada (`nervi/gui/usabilidad/` en los archivos del proyecto).

## Qué se hizo

- `gui/riel.py` (nuevo): el riel, con nombres o solo íconos según la experiencia y el alto disponible.
- `gui/ventana.py`: menús *Cargas* y *Memoria*; *Editar* con seleccionar, mover, copiar, articular, borrar y buscar; íconos, títulos de grupo y atajos en los menús; norma de cargas desde *Cargas*. Se quitó *Herramientas*: *Buscar* pasó a *Editar* y la consola, a *Ayuda › Para desarrolladores*.
- `gui/ayuda.py` (nuevo): *Primeros pasos* (F1) y *Atajos de teclado*.
- `gui/ajustes.py`: apartado *Interfaz* con tarjetas e interruptores (`gui/controles.py`).
- `gui/edificio.py`: `EstadoEdificio.del_piso`, `TablasEdificio.ver_columna` y `PropiedadesEdificio.enfocar_filtro`.
- `gui/iconos.py`: `viento`, `modal`, `importar` y `revision_geometria` pasan a en uso; `herramientas`, a reservado. Ningún dibujo cambia.

## Cómo se verificó

- `tests/test_gui_menus.py` (nuevo): menús según el tipo de proyecto, borrar y seleccionar todo desde el menú, que no se borre fuera de las etapas que editan, que Ctrl+A no le quite la tecla a las tablas, preferencias, falta de alto, avisos sin el asistente y ventanas de ayuda.
- Suite completa, `ruff` y `mypy`. No cambia ningún cálculo.

## Decisiones tomadas

- Los nombres de los menús van sin «…», como se decidió el 26/11/2026, aunque la maqueta los dibujaba con puntos.
- *Análisis modal y espectral* no se ve en un edificio: abría el panel del pórtico plano. El modal del edificio es de U6.
- No se agregó lo que la maqueta mostraba y todavía no existe: *Exportar tablas a planilla* llega con la tanda de tablas, *Nuevo proyecto* y *Ejemplos* con la pantalla de inicio, las cotas con U9 y la densidad con la tanda de listas.
- El riel tiene un botón más que antes; por eso los botones bajan a 34 px cuando la ventana es muy baja.
- Firma DCO: el 23/12/2026 a las 13:22 UTC, Jerónimo Bareiro autorizó por escrito, en la tarjeta del hilo, que el agente firme en su nombre las tandas 2 a 7 («Firmá esta y las cinco que faltan») (`AGENTS.md` §3.5). Se firmó como `Jerónimo Bareiro <345933350+bareirojero@users.noreply.github.com>`.

## Documentación actualizada

- `docs/interfaz.md` (zonas 4 y 9, P5), `docs/diseno-interfaz.md`, `docs/iconos.md` y su lámina, `docs/ESTADO.md`. README, sitio y hoja de ruta no cambian: no describen los menús.

## Pendiente y problemas conocidos

- Faltan cinco tandas: listas; barra única e íconos de elementos; Propiedades y tablas; resultados en planta y envolvente; pantalla de inicio.

## Para quien siga

- Una acción nueva va en el menú de su etapa y suma su ícono a `ventana.ICONOS_ACCION`; si es solo de un edificio, a `Ventana._solo_edificio`.
