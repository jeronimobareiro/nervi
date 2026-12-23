# 2026-12-23-11 · Cotas en la planta

- **Agente:** Claude (Opus 5.5)
- **Pedido por:** Jerónimo Bareiro
- **Rama / PR / commit:** `claude/project-thread-dk2ddp`
- **Fase de la hoja de ruta:** línea Interfaz, U9 (Idea 1) en parte: las cotas automáticas de M25; propuesta 9 de la revisión de usabilidad del 22/12/2026

## Qué se pidió

Mostrar en la planta del edificio las distancias entre ejes y los largos de las vigas, como en un plano, para leer y revisar el modelo sin hacer clic en cada elemento.

## Qué se hizo

- `gui/cotas.py` (nuevo): `familias_ejes` agrupa los ejes paralelos (seno del ángulo ≤ 1e-6) y los ordena sobre su normal, sin repetir los superpuestos; `pintar_cotas_ejes` dibuja la cadena de cotas parciales de cada familia, abajo para los ejes verticales y a la derecha para los horizontales, con trazo oblicuo a 45° en cada eje, líneas de extensión que pasan la burbuja y el valor sobre la línea, paralelo a ella; con tres ejes o más suma la cota total en una segunda línea. `pintar_luces` escribe `L = 6,00` debajo de cada viga, del lado opuesto a su nombre. Valores con coma decimal en la unidad del modelo (2 decimales en m, enteros en cm y mm).
- `gui/edificio.py`: `PlantaEdificio.ver_cotas` y `luces_vigas`, y una sola llamada nueva (`_cotas`) en `paintEvent`, después de las columnas. El encuadre automático deja 24 px más de margen cuando se ven las cotas.
- `gui/ventana.py`: *Ver › Cotas*, casilla con el ícono `cotas`, junto a *Paneles*; `Ventana.mostrar_cotas` guarda lo elegido en las preferencias. En la etapa Cálculo no se escriben las luces de las vigas.
- `gui/cotas.py`, `BotonCotas`: botón con el ícono `cotas` en el lienzo de la planta, abajo a la derecha sobre el cuadro de coordenadas y escala, con el estilo de los botones de zoom. Lo pidió Jerónimo al ver la muestra.
- `gui/etapas.py`: `LUCES_VIGAS`, las etapas en que se escriben las luces (todas menos Cálculo).
- `gui/ajustes.py`: interruptor *Cotas en la planta* en *Preferencias › Interfaz › Qué se ve*, encendido por defecto.
- `gui/iconos.py`: `cotas` pasa a en uso.

## Cómo se verificó

- `tests/test_gui_cotas.py` (nuevo): familias de ejes verticales, horizontales, dibujados al revés y oblicuos; ejes sueltos o superpuestos sin cota; formato de las medidas; menú, botón y preferencia sincronizados; luces fuera de Cálculo; la planta se pinta con y sin cotas.
- Suite completa de `pytest`, `ruff` y `mypy` en verde. No cambia ningún cálculo, así que no hay tiempos que comparar.
- Capturas reales en los dos temas, en Modelo y en Cálculo, sobre `main` con las tandas 3 a 7 de usabilidad aplicadas: `nervi/gui/cotas/` en los archivos del proyecto.

## Decisiones tomadas

- Se sigue la lámina 1 de usabilidad (aprobada el 22/12/2026): cotas abajo y a la derecha, y el alternar en *Ver* y en *Preferencias*. Al ver la muestra, Jerónimo pidió además un botón en el lienzo; va sobre la escala y no en la barra de la planta, que la tanda 4 de usabilidad deja con el ancho justo. Botón, menú y preferencia son el mismo ajuste. Se aparta en un punto: el valor de la cota vertical va girado, paralelo a su línea, como se escribe en los planos (P10); en la maqueta estaba horizontal.
- La cota total se agrega solo con tres ejes o más: con dos, sería igual a la parcial.
- Las luces son de eje a eje (`p1` a `p2` de la viga), el mismo *Largo* de la tabla y de Propiedades. En Cálculo no se escriben porque ahí van los diagramas sobre las vigas.
- El dibujo va en un módulo aparte para no chocar con las tandas de usabilidad que tocan `edificio.py`. Es dibujo de la interfaz, proporcional a la cantidad de ejes y vigas del piso que se ve; no recorre combinaciones ni hace cálculo numérico, por eso queda en Python.
- Una cota que no entra entre sus dos ejes con el zoom actual no escribe su valor (la línea sí se dibuja); lo mismo la luz de una viga corta.

## Documentación actualizada

- `docs/interfaz.md`: registro de *Cotas en la planta* como hecho y la medición rápida como pendiente de U9.
- `docs/iconos.md` y la lámina `docs/img/iconos-*.png`: `cotas` en uso.
- `docs/glosario.md`: *cota* y *luz de una viga*.
- `docs/ESTADO.md`: qué funciona y cuenta de íconos.
- No hizo falta tocar README, CONTRIBUTING, AGENTS ni el sitio: no cambia cómo se instala ni cómo se trabaja. La hoja de ruta no se toca sin el visto bueno de quien la mantiene: U9 queda en parte.

## Pendiente y problemas conocidos

- Resto de U9: cotas a mano (alineadas, angulares) y medición rápida (M25 y M26).
- En losas angostas, el texto de la losa ya se salía de su paño antes de este cambio y se pisa con los rótulos de las vigas verticales y sus luces.
- Las cotas no salen en la memoria ni en láminas (#95).

## Para quien siga

- La geometría está en `nervi.gui.cotas.familias_ejes`, sin Qt, por si las láminas (#95) o la memoria la quieren reutilizar.

## Firma

- Firma DCO: el 23/12/2026 a las 13:59 UTC, Jerónimo Bareiro autorizó por escrito en el hilo («Firmalo por mi») que el agente firme en su nombre los commits de este trabajo (`AGENTS.md` §3.5). Se firmó como `Jerónimo Bareiro <345933350+bareirojero@users.noreply.github.com>`.
