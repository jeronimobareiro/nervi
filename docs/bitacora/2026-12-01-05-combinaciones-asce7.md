# 2026-12-01-05 · Combinaciones del edificio con la norma de cargas (ASCE 7-16)

- **Agente:** Claude (Claude Code)
- **Pedido por:** Jerónimo Bareiro
- **Rama / PR / commit:** `claude/project-thread-y7ab9e`
- **Fase de la hoja de ruta:** C2 (#20), tercero de los tres aportes de la capa de normas

## Qué se pidió

Que el modelo físico arme sus combinaciones con la norma de cargas del proyecto y que esa norma, ASCE 7-16, cite sus propios artículos en vez de los de ACI 318-19 §5.3.1 (decisión aceptada por Jerónimo Bareiro en el hilo del proyecto el 01/12/2026).

## Qué se hizo

- `design/normas/asce7_16.py` (nuevo): combinaciones de resistencia de ASCE/SEI 7-16 §2.3.1 (1) a (5) y §2.3.6 (6) y (7), con su cita. Comparte el generador con `aci318_19.py` (`combinaciones_con`, que recibe la tabla de artículos): los factores y el orden son los mismos y solo cambian el nombre y la referencia.
- `nervi/normas.py`: ASCE 7-16 apunta a su módulo; pierde el alias `aci318-19`, que vuelve a ser el nombre del módulo de ACI 318-19 en `design.generar` (como antes de la capa de normas, compatible).
- `idealizacion.combinaciones(norma)` reemplaza la constante fija `COMBINACIONES` (que queda por compatibilidad, generada con la norma por defecto). `Proyecto.combinaciones_edificio()` usa la norma de cargas activa del proyecto; el cálculo del edificio, la lista de resultados, las tablas de *Cargas* (con la norma como detalle) y *Cálculo* la leen.
- Los nombres de las combinaciones del edificio pasan de `1.4D` y `1.2D+1.6L` a `2.3.1(1): 1.4·D` y `2.3.1(2): 1.2·D + 1.6·L`, con el mismo formato que las del diseño. Los factores no cambian.

## Cómo se verificó

- `tests/test_normas.py`: ASCE 7-16 y `aci318-19` dan los mismos factores, estados y orden con casos D, L, Lr, W y E, y ASCE cita §2.3; el proyecto arma las del edificio con su norma de cargas.
- Pruebas del edificio actualizadas a los nombres nuevos (`test_proyecto.py`, `test_idealizacion.py`, `test_gui_edificio.py`): los desplazamientos siguen coincidiendo con el modelo resuelto directamente (`rtol=1e-12`).
- `pytest` completo con la interfaz, doctests y `ruff` en verde.
- Banco de tiempos: no aplica. No toca el motor ni el cálculo; los factores son los mismos números y las combinaciones se resuelven igual.

## Decisiones tomadas

- El nombre de la combinación lleva el artículo, igual que en el diseño, para que el desplegable diga de dónde sale cada una.
- `design.generar(norma="aci318-19")` sigue disponible para no romper código existente; la norma registrada en la familia cargas es ASCE 7-16.

- **Firma DCO:** con la autorización escrita de Jerónimo Bareiro para este trabajo (hilo del proyecto, 01/12/2026, "Firmalo por mi", anotada en la entrada 2026-12-01-03), el agente agrega su `Signed-off-by` con su nombre y su correo `noreply` de GitHub.

## Documentación actualizada

- `docs/normas.md`, `docs/convenciones.md`, `docs/diseno-interfaz.md`, `docs/ESTADO.md` y `README.md`.
- CONTRIBUTING, AGENTS y la hoja de ruta no cambian.

## Pendiente y problemas conocidos

- El edificio solo tiene casos `D` y `L`: faltan techo, viento y sismo (con el espectro de ASCE 7, C11).
- Implementar ACI 318-25 (C7).

## Para quien siga

- `docs/normas.md` §Dónde vive cada parte.
