# 2026-12-15-03 · Casos Lr, S, H y W del edificio y sus combinaciones

- **Agente:** Claude (Opus 5.5)
- **Pedido por:** Jerónimo Bareiro (15/12/2026)
- **Rama / PR / commit:** `claude/project-thread-1mhi8x`
- **Fase de la hoja de ruta:** Fase 7, modelo de cálculo generado desde el edificio (#74); issue #150. Es la base de #164 (reducción de la sobrecarga) y de viento y sismo (#80, C11).

## Qué se pidió

Issue #150: el edificio solo tenía los casos `D` y `L`. Sumar `Lr` (sobrecarga de techo), `S` (nieve), `H` (empuje de suelo) y `W` (viento), con cargas por piso o por elemento, y las combinaciones de la norma de cargas con todos ellos.

## Qué se hizo

- **Formato** (`nervi/formato/fisico.py`, `fisico` 5): pisos y losas suman `techo` y `nieve` (kN/m², ≥ 0; la de la losa reemplaza a la del piso), los pisos `viento = [Fx, Fy]` (kN) y los muros `empuje = [p_cabeza, p_base]` (kN/m², positiva hacia la izquierda de `p1` → `p2`). `edificio` 2 (`nervi/formato/edificio.py`) admite los casos nuevos en las combinaciones propias y en la masa. Migraciones 4 → 5 y 1 → 2 sin cambios (`migraciones.py`), archivos de referencia `fisico-v5.nrv` y `edificio-v2.nrv`.
- **API** (`nervi/fisico.py`): `agregar_piso(..., techo=, nieve=, viento=)`, `agregar_losa(..., techo=, nieve=)` y `agregar_muro(..., empuje=)`. `editar` ya las acepta. El servidor MCP las toma de las firmas, así que `editar_edificio` ya las ofrece.
- **Reparto** (`nervi/reparto.py`): `CASOS` suma `techo` y `nieve`; el reparto en Rust ya trabajaba con cualquier cantidad de casos y cada caso es una columna independiente, así que los tres de antes dan los mismos números.
- **Modelo generado** (`nervi/idealizacion.py`): `CASOS` es ahora el diccionario de todos los casos posibles (`D`, `L`, `Lr`, `S`, `H`, `Wx`, `Wy`), `casos_de(mf)` dice cuáles usa un edificio y `ModeloCalculo.casos` los que tiene el modelo. `Lr` y `S` vienen del reparto como `L`; `Wx` y `Wy` son la fuerza de cada piso en el maestro de su diafragma (error claro si el piso no tiene losas); `H` es una carga trapezoidal horizontal sobre la columna ancha equivalente del muro, `q(z) = p(z) · largo`. `combinaciones(norma, casos)` genera las de la norma para esos casos, con `Wx` y `Wy` de tipo `W`.
- **Combinaciones** (`nervi/design/combinaciones.py`, `normas/aci318_19.py`): tipo de carga `H` nuevo. Cada combinación de resistencia con `H` sale dos veces, con 1,6 H (suma) y con 0,9 H (se opone, empuje permanente) o sin H (`empuje_permanente=False`); en servicio, 1,0 H. Fuente: ASCE 7-16 §2.3.1 y ACI 318-19 §5.3.8. Sin casos `H`, el generador da exactamente las mismas combinaciones que antes.
- **Proyecto** (`nervi/proyecto.py`): `casos_edificio()`; `combinaciones_edificio()` y `nombres_resultado()` usan los casos del edificio.
- **Interfaz**, solo para que lo nuevo se vea donde ya se listaban los casos: el árbol de *Cargas* y *Cálculo* (`gui/etapas.py`) lista los casos del edificio con su nombre y las cargas por piso suman `Lr`, `S` y `W` cuando las hay; la vista de cargas de la planta (`gui/edificio.py`) suma *Techo (Lr)* y *Nieve (S)* al selector, y el rótulo de la losa y la tabla del apoyo muestran techo y nieve solo si alguna losa las tiene. No hay controles nuevos para editarlas: eso espera su muestra visual.
- Pruebas: `tests/test_casos_edificio.py` (13 pruebas) y las de compatibilidad de `fisico-v5`, `edificio-v2` y las migraciones.

## Cómo se verificó

- **Exactitud:** se guardaron antes del cambio los diagramas, desplazamientos, reacciones, la envolvente y el reparto de tres edificios (el de `examples/edificio_fisico.py` y los del banco de 4 × 3 y 10 × 6 vanos) con sus casos y combinaciones, y después del cambio dan **lo mismo bit a bit** (comparación con `numpy.array_equal`). `medir_diseno.py` no aplica (es el pórtico plano y no cambió).
- **Equilibrio exacto** en el edificio de `fisico-v5.nrv`: `Lr` = 0,96 kN/m² · 60 m² = 57,6 kN, `S` = 39 kN (con la nieve propia de una losa), `H` = (5 + 30) / 2 · 9 m · 5 m = 787,5 kN en x, `Wx` = 30 kN y `Wy` = 18 kN. En las pruebas: `Lr` y `S` con el valor de `L` dan sus mismos números bit a bit; la resultante y el momento del empuje en m y en mm; el signo del empuje; el viento en el diafragma.
- **Banco de tiempos** (`scripts/medir_modelo_calculo.py`, 2420 columnas, 4400 vigas, 2000 losas): generar el modelo, mejor de 5, 0,137 a 0,139 s antes y 0,131 a 0,140 s después; el reparto solo, 0,019 a 0,020 s antes y 0,021 s después (`medir_reparto.py`: 0,018 s antes y después). Es ruido de la máquina: un edificio con solo `D` y `L` hace el mismo trabajo. Un edificio con techo, nieve y viento en los dos sentidos tiene 30 combinaciones en vez de 2 y el cálculo crece con ellas (banco de 10 × 6 vanos: 0,21 s con `D` y `L`, 1,9 s con `D`, `L`, `Lr`, `S`, `Wx` y `Wy`, con envolvente).
- `pytest`: 883 pasan, 14 se saltean; falla `test_vista3d.py::test_flechas_finas_con_su_rotulo` porque este entorno no tiene PyVista (falla igual sin el cambio). `ruff check`, `ruff format --check` y `mypy` en verde. No se tocó Rust.

## Decisiones tomadas

- **Firma DCO:** Jerónimo Bareiro autorizó por escrito, en el hilo del proyecto el 15/12/2026 (tarjeta «¿Firmo el commit del PR #168 (DCO) en tu nombre?», opción «Sí, firmalo»), que el agente agregue su `Signed-off-by` (con su correo `noreply` de GitHub) al commit de este PR.
- **Casos solo si se usan.** Si el modelo tuviera siempre los siete casos, un edificio con solo `D` y `L` pasaría de 2 a 60 combinaciones, con nombres nuevos y 30 veces el cálculo. Así, todo lo que ya existía queda igual.
- **Viento por piso en el diafragma**, como fuerzas que da quien proyecta. Calcularlas con ASCE 7 (presiones, excentricidad del caso 2) es el #80; acá no se inventa ese cálculo. Sin losa no hay diafragma: se avisa con un error en vez de repartir la fuerza de una forma arbitraria.
- **Empuje como presión dada en la cabeza y la base del muro.** Calcularla con los datos del suelo es el #151. El signo da el lado, para no agregar otra clave.
- **H con las dos variantes** (1,6 y 0,9) en vez de pedirle a quien proyecta que diga si suma o se opone: el efecto cambia de signo de un esfuerzo a otro y la envolvente toma la que manda. Duplica las combinaciones solo si hay `H`.
- La masa del modal sigue siendo `D` (ASCE 7-16 §12.7.2); la nieve que entra en el peso sísmico la agrega quien proyecta en `edificio.json`.
- `reparto.cargas_losa` devuelve ahora también `techo` y `nieve` (en cero si no hay); se actualizó la prueba que comparaba el diccionario entero.

## Documentación actualizada

- `docs/ESTADO.md`: lo que funciona ahora y lo que falta.
- `docs/formato-nrv.md`: `fisico` 5 y `edificio` 2 (§4f, §4g, tabla de módulos e historial de versiones).
- `docs/convenciones.md` §Modelo de cálculo generado: casos de carga y combinaciones del edificio.
- `docs/normas.md`: combinaciones con `H` y pendientes.
- `docs/glosario.md`: techo, nieve, viento y empuje de suelo.
- `tests/datos/nrv/README.md`: los dos archivos de referencia nuevos.
- No hizo falta tocar README, sitio, `CONTRIBUTING.md` ni `AGENTS.md`: no cambia cómo se instala ni las reglas, y todavía no se puede editar desde la ventana. La hoja de ruta no se tocó (la cambia quien mantiene el proyecto).

## Pendiente y problemas conocidos

- **Interfaz (con muestra visual antes):** editar techo, nieve y viento por piso y el empuje de cada muro en las tablas y en Propiedades, y dibujar las fuerzas de viento y el empuje en la vista de cargas.
- El viento no lleva excentricidad (torsión accidental) ni se reparte por fachada: llega con #80. El empuje no se calcula desde el suelo: #151.
- `F`, `R`, `T` y `E` del edificio siguen sin cargas propias; el sismo es C11.
- Revisión de un ingeniero estructural de las combinaciones con `H` (módulo experimental).

## Para quien siga

- #164 (reducción de la sobrecarga) puede trabajar sobre `L` sabiendo que la de techo ya es otro caso (`Lr`).
- Para sumar otro caso al edificio: agregalo a `idealizacion.CASOS` y `TIPOS_CASO`, decí en `casos_de` cuándo existe y poné sus cargas en `generar`; `formato.edificio.CASOS` y una versión nueva de los módulos que lo guarden.
