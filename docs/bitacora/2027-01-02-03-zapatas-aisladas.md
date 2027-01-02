# 2027-01-02-03 · Zapatas aisladas con ACI 318-19 y CIRSOC 201-2005

- **Agente:** Claude (Opus 5.5)
- **Pedido por:** Jerónimo Bareiro
- **Rama / PR / commit:** `claude/project-thread-456rfz`
- **Fase de la hoja de ruta:** Fase 10 (fundaciones con los datos del suelo, issue #88). No se tocó la hoja de ruta.

## Qué se pidió

Dimensionar fundaciones con las dos normas de hormigón del proyecto a la vez, empezando por las zapatas aisladas: datos del suelo, combinaciones de servicio para el suelo y mayoradas para el hormigón, tensiones con excentricidad biaxial y despegue, punzonado, cortante en una dirección, flexión y armado y anclaje, en Rust y tomando las reacciones del edificio, sin tocar el análisis ni la interfaz.

## Qué se hizo

- `crates/nervi-core/src/diseno/fundacion/suelo.rs`: tensiones de contacto de una base rígida rectangular sobre un suelo que no toma tracciones, con la resultante en cualquier punto de la base. Dentro del núcleo central es la flexión compuesta cerrada; fuera, el plano `q = a + bx + cy` minimiza la función convexa `½∫max(q,0)² − p·t`, cuyo gradiente es el desequilibrio y cuyo hessiano son las integrales de la zona de contacto, así que el paso de Newton es `p ← H(p)⁻¹ t`, con búsqueda lineal. La zona de contacto es la base recortada por la recta `q = 0` y sus integrales salen de las fórmulas cerradas de Green (sin cuadraturas). Tolerancia 1e-13 relativa en las tres ecuaciones de equilibrio.
- `crates/nervi-core/src/diseno/fundacion/zapata.rs`: `disenar_zapata` (verifica y arma una base dada, con la columna en cualquier punto) y `dimensionar_zapata` (menor base con la relación y el paso pedidos que verifica el suelo y menor altura que cumple el hormigón; si las barras no anclan ni con gancho, agranda la base). Flexión en las caras en todo el ancho con el núcleo de las vigas (`armadura_simple`, `εt ≥ 0,004`), armadura mínima y separación máxima de la norma, separación libre mínima, separación práctica preferida (100 mm por omisión) y banda central del lado corto con `γs = 2/(β+1)`; la armadura paralela al lado largo va abajo. Cortante en una dirección a `d` de las caras con la cuantía colocada. Punzonado en el perímetro a `d/2`, recortado por los bordes (`αs` 40, 30 o 20), con `vu = Vu/Ac + γv Mu c/Jc` en las dos direcciones, el baricentro y los `Jc` del perímetro que queda, y el momento no equilibrado de la columna menos el del suelo dentro del perímetro. Anclaje recto o con gancho desde la cara. Las fallas se informan todas (suelo, contacto o vuelco por combinación, altura útil, punzonado, cortante, flexión y anclaje por dirección).
- `crates/nervi-core/src/diseno/norma.rs`: el trait `NormaHormigon` suma `vc_fundacion`, `vc_punzonado`, `cuantia_minima_fundacion`, `separacion_maxima_fundacion`, `altura_util_minima_fundacion`, `largo_anclaje_recto` y `largo_anclaje_gancho`, con sus artículos en `Aci318_19` y `Cirsoc201_2005`. Los métodos que ya estaban no cambian.
- `crates/nervi-py/src/diseno.rs`: `zapata_disenar` y `zapata_dimensionar` (ampliación compatible del contrato del diseño 5).
- `python/nervi/design/zapatas.py`: API pública tipada (`Suelo`, `Zapata`, `disenar`, `dimensionar` y los resultados como clases de datos); la norma sale de los materiales (`aci318.Materiales` o `cirsoc201.Materiales`).
- `scripts/medir_zapatas.py`: banco de tiempos con `--guardar` y `--comparar`.

## Cómo se verificó

- `crates/nervi-core/tests/zapatas.rs`:
  - Ejemplo 7.I (*base centrada*) de los *Ejemplos de aplicación del Reglamento CIRSOC 201-2005* (INTI-CIRSOC, capítulo 7): `qu` = 276,54 kPa, `Mux` = 295,75 y `Muy` = 311,11 kN·m, cortes a `d` de 280 y 302 kN, `b0` = 3,18 m, `Pu − qu Ao` = 1225 kN y `φVc` = 2067 kN, con menos de 0,2 %. El ejemplo es de una base troncopiramidal, así que no se compara la flexión ni el corte resistente, que dependen del tronco.
  - Ejemplo de zapata aislada que publica el ACI (*318 Example 1*, 12 × 12 ft, resuelto con ACI 318-14): cortante a `d` 231 kip, momento 1005 ft·kip, corte de punzonado 851 kip, `b0` = 198 in y `φVc` = 958 kip despreciando `λs` (§13.2.6.2), `As` = 8,91 in² y `ld` = 28,5 in, con menos de 1 % (el ejemplo redondea `qu` a 6,7 ksf y los coeficientes SI están redondeados).
  - Expresiones simplificadas de anclaje de los *Ejemplos* de INTI-CIRSOC, capítulo 9, reproducidas por la general de §12.2.3 con `(cb+Ktr)/db` = 1,5, y `ldh/db` de los ganchos.
  - Diseño completo con momentos y cortes en las dos direcciones y dimensionado mínimo con las dos normas (5 cm menos de lado o de altura ya no cumple).
- Pruebas unitarias del suelo con soluciones cerradas: flexión compuesta, triángulo de despegue en una dirección (`q_max = 2N / (3B(L/2 − e))`), pirámide de esquina con la resultante a un cuarto de las intersecciones (`q_max = 3N/(8uv)`), equilibrio en despegues generales y errores (sin compresión, vuelco, datos).
- `tests/test_zapatas.py`: la API de Python, la norma por los materiales, el despegue, las fallas, la base rectangular con banda y los errores.
- Diseño de barras sin cambios: `python scripts/medir_diseno.py --guardar` con `main` y `--comparar` con esta rama: **igual a la referencia**. Tiempo del pórtico de referencia (130 barras, 6 combinaciones): 2,40 s en `main` (una corrida) y 1,96 a 2,07 s con esta rama: el ruido de la máquina, no se tocó ese camino.
- Zapatas: 200 bases con 12 combinaciones de servicio y 12 mayoradas, en las dos normas: 3,62 s con la primera versión y 0,64 s después de buscar primero la base solo con el suelo (el diseño entero de una base que no verifica el suelo también la agrandaba), con `--comparar` igual a la referencia.
- `cargo fmt`, `cargo clippy -D warnings`, `cargo test -p nervi-core`, `pytest`, `ruff`, `mypy` en verde.

## Decisiones tomadas

- **Firma (DCO):** Jerónimo Bareiro autorizó por escrito en el hilo del proyecto, el 02/01/2027 a las 01:47 (hora de Asunción), que se firmen en su nombre los commits de este trabajo ("firmalo por mí"). Se firmaron con su nombre y su correo `noreply` de GitHub (`AGENTS.md` §3.5).

- **Cargas como reacciones del análisis** (Z hacia arriba, fuerza del apoyo sobre la estructura), aplicadas en la cara superior de la base: el corte horizontal suma su momento con la altura `h`. Así las combinaciones del edificio entran sin transformar.
- **Presión neta mayorada** para el hormigón (sin el peso propio ni el relleno, que son uniformes), también con despegue si lo hay; **bruta con peso propio** para el suelo en servicio.
- **Efecto de tamaño en ACI 318-19:** por omisión se aplica `λs` (lo conservador); `Suelo(sin_tamano=True)` usa la excepción de §13.2.6.2. Sin armadura de corte vale la opción c de la tabla §22.5.5.1 (`0,66 λs λ ρw^(1/3)`), que en bases con poca cuantía pide bastante más altura que CIRSOC 201-2005 (`√f'c/6`).
- **Separación máxima en ACI 318-19:** `min(2h, 450 mm)` de §8.7.2.2 (losas en dos direcciones), del lado seguro frente a `min(3h, 450 mm)` de §7.7.2.3; la cuantía mínima, 0,0018 de §8.6.1.1. Qué artículo de §13.3 remite a cuáles quedó sin confirmar contra el texto de la norma. En CIRSOC, `min(2,5h, 25db, 300 mm)`, como lo aplican los *Ejemplos* de INTI-CIRSOC en bases. Las dos quedan para la revisión del ingeniero.
- **Anclaje:** `Ktr = 0`, barras inferiores sin epoxi; gancho normal a 90° sin confinamiento (ACI: `ψr = 1,6`, `ψo = 1` solo con recubrimiento lateral de `6db`; CIRSOC: 0,7 con 60 mm de recubrimiento lateral).
- **Elección de barras:** menor área entre los diámetros que entran, anclan y respetan la separación práctica; si no hay, se resigna primero la separación práctica y después el anclaje (y la base queda con la falla).
- No se tocó el análisis ni los módulos de la interfaz, ni el `.nrv` (los datos de fundación se guardarán en su propio módulo cuando lleguen a la interfaz).

## Documentación actualizada

- `docs/ESTADO.md` (qué funciona), `docs/normas.md` (qué decide cada norma en las fundaciones y pendientes), `docs/contrato-datos.md` (funciones nuevas del contrato del diseño 5), `docs/glosario.md` (zapata, tensión admisible, despegue, núcleo central, punzonado, banda central, anclaje), `README.md` y sus traducciones (lo que Nervi hace), `AGENTS.md` y `CONTRIBUTING.md` (banco de tiempos nuevo).
- No se tocaron la hoja de ruta (es de la persona) ni el sitio (todavía no está en la interfaz).

## Pendiente y problemas conocidos

- **Revisión de un ingeniero estructural** (`AGENTS.md` §4): el módulo es experimental.
- Zapatas combinadas, bases troncopiramidales (las de los *Ejemplos* de INTI-CIRSOC), medianeras con viga de equilibrio, plateas y pilotes.
- Vuelco y deslizamiento con coeficientes de seguridad, asientos, aplastamiento en la unión columna-base y pelos de arranque (ACI 318-19 §22.8 y §16.3; CIRSOC 201-2005 §10.17 y §15.8).
- En el punzonado no se toma el brazo del corte horizontal de la columna dentro de la altura del bloque, y la fracción `γv` no usa los ajustes de §8.4.2.2.4 para columnas de borde y de esquina.
- Columnas de acero sobre placa base (otra sección crítica de flexión, §13.2.7.1).
- Datos de fundación en el `.nrv` y la interfaz (etapa *Dimensionamiento*, con muestra visual antes, según la guía de usabilidad).

## Para quien siga

- Empezar por `nervi_core::diseno::fundacion` (el módulo explica el método) y `crates/nervi-core/tests/zapatas.rs`. Para una norma nueva, sumar los siete métodos de fundaciones del trait `NormaHormigon`. Las zapatas combinadas reutilizan `suelo::contacto` tal cual (es para cualquier resultante) y el punzonado por columna.
