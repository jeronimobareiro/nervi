# 2026-12-22-09 · My, Vz y pórticos del edificio en la etapa Cálculo

- **Agente:** Claude (Opus 5.5)
- **Pedido por:** Jerónimo Bareiro
- **Rama / PR / commit:** `claude/project-thread-hbbi3i`
- **Fase de la hoja de ruta:** U6 (hito 0.0.1, punto 3), issue #30 y #74

## Qué se pidió

Mostrar en la etapa Cálculo los esfuerzos del segundo plano local de cada barra del edificio (`My` y `Vz`) y, si entraba, las vistas *Frente* y *Lateral* de un pórtico. Muestra visual aprobada el 22/12/2026 (`/mnt/project-files/nervi/gui/my-vz-porticos/`).

## Qué se hizo

- `gui/escena3d.py`: `diagrama_edificio` dibuja en el plano local elegido (`PLANOS`: *x-y* con `Mz` y `Vy`, *x-z* con `My` y `Vz`; `ESFUERZO_PLANO`), o con la normal de un pórtico, la flexión en el plano del pórtico (`_direcciones`): en cada barra se proyecta el vector `My·y + Mz·z` sobre el eje local más cercano a la normal y se dibuja del lado traccionado, así que en barras alineadas da exactamente `Mz` o `My` con su signo. `ejes_portico`, `acimut_portico` y `portico` dejan en la escena solo las barras con los dos extremos en el plano vertical de un eje, con sus nudos, apoyos, brazos y piezas; `Escena.visibles` y la deformada respetan el filtro. Los rótulos en *x-z* van en columnas y muros, y en un pórtico en vigas y columnas (`ROTULOS_EN`).
- `gui/vista3d.py`: `Vista3D.plano`, `elegir_plano`, `eje` y `elegir_eje` (la cámara va de frente al pórtico); la etiqueta del diagrama dice el esfuerzo («Momento My») o el pórtico («Pórtico 1 · Momento»).
- `gui/ventana.py`: en la barra de Cálculo de un edificio, el grupo *Plano local* (dos botones con ícono) y el desplegable *Pórtico* (*Todo el edificio* o un pórtico por eje, con ícono). Con un pórtico elegido el plano local se deshabilita.
- `gui/resultados_edificio.py`: en *Por elemento › Columnas* y *Muros*, y en Propiedades, el `|V| máx` resultante se separa en `|Vy| máx` y `|Vz| máx`.
- Ventana chica (error E1): el desplegable *Pórtico* es angosto (90 px, como el caso de la planta de U5) y la combinación se angosta en la ventana compacta. Al cambiar de etapa se activan ya los layouts de la barra contextual, porque los controles que la etapa oculta dejaban su ancho mínimo viejo hasta la próxima vuelta del bucle de eventos.
- `gui/iconos.py`: íconos nuevos `plano_xy` y `plano_xz`; lámina regenerada.

## Cómo se verificó

- `tests/test_vista3d.py`: `test_diagramas_del_edificio_en_el_plano_x_z` (My y Vz sobre `z` local con la escala y el signo del motor), `test_portico_de_un_eje_con_la_flexion_en_su_plano` (solo las barras del eje, desvío dentro del plano del pórtico, igual a `Mz` o `My` de cada barra, acimut de frente y lateral, deformada filtrada) y el recorrido en la ventana dentro de `test_edificio_en_3d_con_mostrar_y_resultados`.
- Suite completa, `ruff` y `mypy` en verde. No cambia ningún cálculo: los diagramas son las estaciones del motor sin interpolar, por eso no hace falta el banco de tiempos.

## Decisiones tomadas

- El pórtico se muestra en el mismo visor 3D (visor único), con la cámara de frente, en vez de una vista 2D aparte.
- En un pórtico, el momento de cada barra se toma del eje local más cercano a la normal del plano, para que las columnas giradas también se lean y los valores coincidan con la tabla.

## Documentación actualizada

- `docs/ESTADO.md` (visor 3D y cantidad de íconos: 191, 120 en uso), `docs/interfaz.md` (zona 2 y zona 6 en Cálculo), `docs/diseno-interfaz.md` (columnas de *Por elemento*), `docs/iconos.md` y su lámina, `docs/hoja-de-ruta.md` (U6 en curso). README y sitio no cambian: no dicen nada de los planos locales.

- Firma DCO: el 22/12/2026 a las 19:42 UTC, Jerónimo Bareiro autorizó por escrito en el hilo («firmalo por mí») que el agente firme en su nombre los commits de este trabajo (`AGENTS.md` §3.5). Se firmó como `Jerónimo Bareiro <345933350+bareirojero@users.noreply.github.com>`.

## Pendiente y problemas conocidos

- Del resto de U6 falta el modal del edificio y mostrar un `nervi.Modelo3D` armado a mano.
- *Próximos pasos sugeridos* de `docs/ESTADO.md` sigue nombrando *Frente*, *Lateral* y `My`/`Vz`: no se tocó porque esa sección es de quien mantiene el proyecto.

## Para quien siga

- Las vistas de pórtico son la base para cotas en alzado (#73) y para la memoria del edificio: `escena3d.portico` sirve igual para capturar sin pantalla.
