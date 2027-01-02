# 2027-01-02-02 · Sismo normativo por análisis modal espectral (ASCE 7-16), en el motor

- **Agente:** Claude (Opus 5.5)
- **Pedido por:** Jerónimo Bareiro
- **Rama / PR / commit:** `claude/project-thread-ixmhpu`
- **Fase de la hoja de ruta:** C11 (sismo normativo), issue #81; sigue a #16, #17 y #18 (masas, modal y espectro, Fase 2b)

## Qué se pidió

"Programemos algo más que sea duro": el análisis sísmico modal espectral en el core en Rust, con el espectro de la norma del repositorio, combinación modal y direccional, y el resultado como caso de carga utilizable en combinaciones, envolventes y dimensionamiento. Se puede dividir en varios PR, empezando por el motor.

## Qué se hizo

Nervi ya tenía masas (concentradas, consistentes y desde los casos), modal denso y Lanczos con participación y masa efectiva, y la respuesta espectral de una dirección con SRSS y CQC. Este aporte suma lo normativo y lo que hace falta para diseñar con el sismo:

- **`nervi_core::espacial::sismo`** (nuevo):
  - `EspectroAsce7_16`: espectro de diseño de ASCE 7-16 §11.4.6 (ec. 11.4-5 a 11.4-8) dividido por `R/Ie` (§12.9.1.2), con `Cd/Ie` para los desplazamientos. Se evalúa con la fórmula cerrada en cada periodo, sin tabular.
  - `coeficiente_sismico_asce7_16`: `Cs` de §12.8.1.1 (ec. 12.8-2 a 12.8-6) y la ecuación que lo da.
  - `escalado_asce7_16`: factores de §12.9.1.4.1 (fuerzas a `V/Vt` si `Vt < V`) y §12.9.1.4.2 (derivas a `Cs W/Vt` con el `Cs` de 12.8-6).
  - `CombinacionDireccional` (100 % + 30 % de §12.5.3.1(a), otro porcentaje o SRSS de EN 1998-1 §4.3.3.5.1) y `Sismo3d`, la respuesta de varias direcciones escalada y combinada, con sección, diagramas, desplazamientos, reacciones y fuerzas de extremo.
- **`dinamica.rs`**: trait `EspectroDiseno` (lo implementan el espectro por puntos y el de la norma); `analizar_espectro_3d` es genérico sobre él (despacho estático; con `Espectro` da los mismos números).
- **`analisis.rs`**: el sismo en las combinaciones. `envolvente_barra_sismo`, `envolventes_sismo` y `envolventes_sismo_de` (por grupo), `diagrama_combinado_sismo`, `diagramas_combinados_sismo` y `combinar_extremos_sismo`: la combinación `k` es el estado `Σ f·caso + fE·|E|` en cada magnitud. `envolvente_barra` pasa a un núcleo común (`envolvente_barra_con`) que, sin sismo, hace las mismas operaciones en el mismo orden.
- **`nervi-py`** (`src/sismo.rs`, nuevo): `espectro_3d` (ahora recibe el espectro como diccionario y devuelve `cortante_basal_direccion`), `sismo_3d`, `espectro_asce7_16_sa`, `coeficiente_sismico_asce7_16` y `escalado_asce7_16`; `resolver_portico_3d` acepta `sismo` y `factores_sismo`. Contrato de dinámica 3 y contrato 3D 4.
- **Python**: `nervi.dinamica.EspectroASCE7_16` (con `sa`, `sa_elastica`, `T0`, `TS` y `coeficiente_sismico`), `EscaladoASCE7_16`, `ResultadosModal3D.sismo(espectro, direcciones, regla, escalado, ...)` → `ResultadoSismo3D`, y `Modelo3D.resolver(combinaciones=..., sismo={"E": sismo})`, que resuelve cada combinación con `E` como `nombre (+E)` y `nombre (-E)` y traduce los grupos.
- **Banco de tiempos** `scripts/medir_sismo.py`.

## Cómo se verificó

- `crates/nervi-core/tests/sismo_3d.rs` (8 pruebas): el espectro en cada tramo y continuo en `T0`, `TS` y `TL` contra las ecuaciones de la norma calculadas a mano; `Cs` en cada una de las ecuaciones 12.8-2 a 12.8-6; un grado de libertad con el espectro de la norma (`V = m Sa` exacto, Chopra §13.1) con el escalado de fuerzas y de derivas; las reglas de direcciones; dos direcciones en una columna; envolvente con `±E` comparada combinación por combinación, y la misma envolvente bit a bit sin sismo; estados `(+E)` y `(-E)` de nudos, extremos y diagramas.
- `tests/test_sismo_3d.py` (5 pruebas): lo mismo desde Python, con la expansión de combinaciones y grupos y los errores (segundo orden, nombre de caso, sismo de otro modelo).
- **Exactitud**: envolventes, grupos y desplazamientos del edificio de 6×6 vanos y 8 pisos idénticos bit a bit a `main` (comparación cruzada con la versión anterior); `python scripts/medir_diseno.py --comparar` con la referencia guardada antes del cambio: *igual a la referencia*. Las pruebas de dinámica que ya estaban (Chopra 13.12 y 13.13 en `verification/`) siguen en verde con el espectro por puntos.
- **Tiempos** (pórtico de referencia, `medir_diseno.py`): análisis 0,006 s → 0,004 s y diseño 2,03 s → 1,93 s (ruido; el camino sin sismo no cambió). Resolver con envolvente del edificio 6×6×8: 0,073 s → 0,069 s. `medir_sismo.py`: 6×6 vanos y 8 pisos (1064 barras, 12 modos): modal 0,34 s, sismo X+Y escalado 0,05 s, 6 combinaciones con `±E` y envolvente 0,21 s (2 sin sismo: 0,075 s); 10×10 vanos y 20 pisos (6820 barras): modal 0,66 s, sismo 0,35 s, combinaciones con envolvente 1,30 s (sin sismo 0,58 s).
- `cargo fmt`, `cargo clippy -D warnings`, `cargo test -p nervi-core`, `ruff`, `mypy` y `verificar_bitacora.py` en verde. `pytest`: 1252 pasan y 1 falla (`test_vista3d.py::test_flechas_finas_con_su_rotulo`) porque el entorno no tiene PyVista; falla igual en `main`.

## Decisiones tomadas

- **Norma: ASCE 7-16**, la norma de cargas por defecto del proyecto (decisión del 01/12/2026, #20: "siguen el espectro de ASCE 7 para el análisis espectral (C11)"). INPRES-CIRSOC 103 quedó para después: está sin estudiar (`docs/normas.md`) y el espectro por puntos sirve mientras tanto.
- **Sin tablas de la norma**: `SDS`, `SD1`, `TL`, `R`, `Cd`, `Ie`, `S1` y el periodo de `Cs` los da quien proyecta, como con los destinos de C8. Se implementa el método y se cita el artículo.
- **El sismo como estados `(+E)` y `(-E)`**: la respuesta espectral no tiene signo, así que cada combinación con `E` se resuelve dos veces sumando y restando `|fE|·|E|` en cada magnitud. Es la práctica habitual; queda del lado seguro porque los esfuerzos simultáneos de un estado no se corresponden entre sí. Se descartó el "signo del modo dominante" porque cambia con pequeñas variaciones del modelo.
- **Cada estado es una combinación propia** (con su nombre), en vez de un máximo y mínimo por combinación: así las envolventes, los grupos, `res[nombre]` y los diagramas siguen funcionando sin casos especiales y el índice de la combinación que manda dice si fue `+E` o `-E`.
- **Versiones de contrato**: la dinámica sube a 3 (cambia la firma de `espectro_3d`) y el 3D a 4 (argumentos nuevos). Con los datos de antes, los números son los mismos.
- **Firma (DCO)**: Jerónimo Bareiro autorizó por escrito en el hilo del proyecto, el 01/01/2027 a las 22:11 (hora de Asunción), que la IA agregue su firma a los commits de este trabajo ("firma"). Se usó su correo `noreply` de GitHub, como en los aportes anteriores (`AGENTS.md` §3.5).
- No se usaron números de la hoja de ruta ni del `.nrv`; la entrada 2027-01-02-02 la asignó el coordinador.

## Documentación actualizada

- `docs/ESTADO.md` (qué funciona: sismo normativo; contratos 3D 4 y dinámica 3; casos de verificación).
- `docs/convenciones.md` §Dinámica › Sismo normativo.
- `docs/contrato-datos.md` (contrato 3D 4, dinámica 3, `sismo_3d` y funciones de ASCE 7-16).
- `docs/normas.md` (familia `cargas` y pendientes).
- `docs/glosario.md` (espectro de diseño, coeficiente sísmico, escalado, combinación direccional, sismo de diseño).
- `README.md` y sus traducciones (Dinámica).
- `AGENTS.md` y `CONTRIBUTING.md` (banco `scripts/medir_sismo.py`).
- No se tocó `docs/hoja-de-ruta.md`: el avance de C11 lo marca quien mantiene el proyecto. El sitio público no cambia porque la interfaz todavía no lo muestra.

## Pendiente y problemas conocidos

- **Revisión de un ingeniero estructural** (experimental, `AGENTS.md` §4).
- **Ejemplo publicado**: el criterio de salida de #81 pide reproducir un ejemplo resuelto publicado con < 0,5 %. Los ejemplos de FEMA P-751/P-1051 no se pudieron bajar desde este entorno; la verificación de este aporte es contra las ecuaciones de la norma, la solución exacta de un grado de libertad y los ejemplos de Chopra que ya estaban. Falta transcribir uno con su página (`verification/`).
- Excentricidad accidental (§12.8.4.2) y torsión, `ρ` y `Ev` (§12.4), la deriva de piso combinada del sismo (con `Cd/Ie` y el escalado de §12.9.1.4.2), segundo orden con sismo.
- Siguiente PR (motor del edificio): casos `Ex`, `Ey` en el modelo físico, masa sísmica de la norma, combinaciones de ASCE 7-16 §2.3.6 con `E` y el dimensionamiento de vigas y columnas con el sismo; su guardado en el `.nrv` necesita número de módulo o migración del coordinador.
- Interfaz (U16): necesita muestra visual en los dos temas y revisar la guía de usabilidad antes de programarla.
- INPRES-CIRSOC 103.

## Para quien siga

Leé `crates/nervi-core/src/espacial/sismo.rs` y la sección *Sismo normativo* de `docs/convenciones.md`. Para llevarlo al edificio, el punto de entrada es `nervi.idealizacion.ModeloCalculo` (`modal` y `resolver`) y `nervi.design.edificio`, que consume las envolventes por grupo: con `sismo=` ya llegan con los estados `±E`.
