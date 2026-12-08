# 2026-12-08-02 · Idea 6, parte hormigón: columnas de varios tramos y ventana Columna

- **Agente:** Claude (Claude Code, Opus 5.5)
- **Pedido por:** Jerónimo Bareiro
- **Rama / PR / commit:** `claude/project-thread-aozl7h`
- **Fase de la hoja de ruta:** tarea U4 (Idea 6, parte hormigón), entrada del dimensionamiento de columnas del edificio (C5, #24)

## Qué se pidió

Hacer la Idea 6 de la bitácora de ideas. Hoy solo es viable la parte de hormigón (U4): columna de varios tramos con sección por planta, vínculo en la base, pandeo y recubrimiento, en el modelo físico, en el `.nrv` y en la ventana de la maqueta aprobada (`nervi/gui/columnas/` en los archivos del proyecto). Acero, madera y mixta dependen del motor (C9, C16) y quedan fuera.

## Qué se hizo

- **Formato** (`fisico` 4, `nervi.formato.fisico`): las columnas suman tres claves opcionales. `tramos` (`[{"piso", "seccion"}]`) cambia la sección desde un piso hacia arriba; el piso tiene que estar entre `desde` y `hasta` sin incluirlos y no se repite. `pandeo` (`[kx, ky]`, > 0) es el factor de longitud efectiva de ACI 318-19 §6.6.4.4.3, y `recubrimiento` (mm, > 0) el recubrimiento libre hasta el estribo. Migración 3 → 4 sin cambios (`fisico_3_a_4`). `secciones_por_tramo` da los tramos de sección constante y une los iguales.
- **API** (`nervi.fisico.ModeloFisico`): `agregar_columna(..., tramos=, pandeo=, recubrimiento=)`, `tramos_columna(id)` y `seccion_columna(id, piso)` (la del tramo que llega al piso).
  - `en_piso` ahora incluye las columnas y los muros que atraviesan el piso, no solo los que terminan en él. Así una columna de varios pisos se ve en la planta de cada piso que cruza.
  - No se quita una sección o un piso que use un tramo.
  - `quitar_piso` borra el cambio de sección de ese piso.
  - `copiar_piso` copia la columna con la sección que se ve.
- **Modelo de cálculo** (`nervi.idealizacion.generar`): cada columna pasa a Rust como una fila por tramo de sección constante. Cada barra lleva la sección y el peso de su tramo, y sus abscisas se miden desde el pie de la columna. La viga llega a la cara del tramo más ancho de los que se encuentran en el nudo. Las articulaciones quedan en los extremos de la columna, y el vínculo con la fundación sale de la columna. No hizo falta tocar Rust.
- **Interfaz**:
  - Ventana emergente **Columna** (`nervi.gui.columna`: `DatosColumna` sin Qt, `DialogoColumna` y `Alzado`), en la etapa Modelo (`etapas.EMERGENTES`). Se abre con doble clic sobre una columna de la planta o con *Columna completa…* de Propiedades.
  - Contenido: plantas, ángulo, vínculo en la base (con resortes), pandeo, recubrimiento y hormigón (en gris los del proyecto), sección por tramo rectangular o circular, *Igual en todos*, alzado y mini planta, *Copiar de…* y un solo Ctrl+Z.
  - Propiedades muestra los tramos, el pandeo y el recubrimiento.
  - La planta, el árbol, la elección con rectángulo y la vista 3D del edificio usan la sección de cada tramo.
- **Íconos**: nuevos `apoyo_articulado`, `seccion_rectangular` y `seccion_circular`, de la maqueta. `empotramiento`, `resorte` y `copiar` pasan a estar en uso. La lámina se regeneró.
- **Archivo de referencia** `tests/datos/nrv/fisico-v4.nrv`, con su `.esperado.json`.

## Cómo se verificó

- **Exactitud**: el modelo generado y los resultados (`D`, `L` y las combinaciones de ASCE 7-16: desplazamientos, reacciones, nudos y orígenes de cada barra) son idénticos bit a bit antes y después del cambio. Se comprobó en el banco de 4 × 4 vanos y 3 pisos y en los edificios de `fisico-v1`, `v2`, `v3` y `edificio-v1` (comparación con `numpy.array_equal`).
- **Verificación cruzada** (`tests/test_columnas_tramos.py`): una columna de Planta baja a Piso 3 sin cambios de sección da el mismo modelo que tres columnas apiladas en el mismo lugar. Los desplazamientos de cada nudo coinciden a 1e-15 y las reacciones a 1e-12.
- Las mismas pruebas cubren el peso de cada tramo con el equilibrio vertical exacto, las áreas por tramo, las abscisas desde el pie, el brazo hasta la cara del tramo más ancho y la articulación en la cabeza, solo en el último tramo. También la validación con la ruta del error, la ida y vuelta, `tramos_columna` y `seccion_columna`, quitar sección o piso y copiar planta (24 pruebas).
- `tests/test_gui_columna.py` (9 pruebas):
  - una columna de tres plantas con dos secciones, articulada y con pandeo y recubrimiento, y un Ctrl+Z que la deshace entera junto con la sección nueva;
  - *Cancelar*, elástica con resortes y un dato inválido que deshabilita *Aceptar*;
  - el vínculo deshabilitado fuera de la base, *Igual en todos* con sección circular y *Copiar de…*;
  - el doble clic que abre la ventana solo en Modelo, Propiedades con los tramos y el botón, y `DatosColumna` sin Qt.
- `tests/test_formato_compatibilidad.py`: referencia `fisico-v4` y migración de `fisico-v3` sin cambios.
- `pytest` completo: 796 pruebas en verde, más `ruff check` y `ruff format --check`. No hay cambios en Rust, así que `cargo` no se volvió a correr.
- **Banco de tiempos** (`scripts/medir_modelo_calculo.py`, edificio de 10 × 10 vanos y 20 pisos: 2420 columnas, 4400 vigas y 2000 losas). `generar` tardó 0,139 y 0,145 s (mejor de 5) antes del cambio y 0,123 y 0,135 s después. Es la misma cifra, dentro del ruido.
- Capturas de la ventana real en los dos temas: `docs/img/columna.png` (claro) y, en los archivos del proyecto, `nervi/gui/columnas/implementada-claro.png` y `-oscuro.png`.

## Decisiones tomadas

- La maqueta de la ventana ya estaba aprobada en la guía de interfaz (zona 10, «aprobado en maqueta (U4)»), así que se implementó sin una muestra nueva. Se dejaron fuera, para no forzarlas sin motor que las use: anclaje al eje, alinear tramos, empotramiento en cabeza y pie, rigidez axil, desnivel y altura de apoyo, vínculo *Ninguno*, sección libre y otros materiales.
- `tramos` guarda solo los cambios de sección, no una sección por piso. Así una columna sin cambios queda igual que en la versión 3 y el archivo no repite datos.
- El modelo de cálculo parte la columna solo donde cambia la sección. Partir en cada piso agregaría nudos y cambiaría el redondeo de modelos que ya existen.
- Las medidas de la sección van en cm en la ventana, como en la maqueta y en el nombre de las secciones. El recubrimiento va en mm, como en Configuración del proyecto.
- `en_piso` incluye ahora lo que atraviesa el piso, y eso también vale para los muros de varios pisos. Antes un muro de Planta baja a Piso 3 se veía solo en la planta del Piso 3; ahora se ve en las tres. Con columnas y muros de un piso, que son los que dibuja la herramienta, no cambia nada.
- No se agregó ningún mecanismo de aviso nuevo: el dato inválido usa el aviso en línea con *Aceptar* deshabilitado, como la ventana *Grilla de ejes*.

## Documentación actualizada

- `docs/formato-nrv.md` (`fisico` 4, §4f con *Columnas de varios tramos* y tabla de versiones), `tests/datos/nrv/README.md`, `docs/ESTADO.md`, `docs/hoja-de-ruta.md` (U4), `docs/interfaz.md` (zona 10), `docs/diseno-interfaz.md` (*Ventana Columna*, con captura), `docs/iconos.md` y la lámina, `docs/glosario.md` (pandeo `k`, tramo de columna) y `README.md` con sus traducciones. El sitio no describe el modelo físico en ese detalle, así que no hizo falta cambiarlo. `AGENTS.md` y `CONTRIBUTING.md` no cambian porque no hay reglas nuevas.

## Pendiente y problemas conocidos

- El dimensionamiento del edificio (C5) todavía no lee `pandeo` ni `recubrimiento`. Cuando llegue, los toma de acá, y sin ellos usa sus valores por defecto.
- Partes de la maqueta que faltan: las listadas en *Decisiones*.
- La ventana no se probó en Windows real.
- Firma DCO: Jerónimo autorizó por escrito en el hilo del proyecto, el 08/12/2026, que se agregara su firma a este PR («Dale, firmalo»); se usó su correo `noreply` de GitHub.
- Un módulo de diseño necesita la revisión de un ingeniero estructural. Esto no es diseño, pero los coeficientes de pandeo se van a usar en el de columnas.

## Para quien siga

- C5 (columnas biaxiales por tramo): `ModeloCalculo.origenes` ya dice de qué columna y de qué abscisas sale cada barra, `tramos_columna` da la sección de cada parte, y `pandeo` y `recubrimiento` están en la columna.
- Para sumar acero (U12), el selector de sección por material entra en la caja *Tramo elegido* de `gui/columna.py`, con el botón *Otro material o perfil…* de la maqueta.
