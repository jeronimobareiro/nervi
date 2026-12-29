# 2026-12-28-04 · Cargas por uso y predimensionado (C8)

- **Agente:** Claude (Opus 5.5)
- **Pedido por:** Jerónimo Bareiro
- **Rama / PR / commit:** `claude/project-thread-5rtk4u`
- **Fase de la hoja de ruta:** Fase 8 · Cargas y predimensionado; tarea C8 del cronograma (issues #79 y #82)

## Qué se pidió

Avanzar con C8 del núcleo: cargas por uso según la norma de cargas elegida (ASCE 7-16 o CIRSOC 101-2005) y predimensionado, con los cálculos en Rust y la API de Python, y la interfaz dentro de las etapas, con muestra visual antes de programarla.

## Qué se hizo

- **Motor** (`crates/nervi-core/src/predimensionado.rs`): reducción de la sobrecarga por área de influencia (ASCE 7-16 §4.7.2, ecuación 4.7-1 en SI, con los topes de 0,50 y 0,40; CIRSOC 101-2005 §4.8.1); altura mínima de losas en una dirección y vigas (ACI 318-19 Tablas 7.3.1.1 y 9.3.1.1 con `0,4 + fy/700`; CIRSOC 201-2005 Tabla 9.5(a)); losas en dos direcciones con vigas (ACI 318-19 §8.3.1.2; CIRSOC 201-2005 §9.5.3.3), con `αfm = c/h³` y la menor `h` que cumple su propia condición resuelta en forma cerrada por tramos (en el tramo medio, raíz única de un polinomio convexo por bisección hasta el último bit) y el 10 % de §8.3.1.2.1 en bordes discontinuos débiles; reconocimiento en planta de paños rectangulares, bordes apoyados en vigas o muros, continuidad con paños vecinos, voladizos y extremos de vigas; columnas con las cargas que les llegan por las vigas (ver *Segunda parte*), cargas acumuladas desde arriba también entre columnas apiladas piso por piso, `Pu` con ASCE 7-16 §2.3.1 (1) a (3) (CIRSOC 201-2005 (9-1) a (9-3)) y `Ag` con `φ 0,80 Po` (ACI 318-19 §22.4.2.1 y §22.4.2.2, `φ = 0,65`).
- **Puente** (`crates/nervi-py/src/predimensionado.rs`): `predimensionar_losas`, `predimensionar_vigas`, `predimensionar_columnas` y `factor_reduccion_sobrecarga`, contrato `VERSION_CONTRATO_PREDIMENSIONADO = 1` (asignado por el coordinador).
- **Destinos de uso**: módulo `fisico` 9 del `.nrv` (número asignado por el coordinador) con la lista `destinos` (`nombre`, `caso` sobrecarga o techo, `clave` del catálogo, `valor`, `reducible`) y la clave `destino` de pisos y losas; migración 8 → 9 sin cambios. `ModeloFisico.agregar_destino`; `agregar_piso` y `agregar_losa` aceptan `destino`. `nervi.reparto.cargas_losa` toma la sobrecarga y el techo del destino cuando la losa o el piso no dan su valor. Catálogo `DESTINOS` y `CITAS_DESTINOS` en `asce7_16.py` y `cirsoc101_2005.py` (19 destinos con las mismas claves), y `nervi/usos.py` (`catalogo`, `del_catalogo`, `agregar_destino` con biblioteca, `reducible`, `sin_valor`).
- **API** (`python/nervi/predimensionado.py`): `predimensionar(mf, norma_hormigon, norma_cargas, fy, cuantia, reducir_sobrecarga, kll, pasos de redondeo, lado_minimo)` devuelve `Predimensionado` con `PropuestaLosa`, `PropuestaViga` y `PropuestaColumna` (por tramo), cada una con su cita y avisos; `aplicar` toma las propuestas en un paso (todo o nada), creando las secciones que falten y los `tramos` de las columnas donde cambia la sección.
- Banco de tiempos `scripts/medir_predimensionado.py`.
- Muestra visual de la ventana (U11) en `/mnt/project-files/nervi/gui/predimensionado/`, en los dos temas. La primera (ventana emergente) se cambió por la segunda (*Muestra 2*: todo en la planta y las tablas), que Jerónimo aprobó el 28/12/2026.

### Segunda parte (29/12/2026): columnas por las vigas y ventana

Jerónimo pidió que el predimensionado quede enlazado con lo demás y con la misma intuición de uso: las columnas reciben lo mismo que se ve en Cargas.

- **Camino de la carga** (`predimensionar_columnas`): en lugar de las celdas de Voronoi, toma los tramos del reparto de las losas (`nervi.reparto`, las mismas zonas tributarias que dibuja Cargas), las cargas en planta (puntuales, lineales y en zona, por `RepartoCargas.arreglos()`) y el peso propio de cada viga con su sección. Las vigas alineadas que se tocan forman una cadena; sus apoyos son las columnas que caen sobre ella, los muros y las otras cadenas donde termina. Cada tramo entre apoyos da sus reacciones de viga simplemente apoyada (integrales exactas de las cargas trapeciales) y los voladizos van al apoyo más cercano. Las cadenas que apoyan en otras se resuelven primero (orden topológico; un ciclo se corta soltando sus apoyos en vigas). La columna suma su peso propio por la altura de cada piso. Lo que va a muros y lo que no encuentra apoyo se informa aparte, con un aviso por viga sin apoyo.
- **Ventana** (U11, según la muestra 2): en Cargas, la herramienta *Asignar destino* (clic, ventana o Mayús para todo el piso, un Ctrl+Z), la pestaña *Destinos* con su valor (que queda en la biblioteca) y la columna *Destino* en Pisos y Losas, y las losas rayadas con el color de su destino; en Modelo, el botón *Predimensionado* prende la capa en la planta (lo que falta con el color de *no cumple*, con su rótulo) y la pestaña *Predimensionado (N)*, con casillas, *Ver* y *Aplicar propuestas (N)* en un solo Ctrl+Z (`nervi.gui.destinos`, `nervi.gui.predimensionado`). El criterio quedó registrado en `docs/interfaz.md` §3.1.
- `aplicar(..., solo=...)` aplica solo las propuestas marcadas; `lado_minimo` pasa a 250 mm por omisión.

## Cómo se verificó

- `crates/nervi-core/tests/predimensionado.rs` (9 pruebas): cada regla contra el cálculo a mano (alturas en una dirección con fy 420 y 280, tramo rígido, medio y sin vigas de dos direcciones, con la igualdad de la ecuación y que un poco menos ya no cumple), losas reconocidas en una planta con vértices de más, voladizo y forma en L, vigas continuas y voladizo, áreas tributarias 16, 8 y 4 m² por las vigas de una grilla, la reducción con dos pisos, que las columnas apiladas dan lo mismo, vigas que apoyan en otras y en muros, una viga suelta y una esquina en L con ciclo, con el equilibrio de cada piso.
- `tests/test_predimensionado.py` (8 pruebas, con el peso de vigas y columnas en el cálculo a mano y una con cargas en planta y vigas sobre vigas): edificio de prueba de 2 a 4 pisos contra el cálculo a mano (criterio de salida de #79 y #82: losas en dos direcciones con `αfm` de sus vigas, vigas `ℓ/18,5` y `ℓ/16`, `Pu` y `Ag` de la columna de borde), reducción y destinos no reducibles, orden de la sobrecarga por destino en el reparto, catálogo de las dos normas, aplicar y CIRSOC 201-2005.
- `tests/test_gui_destinos.py` (5 pruebas): asignar con clic, ventana y Mayús con su Ctrl+Z, valor en la biblioteca, la columna *Destino*, el rayado y la capa, pestaña, *Ver* y *Aplicar* del predimensionado.
- `tests/datos/nrv/fisico-v9.nrv` con su `esperado.json` y la prueba de compatibilidad; `fisico-v8.nrv` se migra 8 → 9 sin cambios.
- Tiempos: 2000 losas, 4400 vigas y 121 columnas en 0,07 s y 0,08 s con las cargas por las vigas (0,28 s en su primer borrador, que armaba los tramos como objetos de Python; se pasó a arreglos de numpy). Antes, 0,24 s en el primer borrador del motor: se dejó de copiar el modelo y se agruparon vigas, muros y losas por piso, con resultados idénticos byte a byte). El reparto de las losas (`scripts/medir_reparto.py`) da 0,028 s antes y después.
- `cargo fmt`, `cargo clippy -D warnings`, `cargo test -p nervi-core`, `pytest`, `ruff`, `mypy` y `scripts/verificar_bitacora.py` en verde.

## Decisiones tomadas

- **Los valores de las sobrecargas no vienen con Nervi** (decisión de Jerónimo del 28/12/2026 en el hilo): el catálogo trae los destinos con la tabla citada y quien proyecta carga los kN/m² una vez, en su biblioteca. Así se respeta la regla de no transcribir tablas de normas.
- `Ib` de las vigas con la sección rectangular, sin el ala de losa de §8.4.1.8: da `αf` menor y losas algo más gruesas (del lado seguro). `ℓ2` de cada borde entre ejes de paños vecinos.
- La reducción de la sobrecarga es opcional y `KLL` es un dato (4 por omisión, columnas sin losas en voladizo); no se reduce en destinos de reunión, garajes y depósitos ni con más de 4,79 kN/m² (§4.7.3 a §4.7.5).
- Las columnas toman la carga por las vigas como vigas simplemente apoyadas entre sus apoyos, sin la continuidad (que en el cálculo reparte algo más a las interiores). Los pesos usan la sección actual de vigas y columnas, sin iterar con la propuesta.
- Las columnas se reconocen apiladas por su `punto` (el nudo adonde llegan las vigas) a la tolerancia geométrica del modelo.
- Ruff: el módulo y su prueba suman `RUF001` a `RUF003` en `per-file-ignores` por la notación de las normas (α, β, ρ, ℓ), como `aci318/columna.py`.

## Documentación actualizada

- `docs/ESTADO.md` (ítem nuevo en *Qué funciona*), `docs/hoja-de-ruta.md` (C8 y estado de #79 y #82, con el acuerdo del coordinador), `docs/formato-nrv.md` §4f (versión 9), `docs/contrato-datos.md` (§Predimensionado), `docs/normas.md` (`DESTINOS` y `CITAS_DESTINOS`), `docs/glosario.md` (destino, reducción de la sobrecarga, área de influencia, predimensionado, altura mínima), `AGENTS.md` y `CONTRIBUTING.md` (banco de tiempos nuevo), `README.md` y sus traducciones, `tests/datos/nrv/README.md`.
- `docs/interfaz.md` (zonas 2, 3 y 8, §3.1 y la tabla de qué muestra cada zona).

## Pendiente y problemas conocidos

- La capa de predimensionado en el 3D; viento y sismo en las columnas.
- Perfiles de acero (con C9); losas no rectangulares y losas sin vigas (C12); `KLL` por posición de la columna; reducción de la sobrecarga de cubierta (ASCE 7-16 §4.8.2).
- **Pendiente de revisión de un ingeniero estructural** (C7): las reglas son las de la norma citadas, pero el módulo sale experimental.
- La firma DCO de los commits la hace la persona (no hay autorización para este aporte).

## Para quien siga

- Para la ventana, empezar por la muestra y su `LEEME.md`; la API es `nervi.predimensionado.predimensionar` y `aplicar`, y `nervi.usos.catalogo` para la lista de destinos.
- Para sumar una norma de cargas, sus `DESTINOS` con las mismas claves; para una de hormigón, sus citas en `_CITAS` de `nervi.predimensionado` (y revisar que use los mismos coeficientes).
