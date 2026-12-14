# 2026-12-14-05 · Columnas biaxiales por tramo del edificio (C5, tanda 3)

- **Agente:** Claude (Opus 5.5)
- **Pedido por:** Jerónimo Bareiro
- **Rama / PR / commit:** `claude/project-thread-jue3st`
- **Fase de la hoja de ruta:** C5, dimensionamiento del edificio (#22 y #24), tercera tanda

## Qué se pidió

Seguir C5 por tandas: diseñar las columnas del edificio a flexocompresión biaxial por tramo, sobre los esfuerzos 3D, con los datos de columna de la Idea 6 (tramos de sección, pandeo y recubrimiento).

## Qué se hizo

- `crates/nervi-core/src/diseno/columna.rs`: `disenar_tramos(familias, tramos, solicitaciones)` elige y verifica la armadura de todos los tramos en un lote, en paralelo por tramo. Las candidatas se arman una vez por sección y material (`FamiliaColumna`) y cada tramo apunta a la suya y a su rango de solicitaciones (`TramoColumna`). `elegir_armadura_en_serie` prueba cada candidata, en orden de área, contra las solicitaciones hasta la primera que no resiste, y esa pasa al frente para la siguiente; la que resiste todas devuelve también sus razones, que son las de `verificar`.
- `nervi-py`: `columnas_tramos` (ampliación compatible del contrato del diseño). `columna_elegir_armadura` comparte con ella el armado de las candidatas.
- `python/nervi/design/aci318/columna.py`: `_lote_candidatas` arma las candidatas y el lote para Rust; lo usan `elegir_armadura_columna` (sin cambios de resultado) y el edificio.
- `python/nervi/design/edificio.py`: `disenar_columnas(mc, res, mf, diseno=None, ids=None)`. Por cada barra de cada columna física toma la sección del tramo (rectangular o circular), el `f'c` de su material, `pandeo = [kx, ky]` y el recubrimiento de la columna (o `k = 1` y el de los criterios), arma las solicitaciones con `aci318.columna.solicitaciones_columna` (todas las estaciones de todas las combinaciones resueltas y los momentos magnificados si es esbelta, con `βdns` del caso `D`) y elige y verifica todo en un solo llamado a Rust. Los diagramas se cortan por rangos y se pasan a kN y m (`_VistaResultados`), sin filtrar todas las estaciones por cada barra. Devuelve `DisenoColumnaFisica` con un `TramoColumnaDiseno` por tramo: pisos, sección, el `aci318.DisenoColumna` completo, verificaciones (flexocompresión, compresión axial y cuantías), estado y mensajes.
- `scripts/medir_modelo_calculo.py --resolver` mide además el diseño de todos los tramos de columna.
- Al unir `main` (entrada 2026-12-14-02, Rust y Python seguros): `edificio.py` quedó anotado entero y salió de la lista de deuda de tipado de `pyproject.toml`, y `columnas_tramos` convierte los índices con `try_from` en vez de `as`.

## Cómo se verificó

- `crates/nervi-core/tests/columnas_tramos.rs`: el lote da la misma candidata que `elegir_armadura` y, bit a bit, las mismas razones que `verificar` con la sección elegida sin barras de área nula, en tramos con y sin solución.
- `tests/test_columnas_edificio.py` (4 pruebas). Cada tramo del edificio de referencia del #73 da **bit a bit** lo mismo que `aci318.disenar_columna(..., buscar_armadura=True)` sobre su barra (sección, demandas, razones, esbeltez y avisos). Una columna de tres pisos de una pieza toma en cada tramo su sección, su pandeo y su recubrimiento. El modelo en cm da lo mismo que en m. Hay pruebas de tramos sin armadura que alcance y de columnas que no se diseñan.
- **Comparación contra la búsqueda anterior** en los 2 420 tramos del edificio de 20 pisos: con `elegir_armadura` (la búsqueda de siempre) y con `elegir_armadura_en_serie`, las mismas armaduras y las mismas razones bit a bit en todos los tramos (705 sin solución en ese banco, que tiene columnas de 40 × 40 en los 20 pisos).
- `python scripts/medir_diseno.py --comparar` contra la referencia de `main`: igual.
- `cargo fmt`, `cargo clippy -D warnings`, `cargo test -p nervi-core`, `ruff` y `pytest` en verde (841; la única que falla en este contenedor necesita PyVista, igual que en `main`).
- Banco de tiempos (equipo de 4 núcleos):

  | Medida | Antes | Ahora |
  |---|---|---|
  | Edificio de 20 pisos: diseño de los 2 420 tramos de columna | 48 s estimados con `aci318.disenar_columna` barra por barra | 11,6 s (38 s con el mismo lote y `elegir_armadura`) |
  | Pórtico de referencia (`medir_diseno.py`, 130 barras): diseño | 2,11 a 2,28 s | 2,32 s (ruido del equipo; el recorrido es el mismo) |

  De los 11,6 s, las solicitaciones con la esbeltez en Python cuestan unos 0,5 s; el resto es el cálculo de las razones en Rust.

## Decisiones tomadas

- Se verifican los esfuerzos simultáneos de cada combinación, no la envolvente: en flexión biaxial la envolvente junta máximos de `Pu`, `Mz` y `My` que no ocurren juntos.
- La elección en serie por tramo da exactamente la misma armadura que `elegir_armadura` (la primera candidata sin ninguna razón mayor que 1) y se usa solo en el lote, que ya reparte los tramos entre los hilos. `elegir_armadura` sigue igual para el diseño de una sola barra, donde el paralelismo va adentro.
- `lu` es la altura del tramo entre ejes de piso (del lado seguro) y el pórtico se toma no desplazable: δs llega con la estabilidad global (C6). `βdns` sale del caso `D`.
- `kx` de `pandeo` es el `k` para `Mz` (pandeo alrededor del eje de la cara `b`, como en la ventana *Columna*) y `ky` para `My`.
- Las solicitaciones y la esbeltez quedan en Python (`solicitaciones_columna`): pesan 0,5 s de 11,6 s en el banco. Pasan a Rust si se mide que pesan o antes de llegar a la interfaz (U7).
- **Firma DCO:** Jerónimo Bareiro autorizó en el hilo del proyecto (14/12/2026, eligió «Sí, y firmá el PR por mí» en la tarjeta de la tanda 3) que el agente agregue su `Signed-off-by` a los commits de este PR, con su correo `noreply` de GitHub (AGENTS.md §3.5).

## Documentación actualizada

- `docs/ESTADO.md`: viñeta nueva en *Qué funciona* y C5 al día.
- `docs/hoja-de-ruta.md`: C5 con la tanda 3 hecha.
- `docs/contrato-datos.md`: `columnas_tramos` (ampliación compatible).
- `docs/convenciones.md`: §Modelo de cálculo generado, columnas del edificio.
- README y traducciones, `CONTRIBUTING.md`, `AGENTS.md` y sitio: no cambian, porque el usuario todavía no lo ve en la interfaz (U7).

## Pendiente y problemas conocidos

- Estribos de columnas (cortante y confinamiento) y nudos.
- δs y pórtico desplazable (C6); hoy se toma no desplazable.
- Columnas de acero, mixtas y secciones libres.
- Solicitaciones y esbeltez de columnas en Rust, antes de U7 o si se mide que pesan.
- Módulo de diseño según norma: queda pendiente la revisión de un ingeniero estructural (C7).

## Para quien siga

- Con las tres tandas, C5 queda completa en el motor; la etapa *Dimensionamiento* del edificio (U7) puede leer `disenar_vigas` y `disenar_columnas`.
- El costo que queda está en `razones` (la búsqueda de la capacidad en la dirección del momento): es el lugar para seguir optimizando.
