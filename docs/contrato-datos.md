# Contrato de datos Rust ↔ Python (versión 2)

Función: `nervi._core.resolver_portico_2d(version, coords, conectividad, props, liberaciones, restricciones, resortes, cargas_nodales, cargas_barra, despl_impuestos, n_estaciones=11, combinaciones=None)`.

Reglas:

- Todos los arreglos son NumPy con la forma y el tipo indicados. Rust verifica cada forma y lanza `ValueError` con el nombre del arreglo si no coincide.
- `version` debe ser `nervi._core.VERSION_CONTRATO`. Cualquier cambio incompatible del contrato incrementa este número.
- El cálculo se hace con el GIL liberado.
- `n_casos` se deduce de `cargas_nodales.shape[0]`.

## Entrada

| Arreglo | dtype | Forma | Contenido |
|---|---|---|---|
| `coords` | float64 | `(n_nudos, 2)` | `[x, y]` |
| `conectividad` | int64 | `(n_barras, 2)` | `[nudo_i, nudo_j]` |
| `props` | float64 | `(n_barras, 3)` | `[E, A, I]` |
| `liberaciones` | uint8 | `(n_barras, 6)` | 1 = fuerza de extremo liberada `(N_i, V_i, M_i, N_j, V_j, M_j)` |
| `restricciones` | uint8 | `(n_nudos, 3)` | 1 = GDL restringido `(ux, uy, rz)` |
| `resortes` | float64 | `(n_nudos, 3)` | rigidez de apoyo elástico `(kx, ky, krz)` |
| `cargas_nodales` | float64 | `(n_casos, n_nudos, 3)` | `[Fx, Fy, Mz]` globales |
| `cargas_barra` | float64 | `(n_cargas, 10)` | `[caso, barra, tipo, ejes, a, vx, vy, b, vx2, vy2]` |
| `despl_impuestos` | float64 | `(n_casos, n_nudos, 3)` | asentamientos; solo se usan en GDL restringidos |
| `combinaciones` (opcional) | float64 | `(n_comb, n_casos)` | factores de cada combinación lineal de casos |

`cargas_barra`: `tipo` 0 = uniforme en toda la luz (`vx, vy` = `qx, qy`, `a` se ignora), 1 = puntual a la distancia `a` del nudo `i` (`vx, vy` = `px, py`), 2 = trapezoidal entre `a` y `b` (distancias desde el nudo `i`, `0 ≤ a < b ≤ L`), que vale `vx, vy` = `qx1, qy1` en `a` y `vx2, vy2` = `qx2, qy2` en `b`. 3 = térmica en toda la barra: `a` = `α` (coeficiente de dilatación), `vx` = `ΔT` uniforme, `vy` = `ΔT_g` = `T(cara -y) - T(cara +y)`, `b` = `h` (canto; puede ser 0 si `ΔT_g = 0`); `ejes` se ignora. 4 = momento concentrado a la distancia `a` del nudo `i` (`0 ≤ a ≤ L`): `vx` = `Mz`, antihorario positivo; `ejes` se ignora. Las columnas que un tipo no usa se ignoran (conviene dejarlas en 0). `ejes` 0 = local, 1 = global.

### Historial de versiones

| Versión | Cambio |
|---|---|
| 1 | Versión inicial: `cargas_barra` con 7 columnas, tipos 0 y 1. |
| 2 | `cargas_barra` pasa a 10 columnas (`b, vx2, vy2`) y se agrega el tipo 2, carga trapezoidal o uniforme parcial (issue #2). Un arreglo de 7 columnas se rechaza con `ValueError`. |
| 2 (ampliación compatible) | Argumento opcional `combinaciones` y salida `diagramas_combinaciones` (issue #21). |
| 2 (ampliación compatible) | Tipo 3, acción térmica (issue #4). No cambia la forma de ningún arreglo: los datos válidos de antes siguen valiendo, por eso no se sube la versión. |
| 2 (ampliación compatible) | Tipo 4, momento concentrado en el tramo (issue #3). Tampoco cambia la forma de ningún arreglo. |

## Salida

Diccionario:

| Clave | Forma | Contenido |
|---|---|---|
| `desplazamientos` | `(n_casos, n_nudos, 3)` | `[ux, uy, rz]` globales |
| `reacciones` | `(n_casos, n_nudos, 3)` | `[Rx, Ry, Mz]` globales; cero en GDL libres |
| `fuerzas_extremo` | `(n_casos, n_barras, 6)` | fuerzas sobre la barra en ejes locales |
| `gdl_sin_rigidez` | lista de `(nudo, "ux"/"uy"/"rz")` | GDL fijados automáticamente |
| `condicion` | float | número de condición estimado (norma 1) de la matriz de rigidez escalada por su diagonal ([`nervi_core::solucion`](../crates/nervi-core/src/solucion.rs)); no depende de las unidades. Agregado compatible, sin cambio de versión (entrada 2026-12-08-03) |
| `diagramas` | lista (por caso) de diccionarios | arreglos planos `barra, x, N, V, M, u, v` |
| `diagramas_combinaciones` | lista (por combinación) de diccionarios | igual que `diagramas`, exactos por superposición; todas las combinaciones usan las **mismas estaciones** por barra (puntos de carga de todos los casos y cortante nulo de cada combinación), para comparar punto a punto. Vacía sin `combinaciones` |

## Errores

| Excepción | Cuándo |
|---|---|
| `ValueError` | formas incorrectas, índices fuera de rango, propiedades no positivas, barras de longitud nula, combinaciones de liberaciones inestables |
| `nervi.MecanismoError` | estructura inestable (falta de apoyos o articulaciones de más), o carga sobre un GDL sin rigidez |
| `nervi.CondicionamientoError` | estructura estable pero con la matriz de rigidez tan mal condicionada (número de condición de la matriz escalada de `1e12` o más, por ejemplo barras con rigidez exagerada) que los esfuerzos perderían casi todas sus cifras. Trae el atributo `condicion` (float). Agregado compatible (entrada 2026-12-08-03) |

`nervi.MecanismoError` trae además estos atributos (issue #9), que no cambian la versión del contrato porque son un agregado compatible:

| Atributo | Tipo | Contenido |
|---|---|---|
| `nudo` | `int` o `None` | nudo que más se mueve en el primer modo de mecanismo, o el nudo cargado sin rigidez; `None` si no se pudo localizar |
| `gdl` | `"ux"`, `"uy"`, `"rz"` o `None` | GDL de ese nudo (una traslación, salvo que el modo solo tenga giros) |
| `modos` | lista de listas de `(nudo, gdl, valor)` | modos de mecanismo (hasta 6), cada uno normalizado para que el GDL principal valga 1; solo las componentes con valor absoluto de al menos 1e-6. Vacía para la carga sin rigidez |

# Contrato de datos del pórtico espacial (versión 3D 4)

Función: `nervi._core.resolver_portico_3d(version, coords, conectividad, props, referencias, liberaciones, restricciones, resortes, cargas_nodales, cargas_barra, despl_impuestos, n_estaciones=11, brazos=None, diafragmas=None, maestros=None)` (issues #12, #13 y #14).

Se versiona aparte con `nervi._core.VERSION_CONTRATO_3D` (hoy 4), para que agregar el pórtico espacial no cambie el contrato plano: `resolver_portico_2d` y `VERSION_CONTRATO = 2` siguen iguales. Mismas reglas que arriba: NumPy con forma y tipo fijos, `ValueError` con el nombre del arreglo si una forma no coincide, GIL liberado durante el cálculo y `n_casos` deducido de `cargas_nodales`. Ejes y signos en [`convenciones.md`](convenciones.md) §Pórtico espacial.

## Entrada

| Arreglo | dtype | Forma | Contenido |
|---|---|---|---|
| `coords` | float64 | `(n_nudos, 3)` | `[x, y, z]`, Z vertical hacia arriba |
| `conectividad` | int64 | `(n_barras, 2)` | `[nudo_i, nudo_j]` |
| `props` | float64 | `(n_barras, 6)` | `[E, G, A, Iy, Iz, J]` |
| `referencias` | float64 | `(n_barras, 3)` | vector de referencia del plano `x`–`y` local, en globales; una fila de ceros aplica la regla por defecto |
| `liberaciones` | uint8 | `(n_barras, 12)` | 1 = fuerza de extremo liberada `(N, Vy, Vz, T, My, Mz)` en `i` y luego en `j` |
| `restricciones` | uint8 | `(n_nudos, 6)` | 1 = GDL restringido `(ux, uy, uz, rx, ry, rz)` |
| `resortes` | float64 | `(n_nudos, 6)` | rigidez de apoyo elástico `(kx, ky, kz, krx, kry, krz)` |
| `cargas_nodales` | float64 | `(n_casos, n_nudos, 6)` | `[Fx, Fy, Fz, Mx, My, Mz]` globales |
| `cargas_barra` | float64 | `(n_cargas, 12)` | `[caso, barra, tipo, ejes, a, b, qx1, qy1, qz1, qx2, qy2, qz2]` |
| `despl_impuestos` | float64 | `(n_casos, n_nudos, 6)` | asentamientos; solo se usan en GDL restringidos |
| `brazos` (opcional) | float64 | `(n_barras, 6)` | brazos rígidos `[bix, biy, biz, bjx, bjy, bjz]` en globales, del nudo a la cara; `None` o ceros = sin brazos |
| `diafragmas` (opcional) | int64 | `(n_nudos,)` | índice del diafragma rígido de cada nudo; -1 = ninguno |
| `maestros` (opcional) | int64 | `(n_diafragmas,)` | nudo maestro de cada diafragma; se da junto con `diafragmas` |
| `combinaciones` (opcional) | float64 | `(n_combinaciones, n_casos)` | factor de cada caso en cada combinación; se resuelven junto con los casos (versión 3) |
| `envolvente` (opcional) | bool | — | `True` agrega la salida `envolvente`; necesita `combinaciones`. Agregado compatible (entrada 2026-12-10-01) |
| `grupos` (opcional) | lista de listas de int | — | filas de `combinaciones` de cada grupo; agrega la salida `envolventes_grupo`. Agregado compatible (entrada 2026-12-22-16) |

`cargas_barra`: `tipo` 0 = uniforme en toda la luz (`q1`; `a`, `b` y `q2` se ignoran), 1 = puntual `q1 = (px, py, pz)` a la distancia `a` del nudo `i`, 2 = trapezoidal entre `a` y `b` (`0 ≤ a < b ≤ L`) que vale `q1` en `a` y `q2` en `b`. `ejes` 0 = local, 1 = global. Un arreglo con otro número de columnas se rechaza con `ValueError`.

## Salida

| Clave | Forma | Contenido |
|---|---|---|
| `desplazamientos` | `(n_casos + n_combinaciones, n_nudos, 6)` | `[ux, uy, uz, rx, ry, rz]` globales |
| `reacciones` | `(n_casos + n_combinaciones, n_nudos, 6)` | `[Rx, Ry, Rz, Mx, My, Mz]` globales; cero en GDL libres |
| `fuerzas_extremo` | `(n_casos + n_combinaciones, n_barras, 12)` | fuerzas sobre la barra en ejes locales, `[Fx, Fy, Fz, Mx, My, Mz]` en `i` y en `j` |
| `ejes` | `(n_barras, 3, 3)` | filas: versores `x, y, z` locales de cada barra en globales |
| `gdl_sin_rigidez` | lista de `(nudo, "ux"…"rz")` | GDL fijados automáticamente |
| `condicion` | float | número de condición estimado (norma 1) de la matriz de rigidez escalada por su diagonal; no depende de las unidades. Agregado compatible (entrada 2026-12-08-03) |
| `diagramas` | lista (por caso y después por combinación) de diccionarios | arreglos planos `barra, x, N, Vy, Vz, T, My, Mz, u, v, w, rx` (`u, v, w` desplazamientos y `rx` giro de torsión, en ejes locales); estaciones equidistantes, puntos de carga y puntos donde `Vy` o `Vz` se anulan |

| `envolvente` (solo con `envolvente=True`) | diccionario de arreglos planos | `barra`, `x`, `lado_derecho` (bool) y, por cada esfuerzo `E` de `N, Vy, Vz, T, My, Mz`, `E_max`, `E_min` (float64) y `E_max_comb`, `E_min_comb` (int64, fila de `combinaciones` que da el extremo; a igual valor, la primera). Ordenado por barra y, dentro de cada una, por `x` (en una puntual, primero el lado izquierdo). Agregado compatible (entrada 2026-12-10-01) |
| `envolventes_grupo` (solo con `grupos`) | lista de diccionarios | una `envolvente` por grupo, con `E_max_comb` y `E_min_comb` como filas de `combinaciones` (no del grupo) |

Las combinaciones van después de los casos, en el orden de las filas de `combinaciones`. Sus desplazamientos, reacciones y fuerzas de extremo son la suma de los casos con sus factores, en el orden de los casos. Sus diagramas tienen estaciones propias (las equidistantes, los puntos de carga de los casos con factor distinto de cero y los puntos donde `Vy` o `Vz` **de la combinación** se anulan) y cada sección se evalúa exacta sumando los casos en ella, sin interpolar (`Resultados3d::diagrama_combinado`). Los diagramas de todas las barras se calculan en paralelo por barra; el resultado no depende de la cantidad de hilos.

La envolvente (`Resultados3d::envolvente_barra`) toma en cada barra la unión de las estaciones de todas las combinaciones, así que el máximo y el mínimo de cada combinación están entre ellas, y en cada estación evalúa todas las combinaciones exactas por superposición. Con una sola combinación da sus mismas estaciones y valores. Se calcula en paralelo por barra.

Errores: los mismos que en el plano. `MecanismoError.gdl` puede valer además `"uz"`, `"rx"` o `"ry"`.

## Deformada a lo largo de las barras (`deformada_3d`)

`deformada_3d(version, modelo, desplazamientos, factores, n_tramos=12, axiles=None)` (Idea 13, ventana de deformada), con la misma versión del contrato 3D y el diccionario `modelo` de `Modelo3D.arreglos()`. Se agregó el 28/12/2026 sin cambiar la versión: las demás funciones no cambian.

- `desplazamientos (n_nudos, 6)`: los de los nudos en globales (un caso, una combinación o un modo).
- `factores (n_casos,)` o más corto: multiplican las cargas en el tramo de cada caso (los que faltan valen cero; vacío para un modo).
- `axiles (n_barras,)` (opcional): los de la matriz geométrica de una combinación P-Δ (`axiles_geometricos` de `pdelta_3d`); cambian los desplazamientos de los GDL liberados.
- `n_tramos` de 1 a 1000.

Devuelve, con `P = n_barras · (n_tramos + 1)` puntos en el orden de las barras: `barra (P,)` (int64), `x (P,)` (abscisa sobre la parte flexible, desde la cara `i`), `posicion`, `desplazamiento` y `giro (P, 3)` en globales, `valores (P, 6)` (`|U|, Ux, Uy, Uz`, giro `θz` alrededor de Z y deriva de la barra), `deriva (n_barras,)` (`√(Δux² + Δuy²) / |Δz|` entre los nudos de una columna, la barra cuya proyección vertical supera a la horizontal; `NaN` en las demás), `extremos (6, 2)` (punto y valor con signo del mayor valor absoluto de cada variable; `-1` y `NaN` si no tiene) y `n_tramos`.

Cada punto es la elástica exacta del elemento: Hermite de los desplazamientos de extremo (con los liberados por condensación) más la flecha de la barra biempotrada bajo sus cargas, igual que `u, v, w` de los diagramas; los giros de flexión son la derivada exacta de esa elástica (`elemento::giro_biempotrada`) y el de torsión es lineal. Se calcula en paralelo por barra; el resultado no depende de la cantidad de hilos.

### Historial de versiones (3D)

| Versión | Cambio |
|---|---|
| 1 | Versión inicial (issues #11 y #12): cargas uniformes, puntuales y trapezoidales. |
| 2 | Brazos rígidos (`brazos`, #13) y diafragmas rígidos (`diafragmas`, `maestros`, #14), opcionales: un modelo sin ellos da lo mismo que en la versión 1. Con brazos, `L`, las cargas en el tramo, los diagramas y las fuerzas de extremo se refieren a la parte flexible, entre las caras. |
| 3 | Combinaciones resueltas junto con el modelo (`combinaciones`, opcional; tarea C4, #21 en 3D). Sin ellas, la salida es la de la versión 2, bit a bit. |
| 4 | Sismo en las combinaciones (C11, #81): `sismo` (el diccionario de `sismo_3d`, ver el contrato de dinámica) y `factores_sismo (n_combinaciones,)`, opcionales y juntos. La combinación `k` es el estado `Σ f·caso + factores_sismo[k]·E`, con `E` el sismo combinado en valores absolutos: cada magnitud (desplazamientos, reacciones, fuerzas de extremo, diagramas en las estaciones de la combinación y envolventes, también por grupo) suma `factores_sismo[k]·|E|`. Una combinación de la norma con `±E` llega como dos filas, una con cada signo (`Modelo3D.resolver` las arma). Los desplazamientos de extremo de esas combinaciones son los de la parte estática. Sin sismo, o con factor 0, la salida es la de la versión 3, bit a bit. |

# Contrato de datos de la dinámica del pórtico espacial (versión 3)

Funciones: `nervi._core.resolver_modal_3d(version, modelo, masas_nodales, masas_lineales, masas_casos, gravedad, tipo_masa, n_modos, metodo=0)`, `nervi._core.espectro_3d(version, modelo, omegas, modos, inercias, espectro, direccion, amortiguamiento, combinacion, n_estaciones=11)` (issues #16, #17 y #18) y, desde la versión 3 (C11, #81), `sismo_3d(version, modelo, sismo, n_estaciones=11)`, más las funciones de la norma `espectro_asce7_16_sa(parametros, periodos)`, `coeficiente_sismico_asce7_16(parametros, periodo, s1)` y `escalado_asce7_16(parametros, periodo, s1, peso, v_modal)`, que no llevan versión.

Se versiona aparte con `nervi._core.VERSION_CONTRATO_DINAMICA` (hoy 3). `modelo` es un diccionario con los arreglos de entrada del contrato 3D (las claves de la tabla de arriba, lo que devuelve `Modelo3D.arreglos()`; `brazos`, `diafragmas` y `maestros` pueden faltar); los dos contratos anteriores no cambian. Convenciones en [`convenciones.md`](convenciones.md) §Dinámica.

## Entrada de `resolver_modal_3d`

| Argumento | dtype | Forma | Contenido |
|---|---|---|---|
| `masas_nodales` | float64 | `(n_nudos, 6)` | `[mx, my, mz, Jx, Jy, Jz]` globales |
| `masas_lineales` | float64 | `(n_barras,)` | masa por unidad de longitud de cada barra |
| `masas_casos` | float64 | `(n_casos,)` | factor de cada caso para convertir sus cargas verticales en masa (0 = no se usa) |
| `gravedad` | float | — | en las unidades del modelo |
| `tipo_masa` | int | — | 0 = concentrada, 1 = consistente |
| `n_modos` | int | — | cantidad de modos pedidos (al menos 1) |
| `metodo` | int | — | 0 = automático, 1 = denso, 2 = Lanczos |

## Salida de `resolver_modal_3d`

| Clave | Forma | Contenido |
|---|---|---|
| `omegas`, `periodos`, `frecuencias` | `(n_modos,)` | `ω`, `T = 2π/ω`, `f = 1/T`, de menor a mayor frecuencia |
| `modos` | `(n_modos, n_nudos, 6)` | formas modales normalizadas a masa, globales |
| `inercias` | `(n_modos, n_nudos, 6)` | `M φ` de cada modo en los GDL independientes libres (cero en los restringidos; con diafragma, la parte horizontal del piso está en el maestro) |
| `factores_participacion` | `(n_modos, 3)` | `Γ` en X, Y y Z |
| `masas_efectivas` | `(n_modos, 3)` | `Γ²` en X, Y y Z |
| `masa_total` | `(3,)` | `rᵀ M r` en X, Y y Z |
| `n_gdl_masa` | int | GDL libres con masa |
| `metodo` | `"denso"` o `"lanczos"` | método usado |
| `gdl_sin_rigidez` | lista de `(nudo, gdl)` | GDL libres sin rigidez ni masa fijados automáticamente |
| `condicion` | float | número de condición estimado (norma 1) de la matriz de rigidez escalada por su diagonal ([`nervi_core::solucion`](../crates/nervi-core/src/solucion.rs)); no depende de las unidades. Agregado compatible, sin cambio de versión (entrada 2026-12-08-03) |
| `diafragmas` | lista de diccionarios | por diafragma: `maestro`, `masa` `[mx, my]`, `centro_masa` `[x, y]` e `inercia` alrededor del eje vertical por el centro de masa |

## Entrada y salida de `espectro_3d`

`omegas (n_modos,)`, `modos` e `inercias (n_modos, n_nudos, 6)` son los de `resolver_modal_3d` con el mismo modelo. `espectro` es un diccionario: `{"tipo": "puntos", "periodos", "aceleraciones"}` (float64, mismo largo, periodos estrictamente crecientes y aceleraciones no negativas) o `{"tipo": "ASCE 7-16", "SDS", "SD1", "TL", "R", "Cd", "Ie", "g"}` (todos positivos; `SDS` y `SD1` en `g`, `g` en las unidades del modelo). `direccion` (float64 `(3,)`), `amortiguamiento` en `[0, 1)` y `combinacion` 0 = SRSS, 1 = CQC.

| Clave | Forma | Contenido |
|---|---|---|
| `desplazamientos`, `reacciones` | `(n_nudos, 6)` | combinados, valores absolutos |
| `fuerzas_extremo` | `(n_barras, 12)` | combinadas, valores absolutos |
| `cortante_basal` | `(3,)` | combinación de los cortantes basales de cada modo |
| `cortante_basal_direccion` | float | combinación de la proyección del cortante de cada modo sobre la dirección unitaria de la excitación (el `Vt` de ASCE 7-16 §12.9.1.4) |
| `cortante_basal_modal` | `(n_modos, 3)` | suma de reacciones de cada modo, con signo |
| `aceleraciones`, `factores` | `(n_modos,)` | `Sa(Tₙ)` y `Γₙ` en la dirección de excitación |
| `correlacion` | `(n_modos, n_modos)` | coeficientes `ρᵢⱼ` (identidad en SRSS) |
| `diagramas` | diccionario | como un caso de `resolver_portico_3d`, combinado, en `n_estaciones` estaciones equidistantes por barra |

## Sismo de diseño: `sismo_3d` y las funciones de la norma

`sismo` es un diccionario con `omegas`, `modos` e `inercias` (los modos), `espectro` (como en `espectro_3d`), `direcciones (k, 3)`, `factores_fuerzas (k,)` y `factores_desplazamientos (k,)` (positivos: escalan esfuerzos, fuerzas y reacciones, y desplazamientos y giros de cada dirección), `amortiguamiento`, `combinacion` (0 = SRSS, 1 = CQC entre modos), `regla` (0 = SRSS entre direcciones, 1 = porcentaje) y `porcentaje` en `[0, 1]` (0,3 para el 100 % + 30 %). Devuelve `desplazamientos, reacciones (n_nudos, 6)`, `fuerzas_extremo (n_barras, 12)` y `diagramas` (en `n_estaciones` equidistantes) combinados entre direcciones, en valores absolutos, y `cortante_basal (k, 3)`, el de cada dirección ya escalado. El mismo diccionario va en `resolver_portico_3d(..., sismo=, factores_sismo=)` (contrato 3D 4).

- `espectro_asce7_16_sa(parametros, periodos (n,))`: `sa (n,)` (`Sa·g·Ie/R`) y `sa_elastica (n,)` (en `g`), `T0` y `TS`. `parametros` es el diccionario del espectro de ASCE 7-16.
- `coeficiente_sismico_asce7_16(parametros, periodo, s1)`: `Cs`, `ecuacion` (`"12.8-2"` a `"12.8-6"`) y `Cs_campo_cercano`.
- `escalado_asce7_16(parametros, periodo, s1, peso, v_modal)`: lo anterior más `V`, `Vt`, `factor_fuerzas`, `factor_derivas` y `factor_desplazamientos`.

Errores: `ValueError` por datos inválidos (masas negativas, modelo sin masa, espectro mal definido, parámetros de la norma no positivos, peso o cortante modal nulos) y `MecanismoError` si la estructura es inestable o hay masa en un GDL sin rigidez.

### Historial de versiones (dinámica)

| Versión | Cambio |
|---|---|
| 1 | Versión inicial (issues #16, #17 y #18): masas nodales, lineales y desde casos; modal denso y Lanczos; espectro con SRSS y CQC. |
| 2 | El modelo admite brazos rígidos y diafragmas (contrato 3D 2); `resolver_modal_3d` devuelve además `diafragmas`, y las `inercias` se dan en los GDL independientes. |
| 3 | Sismo normativo (C11, #81): `espectro_3d` recibe el espectro como diccionario (por puntos o de ASCE 7-16) en lugar de `periodos_espectro` y `aceleraciones_espectro`, y devuelve `cortante_basal_direccion`; nuevas `sismo_3d` y las funciones de ASCE 7-16. Con el mismo espectro por puntos, los números son los de la versión 2, bit a bit. |

# Contrato de datos del segundo orden (versión 1)

Funciones (issue #19, tarea C6), con el diccionario `modelo` del contrato 3D. Se versionan con `nervi._core.VERSION_CONTRATO_SEGUNDO_ORDEN` (hoy 1); los contratos anteriores no cambian. Convenciones en [`convenciones.md`](convenciones.md) §Segundo orden.

- `pdelta_3d(version, modelo, combinaciones, n_estaciones=11, envolvente=False, grupos=None)`: `combinaciones (n_comb, n_casos)` son los factores. Devuelve `desplazamientos` y `reacciones (n_comb, n_nudos, 6)`, `fuerzas_extremo (n_comb, n_barras, 12)`, `diagramas` (uno por combinación, como en el contrato 3D), `iteraciones` (pasos de cada combinación, contando el lineal), `axiles_geometricos (n_comb, n_barras)` (axiles de la matriz geométrica con que convergió cada combinación, para `deformada_3d`; agregado el 28/12/2026 sin cambiar la versión), `condicion` y, si se pide, `envolvente`. `grupos` (opcional, listas de índices de combinaciones, como en `resolver_portico_3d`) agrega `envolventes_grupo`, la envolvente P-Δ de cada grupo. Se agregó el 23/12/2026 sin cambiar la versión: sin `grupos` todo sigue igual.
- `pandeo_3d(version, modelo, factores, n_modos, matriz)`: `factores (n_casos,)`; `matriz` 0 = P-Δ, 1 = consistente. Devuelve `factores (k,)` de menor a mayor con `k ≤ n_modos` (solo los positivos), `modos (k, n_nudos, 6)`, `axiles (n_barras,)` y `condicion`.
- `estabilidad_pisos_3d(version, modelo, combinaciones, maestros, cotas, alturas)`: `combinaciones (n_comb + 2, n_casos)`, donde las dos últimas filas son las cargas laterales en X y en Y; los pisos, de abajo hacia arriba. Devuelve `carga_vertical (n_comb, n_pisos)`, `flexibilidad (n_pisos, 2)` e `indice (n_comb, n_pisos, 2)`.
- `envolvente_amplificada_3d(version, modelo, combinaciones, laterales, barras, amplificacion, n_estaciones=11)`: envolvente de las `barras (k,)` con los casos `laterales (n_casos,)` (booleanos) multiplicados, en cada combinación y barra, por `amplificacion (n_comb, k)`. Devuelve las columnas de `envolvente` del contrato 3D, con `barra` como posición en `barras`. Se agregó sin cambiar la versión: las demás funciones no cambian.

Errores: los del contrato 3D y, en `pdelta_3d`, `InestabilidadError` (subclase de `RuntimeError`) si la carga de una combinación supera la crítica.

# Contrato de datos del diseño (versión 5)

**Versión 3** (entrada 2026-12-28-01): las funciones de sección (`columna_seccion_en`, `columna_capacidad`, `columna_razones`, `columna_elegir_armadura`, `viga_resistencia`, `viga_armadura_simple`, `viga_elegir_barras`, `viga_armadura_cortante`, `viga_elegir_estribos` y `viga_separacion_maxima`) suman un último argumento por nombre, `norma`, con el identificador de una norma de `nervi._core.NORMAS_HORMIGON` (`"ACI 318-19"` por defecto, o `"CIRSOC 201-2005"`); una norma desconocida da `ValueError`. Sin `norma` los resultados son los de la versión 2, bit a bit.

**Versión 5** (entrada 2026-12-28-03; la 4 quedó reservada para otro aporte): `columnas_tramos` y `vigas_continuas` suman también el argumento por nombre `norma`, con el mismo significado; sin él calculan con ACI 318-19 y dan lo mismo que en la versión 3, bit a bit. Las de armado (`armado_verificar`, `armado_optimizar`) siguen con ACI 318-19.

Funciones de `nervi._core` que usan `nervi.design.aci318.columna` (issue #24) para la flexocompresión biaxial de columnas, calculada en `nervi_core::diseno::columna`, y `nervi.design.aci318.flexion` (issue #22) para la flexión de vigas, calculada en `nervi_core::diseno::viga`. No son API pública: se llaman a través de `verificar_columna`, `diagrama_interaccion`, `elegir_armadura_columna`, `disenar_columna`, `resistencia_flexion`, `armadura_flexion`, `elegir_barras` y `disenar_viga`, que no cambiaron. Se versiona aparte con `nervi._core.VERSION_CONTRATO_DISENO` (hoy 5); los contratos del análisis no cambian. `nervi.design.aci318` pasa en `norma` la de los materiales (`Materiales.NORMA`), así que con `nervi.design.cirsoc201.Materiales` las mismas funciones calculan con `norma="CIRSOC 201-2005"`.

Argumentos comunes (float64 contiguos, mm y MPa): `contorno (k, 2)` con los vértices `(y, z)` del polígono convexo antihorario con el origen en el baricentro, `barras (n, 2)` con las posiciones `(y, z)`, `areas (n,)` en mm² (las barras de área nula se ignoran), `fc`, `fy` y `zunchada`. Signos de [`convenciones.md`](convenciones.md) y del módulo de Python: `Pn` y `Pu` positivos en compresión.

| Función | Entrada propia | Salida |
|---|---|---|
| `columna_seccion_en(version, contorno, barras, areas, fc, fy, zunchada, theta, c)` | `theta (m,)` inclinación del eje neutro (rad), `c (m,)` profundidad (mm) | diccionario con `pn` (N), `mz`, `my` (N·mm), `eps_t` y `phi`, cada uno `(m,)` |
| `columna_capacidad(version, contorno, barras, areas, fc, fy, zunchada, p_obj, alfa)` | `p_obj (m,)` en N y `alfa (m,)` dirección en el plano `(Mz, My)` | `(phi_mn (N·mm), theta, c, ok)`, cada uno `(m,)` |
| `columna_razones(version, contorno, barras, areas, fc, fy, zunchada, solicitaciones_kn, phi_pn_max, phi_pnt)` | `solicitaciones_kn (m, 3)` = `(Pu, Mz, My)` en kN y kN·m; `φPn,max` y `φPnt` en kN | `(phi_mn (kN·m), razon_momento, razon_axial, razon)`, cada uno `(m,)` |
| `columna_elegir_armadura(version, contorno, barras, areas, phi_pn_max, phi_pnt, fc, fy, zunchada, solicitaciones_kn)` | `barras (K, n, 2)` y `areas (K, n)` con K armaduras candidatas ordenadas por área (completadas con barras de área nula), `phi_pn_max` y `phi_pnt (K,)` en kN | índice de la primera candidata que resiste todas las solicitaciones, o `None` |
| `columnas_tramos(version, familias, familia, inicio, solicitaciones_kn)` | `familias`: lista de tuplas `(contorno, barras (K, n, 2), areas (K, n), phi_pn_max (K,), phi_pnt (K,), fc, fy, zunchada)` como en `columna_elegir_armadura`; `familia (T,)` int64, la de cada tramo; `inicio (T + 1,)` int64, desplazamientos crecientes desde 0 de las solicitaciones de cada tramo en `solicitaciones_kn (P, 3)` | `(elegida (T,) int64, phi_mn, momento, axial, razon (P,))`: la candidata elegida de cada tramo (−1 si ninguna alcanza) y las razones de sus solicitaciones con ella (NaN en los tramos sin candidata); lo mismo que `columna_elegir_armadura` seguida de `columna_razones` con la sección elegida |

Errores: `ValueError` si la versión no coincide, las formas no son las esperadas, el contorno tiene menos de 3 vértices o `f'c` o `fy` no son positivos.

## Flexión de vigas

Argumentos comunes (mm, mm² y MPa; momentos en kN·m): `b`, `d`, `fc`, `fy`. La validación de los datos y los mensajes de error de la API quedan en Python. `resistencia` es la tupla `(Mn, φ, φMn, c, a, εt, fs, fs_comp)` de `ResistenciaFlexion`, con `Mn` y `φMn` en kN·m.

| Función | Entrada propia | Salida |
|---|---|---|
| `viga_resistencia(version, b, d, As, fc, fy, As_comp, d_comp, dt)` | armaduras traccionada y comprimida, `d_comp` y `dt` (capa más traccionada) | `resistencia` |
| `viga_armadura_simple(version, Mu, b, d, dt, fc, fy, lim)` | `Mu` en valor absoluto y `lim`, el `εt` mínimo | `(As_lim, c_lim, resistencia con As_lim, simple)`, donde `simple` es `None` si hace falta armadura de compresión o `(As_req, As, resistencia con As)` |
| `viga_elegir_barras(version, Mu, b, h, recubrimiento, d_estribo, d_agregado, fc, fy, lim, diametros, max_capas, max_barras)` | `diametros (k,)` float64 positivos | `None` o `(capas, As, d, dt, b_nec, s_libre, As_req, resistencia)`, con `capas` como listas de índices en `diametros`, desde la capa más traccionada |
| `viga_armadura_cortante(version, Vu, b, d, fc, fyt, lam, rho_w=None)` | `Vu` en kN, `lam` factor de hormigón liviano y `rho_w` cuantía traccionada (opcional) | `(Vu, φ, Vc, Vs_req, Av/s_req, Av/s_min, Av/s, requiere_estribos, s_max, Vu_max_seccion)` en kN, mm²/mm y mm |
| `viga_elegir_estribos(version, Vu, b, d, fc, fyt, lam, rho_w, diametros, ramas, s_min, paso)` | listas de enteros `diametros` y `ramas`, `s_min` y `paso` en mm | `None` si no hacen falta estribos, o `(diámetro, ramas, s, Av, Av/s, Vs, φVn, requerido)` con `requerido` como la salida anterior |
| `viga_separacion_maxima(version, Vs, b, d, fc)` | `Vs` en kN | separación máxima en mm |
| `vigas_continuas(version, b, h, fc, barras_de_viga, estaciones_de_barra, cara_i, cara_j, x, mz_max, mz_min, vy_max, vy_min, recubrimiento, d_estribo, d_agregado, fy, fyt, lam, eps_t_min, diametros, max_capas, max_barras, diametros_estribo, ramas, s_min, paso, seccion_critica_a_d)` | por viga `b, h, fc (n_vigas,)`; `barras_de_viga (n_vigas + 1,)` y `estaciones_de_barra (n_barras + 1,)` int64, desplazamientos crecientes desde 0; `cara_i, cara_j (n_barras,)` bool (extremo en la cara de una columna o un muro); envolvente `(n_estaciones,)` con `x` en m desde la parte flexible de su barra, `Mz` en kN·m y `Vy` en kN | lista por viga de `(apoyos, inferior, cortante)`: `apoyos` (un nudo más que barras) e `inferior` (uno por barra) como `(Mu, estacion, requerida, disposicion)` con `disposicion` como en `viga_elegir_barras`; `cortante` como `(Vu, x, estacion, de_maximo, d, rho_w, (tipo, estribos, extra))` con `tipo` `"estribos"`, `"ninguno"` (`extra` la verificación sin estribos), `"seccion"` (`extra[2]` el tope), `"fyt"` o `"sin_estribo"` |

### Armado de vigas barra por barra (Idea 12)

`nervi.design.armado` (`verificar_armado` y `optimizar_armado`) llama a `nervi_core::diseno::armado`. Datos de la viga `viga (10,)` float64: `[b, h, recubrimiento, d_estribo, d_agregado, fc, fy, fyt, λ, εt_min]` (mm y MPa). `anclajes (k, 4)`: por diámetro, `[db, ld recto inferior, ld recto superior, ldh con gancho]` en m (los da Python con `aci318.detalle`). `caras`: lista de `(abscisa, el tramo sigue hacia +s)` de las caras de columnas y muros. Barras en dos arreglos con una fila por barra: `enteros (n, 8)` int64 `[cara (0 abajo, 1 arriba), cantidad, capa, extremo_i, extremo_j (0 recto, 1 gancho), cantidad mínima, acortable_i, acortable_j]` y `reales (n, 3)` `[diámetro (mm), desde, hasta (m)]`; `extra (n,)` el largo de más por ganchos (m). Estribos `(m, 4)` `[desde, hasta (m), diámetro, s (mm)]` y `ramas (m,)`. Envolvente `(s, Mz_max, Mz_min, Vy_max, Vy_min)` con `s` creciente en m.

| Función | Entrada propia | Salida |
|---|---|---|
| `armado_verificar(version, viga, anclajes, caras, seccion_critica_a_d, enteros, reales, extra, estribos, ramas, envolvente)` | la de arriba | diccionario con arreglos por estación (`phi_mn_pos`, `phi_mn_neg`, `mn_*`, `phi_*`, `c_*`, `eps_t_*`, `as_*`, `d_*`, `av_s`, `phi_vn`, `vu_max_seccion`, `d_cortante`; la capacidad a flexión contando de cada barra lo que desarrolla), `verificaciones` (por clave, `None` o `(relación, estación, solicitación, resistencia)`), `peso_barras` y `peso_estribos` en kg |
| `armado_optimizar(version, …, envolvente, diametros, paso)` | lo mismo más `diametros (k,)` y `paso` (m) para acortar | `(enteros, reales, peso_antes, peso_despues)` con las barras del armado más liviano que cumple |

Los errores de datos son `ValueError` con el motivo.

Los errores de cortante son `ValueError((tipo, a, b))` con `tipo` `"fyt"`, `"seccion"` (`a = Vu`, `b = φVn` máximo de la sección, kN) o `"sin_estribo"`; el mensaje lo arma Python.

### Norma

Todas estas funciones calculan con ACI 318-19 (`nervi_core::diseno::norma::Aci318_19`). `nervi._core.NORMAS_HORMIGON` es la lista de normas de hormigón que sabe calcular el motor (hoy `["ACI 318-19"]`), con los mismos identificadores que `nervi.normas`. Cuando se sume otra, las funciones agregan un argumento `norma` y el contrato sube de versión ([`normas.md`](normas.md)).

### Barras de acero según AISC 360-22

`nervi.design.aisc360` llama a `nervi_core::diseno::acero` (issue #84, entrada 2026-12-28-05). Unidades coherentes cualesquiera (Nervi usa N, mm y MPa; momentos en N·mm). Vectores float64:

- perfil `(18,)`: `[d, bf, tf, tw, h, ho, A, Ix, Iy, Sx, Sy, Zx, Zy, rx, ry, J, Cw, rts]` y `soldado` (bool); `h` es la altura del alma para la esbeltez y el corte (`d − 2k` en laminados, entre alas en soldados);
- material `(4,)`: `[Fy, Fu, E, G]`;
- datos de la barra `(7,)`: `[Lcx, Lcy, Lcz, Lb, Cb, An, U]`;
- solicitaciones `(m, 5)`: `[N, Mx, My, Vx, Vy]`, con `N` positivo en tracción, `Mx` y `Vx` del eje fuerte (corte paralelo al alma) y `My` y `Vy` del débil;
- `metodo`: `"LRFD"` (`φ Rn`) o `"ASD"` (`Rn/Ω`).

| Función | Entrada propia | Salida |
|---|---|---|
| `acero_perfil_i(version, dimensiones, soldado)` | `[d, bf, tf, tw, r]`, `r` el radio del acuerdo (0 en soldados) | perfil `(18,)` |
| `acero_resistencias(version, perfil, soldado, material, datos, metodo)` | los vectores de arriba | diccionario con `traccion`, `compresion`, `flexion_x`, `flexion_y`, `corte_alma` y `corte_alas` (cada uno `nominal`, `disponible`, `estado`, `articulo`), `fe`, `fn`, `ae`, `lp`, `lr`, `cv1` y `clasificacion` (por elemento `(λ, λp, λr, clase)` y `kc`) |
| `acero_verificar_barras(version, perfiles (n, 18), soldados (n,), materiales (n, 4), datos (n, 7), solicitaciones (m, 5), inicio (n+1,), metodo)` | `inicio` int64 no decreciente de 0 a `m`: las filas de la barra `i` son `inicio[i]:inicio[i+1]` | diccionario de arreglos por barra: `razon`, `fila` (relativa a la barra, −1 sin filas), `gobierna` (0 H1-1a, 1 H1-1b, 2 corte del alma, 3 corte de las alas, −1 sin filas), `traccion`, `razon_h1`, `razon_corte_alma`, `razon_corte_alas` y `disponibles (n, 6)` = `[tracción, compresión, Mx, My, V alma, V alas]` |

Errores: `ValueError` con el motivo (dimensiones o datos no positivos, `U > 1`, alma más esbelta que F13.2 sin rigidizadores; en el lote, con el número de barra).

### Zapatas aisladas

`nervi.design.zapatas` llama a `nervi_core::diseno::fundacion` (issue #88, entrada 2027-01-02-03). Geometría de la base en m, cargas en kN y kN·m, tensiones del suelo en kPa; hormigón y armaduras en MPa y mm. Todas reciben `norma` (`"ACI 318-19"` o `"CIRSOC 201-2005"`).

- reacciones `(m, 5)` float64: `[Rx, Ry, Rz, Mx, My]`, la reacción del análisis en el pie de la columna (la fuerza que el apoyo ejerce sobre la estructura, Z hacia arriba, [`convenciones.md`](convenciones.md) §Reacciones), sobre la cara superior de la base;
- `zapata`: `(bx, by, h, cx, cy, x_col, y_col)`, lados de la base, altura, lados de la columna y centro de la columna respecto del de la base;
- `criterios`: `(q_adm, gamma_hormigon, q_sobre, recubrimiento, d_agregado, separacion_practica, sin_tamano)`; `diametros`: lista de diámetros en mm.

| Función | Entrada propia | Salida |
|---|---|---|
| `zapata_disenar(version, zapata, fc, fy, lam, criterios, diametros, servicio, mayoradas, norma)` | reacciones de servicio (suelo) y mayoradas (hormigón) | diccionario del diseño |
| `zapata_dimensionar(version, cx, cy, fc, fy, lam, criterios, diametros, relacion, paso, h_min, servicio, mayoradas, norma)` | relación `by/bx`, paso de las medidas y altura mínima, m | el mismo diccionario, con la base que encontró |

El diccionario tiene `zapata` (la tupla de arriba), `suelo` (por combinación de servicio `(combinacion, N, ex, ey, q_max, q_min, fraccion)`), `razon_suelo`, `armadura_x` y `armadura_y` (`None` si no hay armadura simple que entre, o un diccionario con `direccion`, `inferior`, `diametro`, `n`, `separacion`, `area`, `as_req`, `as_min`, `d`, `mu`, `phi_mn`, `anclaje` = `(tipo, disponible, ld, ldh)` con `tipo` `"recto"`, `"gancho"` o `"insuficiente"`, y `banda` = `(gamma_s, ancho, n_banda, s_banda, s_fuera)` o `None`), `cortante_x` y `cortante_y` (`(vu, phi_vc, combinacion)`), `punzonado` (`(vu kN, vu_max MPa, phi_vc MPa, b0 mm, d mm, alfa_s, combinacion)` o `None` si el perímetro crítico cubre la base) y `fallas`, una lista de `(tipo, detalle, combinacion)` con `tipo` `suelo`, `contacto_servicio`, `contacto_mayorada` (el detalle dice si no comprime o vuelca), `altura_util`, `punzonado`, `cortante`, `flexion` o `anclaje` (el detalle es la dirección). Errores: `ValueError` con el motivo (medidas, materiales o criterios no válidos, columna fuera de la base, o ninguna base que cumpla dentro de los tamaños que se prueban).

### Historial de versiones (diseño)

| Versión | Cambio |
|---|---|
| 1 | Versión inicial: flexocompresión biaxial de columnas (antes en NumPy, mismos resultados). |
| 2 | Flexión de vigas: `viga_resistencia`, `viga_armadura_simple` y `viga_elegir_barras` (antes en Python, mismos resultados). Las funciones de columnas no cambian. |
| 2 (ampliación compatible) | Cortante de vigas: `viga_armadura_cortante`, `viga_elegir_estribos` y `viga_separacion_maxima` (antes en Python, mismos resultados bit a bit; entrada 2026-12-10-02). Son funciones nuevas y las demás no cambian, así que no sube la versión. |
| 2 (ampliación compatible) | `vigas_continuas`: lote de vigas continuas del edificio (entrada 2026-12-14-01). |
| 2 (ampliación compatible) | `columnas_tramos`: lote de tramos de columna del edificio (entrada 2026-12-14-05). |
| 2 (ampliación compatible) | `armado_verificar` y `armado_optimizar`: armado de vigas barra por barra (Idea 12, entrada 2026-12-22-04). |
| 5 (ampliación compatible) | `acero_perfil_i`, `acero_resistencias` y `acero_verificar_barras`: barras de acero según AISC 360-22 (#84, entrada 2026-12-28-05). |
| 5 (ampliación compatible) | `zapata_disenar` y `zapata_dimensionar`: zapatas aisladas con ACI 318-19 y CIRSOC 201-2005 (#88, entrada 2027-01-02-03). |

# Reparto de losas (`repartir_losas`)

Reparte las losas del modelo físico a sus vigas y muros por áreas tributarias (issue #78, `nervi_core::losas`). Contrato propio, `VERSION_CONTRATO_LOSAS = 3`, que se versiona aparte de los demás. Lo usa `nervi.reparto`; no es API pública. Método, fuentes y lo que todavía no se reparte en la documentación del módulo de Rust.

## Entrada

| Argumento | Forma y tipo | Contenido |
|---|---|---|
| `version` | entero | `VERSION_CONTRATO_LOSAS` |
| `vertices` | `(V, 2)` float64 | Contornos de todas las losas, uno detrás del otro, en planta |
| `inicio` | `(L + 1,)` int64 | Dónde empieza cada contorno en `vertices` (el último es `V`) |
| `grupos_losas` | `(L,)` int64 | Grupo (piso) de cada losa: solo la apoyan los apoyos del mismo grupo |
| `apoyos` | `(M, 4)` float64 | Eje de cada viga o muro, `x1 y1 x2 y2` |
| `grupos_apoyos` | `(M,)` int64 | Grupo de cada apoyo (un muro que alcanza varios pisos va una vez por piso) |
| `cargas` | `(L, C)` float64 | Carga de superficie de cada losa en cada caso, ya multiplicada por el factor que deja la carga lineal en las unidades buscadas |
| `huecos` | `(H, 2)` float64 | Contornos de todos los huecos (#148), uno detrás del otro, en planta (versión 2). Los huecos de un mismo grupo no se superponen |
| `inicio_huecos` | `(N + 1,)` int64 | Dónde empieza cada contorno en `huecos` (el último es `H`) |
| `grupos_huecos` | `(N,)` int64 | Grupo (piso) de cada hueco: solo descuenta de las losas del mismo grupo |
| `tol` | float | Tolerancia geométrica (unidades de longitud): un apoyo está sobre un borde si sus extremos están a menos de `tol` de su recta; no cambia la exactitud del reparto |

## Salida

Un diccionario con:

- `piezas (K, 6)`: `losa, apoyo, a, b, ancho_a, ancho_b`. El ancho tributario varía linealmente de `ancho_a` en `a` a `ancho_b` en `b` (`a < b`, abscisas desde `p1` del apoyo).
- `cargas (K, C, 2)`: carga lineal en `a` y en `b` de cada caso (`cargas[losa, caso] · ancho`).
- `regiones`: lista de `(losa, [apoyos], vértices (R, 2))`, la zona tributaria de cada borde apoyado, en sentido antihorario.
- `avisos`: lista de `(losa, lado o None, motivo)`, con `motivo` ∈ {`no_convexa`, `sin_apoyos`, `borde_parcial`, `fuera_del_borde`}. `lado` cuenta desde el lado que va del punto 0 al 1 del contorno dado.
- `repartida (L,)` bool: si la losa se repartió entera. Una losa no convexa, sin bordes apoyados o con una zona que se sale de su borde no recibe ninguna pieza.
- `area_huecos (L,)` float64: área del contorno de cada losa que cae dentro de los huecos de su grupo (0 si no toca ninguno). El área neta de la losa es la de su contorno menos esta (versión 2).

Garantía: para cada losa repartida, la suma de `0,5 · (ancho_a + ancho_b) · (b − a)` de sus piezas es el área neta de la losa (la del contorno menos `area_huecos`), salvo el redondeo de la aritmética de doble precisión (equilibrio global exacto). Sin huecos que toquen una losa, sus piezas son bit a bit las de la versión 1.

Errores: `ValueError` si la versión no coincide, las formas no son las esperadas, `tol` no es positiva, una losa o un hueco tiene menos de 3 puntos, coordenadas no finitas o área nula, o un apoyo no es un segmento.

### Historial de versiones (losas)

| Versión | Cambio |
|---|---|
| 1 | Versión inicial: reparto por áreas tributarias en losas convexas. |
| 2 | Huecos (#148): entradas `huecos`, `inicio_huecos` y `grupos_huecos` y salida `area_huecos`; a cada zona tributaria se le resta lo que cae dentro de los huecos. |
| 3 | Función nueva `repartir_cargas_planta` (cargas en planta, U19). `repartir_losas` no cambia: con las mismas entradas da lo mismo bit a bit. |

## Cargas en planta (`repartir_cargas_planta`, versión 3)

Reparte las cargas que se dibujan en la planta (U19, `nervi_core::losas::cargas`) con la regla de las losas: sobre el eje de una viga o un muro, la recibe entera ese apoyo; sobre una losa, cada punto de la carga va al borde apoyado más cercano (la zona tributaria de ese borde), así que un tramo de carga lineal paralelo a un borde llega como carga lineal y uno perpendicular llega como fuerza. Lo usa `nervi.reparto`.

| Argumento | Forma y tipo | Contenido |
|---|---|---|
| `version` | entero | `VERSION_CONTRATO_LOSAS` |
| `vertices`, `inicio`, `grupos_losas` | | Las losas, como en `repartir_losas` |
| `apoyos`, `grupos_apoyos` | | Los ejes de vigas y muros, como en `repartir_losas` |
| `huecos`, `inicio_huecos`, `grupos_huecos` | | Los huecos, como en `repartir_losas` |
| `tipos` | `(N,)` int64 | Forma de cada carga: 0 puntual, 1 lineal, 2 zona |
| `puntos` | `(P, 2)` float64 | Los puntos de cada carga, uno detrás del otro: uno, los dos extremos o el contorno |
| `inicio_puntos` | `(N + 1,)` int64 | Dónde empiezan los puntos de cada carga (el último es `P`) |
| `grupos_cargas` | `(N,)` int64 | Grupo (piso) de cada carga |
| `valores` | `(N, 2)` float64 | Puntual: `P` en kN. Lineal: kN/m en el primer y el segundo punto. Zona: kN/m² (la segunda columna no se usa). No negativos |
| `metros` | float | Largo en metros de la unidad de las coordenadas |
| `tol` | float | Tolerancia geométrica, como en `repartir_losas` |

Salida: un diccionario con `piezas (K, 6)` (`carga, apoyo, a, b, q_a, q_b`, carga lineal en kN/m de la abscisa `a` a la `b` desde `p1` del apoyo), `puntuales (Q, 4)` (`carga, apoyo, s, P`, fuerza en kN en la abscisa `s`), `sin_repartir (N,)` (kN de cada carga que no llegan a ningún apoyo) y `avisos`, lista de `(carga, motivo)` con `motivo` ∈ {`fuera_de_losas` (cae fuera de las losas o en un hueco), `losa_sin_repartir` (cae en una losa que no se reparte)}.

Garantía: para cada carga, lo que suman sus piezas y sus fuerzas más `sin_repartir` es su resultante (la fuerza, la integral de la carga lineal o la carga de la zona por su área), salvo el redondeo de la aritmética de doble precisión (equilibrio exacto). Las zonas de los bordes son convexas, así que cada tramo de carga cae en una por vez y las piezas son trapecios exactos.

Errores: `ValueError` como en `repartir_losas` y además si una carga no tiene los puntos de su forma, tiene coordenadas o valores no finitos, un valor negativo, `metros` no es positivo o una zona tiene área nula.

# Modelo de cálculo generado (`idealizar_edificio`)

Genera el modelo de cálculo (pórtico espacial) desde el modelo físico del edificio (issue #74, `nervi_core::idealizacion`). Contrato propio, `VERSION_CONTRATO_IDEALIZACION = 4`, que se versiona aparte de los demás. Lo usa `nervi.idealizacion`, que arma con la salida un `Modelo3D`; no es API pública. Las reglas de la idealización y sus fuentes, en la documentación del módulo de Rust.

## Entrada

| Argumento | Forma y tipo | Contenido |
|---|---|---|
| `version` | entero | `VERSION_CONTRATO_IDEALIZACION` |
| `columnas` | `(C, 10)` float64 | `x y z1 z2 b h angulo circular ex ey`, una fila por tramo de sección constante: punto fijo en planta (donde van los nudos), niveles, sección (ancho `b` sobre la dirección girada `angulo`, en radianes antihorario desde X, y alto `h` en la perpendicular; en una circular, `b` es el diámetro y `circular` vale 1) y el vector `ex ey` del punto fijo al eje del tramo (`0 0` si va por el centro; issue #144, lo calcula `nervi.formato.fisico.excentricidad_columna`) |
| `muros` | `(M, 7)` float64 | `x1 y1 x2 y2 z1 z2 espesor` |
| `vigas` | `(V, 5)` float64 | `x1 y1 x2 y2 z` |
| `niveles` | `(L,)` float64 | Niveles de los pisos, de abajo hacia arriba: los muros tienen un nudo en el centro en cada uno que alcanzan |
| `base` | float | Nivel de la base: las columnas y los muros que arrancan ahí llevan un apoyo |
| `diafragmas` | `(D,)` int64 | Niveles (índices en `niveles`) con diafragma rígido |
| `tramos` | `(T, 5)` float64 | `tipo elemento nivel a b`: carga lineal sobre una viga (`tipo` 0) o un muro (`tipo` 1, en el nivel `nivel`), de la abscisa `a` a la `b` medidas desde `p1` |
| `cargas` | `(T, K, 2)` float64 | Carga vertical hacia abajo en `a` y en `b` de cada caso, en fuerza por unidad de longitud del modelo |
| `puntuales` | `(P, 4)` float64 | `tipo elemento nivel s`: fuerza concentrada sobre una viga (`tipo` 0) o un muro (`tipo` 1, en el nivel `nivel`) en la abscisa `s` desde `p1` (versión 4, cargas en planta U19) |
| `cargas_puntuales` | `(P, K)` float64 | Fuerza vertical hacia abajo de cada caso |
| `tol` | float | Tolerancia geométrica: dos puntos a menos de `tol` son el mismo nudo, y un nudo está sobre un eje si está a menos de `tol` de él |

Todas las longitudes van en la unidad del modelo (también las secciones y los espesores).

## Salida

Un diccionario con:

- `nudos (N, 3)`: coordenadas.
- `barras (B, 10)`: `tipo origen i j s0 s1 brazo_i brazo_j ex ey`. `tipo` 0 columna, 1 muro y 2 viga; `origen` es la fila del elemento en su arreglo; `s0` y `s1` son las abscisas del tramo sobre el eje del elemento (desde `p1` en vigas y muros, desde `z1` en columnas); los brazos rígidos `brazo_i` y `brazo_j` se miden desde cada nudo sobre el eje de la barra (vigas). `ex ey` es el brazo rígido horizontal de los dos extremos de una columna ubicada por un punto fijo que no es su centro: del nudo (el punto fijo) al eje de la columna (0 en las demás barras).
- `apoyos (A,)` int64: nudos de apoyo, ordenados.
- `origen_apoyos (A, 2)` int64: `tipo origen` del elemento (columna 0 o muro 1) que arranca en cada apoyo; si hay más de uno en el mismo nudo, el primero en el orden de las barras. De él toma `nervi.idealizacion` el vínculo con la fundación (`apoyo` de `fisico.json`, versión 3).
- `diafragmas`: lista de `(nivel, [nudos])`.
- `cargas_barra (K, 6)`: `barra caso a b q_a q_b`, carga trapezoidal vertical hacia abajo sobre la parte flexible de la barra, con `a` y `b` desde el fin del brazo del nudo `i`.
- `cargas_puntuales (Q, 4)`: `barra caso a p`, fuerza vertical hacia abajo sobre la parte flexible de la barra, con `a` desde el fin del brazo del nudo `i` (versión 4).
- `cargas_nudo (K, 5)`: `nudo caso fz mx my`, en ejes globales (`fz` positiva hacia arriba): lo que cae sobre un brazo rígido o sobre una viga apoyada en un muro, con el momento de su excentricidad. Una fuerza de `puntuales` que cae en un brazo rígido o sobre un muro también va acá.
- `avisos`: lista de `(viga, otro o None, motivo)`, con `motivo` ∈ {`viga_sobre_muro` (la viga apoya en todo su largo sobre el muro `otro` y no es una barra: su carga pasa al muro), `brazos_sin_luz` (los brazos de un tramo ocupan toda su luz: va sin brazos)}.

Garantía: la fuerza vertical y los momentos totales de `cargas_barra`, `cargas_puntuales` y `cargas_nudo` son los de los `tramos` y los `puntuales`, salvo el redondeo de la aritmética de doble precisión (estática exacta).

Errores: `ValueError` si la versión no coincide, las formas no son las esperadas, `tol` no es positiva, una columna o un muro no tienen altura, largo, sección o espesor, una viga no tiene largo o un tramo referencia un elemento o nivel que no existe.

### Historial de versiones (modelo de cálculo generado)

| Versión | Cambio |
|---|---|
| 1 | Versión inicial: columnas, vigas y muros como columna ancha, brazos rígidos de las vigas, diafragmas por nivel, empotramientos en la base y cargas lineales por estática exacta. |
| 2 | `origen_apoyos`: de qué elemento sale cada apoyo, para darle su vínculo con la fundación (tarea C4). Lo demás no cambia. |
| 3 | Punto fijo de las columnas (issue #144): `columnas` pasa a 10 columnas (`ex ey`) y `barras` a 10 (`ex ey`, el brazo horizontal de la columna excéntrica). Con `ex = ey = 0` el resultado es el de la versión 2 bit a bit. |
| 4 | Fuerzas concentradas de las cargas en planta (U19): entradas `puntuales` y `cargas_puntuales` y salida `cargas_puntuales`. Sin fuerzas el resultado es el de la versión 3 bit a bit. |

# Extremos sobre las combinaciones (`resumir_elementos_3d`, `extremos_por_valor`)

Funciones internas, sin versión propia: leen arreglos que ya dio el motor, no calculan esfuerzos nuevos ni interpolan. A igual valor manda la primera combinación.

- `resumir_elementos_3d(diagramas, elemento, origen, n)`: `diagramas` son diccionarios de `resolver_portico_3d`, uno por combinación; `elemento (n_barras,)` int64 es la posición (0 a `n - 1`) del elemento físico de cada barra, -1 si no interesa; `origen (n_barras,)` float64, la abscisa del eje del elemento donde empieza la parte flexible de la barra. Devuelve `estaciones (n,)` int64 (0: sin barras, y sus demás valores no valen) y, por cada esfuerzo `E` de `N, Vy, Vz, T, My, Mz`, `E_i_*` (principio del eje), `E_j_*` (final) y `E_*` (sobre el eje), con `*` = `max`, `min` (float64), `max_comb` y `min_comb` (int64, posición en `diagramas`); además `V_max` y `V_max_comb` del cortante `hypot(Vy, Vz)`, compuesto en cada estación de cada combinación.
- `extremos_por_valor(valores)`: lista de arreglos `(filas, columnas)` float64, uno por combinación. Devuelve `max`, `min`, `max_comb` y `min_comb` con esa forma.

Errores: `ValueError` si los largos no coinciden, falta una columna o un diagrama nombra una barra que no está en `elemento`.

# Predimensionado (`predimensionar_*`, versión 1)

Predimensionado de losas, vigas y columnas y reducción de la sobrecarga por área de influencia (tarea C8, issues #79 y #82, `nervi_core::predimensionado`). Contrato propio, `VERSION_CONTRATO_PREDIMENSIONADO = 1`. Lo usa `nervi.predimensionado`; no es API pública. Las entradas son listas de tuplas, con longitudes en metros (también anchos y altos de las secciones), módulos y resistencias en MPa y cargas en kN/m². Los pisos van por su índice de abajo hacia arriba (0 es la base). Las reglas y sus artículos, en la documentación del módulo de Rust.

| Función | Entrada | Salida por elemento |
|---|---|---|
| `predimensionar_losas(losas, vigas, muros, fy, tol)` | `losas`: `(piso, contorno, E)`; `vigas`: `(piso, x1, y1, x2, y2, b, h, E)`; `muros`: `(piso, x1, y1, x2, y2)`, uno por cada piso que apoya | `(estado, tipo, apoyos, luz, h, β, αfm)`: `estado` es `hecho` o el motivo (`no_rectangular`, `apoyos`, `sin_vigas`); `tipo` ∈ {`una_direccion`, `voladizo`, `dos_direcciones`}; `apoyos` ∈ {`simple`, `un_extremo_continuo`, `ambos_continuos`, `voladizo`} (vacío en dos direcciones); `luz` y `h` en m |
| `predimensionar_vigas(vigas, columnas, muros, fy, tol)` | `columnas`: `(x, y, desde, hasta)` (apoya los pisos `desde + 1 … hasta`) | `(apoyos, luz, h)`; `apoyos` vacío si ningún extremo apoya |
| `predimensionar_columnas(columnas, vigas, piezas_viga, piezas, puntuales_viga, puntuales, muros, niveles, *, fy, cuantia, phi, reducir, kll, tol)` | `columnas`: `(x, y, desde, hasta, f'c, peso)` con el peso propio en kN/m; `vigas`: `(piso, x1, y1, x2, y2, peso)`; `piezas` (arreglo K x (2 + 2C)): `(a, b, q1, q2)` de cada carga repartida sobre la viga `piezas_viga[k]`, con `a` y `b` en m desde su inicio y `q1`, `q2` en kN/m por componente; `puntuales` (P x (1 + C)): `(a, P)` sobre `puntuales_viga[p]`; componentes `C = 7`: área, área reducible, D, L reducible, L no reducible, Lr, S; `muros`: `(piso, x1, y1, x2, y2)`; `niveles`: cota de cada piso en m | `(tramos, a_muros, sin_apoyo, vigas_sin_apoyo)`: `tramos` de abajo hacia arriba `(piso, área del piso, área acumulada, D, L, Lr, S, L reducida, factor, Pu, Ag)`, áreas en m², cargas en kN, `Ag` en m²; `a_muros` y `sin_apoyo`: las 7 componentes que bajan a muros o que no encuentran apoyo; `vigas_sin_apoyo`: índices de las vigas que no apoyan |
| `factor_reduccion_sobrecarga(kll, area, pisos)` | | `L / L0` de ASCE 7-16 §4.7.2 |

Garantías: lo que entra a las vigas de un piso sale entero por columnas, muros y `sin_apoyo` (reacciones de viga simplemente apoyada entre apoyos, integradas en forma exacta; las cadenas de vigas alineadas que apoyan en otras se resuelven primero), salvo el redondeo de la aritmética de doble precisión; una columna que nace en el piso donde termina otra y a menos de `tol` en planta le baja lo que junta, así que modelar las columnas piso por piso da lo mismo que de una pieza. Errores: `ValueError` si hay datos no finitos, una cuantía fuera de `[0, 1)`, `φ` no positivo una columna con pisos fuera de orden o una viga en un piso que no existe.
