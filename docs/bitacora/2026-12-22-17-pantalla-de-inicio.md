# 2026-12-22-17 · Pantalla de inicio

- **Agente:** Claude (Opus 5.6)
- **Pedido por:** Jerónimo Bareiro
- **Rama / PR / commit:** `claude/project-thread-cvdtix`
- **Fase de la hoja de ruta:** línea Interfaz; última de las siete tandas de la revisión de usabilidad del 22/12/2026

## Qué se pidió

La propuesta K de la maqueta aprobada: una pantalla de inicio siempre superpuesta al abrir, con la interfaz desenfocada y quieta detrás, un fondo que se mueve y la salida «La N vuelve a su lugar». También, los íconos de columna, viga y losa de la propuesta M. Antes de incorporarla había que medir cuánto consume el fondo.

## Qué se hizo

- `gui/fondo_inicio.py` (nuevo): el fondo. Lo quieto (interfaz desenfocada, velo, sombra y vidrio) se dibuja una vez; por cuadro solo se superponen el patrón, trasladado, y tres luces.
- `gui/inicio.py` (nuevo): `PantallaInicio`, con la tarjeta, el control del movimiento y la salida.
- `ejemplos.py` (nuevo): el edificio de ejemplo de 4 pisos, que hasta ahora no venía con el programa.
- `formato.tipo_de_archivo`: tipo de un `.nrv` leyendo solo su manifiesto, para el ícono de los recientes.
- `gui/ventana.py`: *Archivo › Nuevo proyecto* (Ctrl+N) abre la pantalla de inicio y reemplaza a *Nuevo edificio* y *Nueva estructura de barras*. `gui/app.py`: sin archivo, Nervi abre con ella. `gui/marco.py`: su franja superior hace de barra de título mientras se ve.
- `gui/ajustes.py`: se quita la preferencia *Al abrir Nervi*, que ya no tiene efecto, y con ella el apartado *General*, que quedaba vacío.
- `gui/iconos.py`: dibujos nuevos de columna, viga y losa (propuesta M), aprobados por Jerónimo el 23/12/2026 con una muestra en los dos temas. Van en el árbol y en la barra de dibujo.

## Cómo se verificó

- `tests/test_gui_inicio.py` (nuevo): crear los dos tipos con normas y unidades, recientes, ejemplos, DXF, volver, cambios sin guardar, atajos, Tab, ciclo cerrado del fondo, movimiento reducido, reloj apagado al cerrar, ventana chica, tema y visor 3D.
- Suite completa de Python, `ruff` y `mypy`.

### Consumo del fondo (6 s, sin GPU, parte de un núcleo)

| Ventana | Por cuadro | Cuadros por segundo | Consumo |
|---|---|---|---|
| 1440 × 900 | 5,9 ms | 14,8 | 13 % |
| 1920 × 1040 | 7,6 ms | 13,0 | 15 % |
| 1440 × 900, pantalla al 200 % | 14,4 ms | 8,0 | 19 % |
| Detenido | | 0 | 0,5 % |

Armar el fondo tarda entre 0,1 y 0,3 s, una vez.

## Decisiones tomadas

- El movimiento es lento (9 px por segundo): la cantidad de cuadros se adapta al equipo en vez de fijarse en 60. Con 60 el consumo sería de cuatro a siete veces mayor sin que se note.
- *Volver al proyecto*, que la maqueta no tenía: sin él, Ctrl+N por error obligaba a empezar o abrir otro proyecto.
- Los botones de minimizar, maximizar y cerrar quedan a la vista: la maqueta los tapaba y no se podía cerrar Nervi.
- Con un archivo en la línea de comandos (doble clic en un `.nrv`) se abre directo, sin la pantalla.
- Los botones van sin puntos suspensivos, como los menús.
- Si la vista que queda es la 3D, que es una ventana nativa, la salida es inmediata: la animación quedaría tapada.
- Firma DCO: el 23/12/2026 a las 13:22 UTC, Jerónimo Bareiro autorizó por escrito, en la tarjeta del hilo, que el agente firme en su nombre las tandas 2 a 7 («Firmá esta y las cinco que faltan») (`AGENTS.md` §3.5). Se firmó como `Jerónimo Bareiro <345933350+bareirojero@users.noreply.github.com>`.

## Documentación actualizada

- `docs/interfaz.md`, `docs/diseno-interfaz.md`, `docs/iconos.md` y su lámina, `docs/ESTADO.md`. README, sitio y hoja de ruta no cambian.

## Pendiente y problemas conocidos

- Falta verla en un Windows y un Linux reales: acá se probó sin pantalla. En especial, el arrastre de la ventana desde la franja y la detección de «reducir animaciones».
- La tarjeta se repinta uno de cada cuatro cuadros: detrás de ella solo pasan las luces, muy difusas.

## Para quien siga

- La pantalla no crea ni abre proyectos: avisa con señales y la ventana llama a `Ventana._entrar` cuando ya tiene el suyo.
- Un ejemplo nuevo se suma en `inicio.EJEMPLOS` y `Ventana.abrir_ejemplo`.
