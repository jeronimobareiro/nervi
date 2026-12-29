# 2026-12-28-03 · Dimensionar el pórtico y el edificio con CIRSOC 201-2005

- **Agente:** Claude (Opus 5.5)
- **Pedido por:** Jerónimo Bareiro
- **Rama / PR / commit:** `claude/project-thread-r3dfaq`
- **Fase de la hoja de ruta:** capa de normas (#20), Idea 7 de la bitácora de ideas; dimensionamiento del edificio (C5)
- **Firma DCO:** la agrega Claude en nombre de Jerónimo Bareiro, con su correo `noreply` de GitHub, por su autorización escrita en el hilo del pedido ("Firmalo y mergealo por mi", 28/12/2026), según AGENTS.md §3.5.

## Qué se pidió

Seguir con la Idea 7 sobre la base de la entrada 2026-12-28-01: que el proyecto (el edificio con sus vigas y columnas) se dimensione con CIRSOC 201-2005, con el cálculo en el núcleo Rust y la misma API de Python, conectado a la etapa *Dimensionamiento* y a la memoria PDF, verificado con ejemplos de INTI-CIRSOC, medido con el banco de tiempos y sin cambiar los resultados con ACI 318-19. Las losas quedaron para un aporte aparte (decisión del 28/12/2026: hoy no se dimensionan con ninguna norma).

## Qué se hizo

- `crates/nervi-py/src/diseno.rs`: `columnas_tramos` y `vigas_continuas` (el diseño por lotes del edificio) reciben `norma` como las funciones de sección, con despacho estático por `con_norma!` sobre los núcleos genéricos `disenar_tramos<N>` y `disenar_vigas<N>` que ya existían. `VERSION_CONTRATO_DISENO` sube a 5 (número asignado por el coordinador; la 4 queda para otro aporte).
- `python/nervi/design/aci318/materiales.py`: `Materiales` lleva la norma (`NORMA`, `PHI_ZUNCHO`, `beta1`, `eps_t_traccion`) y cada función de `nervi.design.aci318` (flexión, cortante, columnas, esbeltez) se la pasa al motor. Con ACI 318-19 la aritmética es la misma.
- `python/nervi/design/cirsoc201.py`: `Materiales` pasa a ser un `aci318.Materiales` que calcula con CIRSOC 201-2005 (`φ` de 0,70 con zunchos, §9.3.2.2; `β1` de §10.2.7.3; tracción controlada desde `εt = 0,005`, §10.3.4); el módulo expone la misma API que `aci318` para vigas y columnas (`elegir_barras`, `disenar_viga`, `verificar_columna`, `disenar_columna`…) y la tabla `EQUIVALENCIAS_ACI318_19` (artículo de CIRSOC 201-2005 de cada artículo de ACI 318-19 que cita el diseño).
- `python/nervi/design/hormigon.py` (nuevo): materiales de cada norma y `citar`, que pasa los artículos de mensajes y verificaciones a los de la norma del proyecto.
- `python/nervi/design/edificio.py` y `proyecto.py`: el edificio y el pórtico se diseñan con la norma de hormigón del proyecto (antes daban error con otra que no fuera ACI 318-19); `CIRSOC 201-2005` comparte los diseñadores de ACI 318-19 en `DISENADORES_POR_NORMA`. El tope de `Vs` de los mensajes sale de la norma.
- `python/nervi/normas.py`: `CIRSOC 201-2005` queda implementada (`modulo = nervi.design.cirsoc201`), así que la interfaz la ofrece en Configuración del proyecto › Normas y en la barra de *Dimensionamiento* sin "en preparación".
- Memoria: el aviso de diseño experimental nombra la norma aplicada (`proyecto.aviso_experimental`); la memoria del edificio y la del pórtico citan CIRSOC 201-2005 en el título, el texto y cada verificación.
- `python/nervi/design/armado.py`: con CIRSOC, el armado barra por barra da un error que dice que todavía no está (usa los anclajes de ACI 318-19 §25.4).

## Cómo se verificó

- `tests/test_cirsoc_edificio.py` (nuevo, 12 pruebas): ejemplos de *Ejemplos de aplicación del Reglamento Argentino de Estructuras de Hormigón* (INTI-CIRSOC, 2005): 5.VI b, columna zunchada H-30 con `Pu = 1256 kN` (`Pn = 2110,92 kN` y `Ast = 781 mm²`, `φ = 0,70` y 0,85); 5.VII, columna de 250 × 300 mm H-20 (`Ast = 653,75 mm²` con `Pu = 800 kN`, `φPn,max` de §10.3.6 con 4Ø16, y sin armadura necesaria con 400 kN); 6.II, magnificación sin desplazamiento (`k·lu/r = 43,22 > 40`, `Cm = 0,40`, `Ec = 21019 MPa`, `EI = 1319 kN·m²`, `Pc = 1935 kN`, `δns = 11,281` y `Mc = 394,84 kN·m`, a 1 % por lo sensible que es δ con `Pu/(0,75 Pc) = 0,96`). Cada viga y cada tramo de columna del edificio con CIRSOC da bit a bit lo mismo que la API por sección con `cirsoc201.Materiales`; cada artículo citado por el diseño tiene su equivalente; el edificio con CIRSOC no cita ACI 318-19; el pórtico con CIRSOC y su capítulo de memoria.
- Prueba de punta a punta: un proyecto de edificio con CIRSOC 101-2005 y CIRSOC 201-2005 se dimensiona y su memoria PDF cita CIRSOC 201-2005 en 19 lugares y ACI 318-19 en ninguno.
- **Exactitud con ACI 318-19:** `python scripts/medir_diseno.py --comparar` contra `main` da *igual a la referencia* (pórtico de 130 barras, 1e-12). Además, una foto completa del diseño del edificio de 4 × 4 vanos y 6 pisos (240 vigas y 150 columnas: estado, momentos, barras, estribos, cada verificación con su artículo y cada mensaje) es **idéntica byte a byte** en `main` y en esta rama.
- **Tiempos** (`scripts/medir_modelo_calculo.py --vanos 6 --pisos 10 --resolver`, 840 vigas y 490 tramos de columna, ACI 318-19, 4 núcleos compartidos): vigas 0,565 s en `main` y 0,45 a 0,50 s en esta rama; columnas 4,85 s en `main` y 3,7 a 5,5 s en esta rama en cuatro corridas (el ruido de la máquina es mayor que cualquier diferencia: el código de Rust de ACI es el mismo). Con CIRSOC 201-2005 el mismo edificio tarda lo mismo (0,59 s las vigas y 3,6 s las columnas). Pórtico de referencia (`medir_diseno.py`): 3,27 s en `main` y 3,15 s en esta rama.
- `cargo fmt`, `cargo clippy -D warnings`, `cargo test -p nervi-core` (211 pruebas), `ruff`, `mypy` (sin errores en 124 archivos) y `pytest` completo con las pruebas de interfaz en `QT_QPA_PLATFORM=offscreen`: 1205 pasan; solo falla `test_vista3d.py`, que necesita PyVista (`nervi[visor3d]`), no instalado en este entorno.
- Se actualizaron dos pruebas que fijaban el estado anterior: `test_cirsoc.py::test_registro` (CIRSOC 201-2005 ya no está *en preparación*) y `test_columna_rust.py::test_version_del_contrato` (contrato 5).

## Decisiones tomadas

- **La norma va en los materiales**, no en un argumento nuevo en cada función: `cirsoc201.Materiales` es un `aci318.Materiales`, así que toda la cadena (vigas continuas, columnas con esbeltez, estabilidad de piso) calcula con CIRSOC sin duplicar código y ACI 318-19 no cambia ni un bit.
- **Mismos diseñadores, citas traducidas.** CIRSOC 201-2005 sigue a ACI 318-05: la esbeltez (§10.10 a §10.13) es la misma magnificación de momentos con el mismo `Pc`, `(EI)eff`, `Cm`, `M2,min`, `Q` y `δs ≤ 1,5`; `Pn,max` con 0,80 y 0,85 (§10.3.6); cuantías 1 % y 8 % (§10.9.1). Por eso los textos se escriben una vez con ACI 318-19 y `hormigon.citar` los pasa con una tabla de equivalencias. Una prueba exige que la tabla cubra cada artículo citado, para que un texto nuevo no se quede sin equivalente.
- El aviso de ACI 318-19 §6.2.5.3 (segundo orden mayor que 1,4 veces el primero) no está en CIRSOC 201-2005; se mantiene del lado seguro y se cita como *criterio adicional de ACI 318-19 §6.2.5.3*.
- Vigas de CIRSOC controladas por tracción con `εt ≥ 0,005` (§10.3.4), el mismo criterio que `cirsoc201.armadura_flexion` (con ACI 318-19 se usa `εty + 0,003`).
- `fy ≤ 550 MPa` y `f'c ≥ 17 MPa` son límites de `aci318.Materiales`; `cirsoc201.Materiales` conserva las validaciones de la entrada 2026-12-28-01 (valores positivos).
- El armado barra por barra (Idea 12) no se pasó a CIRSOC: sus anclajes son los de ACI 318-19 §25.4 y los de CIRSOC 201-2005 §12 tienen otras expresiones; da un error claro.
- No cambia la interfaz: CIRSOC 201-2005 aparece habilitada en los desplegables de norma que ya existían.

## Documentación actualizada

- `docs/normas.md`: familias, *Normativa argentina* (diseño de elementos, equivalencias, verificación de columnas) y pendientes.
- `docs/contrato-datos.md`: contrato del diseño 5 (`norma` en `columnas_tramos` y `vigas_continuas`).
- `docs/ESTADO.md`: capa de normas y rendimiento del diseño.
- `README.md`, `README.en.md`, `README.pt.md`, `README.ru.md`: el diseño también con CIRSOC 201-2005.
- `sitio/index.md` y sus traducciones: Nervi dimensiona con CIRSOC 201-2005 (y se corrigió que las columnas del edificio ya se dimensionan).
- Hoja de ruta: no se toca (es de la persona); el estado de la Idea 7 se anota en la bitácora de ideas del proyecto.

## Pendiente y problemas conocidos

- Revisión de un ingeniero estructural (todo el diseño con CIRSOC es experimental).
- Losas (con cualquier norma), armado barra por barra con CIRSOC (§12), servicio con CIRSOC (flechas, fisuración), doble armadura y `fy` máximo de CIRSOC.
- CIRSOC 301, 102, 104 e INPRES-CIRSOC 103; ABNT NBR.

## Para quien siga

- `docs/normas.md` §Normativa argentina y `python/nervi/design/hormigon.py`. Un texto nuevo del diseño se escribe con el artículo de ACI 318-19 y su equivalente se suma a `cirsoc201.EQUIVALENCIAS_ACI318_19` (la prueba lo pide). Para las losas, empezar por decidir el método (CIRSOC 201-2005 §13 o coeficientes) y ponerlo en `nervi-core` con el trait `NormaHormigon`.
