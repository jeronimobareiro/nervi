# 2026-12-16-03 · Dimensionar el edificio desde el proyecto y la ventana (U7, paso 2)

- **Agente:** Claude (Opus 5.5), Claude Code
- **Pedido por:** Jerónimo Bareiro
- **Rama / PR / commit:** `claude/project-thread-n2du8k`
- **Fase de la hoja de ruta:** U7, etapa *Dimensionamiento* del edificio (camino crítico C5 → U7)

## Qué se pidió

Completar la etapa *Dimensionamiento* del edificio, dividida en pasos con un PR cada uno. Este es el paso 2: dimensionar vigas y columnas desde el proyecto y desde la ventana, con el motor de C5.

## Qué se hizo

- **Muestra visual** (paso 1) en `/mnt/project-files/nervi/gui/dimensionamiento-edificio/`, en los dos temas, con la ventana real y el motor real. La v1 (tabla de verificaciones siempre a la vista) quedó saturada; la v2, aprobada el 16/12/2026, deja la vista principal liviana y lleva lo que no cumple a una ventana emergente *Resolver no cumplimientos* con soluciones calculadas por el motor.
- `nervi.design.edificio.disenar` y `DisenoEdificio`: vigas (`disenar_vigas`) y columnas (`disenar_columnas`) del edificio en un solo resultado, con `elemento`, `estado`, `no_cumplen` y `pendientes`.
- `Proyecto.disenar_edificio()`: calcula si hace falta (con la envolvente de las combinaciones en la misma llamada a Rust) y dimensiona con la norma, el acero y los criterios del proyecto. Reusa el cálculo si está al día y ya tiene la envolvente de las combinaciones vigentes. `diseno_edificio_al_dia` vence con un cambio del edificio, de sus combinaciones o de los datos de diseño, y con deshacer. `calcular_edificio(envolvente=...)`; *Calcular* deja la envolvente una vez que el edificio se dimensionó.
- Ventana: botón **Dimensionar** (ícono `dimensionar`, solo ícono, principal) en la barra de la etapa, solo en un edificio; F6 (acción *Diseñar*, que en un edificio dimensiona). Pasa a la etapa, avisa en la barra de estado lo que hizo y el panel *Diseño del edificio* muestra el estado (sin dimensionar, al día con cuántos no cumplen y sin diseño, o desactualizado). Los errores siguen la tabla §3.1: los del cálculo como *Calcular*, los del diseño (norma sin diseño en Nervi) con `avisos.aviso` «No se pudo dimensionar».

## Cómo se verificó

- `tests/test_dimensionar_edificio.py` (8 pruebas): da lo mismo que `disenar_vigas` y `disenar_columnas` llamados a mano; estados y consultas; elementos que no cumplen; el cálculo con envolvente da los mismos desplazamientos y reacciones **bit a bit** que sin ella; se reusa el cálculo cuando está vigente; vence con cada cambio y con deshacer; avisos y datos de diseño guardados; un proyecto de barras no se dimensiona como edificio; advertencia de módulo experimental.
- `tests/test_gui_edificio.py`: Dimensionar (F6) en la ventana y el estado del panel; el botón no está en una estructura de barras.
- Suite completa de Python: 929 pruebas en verde; `ruff` y `mypy` en verde.
- Tiempos (`scripts/medir_modelo_calculo.py --vanos 6 --pisos 10 --resolver`, 1330 barras): resolver sin envolvente 0,104 s y con envolvente 0,118 s; diseño de 840 vigas 0,41 s y de 490 tramos de columna 1,59 s. No cambia ningún cálculo: solo se llaman juntos los de C5.

## Decisiones tomadas

- Aprobado por Jerónimo el 16/12/2026 con la muestra v2: excepción a la regla **P6** (la ventana *Resolver no cumplimientos* puede cambiar la sección o el material desde Dimensionamiento, en un solo Ctrl+Z) y aviso nuevo (**P9**): botón con el ícono `aviso` y la cantidad de no cumplimientos. Los dos quedaron en `docs/interfaz.md`.
- **Firma DCO:** Jerónimo Bareiro autorizó por escrito, en el hilo del proyecto el 16/12/2026 («firmalo por mi»), que el agente agregue su firma `Signed-off-by` a los commits de este trabajo, con su correo `noreply` de GitHub (AGENTS.md §3.5).
- El dimensionamiento no se guarda en el `.nrv`: se rehace con F6, como el diseño del pórtico. No cambia ningún módulo del formato.

## Documentación actualizada

- `docs/interfaz.md`: P6 con su excepción, fila nueva en §3.1 (no cumplimientos del edificio), registro de *Dimensionar* (hecho), *Resolver no cumplimientos* (aprobado) y su ventana emergente.
- `docs/ESTADO.md`: estado de U7.
- No hizo falta tocar README, sitio ni hoja de ruta: la etapa todavía no muestra el diseño por elemento (pasos 3 a 5).

## Pendiente y problemas conocidos

- Paso 3: tabla liviana por elemento y verificaciones con doble clic. Paso 4: planta, 3D, árbol y Propiedades con el estado. Paso 5: ventana *Resolver no cumplimientos*.
- Los muros todavía no se diseñan; las vigas apoyadas en un muro en todo su largo quedan sin diseño.
- Columnas de un edificio grande: el diseño de 2420 tramos tarda unos 16 s (en Rust, `columnas_tramos`); conviene medirlo antes de llevarlo a la interfaz con un botón que bloquea.
- El diseño según norma sigue siendo experimental, pendiente de revisión de un ingeniero estructural (C7).

## Para quien siga

- Leé la muestra v2 y su `LEEME.md` en `gui/dimensionamiento-edificio/` y `Proyecto.disenar_edificio`. El panel `Ventana.diseno_edificio` es hoy una etiqueta de estado: el paso 3 lo reemplaza por la tabla.
