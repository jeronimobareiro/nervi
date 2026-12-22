# 2026-12-22-05 · δs de los pisos desplazables en las columnas del edificio (cierre de C5)

- **Agente:** Claude (Claude Code, Opus 5.6)
- **Pedido por:** Jerónimo Bareiro
- **Rama / PR / commit:** `claude/project-thread-6r1vf5`
- **Fase de la hoja de ruta:** tarea C5 (issues #22 y #24)

## Qué se pidió

Al terminar C6, retomar y cerrar C5: faltaba que el dimensionamiento de las columnas del edificio tuviera en cuenta los pisos desplazables (`δs`).

## Qué se hizo

- `disenar_columnas` calcula el índice de estabilidad `Q` de cada piso, en cada combinación y dirección, con las inercias reducidas de §6.6.3.1.1, y se lo da a cada tramo de columna.
- `aci318.columna.solicitaciones_columna` acepta `estabilidad` y `laterales`: si `Q > 0.05` y la columna es esbelta, usa `Mns + δs·Ms` y después magnifica a lo largo de la barra. `MagnificacionEje` suma `q` y `delta_s`.
- Cada tramo en un piso desplazable con cargas laterales lleva la verificación *Estabilidad del piso*. Si `δs` pasa de 1,5, no cumple y el mensaje dice qué agrandar, también cuando ninguna armadura alcanza.
- `Modelo3D.estabilidad` acepta `factores_inercia` (uno por barra) y ya no cuenta como piso un diafragma en la base.

## Cómo se verificó

- `tests/test_columnas_edificio.py`:
  - los momentos de extremo contra `Mns + δs·Ms` armados a mano desde los casos, en cada tramo, eje y combinación de un edificio con viento;
  - `Q` contra `Modelo3D.estabilidad`, y su relación con la rigidez;
  - un piso demasiado flexible, una columna girada y un edificio sin diafragma.
- **En los pisos no desplazables no cambia nada:** cada tramo sigue dando bit a bit lo mismo que `aci318.disenar_columna` barra por barra.
- Batería completa: 1008 pruebas pasaron y falló una nueva, por una condición mal escrita en la propia prueba. Corregida, se volvió a correr ese archivo: 10 de 10.
- **Tiempo** (edificio de 20 pisos, 2 420 tramos, 4 núcleos, una corrida): de 13,5 s a 16,0 s. Con el perfilador, el índice `Q` lleva 0,3 s y la magnificación 0,8 s más que antes; el resto es la búsqueda de armadura en Rust, con momentos mayores y más tramos sin solución.
- En ese edificio cumplen 1 571 tramos en vez de 1 715. No tiene viento: el cambio viene del límite de esbeltez, que en un piso desplazable es 22.

## Decisiones tomadas

- **Muros con 0,35 de la inercia bruta** (fisurados), del lado seguro. Los factores se cotejaron con material público, no con la norma.
- **Una columna girada toma el mayor `Q` de las dos direcciones**, del lado seguro.
- **`Ms` son los momentos de los casos de viento y empuje.** El desplazamiento lateral que causan las cargas verticales en un edificio asimétrico no se separa.
- **El límite `δs ≤ 1,5`** viene de C6 y sigue sin cotejar con la norma.
- **Firma DCO:** Jerónimo Bareiro autorizó por escrito, en el hilo del proyecto el 22/12/2026 (eligió «Firmá el PR 178»), que el agente agregue su firma `Signed-off-by` al commit de este PR, con su correo `noreply` de GitHub (AGENTS.md §3.5).

## Documentación actualizada

- `docs/ESTADO.md`, `docs/hoja-de-ruta.md` (C5 y C6) y `docs/convenciones.md`.
- README, `CONTRIBUTING.md`, `AGENTS.md` y el contrato de datos no cambian. *Próximos pasos sugeridos* de `ESTADO.md` la cambia quien mantiene el proyecto.

## Pendiente y problemas conocidos

- **Las vigas de un piso desplazable todavía no llevan los momentos magnificados de las columnas** (§6.6.4.6.3): hoy se diseñan con los de primer orden, del lado inseguro (#177).
- Estribos de columnas, `k > 1` calculado por el programa y revisión de un ingeniero estructural (C7).

## Para quien siga

- Los momentos de viga salen de la envolvente en Rust: para llevar `δs` hay que separar ahí los casos laterales.
