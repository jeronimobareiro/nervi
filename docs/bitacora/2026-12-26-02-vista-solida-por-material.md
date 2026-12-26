# 2026-12-26-02 · Vista sólida del edificio por material, con la alámbrica como opción

- **Agente:** Claude (Opus 5.5)
- **Pedido por:** Jerónimo Bareiro
- **Rama / PR / commit:** `claude/project-thread-v9uqvf`
- **Fase de la hoja de ruta:** interfaz del edificio (#30, visor 3D; #73, planta del edificio)

## Qué se pidió

«¿Por qué se ve así el 3D y el 2D? Quiero que se vea el diseño de la estructura con los colores y los volúmenes de materiales». Con la muestra `gui/volumenes-material/` (su propio edificio, en los dos temas) pidió: «Haz que la vista propuesta sea la predeterminada y que sea una opción la vista alámbrica».

## Qué se hizo

- **3D** (`gui/escena3d.py`, `gui/vista3d.py`): `escena3d.piezas(mf)` devuelve, además de las cajas y las losas de `piezas_edificio`, el tipo de material, el espesor de cada pieza de losa, el elemento del que sale cada pieza y las aristas de cada losa entera. `vista3d._piezas_solidas` dibuja columnas, vigas y muros como prismas y las losas extruidas en su espesor (sin sus huecos), con luz y sombreado plano, en el color de su material; la pieza elegida en acento, en Dimensionamiento el color del estado y en Cálculo al 35 % para que se vean barras y diagramas. Las losas suben 1e-4 del tamaño del modelo solo en el dibujo, para que su cara no se mezcle con la de vigas y columnas.
- **Planta** (`gui/edificio.py`): la losa, la banda (viga de 1 m o más) y la viga en tonos del material sobre el fondo (`mezcla`), columnas y muros cortados llenos; rótulos cortos que solo se dibujan si entran: medidas de la viga (`30 × 30`, la banda con el rótulo adentro), nombre de la losa acortado y espesor y área si entran (en el tramo más ancho de adentro si la losa está recortada, `_lugar_rotulo`) y el del hueco acortado a su ancho. Con las cargas del caso, la losa vuelve al relleno tenue para que se lean las zonas tributarias.
- **Colores de material** (`gui/estilo.py`): `COLORES_MATERIAL` y `color_material`, iguales en los dos temas (P10).
- **Opción alámbrica**: botón `vista_alambrica` (ícono nuevo del catálogo) al final del grupo de zoom y encuadre de la planta y del 3D del edificio (`BotonesNavegacion.agregar_alambrica`), casilla *Ver › Vista alámbrica* y *Preferencias › Interfaz › Vista alámbrica del edificio* (`interfaz/alambrica`, apagada por defecto); `Ventana.mostrar_alambrica` los mantiene iguales. La vista alámbrica es la de antes, sin cambios.
- La ventana pasa al 3D el elemento elegido (`Vista3D.resaltar(barras, eleccion)`), porque en la vista sólida las barras quedan dentro de los volúmenes.

## Cómo se verificó

- `tests/test_vista_solida.py` (7 pruebas): material, espesor, elemento y aristas de cada pieza en el orden de `orden_piezas`; colores de material; `mezcla`; el rótulo de una losa en U cae adentro; vista sólida por defecto, *Ver › Vista alámbrica*, botón del lienzo y preferencias como un solo ajuste; el 3D sólido tiñe con el gris del hormigón mucho más que el alámbrico (render sin pantalla).
- Capturas de la app con el edificio del pedido (3 plantas, bandas, huecos de escalera y rampa) en los dos temas, planta y 3D, sólida y alámbrica.
- `ruff`, `mypy` y `pytest` completos en verde. No cambia ningún cálculo: nada en Rust ni en el motor.

## Decisiones tomadas

- Color por **tipo** de material (hormigón, acero) y no por material del proyecto: dos hormigones de distinta resistencia se ven igual, como en los planos. Un tipo que no esté en la tabla se dibuja como hormigón.
- En todas las etapas, como pidió Jerónimo («la vista propuesta sea la predeterminada»); en Cálculo las piezas quedan al 35 % para no tapar los diagramas.
- Columnas y muros en la planta siguen en `estructura` (lleno, convención del corte) en vez del gris del material, como en la muestra aprobada; el acero sí lleva su color.

- **Firma (DCO):** Jerónimo Bareiro autorizó por escrito en el hilo del proyecto, el 26/12/2026, que el agente agregue su `Signed-off-by` a los commits de este trabajo («firmalo por mi»). Se usó su correo `noreply` de GitHub.

## Documentación actualizada

- `docs/diseno-interfaz.md` (aspecto del 3D y vista del edificio), `docs/interfaz.md` (registro del botón), `docs/iconos.md` y láminas `docs/img/iconos-*.png` (ícono `vista_alambrica`), `docs/ESTADO.md` (visor 3D y conteo del catálogo, que estaba desactualizado: 193 íconos, 130 en uso). README y sitio no cambian: no describen el aspecto de la planta ni del 3D.

## Pendiente y problemas conocidos

- Las luces de las vigas (cotas, `L = 6,20`) de las bandas caen dentro de las losas vecinas y a veces se cruzan con el rótulo de la losa; las luces no se tocaron.
- Las piezas de una losa con huecos se pintan con sus caras internas; al 35 % (Cálculo) puede verse alguna arista interna tenue.
- Faltan colores para otros materiales (mampostería, madera) cuando el modelo físico los tenga.

## Para quien siga

- Los colores viven en `estilo.COLORES_MATERIAL`; el dibujo sólido del 3D en `vista3d._piezas_solidas` y el de la planta en `PlantaEdificio._losas`, `_vigas` y `_muros` (atributo `vista_solida`).
