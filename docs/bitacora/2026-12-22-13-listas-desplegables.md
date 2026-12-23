# 2026-12-22-13 · Listas desplegables agrupadas y densidad

- **Agente:** Claude (Opus 5.6)
- **Pedido por:** Jerónimo Bareiro
- **Rama / PR / commit:** `claude/project-thread-cvdtix`
- **Fase de la hoja de ruta:** línea Interfaz; tercera de siete tandas de la revisión de usabilidad del 22/12/2026

## Qué se pidió

La propuesta I de la maqueta aprobada: listas más compactas, mejor agrupadas y con un mismo criterio. Suma la preferencia *Densidad*.

## Qué se hizo

- `gui/listas.py` (nuevo): `Lista`, un `QComboBox` con títulos, tres columnas, separadores y acciones al pie.
- `rotulos.py` (nuevo, sin Qt): nombre corto de las combinaciones, nombres de los casos y números con coma.
- `gui/ventana.py`: *Piso*, *Caso* y *Combinación* usan `Lista`; *Enganches* se agrupa en *Puntos*, *Sobre elementos* y *Guías*; el nombre del calco pasa a título de grupo.
- `gui/edificio.py`: `filas_casos`, los casos con el valor del piso.
- `proyecto.py`: `Proyecto.rotulos_combinacion`.
- `gui/estilo.py` y `gui/ajustes.py`: `Tema.fila` (24 o 28 px) y *Preferencias › Interfaz › Densidad*.

## Cómo se verificó

- `tests/test_gui_listas.py` (nuevo): títulos que no se eligen, nombre interno intacto, acción al pie, ancho máximo, valores por piso, rótulos de combinaciones de la norma y propias, enganches completos y alto real de las filas en las dos densidades, con tres letras y tres tamaños (el CI, con otra letra, mostró que el relleno estimado las dejaba 1 px bajas; ahora el alto sale de `min-height`).
- Suite completa, `ruff` y `mypy`. No cambia ningún cálculo.

## Decisiones tomadas

- El texto de cada opción sigue siendo el nombre interno; el rótulo corto solo se dibuja. Así no cambian los resultados guardados, el `.nrv`, la memoria ni quien elige una combinación por su nombre.
- Si las losas de un piso no tienen todas la misma carga, *Caso* dice «según la losa» en lugar de un valor que no vale para todas.
- La envolvente no está en la lista todavía: llega con la tanda de resultados.
- Firma DCO: el 23/12/2026 a las 13:22 UTC, Jerónimo Bareiro autorizó por escrito, en la tarjeta del hilo, que el agente firme en su nombre las tandas 2 a 7 («Firmá esta y las cinco que faltan») (`AGENTS.md` §3.5). Se firmó como `Jerónimo Bareiro <345933350+bareirojero@users.noreply.github.com>`.

## Documentación actualizada

- `docs/diseno-interfaz.md` (§Listas, nuevo), `docs/interfaz.md` (P4 y registro), `docs/ESTADO.md`. README, sitio y hoja de ruta no cambian.

## Pendiente y problemas conocidos

- El árbol, las tablas y la etiqueta del visor siguen con el nombre largo de la combinación: pasan al corto con la tanda de resultados.
- Faltan cuatro tandas: barra única e íconos de elementos; Propiedades y tablas; resultados en planta y envolvente; pantalla de inicio.

## Para quien siga

- Una lista nueva usa `gui.listas.Lista`; para sumar un grupo, `titulo()` y después `agregar()`.
