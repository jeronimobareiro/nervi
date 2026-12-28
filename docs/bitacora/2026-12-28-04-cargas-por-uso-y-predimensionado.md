# 2026-12-28-04 · Cargas por uso y predimensionado (C8)

- **Agente:** Claude (Opus 5.5)
- **Pedido por:** Jerónimo Bareiro
- **Rama / PR / commit:** `claude/project-thread-5rtk4u`
- **Fase de la hoja de ruta:** Fase 8 · Cargas y predimensionado; tarea C8 del cronograma (issues #79 y #82)

## Qué se pidió

Avanzar con C8 del núcleo: cargas por uso según la norma de cargas elegida (ASCE 7-16 o CIRSOC 101-2005) y predimensionado, con los cálculos en Rust y la API de Python, y la interfaz dentro de las etapas, con muestra visual antes de programarla.

## Qué se hizo

- **Motor** (`crates/nervi-core/src/predimensionado.rs`): reducción de la sobrecarga por área de influencia (ASCE 7-16 §4.7.2, ecuación 4.7-1 en SI, con los topes de 0,50 y 0,40; CIRSOC 101-2005 §4.8.1); altura mínima de losas en una dirección y vigas (ACI 318-19 Tablas 7.3.1.1 y 9.3.1.1 con `0,4 + fy/700`; CIRSOC 201-2005 Tabla 9.5(a)); losas en dos direcciones con vigas (ACI 318-19 §8.3.1.2; CIRSOC 201-2005 §9.5.3.3), con `αfm = c/h³` y la menor `h` que cumple su propia condición resuelta en forma cerrada por tramos (en el tramo medio, raíz única de un polinomio convexo por bisección hasta el último bit) y el 10 % de §8.3.1.2.1 en bordes discontinuos débiles; reconocimiento en planta de paños rectangulares, bordes apoyados en vigas o muros, continuidad con paños vecinos, voladizos y extremos de vigas; columnas por área de influencia (celdas de Voronoi recortadas a las losas con Sutherland y Hodgman), cargas acumuladas desde arriba también entre columnas apiladas piso por piso, `Pu` con ASCE 7-16 §2.3.1 (1) a (3) (CIRSOC 201-2005 (9-1) a (9-3)) y `Ag` con `φ 0,80 Po` (ACI 318-19 §22.4.2.1 y §22.4.2.2, `φ = 0,65`).
- **Puente** (`crates/nervi-py/src/predimensionado.rs`): `predimensionar_losas`, `predimensionar_vigas`, `predimensionar_columnas` y `factor_reduccion_sobrecarga`, contrato `VERSION_CONTRATO_PREDIMENSIONADO = 1` (asignado por el coordinador).
- **Destinos de uso**: módulo `fisico` 9 del `.nrv` (número asignado por el coordinador) con la lista `destinos` (`nombre`, `caso` sobrecarga o techo, `clave` del catálogo, `valor`, `reducible`) y la clave `destino` de pisos y losas; migración 8 → 9 sin cambios. `ModeloFisico.agregar_destino`; `agregar_piso` y `agregar_losa` aceptan `destino`. `nervi.reparto.cargas_losa` toma la sobrecarga y el techo del destino cuando la losa o el piso no dan su valor. Catálogo `DESTINOS` y `CITAS_DESTINOS` en `asce7_16.py` y `cirsoc101_2005.py` (19 destinos con las mismas claves), y `nervi/usos.py` (`catalogo`, `del_catalogo`, `agregar_destino` con biblioteca, `reducible`, `sin_valor`).
- **API** (`python/nervi/predimensionado.py`): `predimensionar(mf, norma_hormigon, norma_cargas, fy, cuantia, reducir_sobrecarga, kll, pasos de redondeo, lado_minimo)` devuelve `Predimensionado` con `PropuestaLosa`, `PropuestaViga` y `PropuestaColumna` (por tramo), cada una con su cita y avisos; `aplicar` toma las propuestas en un paso (todo o nada), creando las secciones que falten y los `tramos` de las columnas donde cambia la sección.
- Banco de tiempos `scripts/medir_predimensionado.py`.
- Muestra visual de la ventana (U11) en `/mnt/project-files/nervi/gui/predimensionado/` (destinos en Propiedades y su ventana emergente; ventana *Predimensionado*), en los dos temas, a la espera del visto bueno. No se tocó `python/nervi/gui/`.

## Cómo se verificó

- `crates/nervi-core/tests/predimensionado.rs` (8 pruebas): cada regla contra el cálculo a mano (alturas en una dirección con fy 420 y 280, tramo rígido, medio y sin vigas de dos direcciones, con la igualdad de la ecuación y que un poco menos ya no cumple), losas reconocidas en una planta con vértices de más, voladizo y forma en L, vigas continuas y voladizo, áreas de influencia 16, 8 y 4 m² en una grilla, la reducción con dos pisos y que las columnas apiladas dan lo mismo.
- `tests/test_predimensionado.py` (7 pruebas): edificio de prueba de 2 a 4 pisos contra el cálculo a mano (criterio de salida de #79 y #82: losas en dos direcciones con `αfm` de sus vigas, vigas `ℓ/18,5` y `ℓ/16`, `Pu` y `Ag` de la columna de borde), reducción y destinos no reducibles, orden de la sobrecarga por destino en el reparto, catálogo de las dos normas, aplicar y CIRSOC 201-2005.
- `tests/datos/nrv/fisico-v9.nrv` con su `esperado.json` y la prueba de compatibilidad; `fisico-v8.nrv` se migra 8 → 9 sin cambios.
- Tiempos: 2000 losas, 4400 vigas y 121 columnas en 0,07 s (era 0,24 s en el primer borrador: se dejó de copiar el modelo y se agruparon vigas, muros y losas por piso, con resultados idénticos byte a byte). El reparto de las losas (`scripts/medir_reparto.py`) da 0,028 s antes y después.
- `cargo fmt`, `cargo clippy -D warnings`, `cargo test -p nervi-core`, `pytest`, `ruff`, `mypy` y `scripts/verificar_bitacora.py` en verde.

## Decisiones tomadas

- **Los valores de las sobrecargas no vienen con Nervi** (decisión de Jerónimo del 28/12/2026 en el hilo): el catálogo trae los destinos con la tabla citada y quien proyecta carga los kN/m² una vez, en su biblioteca. Así se respeta la regla de no transcribir tablas de normas.
- `Ib` de las vigas con la sección rectangular, sin el ala de losa de §8.4.1.8: da `αf` menor y losas algo más gruesas (del lado seguro). `ℓ2` de cada borde entre ejes de paños vecinos.
- La reducción de la sobrecarga es opcional y `KLL` es un dato (4 por omisión, columnas sin losas en voladizo); no se reduce en destinos de reunión, garajes y depósitos ni con más de 4,79 kN/m² (§4.7.3 a §4.7.5).
- En el área de influencia de las columnas no se descuentan huecos ni muros y el axil no suma peso de vigas y columnas ni cargas en planta: el predimensionado queda del lado seguro en lo primero y pide revisar lo segundo al calcular.
- Las columnas se reconocen apiladas por su `punto` (el nudo adonde llegan las vigas) a la tolerancia geométrica del modelo.
- Ruff: el módulo y su prueba suman `RUF001` a `RUF003` en `per-file-ignores` por la notación de las normas (α, β, ρ, ℓ), como `aci318/columna.py`.

## Documentación actualizada

- `docs/ESTADO.md` (ítem nuevo en *Qué funciona*), `docs/hoja-de-ruta.md` (C8 y estado de #79 y #82, con el acuerdo del coordinador), `docs/formato-nrv.md` §4f (versión 9), `docs/contrato-datos.md` (§Predimensionado), `docs/normas.md` (`DESTINOS` y `CITAS_DESTINOS`), `docs/glosario.md` (destino, reducción de la sobrecarga, área de influencia, predimensionado, altura mínima), `AGENTS.md` y `CONTRIBUTING.md` (banco de tiempos nuevo), `README.md` y sus traducciones, `tests/datos/nrv/README.md`.
- El sitio no cambia: todavía no hay nada que el usuario haga desde la ventana.

## Pendiente y problemas conocidos

- Ventana (U11): muestra en `gui/predimensionado/` esperando el visto bueno de la persona, incluido el aviso dentro de la ventana emergente, que es un mecanismo nuevo para `docs/interfaz.md` §3.1.
- Perfiles de acero (con C9); losas no rectangulares y losas sin vigas (C12); `KLL` por posición de la columna; reducción de la sobrecarga de cubierta (ASCE 7-16 §4.8.2).
- **Pendiente de revisión de un ingeniero estructural** (C7): las reglas son las de la norma citadas, pero el módulo sale experimental.
- La firma DCO de los commits la hace la persona (no hay autorización para este aporte).

## Para quien siga

- Para la ventana, empezar por la muestra y su `LEEME.md`; la API es `nervi.predimensionado.predimensionar` y `aplicar`, y `nervi.usos.catalogo` para la lista de destinos.
- Para sumar una norma de cargas, sus `DESTINOS` con las mismas claves; para una de hormigón, sus citas en `_CITAS` de `nervi.predimensionado` (y revisar que use los mismos coeficientes).
