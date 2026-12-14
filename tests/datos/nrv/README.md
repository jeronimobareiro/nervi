# Archivos de referencia del formato `.nrv`

Estos archivos garantizan que un proyecto guardado con una versión vieja de Nervi se siga abriendo y dé los mismos resultados (`docs/formato-nrv.md` §6.3). Los usa `tests/test_formato_compatibilidad.py`.

**No se borran, no se regeneran y no se editan.** Si una prueba falla, el error está en el cambio nuevo.

| Archivo | Qué es |
|---|---|
| `modelo-v1.nrv` | Módulo `modelo` versión 1: pórtico plano de 5 nudos y 4 barras con todos los tipos de carga de la versión 1, resorte, asentamiento, articulación y dos combinaciones. Guardado el 2026-11-12. |
| `modelo-v1-sin-modulos.nrv` | El mismo proyecto con el manifiesto que escribía Nervi antes de que existiera `modulos` (GUI del 2026-11-10 al 2026-11-12). |
| `modelo-v1.esperado.json` | Desplazamientos, reacciones y fuerzas de extremo de cada caso, calculados con el motor del 2026-11-12. |
| `diseno-v1.nrv` | Módulo `diseno` versión 1 junto con `modelo` 1: el pórtico de ejemplo de la interfaz con H-21, estribos Ø8, B1 marcada como columna, B2 con sección propia de 250 × 550 mm y B3 sin diseñar. Guardado el 2026-11-17. |
| `diseno-v1.esperado.json` | Resultados de cada caso (motor del 2026-11-17) y, en `diseno`, el tipo y la sección de cada barra y los materiales que se tienen que leer. |
| `dinamica-v1.nrv` | Módulo `dinamica` versión 1 junto con `modelo` 1: el pórtico de ejemplo de la interfaz con masa desde D + 0,25 L, 4 modos y dos espectros (`Sismo X` en X con CQC y `Vertical` en Y con SRSS y 2 % de amortiguamiento). Guardado el 2026-11-19. |
| `dinamica-v1.esperado.json` | Resultados de cada caso y, en `dinamica`, los datos que se tienen que leer, los periodos, la masa total y efectiva y el cortante basal de cada espectro (motor del 2026-11-19). |
| `diseno-v2.nrv` | Módulo `diseno` versión 2 junto con `modelo` 1: el pórtico de ejemplo de la interfaz con H-25, estribos Ø8, B1 como columna de 350 × 350 mm con la búsqueda de armadura limitada a Ø16 (`diametros_columna`), B2 viga de 250 × 550 mm y B3 sin diseñar. Guardado el 2026-11-24. |
| `diseno-v2.esperado.json` | Resultados de cada caso (motor del 2026-11-24) y, en `diseno`, los datos que se tienen que leer y la armadura de B1 (8 barras Ø16; con todos los diámetros saldría 4Ø20). |
| `diseno-v3.nrv` | Módulo `diseno` versión 3 junto con `modelo` 1: el mismo proyecto que `diseno-v2.nrv` guardado con `normas` (ASCE 7-16, ACI 318-19 y AISC 360-22) en lugar de `norma`. Guardado el 2026-12-01. |
| `diseno-v3.esperado.json` | Lo mismo que `diseno-v2.esperado.json` más, en `diseno.normas`, las normas que se tienen que leer. |
| `proyecto-v1.nrv` | Módulo `proyecto` versión 1 junto con `modelo` 1: el pórtico de ejemplo de la interfaz con los seis datos de la carátula cargados. Guardado el 2026-11-24. |
| `proyecto-v1.esperado.json` | Resultados de cada caso y, en `proyecto`, el contenido de `proyecto.json` que se tiene que leer. |
| `historial-v1.nrv` | Módulo `historial` versión 1 junto con `modelo` 1: el pórtico de ejemplo de la interfaz con dos propuestas aplicadas (`ia: Claude` cambia la sección de B2; `importador: planilla` agrega viento en N3) y la segunda deshecha. Guardado el 2026-11-24. |
| `historial-v1.esperado.json` | Resultados de cada caso (motor del 2026-11-24) y, en `historial`, los tres cambios que se tienen que leer. |
| `historial-v2.nrv` | Módulo `historial` versión 2 junto con `modelo` 1 y `fisico` 4: un edificio de una planta (grilla A-B / 1-2, cuatro columnas C1 a C4 de 30 x 30, cuatro vigas y una losa) armado por un agente de IA con `nervi-mcp --editar` (`ia: Claude`): el edificio, el cambio de las vigas a 20 x 55 y unas combinaciones propias que después deshizo. Guardado el 2026-12-14. |
| `historial-v2.esperado.json` | En `historial`, los cuatro cambios que se tienen que leer (partes `fisico` y `edificio`, nuevas en la versión 2) y, en `fisico`, el contenido de `fisico.json`. |
| `fisico-v1.nrv` | Módulo `fisico` versión 1 junto con `modelo` 1: el pórtico de ejemplo de la interfaz y, como modelo físico, el edificio de `examples/edificio_fisico.py` (4 niveles, 5 ejes, H-25, 18 columnas de 40 x 40, 21 vigas de 25 x 50, 6 losas macizas de 12 cm y un muro de 20 cm). Guardado el 2026-11-25. |
| `fisico-v1.esperado.json` | Resultados de cada caso (motor del 2026-11-25) y, en `fisico`, el contenido de `fisico.json` que se tiene que leer. |
| `fisico-v2.nrv` | Módulo `fisico` versión 2 junto con `modelo` 1: el edificio de `examples/edificio_fisico.py` con cargas por planta (1,5 kN/m² de permanente en los tres pisos, 2 kN/m² de sobrecarga en los pisos 1 y 2 y 1 kN/m² en la azotea) y la primera losa con 5 kN/m² de sobrecarga propia y un hormigón de 20 kN/m³ (`H-25 liviano`). Guardado el 2026-11-27. |
| `fisico-v2.esperado.json` | Resultados de cada caso (motor del 2026-11-27), en `fisico` el contenido de `fisico.json` y, en `reparto`, la carga total por caso y la resultante de cada viga y muro en cada caso (reparto del 2026-11-27). |
| `fisico-v3.nrv` | Módulo `fisico` versión 3 junto con `modelo` 1: el edificio de `fisico-v2.nrv` con vínculos y articulaciones (tarea C4): la primera columna de la base articulada, la segunda sobre resortes (`[1e5, 1e5, 4e5, 2e4, 2e4, 1e4]` kN/m y kN·m/rad), la primera columna del último piso articulada en la cabeza, la primera viga articulada en `p1`, la segunda en los dos extremos y el muro articulado en la base. Guardado el 2026-12-04. |
| `fisico-v3.esperado.json` | Resultados de cada caso del pórtico plano, en `fisico` el contenido de `fisico.json` y, en `calculo`, la cantidad de apoyos y barras del modelo generado y, para `D`, `L` y las combinaciones de ASCE 7-16, las reacciones de cada apoyo y los desplazamientos de los maestros de los diafragmas (motor del 2026-12-04). |
| `fisico-v4.nrv` | Módulo `fisico` versión 4 junto con `modelo` 1: el edificio de `fisico-v3.nrv` con la pila de tres columnas de (6, 0) convertida en una sola columna de Planta baja a Piso 3 con 40 x 40 hasta el piso 2 y 30 x 30 desde ahí (`tramos`), pandeo `[1.2, 1.0]` y recubrimiento de 40 mm; otra columna con pandeo `[2.0, 2.0]` (Idea 6). Guardado el 2026-12-08. |
| `fisico-v4.esperado.json` | Lo mismo que `fisico-v3.esperado.json` para este edificio: resultados del pórtico plano, `fisico.json` y, en `calculo`, apoyos, barras, reacciones y desplazamientos de los maestros con `D`, `L` y las combinaciones de ASCE 7-16 (motor del 2026-12-08). |
| `edificio-v1.nrv` | Módulo `edificio` versión 1 junto con `modelo` 1 y `fisico` 3: el edificio de `fisico-v3.nrv` con combinaciones propias (`1.4D`, `1.2D+1.6L` y `D+L` de servicio) y modal con masa `D + 0,25 L` y 4 modos. Guardado el 2026-12-04. |
| `calco-v1.nrv` | Módulo `calco` versión 1 junto con `modelo` 1, `fisico` 3 y `edificio` 1: el proyecto de `edificio-v1.nrv` con dos calcos, `arquitectura-piso-1.dxf` en el Piso 1 (capas `ARQ-MUROS` y `ARQ-ABERTURAS`) y `terreno.dxf` en todas las plantas (capa `LINDEROS`, con id 3). Guardado el 2026-12-08. |
| `calco-v1.esperado.json` | Resultados de cada caso del pórtico plano (los de `edificio-v1.esperado.json`) y, en `calco`, el contenido de `calco.json` que se tiene que leer. |
| `edificio-v1.esperado.json` | Lo mismo que `fisico-v3.esperado.json` con las combinaciones propias y, en `edificio`, el contenido de `edificio.json` y, en `modal`, los periodos y la masa total (motor del 2026-12-04). |

Cuando un módulo sube de versión, se **agrega** su archivo (`modelo-v2.nrv`, `modelo-v2.esperado.json`) y se anota acá. Los anteriores se quedan.
