# 2027-01-02-06 · Sismo de diseño en el edificio: combinaciones, dimensionamiento y `.nrv`

- **Agente:** Claude (Opus 5.5)
- **Pedido por:** Jerónimo Bareiro
- **Rama / PR / commit:** `claude/project-thread-ixmhpu`
- **Fase de la hoja de ruta:** C11 (sismo normativo), issue #81, segunda parte; sigue a la entrada [2027-01-02-02](2027-01-02-02-sismo-asce7-modal-espectral.md)

## Qué se pidió

Del mismo pedido que la primera parte ("Programemos algo más que sea duro"): que el sismo modal espectral, ya en el motor, se use en el edificio como un caso de carga más, en las combinaciones de la norma, las envolventes y el dimensionamiento, y se guarde en el `.nrv`. El coordinador asignó esta entrada, el módulo `edificio` 4, la migración 3 → 4 y `edificio-v4.nrv`.

## Qué se hizo

- **Efecto sísmico de ASCE 7-16 §12.4.2 en las combinaciones** (`nervi.design.combinaciones.generar`, `normas/aci318_19.py`): opciones nuevas `sismo_vertical` (`0,2 SDS`, `Ev` de §12.4.2.2) y `redundancia` (`ρ`, `Eh = ρ QE` de §12.4.2.1). En 2.3.6 (6) = 5.3.1e el factor de `D` pasa a `1,2 + 0,2 SDS` y en (7) = 5.3.1g a `0,9 - 0,2 SDS`; `E` entra con `ρ`. Sin las opciones, las mismas combinaciones con los mismos factores. `CITAS_CASOS` de ASCE 7-16 suma `E` (§12.4.2).
- **Modelo de cálculo** (`nervi.idealizacion`): `CASO_SISMO = "E"`; `combinaciones(norma, casos, sismo=)` acepta `E` y deja una sola combinación sísmica por artículo (la de `-E` es la misma: el sismo no tiene signo), con `Ev` y `ρ` de los datos del sismo; `expandir_sismo` arma los dos estados `nombre (+E)` y `nombre (-E)`; `ModeloCalculo.sismo(datos, modal)` resuelve el sismo con el espectro de ASCE 7-16 en las unidades del modelo y `W = masa_total · g` por dirección (§12.7.2), y `ModeloCalculo.resolver(..., sismo=)` resuelve los estados ya armados (`Modelo3D.resolver(..., expandir_sismo=False)`). `EscaladoASCE7_16.peso` acepta un peso por dirección.
- **Resultados** (`nervi.modelo3d`): `Resultados3D.sismo` guarda el sismo con que se resolvieron las combinaciones; `Resultados3D.combinar` rechaza una combinación con sismo (no se arma por superposición).
- **Dimensionamiento** (ACI 318-19 §6.6.4.6): el sismo es una carga lateral. `design.estabilidad.laterales` lo suma a los casos con `Ms`; en las columnas, `Ms` de un estado sísmico es `fE·|E|` con los diagramas del sismo (`_VistaResultados`); en las vigas, `Modelo3D.envolvente_amplificada(..., sismo=)` multiplica también el factor del sismo por `δs`. `ΣPu` del índice `Q` sale de las combinaciones sin el sismo. Los mensajes dicen "viento, empuje y sismo".
- **Motor**: `Resultados3d::envolventes_amplificadas_sismo` (con validación de datos) y `envolvente_amplificada_3d` de `nervi-py` con `sismo` y `factores_sismo` opcionales; `sismo_con_factores` junta la lectura del sismo de `resolver_portico_3d` y de esta función. Sin sismo, el camino de antes.
- **Proyecto** (`nervi.proyecto`): `Proyecto.sismo`; con sismo, `combinaciones_edificio` da cada combinación con `E` en sus dos estados, `combinaciones_norma_edificio` suma las sísmicas de la norma y `calcular_edificio` calcula el modal y el sismo del mismo modelo antes de resolver. Cambiar los datos del sismo deja los resultados vencidos. Con P-Δ da un error que lo explica. `rotulos.combinaciones` da a los dos estados el estado límite de su combinación.
- **Formato** (`nervi.formato.edificio`, versión 4): clave `sismo` (norma, parámetros del sitio y del sistema, direcciones, reglas, amortiguamiento, `ρ`, `Ev` y escalado) y el caso `E` en las combinaciones propias solo si hay `sismo`; la masa no lo admite. Migración 3 → 4 sin cambios (`edificio_3_a_4`) y archivo de referencia `tests/datos/nrv/edificio-v4.nrv` con su `.esperado.json`.
- **Interfaz**: solo la ventana *Combinaciones del edificio* suma la columna `E` cuando el edificio tiene sismo o una propia lo usa, para no perder el factor al editar. El resto de la interfaz (U16) espera su muestra visual.
- **Banco** `scripts/medir_sismo.py`: mide además el camino del edificio.

## Cómo se verificó

- `crates/nervi-core/tests/sismo_3d.rs`: `envolvente_amplificada_con_sismo` compara la envolvente amplificada con sismo con `envolvente_barra_sismo` de los factores multiplicados a mano, bit a bit; sin sismo, igual a la amplificada de antes; errores de datos.
- `tests/test_sismo_edificio.py` (21 pruebas): `Ev` y `ρ` en los factores de 5.3.1e y g contra las fórmulas de §12.4.2; las combinaciones sin sismo iguales a las de antes; `W`, `Cs` (12.8-2), `V = Cs W` y el cortante escalado de cada dirección; cada estado `(+E)`/`(-E)` igual a la superposición de los casos más `fE·|E|`; la envolvente amplificada con amplificación 1 igual a la del análisis, bit a bit, y mayor con `δs`; `ΣPu` y `Q` iguales a los de las combinaciones sin sismo; `Ms = fE·|E|` en una columna de un edificio con pisos desplazables (columnas de 20 x 20) y vigas con `δs`; el proyecto completo (calcular, envolvente, rótulos, dimensionar, error con P-Δ); propias con sismo de servicio; once errores de `edificio.json`.
- `tests/test_formato_compatibilidad.py`: `edificio-v4.nrv` se abre y da los mismos periodos, escalados, reacciones y desplazamientos de los estados sísmicos y, en las combinaciones sin sismo, lo mismo que `edificio-v2.nrv`; `edificio-v3.nrv` se migra a 4 sin cambios.
- Suite completa: 1276 pasan; falla solo `test_vista3d.py::test_flechas_finas_con_su_rotulo`, que pide PyVista y falla igual en `main` en este entorno. Dos pruebas de `tests/test_casos_edificio.py` usaban `E` como ejemplo de caso desconocido: ahora usan `Ex` y una nueva comprueba que `E` sin `sismo` da su error. `cargo test`, `clippy -D warnings`, `cargo fmt`, `ruff` y `mypy` (sin errores nuevos; los 4 de `gui/escena3d.py` y `gui/vista3d.py` vienen de `main` sin PyVista) pasan.
- **Igual que `main`, bit a bit**: envolventes, grupos y desplazamientos del edificio de 6 x 6 vanos y 8 pisos sin sismo (`resolver` con envolvente, 0,079 s antes y 0,080 s después); el dimensionamiento completo de vigas y columnas del edificio de referencia de `tests/test_idealizacion.py` con columnas de 40 x 40 y con columnas de 20 x 20 (pisos desplazables, con `δs`), comparando cada elemento con todos sus números (0,065 s y 0,051 s antes y después); `scripts/medir_diseno.py --comparar` contra la referencia de `main` (análisis 0,008 → 0,004 s, diseño 2,23 → 2,18 s).
- **Banco** `scripts/medir_sismo.py` (antes → después en lo que ya medía): 6 x 6 x 8 (1064 barras), modal 0,408 → 0,403 s, sismo 0,063 → 0,062 s, combinaciones con `±E` 0,182 → 0,173 s; el camino nuevo del edificio, sismo de `edificio.json` 0,062 s, seis estados de la norma 0,177 s y estabilidad más vigas con `δs` 0,140 s (504 vigas en pisos desplazables). 10 x 10 x 20 (6820 barras): modal 0,670 s, sismo 0,390 s, combinaciones 1,215 s, camino del edificio 0,411 + 1,249 + 0,936 s (4070 vigas).

## Decisiones tomadas

- **Los dos estados se arman en `Proyecto`, no en `Modelo3D.resolver`**: así `combinaciones_edificio`, las envolventes ELU/ELS, los rótulos, el diseño y la comparación "mismas combinaciones" trabajan con los nombres que tiene el resultado, sin traducir grupos. `Modelo3D.resolver` sigue expandiendo por omisión para quien lo usa directo.
- **Una sola combinación sísmica por artículo**: `generar` da `+E` y `-E` (para el viento hace falta); con un sismo espectral son la misma, y los dos estados salen de `expandir_sismo`.
- **El factor `0,2 SDS` se aplica a todo `D`**, como dice §12.4.2.2 (y ACI 318-19 §5.3.1); `ρ` y `SDS` los da quien proyecta. `Ev` entra salvo que `vertical` sea falso.
- **`W` es la masa que participa por `g`**: es la masa de los GDL libres del modal, la misma del cortante basal modal, y sale de los casos con los factores de masa de la norma (§12.7.2).
- **Sin P-Δ**: el sismo espectral con segundo orden no está hecho; el diseño amplifica con `δs`.
- **Firma (DCO)**: Jerónimo Bareiro autorizó por escrito en el hilo del proyecto, el 02/01/2027 a las 02:42 (hora de Asunción), que la IA agregue su firma al commit de este PR ("Sí, firmalo"), como en el PR 213 (entrada [2027-01-02-02](2027-01-02-02-sismo-asce7-modal-espectral.md)). Se usó su correo `noreply` de GitHub (`AGENTS.md` §3.5).

## Documentación actualizada

- `docs/ESTADO.md`, `docs/convenciones.md` §Sismo normativo, `docs/formato-nrv.md` §4g y su historial, `docs/contrato-datos.md` (`envolvente_amplificada_3d`, agregado compatible sin cambio de versión), `docs/normas.md`, `docs/glosario.md`, `README.md` y sus traducciones, `tests/datos/nrv/README.md`. La hoja de ruta no se tocó (cambia solo con el visto bueno del mantenedor).

## Pendiente y problemas conocidos

- Excentricidad accidental (§12.8.4.2), deriva de piso del sismo con su límite (§12.12), segundo orden con sismo y otras normas sísmicas.
- La interfaz del sismo (U16): datos, resultados y memoria, con muestra visual antes.
- El periodo `T` del escalado lo da quien proyecta (Nervi no calcula `Cu Ta`).

## Para quien siga

- Leer `docs/convenciones.md` §Sismo normativo y `nervi.idealizacion.ModeloCalculo.sismo`; el camino completo está en `Proyecto.calcular_edificio`.
