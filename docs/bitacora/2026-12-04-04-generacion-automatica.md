# 2026-12-04-04 · Idea 5, tanda 1: grilla de ejes, vigas y losas automáticas en el motor (M14, M15, M16)

- **Agente:** Claude (Claude Code, Opus 5.5)
- **Pedido por:** Jerónimo Bareiro
- **Rama / PR / commit:** `claude/project-thread-ukw9ty`
- **Fase de la hoja de ruta:** tarea U8 (Idea 5, *Modelo esencial*), primera tanda; Fase 7 (#73)

## Qué se pidió

"Hagamos la idea 5": las 14 herramientas del *Modelo esencial* de la bitácora de ideas, en tandas chicas. Esta primera tanda hace en el motor y la API de Python la generación automática: grilla de ejes en un paso (M14), vigas sobre los ejes entre columnas (M15) y losas en los paños cerrados (M16). La interfaz de estas herramientas espera la aprobación de la muestra visual.

## Qué se hizo

- **Rust** (`nervi_core::planta`): el grafo plano de `pano_en` pasa a una estructura propia (`Grafo`, con el recorrido de una cara y el polígono limpio), sin cambiar su resultado. Funciones nuevas: `panos` (todas las caras acotadas, cada una igual a la que da `pano_en` con un punto de adentro), `panos_libres` (las que no caen dentro de una losa que ya hay), `punto_interior`, `dentro` y `vigas_entre_columnas` (columnas sobre cada eje, ordenadas, una viga entre consecutivas salvo donde ya hay viga sobre ese eje, sin repetir entre ejes iguales). Puente PyO3 en `crates/nervi-py/src/enganche.rs`.
- **Python**: `nervi.enganche.panos`, `panos_libres` y `vigas_entre_columnas`; módulo nuevo `nervi.generacion` con `agregar_grilla`, `vigas_automaticas` y `losas_automaticas`, también como métodos de `ModeloFisico`. Cada función agrega todo o nada: si un elemento no es válido, quita lo agregado y el modelo queda igual. La grilla nombra los ejes como la herramienta *Eje* (verticales con letras, horizontales con números, salteando los nombres usados).
- `scripts/medir_generacion.py`: banco de tiempos de la generación y de la herramienta *Losa* con un clic, con `--guardar` y `--comparar` para la comparación cruzada de `pano_en`.

## Cómo se verificó

- `crates/nervi-core/tests/planta.rs`: 5 pruebas nuevas (paños de una planta con voladizo, L y triángulo, paños libres con losas que ya están, punto interior, vigas entre columnas con vigas existentes y ejes repetidos); las 6 de antes siguen igual.
- `tests/test_generacion.py` (9 pruebas): el edificio de referencia del #73 armado con grilla, vigas y losas automáticas tiene las mismas vigas y losas que el armado elemento por elemento (`tests/test_idealizacion.py`) y el mismo modelo de cálculo, con los mismos desplazamientos y reacciones (en m y en cm); no repite lo que ya hay; vigas solo donde faltan; losas con muros y con una losa existente; errores que no cambian el modelo.
- **Comparación cruzada de `pano_en`** contra `main` (`0675978`), 200 clics al azar en una planta de 20 × 20 vanos y 50 en una de 40 × 40: contornos **bit a bit iguales**. Tiempo por clic: 1,69 ms antes y 1,59 ms después (20 × 20); 11,9 ms antes y 11,4 ms después (40 × 40), es decir, igual.
- **Banco de tiempos** (`scripts/medir_generacion.py`, 40 × 40 vanos): grilla de 82 ejes en 1 ms, 3280 vigas automáticas en 60 a 90 ms y 1600 losas automáticas en 38 a 46 ms. La parte de Rust es 2,6 ms (vigas) y 13,6 ms (paños); el resto es la validación de cada elemento en `ModeloFisico`, que ya existía.

## Decisiones tomadas

- Las vigas automáticas toman las columnas que llegan al piso desde abajo y también las que salen de él hacia arriba, así la planta más baja (vigas de fundación) también se puede generar.
- Una viga nueva se saltea si su punto medio cae sobre una viga que ya está sobre la línea del mismo eje: así una viga a mano de punta a punta no se duplica en tramos.
- Las losas automáticas son exactamente los paños de la herramienta *Losa* con un clic (mismo grafo, mismo recorrido), para que las dos herramientas no den contornos distintos.
- La interfaz (barra de dibujo, panel de la herramienta y ventana emergente de la grilla) no entra en este aporte: primero la muestra visual (`/mnt/project-files/nervi/gui/modelo-esencial/` del proyecto), según la regla de diseño.

## Documentación actualizada

- `docs/ESTADO.md`: generación automática en *Qué funciona* y la Idea 5 en curso.
- `docs/hoja-de-ruta.md`: U8 empezada, con la tanda 1 hecha.
- `docs/glosario.md`: *paño* y *planta tipo* no cambian; se suma *generación automática*.
- No cambian el README, el sitio ni la guía de interfaz: todavía no hay nada nuevo en la ventana.

## Pendiente y problemas conocidos

- Interfaz de M14, M15 y M16 (tanda siguiente, después de aprobar la muestra).
- Tandas que siguen: control de calidad (M32 revisión de geometría y M33 fusionar nudos, en Rust), edición (M1 a M5), medición rápida (M26), plantas tipo vinculadas (M36, toca el `.nrv`) y reemplazar sección o material (M37). M30 (DXF de fondo) espera C13.
- Agregar muchos elementos tarda más en la validación de Python (`ModeloFisico._agregar` busca el id máximo cada vez) que en la geometría; si pesa en modelos grandes, se lleva a un agregado en bloque.

## Para quien siga

- Leé `python/nervi/generacion.py` y la muestra `nervi/gui/modelo-esencial/` (archivos del proyecto) con su LEEME. Los íconos nuevos propuestos están en `NUEVOS` de su `gen.py`: al aprobarse, pasan al catálogo `iconos.py`.
