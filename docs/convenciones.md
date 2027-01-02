# Convenciones de signos y unidades

## Unidades

El motor no impone unidades: hay que usar un sistema **consistente**. Recomendado: kN y m (E en kN/m², I en m⁴, cargas distribuidas en kN/m, momentos en kN·m).

## Ejes globales y grados de libertad

- X horizontal, Y vertical hacia arriba. Giros positivos antihorarios (regla de la mano derecha, eje Z saliendo del plano).
- **3 GDL por nudo**: `ux, uy, rz`. El nudo `i` ocupa los índices globales `3i, 3i+1, 3i+2`.
- Cada barra tiene 2 nudos: 6 GDL y matriz de rigidez 6×6.

## Ejes locales de barra

- `x` local va del nudo `i` al nudo `j`.
- `y` local está a 90° antihorario de `x`. En una viga dibujada de izquierda a derecha, `y` apunta hacia arriba.
- Cosenos directores `c = Δx/L`, `s = Δy/L`; transformación `{v_local} = [T]{v_global}` con `[T] = diag(λ, λ)`, `λ = [[c, s, 0], [-s, c, 0], [0, 0, 1]]`.

## Cargas

- **Nodales**: `[Fx, Fy, Mz]` en ejes globales.
- **En barra**, en ejes locales o globales:
  - Uniforme en toda la luz `(qx, qy)`. En ejes globales se entiende **por unidad de longitud de barra** (no proyectada). Para una carga de nieve o de cubierta dada por metro de proyección horizontal, multiplicar por `cos α` antes de cargarla.
  - Puntual `(px, py)` a la distancia `a` del nudo `i`.
  - Trapezoidal entre `a` y `b` (`0 ≤ a < b ≤ L`): vale `(qx1, qy1)` en `a` y `(qx2, qy2)` en `b` y varía linealmente entre ambos. Con intensidades iguales es una uniforme parcial; con `a = 0`, `b = L` y `q1 = 0`, una triangular. En ejes globales vale lo mismo que para la uniforme (por unidad de longitud de barra).
  - Momento concentrado `Mz` (antihorario positivo, igual que los momentos nodales) a la distancia `a` del nudo `i`, con `0 ≤ a ≤ L`. Es el mismo en ejes locales y globales. Con `a = 0` o `a = L` equivale a un momento nodal en el nudo de ese extremo de la barra.
  - Térmica en toda la barra: variación uniforme `ΔT` y diferencia `ΔT_g = T(cara -y) - T(cara +y)` entre caras de una sección de canto `h`, con coeficiente de dilatación `α`. Deformaciones libres `ε₀ = α·ΔT` y `κ₀ = α·ΔT_g/h`. Con `ΔT_g > 0` la cara `-y` (abajo en una viga de izquierda a derecha) está más caliente y la barra se curva como con momento positivo. Las cargas equivalentes son `[-EAε₀, 0, -EIκ₀, EAε₀, 0, EIκ₀]` (ejes locales) y no hay fuerzas en el tramo, así que los diagramas `N, V, M` muestran solo los esfuerzos mecánicos; una barra libre de deformarse queda sin esfuerzos.
- Una carga gravitatoria en una viga horizontal es `qy < 0`.

## Esfuerzos internos

| Esfuerzo | Signo positivo |
|---|---|
| Axil `N` | Tracción |
| Cortante `V` | Definido para que `V = dM/dx` |
| Momento `M` | Tracciona la fibra del lado `-y` local (abajo en una viga dibujada de izquierda a derecha) |

A partir de las fuerzas de extremo `{f} = [k]{u} - {F_eq}` (en ejes locales, actuando sobre la barra), para carga uniforme:

```
N(x) = -f1 - qx·x
V(x) =  f2 + qy·x
M(x) = -f3 + f2·x + qy·x²/2
```

Con una carga puntual en `a`, para `x > a` se suman `-px`, `+py` y `+py·(x - a)` respectivamente. En `x = a` los diagramas tienen dos estaciones (izquierda y derecha del salto).

Con un momento concentrado `Mz` en `a`, para `x > a` se suma `-Mz` al momento flector: un par antihorario a la izquierda del corte resta, igual que el momento de extremo `f3`. El diagrama de `M` salta en `-Mz` en `a` (dos estaciones, como bajo una carga puntual) y `N` y `V` no cambian. Las cargas equivalentes son `Mz·dN/dx(a)` con las funciones de Hermite: con `ξ = a/L`, `[0, -6Mz·ξ(1-ξ)/L, Mz·(1 - 4ξ + 3ξ²), 0, 6Mz·ξ(1-ξ)/L, Mz·(3ξ² - 2ξ)]`.

Con una carga trapezoidal se suman las resultantes de la parte de la carga que está en `[a, min(x, b)]`: `-∫qx ds`, `+∫qy ds` y `+∫qy·(x - s) ds`. Los diagramas tienen estaciones en `a` y en `b`, y como entre ellos `V` es cuadrático el punto de cortante nulo (momento extremo) se calcula exactamente.

Las cargas nodales equivalentes de la trapezoidal son el vector de cargas consistente `F = ∫ Nᵀ q ds` con las funciones de forma lineales (axil) y de Hermite (flexión), que en la barra de Euler-Bernoulli coincide con las reacciones de empotramiento exactas. Las integrales se hacen con Gauss-Legendre de 3 puntos, exacta para estos polinomios (grado ≤ 4).

Ejemplo: viga biapoyada con `qy = -q` → `M(L/2) = +qL²/8` (positivo, tracciona abajo).

## Reacciones

Fuerza que el apoyo ejerce **sobre** la estructura, en ejes globales. En un apoyo elástico es `-k·u`.

## Liberaciones

Cada barra tiene seis liberaciones `(N_i, V_i, M_i, N_j, V_j, M_j)`. Una articulación es `M = 0` en ese extremo. Se aplican por condensación estática; la barra conserva su giro propio en el extremo liberado, que se usa para la deformada.

Si en un nudo todas las barras están articuladas y no hay apoyo al giro (nudos de cercha), ese giro no tiene rigidez: el motor lo fija automáticamente y lo informa en `gdl_sin_rigidez`. Si además hay un momento aplicado en ese nudo, el análisis se detiene con un error.

## Pórtico espacial (Fase 2a)

Módulo `nervi_core::espacial` en Rust y `nervi.Modelo3D` en Python (issue #11). Es aparte del pórtico plano: nada de lo anterior cambia.

### Ejes globales y grados de libertad

- X e Y horizontales, **Z vertical hacia arriba** (terna derecha). El peso propio es `qz < 0` en ejes globales.
- **6 GDL por nudo**: `ux, uy, uz, rx, ry, rz`, giros por la regla de la mano derecha. El nudo `i` ocupa los índices globales `6i … 6i + 5`.
- Cada barra tiene 12 GDL y matriz de rigidez 12×12. Por extremo, en ejes locales: `[u, v, w, θx, θy, θz]`.

### Ejes locales de barra

- `x` local va del nudo `i` al nudo `j`.
- El plano `x`–`y` local lo fija un **vector de referencia** `v` en globales: `z = x × v / |x × v|` e `y = z × x`, o sea, `y` es la componente de `v` perpendicular a la barra. Si `v` es nulo o paralelo a la barra, el modelo es inválido.
- **Regla por defecto** (sin vector): `v = +Z`, así que en vigas y barras inclinadas `y` apunta hacia arriba y `z` queda horizontal. En una viga sobre X: `y = +Z`, `z = -Y`; sobre Y: `y = +Z`, `z = +X`.
- **Barras verticales** (proyección horizontal menor que `1e-6·L`): `z = -Y` e `y = z × x`. Una columna que sube tiene `y = -X`; una que baja, `y = +X`.
- Con esta regla, un pórtico plano dibujado en el plano XZ (visto desde `-Y`, con X a la derecha y Z hacia arriba) tiene en todas sus columnas y en las vigas dibujadas de izquierda a derecha los mismos ejes locales que en el motor plano, con `z = -Y`. Para barras dibujadas de derecha a izquierda, el vector de referencia `(-sen α, 0, cos α)` reproduce el eje `y` plano. El giro plano `rz` equivale a `-ry` y el momento plano `Mz` a `-My` global.
- Transformación `{v_local} = [T]{v_global}` con `[T] = diag(λ, λ, λ, λ)` y `λ` la matriz cuyas filas son los versores `x, y, z` locales en globales.

### Propiedades

`E, G, A, Iy, Iz, J`: `Iz` es la inercia de la flexión en el plano `x`–`y` (giro `θz`, desplazamiento `v`) e `Iy` la del plano `x`–`z`. Con los ejes por defecto, la flexión de una viga por cargas gravitatorias usa **`Iz`**. En `nervi.secciones` el canto `h` se mide sobre `y` y el ancho `b` sobre `z`, así que una viga rectangular tiene `Iz = b·h³/12`. `J` es la constante de torsión de Saint-Venant (sin alabeo).

### Cargas

- **Nodales**: `[Fx, Fy, Fz, Mx, My, Mz]` en ejes globales.
- **En barra**, en ejes locales o globales (las distribuidas, por unidad de longitud de barra): uniforme `(qx, qy, qz)`, puntual `(px, py, pz)` a la distancia `a` y trapezoidal entre `a` y `b`, igual que en el plano pero con tres componentes. Todavía no hay momentos en el tramo, cargas térmicas ni torsores distribuidos en 3D.
- Las cargas equivalentes de cada plano de flexión son las de la barra plana: el plano `x`–`y` es idéntico al pórtico plano y el `x`–`z` se lleva a él con `v → w` y `θ → -θy` (porque `θy = -dw/dx`).

### Esfuerzos internos

Componentes, en ejes locales, de la acción de la parte `[x, L]` de la barra sobre la parte `[0, x]` (la cara positiva), salvo los cortantes:

| Esfuerzo | Signo positivo |
|---|---|
| Axil `N` | Tracción |
| Torsor `T` | Momento alrededor de `+x` en la cara positiva (regla de la mano derecha) |
| Momento `Mz` | Tracciona la fibra del lado `-y` (igual que `M` del pórtico plano) |
| Momento `My` | Tracciona la fibra del lado `+z` (momento alrededor de `+y` en la cara positiva) |
| Cortante `Vy` | `Vy = dMz/dx` (igual que `V` del pórtico plano) |
| Cortante `Vz` | `Vz = dMy/dx` |

Con las fuerzas de extremo `{f}` sobre la barra (doce componentes `[Fx, Fy, Fz, Mx, My, Mz]` en `i` y en `j`) y sin cargas en el tramo: `N = -f1`, `T = -f4`, `Vy = f2`, `Mz = -f6 + f2·x`, `Vz = -f3`, `My = -f5 - f3·x`. Ejemplos: en un voladizo sobre X empotrado en `x = 0` con una carga `Py` (local) en la punta, `Mz(x) = Py·(L - x)`; con `Pz`, `My(x) = -Pz·(L - x)`. En una viga biapoyada con `qz = -q` (local), `My(L/2) = -qL²/8`.

### Liberaciones

Doce liberaciones por barra, `(N, Vy, Vz, T, My, Mz)` en `i` y luego en `j`, por condensación estática como en el plano. Una articulación esférica libera `My` y `Mz`; una biela de cercha espacial libera además `T` en un extremo (si no, el giro alrededor de su eje queda indeterminado). Son inestables y se rechazan: `N`, `Vy`, `Vz` o `T` liberados en los dos extremos, y `Vy` con `Mz` o `Vz` con `My` en el mismo extremo. Los giros de nudos sin rigidez (nudos de cercha) se fijan solos y se informan en `gdl_sin_rigidez`, como en el plano.

### Brazos rígidos

Issue #13. Cada extremo de una barra puede tener un **brazo rígido** (zona rígida de la unión): un vector en ejes globales desde el nudo hasta la cara de la unión, donde empieza la parte flexible. En Python, `brazo_i` y `brazo_j` de `agregar_barra` aceptan un número (largo del brazo sobre el eje de la barra, desde el nudo hacia el otro extremo) o un vector `(x, y, z)` global, que puede ser excéntrico (ejes que no se cruzan).

- La **parte flexible** va de `nudo_i + brazo_i` a `nudo_j + brazo_j`: de ella salen la longitud `L`, los ejes locales, las cargas en el tramo (`a` y `b` se miden desde la cara `i`), las estaciones de los diagramas y la masa lineal. Si los brazos se tocan, el modelo es inválido.
- Cinemática de cuerpo rígido con giros pequeños: `u_cara = u_nudo + θ × r` y `θ_cara = θ_nudo`; las fuerzas pasan con la traspuesta, `F_nudo = F_cara` y `M_nudo = M_cara + r × F_cara`, y la rigidez y la masa con `Bᵀ k B`.
- Las **fuerzas de extremo** y los diagramas son **en las caras**; las **reacciones** y el equilibrio de los nudos, en los nudos.
- Las liberaciones actúan en la cara (el extremo de la parte flexible).
- La masa desde los casos (cargas en el tramo) se reparte entre los nudos según dónde cae la resultante sobre la recta que los une.

### Diafragma rígido

Issue #14. `Modelo3D.diafragma(nudos, maestro=None)` declara que los nudos de un piso se mueven como un cuerpo rígido en el **plano horizontal XY**:

- Con `(dx, dy)` la posición del nudo respecto del maestro: `ux = ux_m - dy·rz_m`, `uy = uy_m + dx·rz_m`, `rz = rz_m`. `uz`, `rx` y `ry` de cada nudo quedan libres (la losa no tiene rigidez fuera de su plano). Los nudos de un diafragma no necesitan estar a la misma altura.
- Se impone **por transformación** (`u = T û`): los GDL `ux, uy, rz` de los esclavos se eliminan del sistema; no hay penalización. Los desplazamientos de los esclavos se reconstruyen y se informan como los de cualquier nudo.
- **Maestro**: el nudo que se indique, o uno nuevo en el centroide de los nudos (a su altura media) con `uz, rx, ry` restringidos, porque no lo toca ninguna barra. Ahí se leen los desplazamientos del piso y se pueden aplicar las fuerzas de piso.
- Solo el maestro puede tener restringidos `ux`, `uy` o `rz` (lo restringe todo el piso); un esclavo con esos GDL restringidos es un error. Cada nudo puede estar en un solo diafragma. Los resortes de los esclavos actúan sobre el piso y su reacción es `-k u`.
- Las barras entre nudos del mismo diafragma no se alargan en su eje ni se flexionan en el plano: sus esfuerzos `N` y `Vy`/`Vz` horizontales salen de la deformación que el diafragma permite (cero en una viga horizontal entre dos nudos del piso).
- **Derivas de piso** (`Resultados3D.derivas(caso)` y `ResultadoEspectro3D.derivas()`): diferencia de `ux` y `uy` de los maestros de dos pisos consecutivos (ordenados por altura) dividida por la altura de entrepiso; el primer piso se compara con desplazamiento nulo en la cota más baja del modelo. Se miden en el maestro de cada piso. En el espectro se combina la deriva de cada modo, no la diferencia de los desplazamientos combinados.

### Modelo de cálculo generado desde el edificio

Issue #74 (`nervi.idealizacion.generar`, `ModeloFisico.modelo_calculo()`; reglas en `nervi_core::idealizacion`). El pórtico espacial que sale del modelo físico sigue estas convenciones:

- **Ejes de las barras:** columnas y muros sobre su eje vertical, de la base hacia arriba (una columna ubicada por una cara o una esquina, issue #144, tiene sus nudos en ese punto fijo y su parte flexible en el eje de cada tramo, unidos por un brazo rígido horizontal en cada extremo); vigas sobre su eje en planta, en el nivel del piso (la cara superior de la losa), de `p1` a `p2`. No se modela la excentricidad vertical de la viga.
- **Sección de las columnas:** el ancho `b` va sobre la dirección girada `angulo` (antihorario desde X) y el alto `h` sobre su perpendicular, que es el eje `y` local (`referencia` = esa perpendicular). Con `angulo` = 0, `b` va sobre X y `h` sobre Y, como en la planta. Las columnas circulares usan los ejes por omisión.
- **Muros** (provisorio hasta las láminas, Fase 6): columna ancha equivalente sobre el centro del muro, con el largo del muro sobre `y` local, y un nudo en el centro en cada piso que alcanza. Una viga apoyada en todo su largo sobre un muro no es una barra: su carga pasa al nudo del muro con el momento de su excentricidad.
- **Nudos:** dos puntos a menos de la tolerancia (1e-6 del tamaño del modelo, al menos 1 m) son el mismo nudo. Cada barra se parte en los nudos que caen sobre su eje; dos vigas del mismo piso que se cruzan se unen en un nudo.
- **Brazos rígidos:** en las vigas, del nudo a la cara de la columna o del muro donde llega (el semiancho de la sección en la dirección de la viga, medido desde el punto fijo si la columna no va por el centro: `d·e + semiancho`, nunca negativo). Si los brazos de un tramo ocupan toda su luz, el tramo va sin brazos y se avisa. En las columnas ubicadas por una cara o una esquina (#144), un brazo horizontal `e` del punto fijo al eje en los dos extremos de cada barra (McGuire, Gallagher y Ziemian, *Matrix Structural Analysis*, 2.ª ed., §13.5); con el punto fijo en el centro no llevan brazos.
- **Apoyos:** un apoyo en la base de cada columna y muro que arranca del piso más bajo, con el vínculo del elemento (`apoyo` de `fisico.json` 3, tarea C4): `empotrado` (por omisión) restringe los seis GDL; `articulado`, las tres traslaciones; `elastico` pone resortes `[kx, ky, kz, krx, kry, krz]` en ejes globales, dados en kN/m y kN·m/rad y pasados a la unidad del modelo (`k·a` en traslación y `k/a` en giro, con `a` metros por unidad). Si dos elementos arrancan en el mismo nudo, manda el primero en el orden de las barras.
- **Articulaciones:** `articulada_p1` / `articulada_p2` (vigas) y `articulada_base` / `articulada_cabeza` (columnas) liberan `My` y `Mz` en ese extremo (el torsor pasa), por condensación en la barra (`Modelo3D.agregar_barra(..., liberaciones=)`). Van solo en los extremos del elemento físico, no donde el modelo lo parte; en una viga con brazo rígido, la articulación queda en la cara del apoyo, al final de la parte flexible.
- **Diafragmas:** uno por cada piso con losas, con todos los nudos de su nivel y el maestro en su centroide.
- **Casos de carga:** `D` = peso propio de losas y barras + permanente de las losas; `L` = sobrecarga. Las cargas de las losas son las del reparto (#78). Lo que cae sobre un brazo rígido pasa al nudo como fuerza vertical con el momento de su excentricidad (estática exacta). Desde el issue #150, si el edificio los usa (`idealizacion.casos_de`, en este orden): `Lr` = sobrecarga de techo (`techo`) y `S` = nieve (`nieve`) de las losas, repartidas igual que `L`; `H` = empuje de suelo de cada muro con `empuje = [p_cabeza, p_base]` (kN/m²), una carga trapezoidal horizontal sobre la columna ancha equivalente, `q(z) = p(z) · largo` en kN/m, perpendicular al muro y positiva hacia la izquierda de `p1` → `p2`; `Wx` y `Wy` = fuerza `viento = [Fx, Fy]` (kN) de cada piso en el nudo maestro de su diafragma (sin excentricidad: la torsión accidental del viento llega con #80). Un caso sin cargas no se crea, así un edificio con solo `D` y `L` da el mismo modelo y los mismos resultados bit a bit.
- **Materiales:** `E` del material o, si falta, `4700 √f'c` MPa en hormigón (ACI 318-19 §19.2.2.1(b)) y 200 000 MPa en acero; `G = E / (2 (1 + ν))` con ν = 0,2 en hormigón y 0,3 en acero. Peso específico del material o 25 kN/m³ en hormigón y 78,5 kN/m³ en acero.
- **Vuelta al elemento físico:** cada barra guarda el elemento y el tramo de su eje (`s0`, `s1`) del que sale; `ModeloCalculo.diagrama(resultado, lista, id)` arma los diagramas del elemento con los de sus barras, con la abscisa `s` sobre su eje.
- **Combinaciones del edificio:** el proyecto calcula sus casos (`Proyecto.casos_edificio()`) y las combinaciones propias de `edificio.json` o, si no tiene, las de resistencia de su norma de cargas para esos casos (`Proyecto.combinaciones_edificio()`, `idealizacion.combinaciones(norma, casos)`): `Lr` y `S` son cargas de cubierta alternativas, `Wx` y `Wy` van con los dos signos y `H` entra con su factor cuando suma (1,6) y cuando se opone (0,9, empuje permanente), ASCE 7-16 §2.3.1 y ACI 318-19 §5.3.8. Con ASCE 7-16 son `2.3.1(1): 1.4·D` y `2.3.1(2): 1.2·D + 1.6·L` (§2.3.1, combinaciones 1 y 2); el nombre lleva el artículo, como las del diseño. `idealizacion.COMBINACIONES` queda por compatibilidad y devuelve las de la norma por defecto. Las combinaciones se resuelven **en Rust junto con los casos** (`ModeloCalculo.resolver`, `Modelo3D.resolver(combinaciones=)`, tarea C4): nudos y extremos por superposición y diagramas evaluados exactos en sus propias estaciones, que incluyen los puntos de cortante nulo de la combinación. `Resultados3D.combinar` (en Python, interpolando cuando las estaciones de los casos difieren) queda para combinaciones armadas después de calcular.
- **Envolventes del edificio** (C5, tanda 1): `ModeloCalculo.resolver(combinaciones, envolvente=True)` calcula en Rust la envolvente de cada barra en la unión de las estaciones de todas las combinaciones, cada una evaluada exacta; `ModeloCalculo.envolvente(res, lista, id)` la devuelve por elemento físico con `s` desde `p1` o la base, como `ModeloCalculo.diagrama`. Los esfuerzos están en los ejes locales de cada barra (en vigas, `Mz` es la flexión vertical) y, en cada estación, `E_max_comb` y `E_min_comb` dicen qué combinación da el extremo. Para el diseño de columnas, que necesita esfuerzos simultáneos, no sirve la envolvente: se usan las combinaciones por separado. `resolver(..., grupos={nombre: combinaciones})` agrega la envolvente de cada grupo, y `ModeloCalculo.resumen_envolvente(res, lista)` da los extremos de cada elemento con su combinación; el cortante resultante se compone dentro de cada combinación, nunca con máximos de combinaciones distintas. La interfaz muestra la de resistencia (ELU) y la de servicio (ELS) por separado (`Proyecto.envolvente_edificio`).
- **Vigas continuas del edificio** (C5, tanda 2b): una viga física se diseña con un **apoyo por nudo** (sus extremos y cada columna, muro u otra viga donde el modelo la parte) y un **tramo por barra**. En el apoyo, armadura superior para el `Mz` más negativo de las caras que llegan (las estaciones empiezan en la cara porque los brazos rígidos no tienen; a igual momento manda la cara izquierda); en el tramo, inferior para el `Mz` positivo más grande y estribos para el `Vy` más grande entre las secciones críticas, a `d` de la cara en los extremos con columna o muro (ACI 318-19 §9.4.3.2, si `seccion_critica_a_d`) y en el nudo mismo cuando apoya en otra viga. Para el cortante, `d` y `ρw` son los de la disposición más desfavorable de las tres del tramo (inferior y las dos superiores). Los momentos del orden del redondeo (menos de `1e-9` del mayor de la viga) no piden armadura.
- **Columnas del edificio** (C5, tanda 3): se diseña **cada tramo entre pisos** (una barra del modelo de cálculo) con su sección del modelo físico: `h` sobre el eje `y` local (el de `Mz`) y `b` sobre `z` (el de `My`). Se verifican los `(Pu, Mz, My)` simultáneos de todas las estaciones de todas las combinaciones resueltas, no la envolvente, que separa los máximos de cada esfuerzo. `pandeo = [kx, ky]`: `kx` es el `k` para `Mz` (pandeo alrededor del eje de la cara `b`) y `ky` para `My`; sin dato, `k = 1`. `lu` es la altura del tramo entre ejes de piso (del lado seguro); `βdns` sale del axil del caso `D`. El recubrimiento es el de la columna o, sin dato, el de los criterios.
- **Análisis modal del edificio:** `ModeloCalculo.modal(masa, n_modos)` convierte en masa las cargas verticales de los casos con los factores `masa` (`m = Fz · factor / g`, con `g` = 9,80665 m/s² pasada a la unidad del modelo) y resuelve con `Modelo3D.modal`; la masa horizontal de cada piso queda concentrada en el maestro de su diafragma (§Dinámica). Por omisión, la masa de la norma de cargas (`idealizacion.masa_por_defecto`; con ASCE 7-16 §12.7.2, `D` completo). Las masas quedan en kN·s²/(unidad de longitud) y los periodos en s, en cualquier unidad.
- **Esfuerzos por elemento:** `ModeloCalculo.resumen(resultado, lista)` da, para cada viga, columna o muro, el valor de cada esfuerzo local (`N, Vy, Vz, T, My, Mz`) al principio (`p1` o la base) y al final del elemento y su máximo y mínimo sobre todas sus barras, más el cortante resultante `hypot(Vy, Vz)` máximo. En una viga, `y` local es vertical hacia arriba: `Mz` es la flexión vertical, negativa sobre los apoyos y positiva en el tramo. Es lo que muestra *Resultados › Por elemento*; los valores son exactamente los de las estaciones del motor (sin interpolar).
- **Diagramas en 3D:** el visor dibuja el esfuerzo del plano `x-y` local de cada barra (`Mz`, `Vy`, `N`) sobre su eje `y` local, desde la cara del brazo rígido, con el mismo lado que el pórtico plano: el momento positivo del lado `-y` (la fibra traccionada).
- **Pisos desplazables en las columnas del edificio:** el índice `Q` se calcula por combinación, piso y dirección global (`Modelo3D.estabilidad`) con las inercias brutas por 0.70 en columnas y 0.35 en vigas y muros (§6.6.3.1.1), y con los casos `Wx` y `Wy` si están o una fuerza igual por piso si no. A cada tramo le toca el mayor `Q` de los pisos que cruza; `Mz` usa el de la dirección del eje local `y` y `My` el del `z`, y una columna girada, el mayor de los dos. Si `Q > 0.05` y `k·lu/r > 22` (con `k ≥ 1`), los momentos son `Mns + δs·Ms`, con `Ms` los de los casos de viento y empuje, y con ellos se aplica después `δ` a lo largo de la barra. El tramo no cumple si `Q > 1/3` (`δs > 1.5`) en una combinación con cargas laterales, o si `Q ≥ 1` en cualquiera. Sin diafragmas no hay `Q`: el tramo se toma no desplazable y lo avisa.
- **Vigas de los pisos desplazables:** la viga equilibra en el nudo los momentos magnificados de las columnas (§6.6.4.6.3), así que su envolvente se rehace con los casos de viento y empuje multiplicados por `δs`, con todos sus esfuerzos. `Q` es el mayor de los pisos que llegan a su cota por abajo y por arriba, en la dirección de la viga (en una oblicua, el mayor de las dos). Se aplica aunque las columnas del piso no sean esbeltas, del lado seguro. Si `δs > 1.5` en una combinación con cargas laterales, la viga no cumple. Con resultados P-Δ no se amplifica nada. Los diagramas de la etapa *Cálculo* siguen siendo los del análisis, sin `δs`.

## Segundo orden: P-Δ, carga crítica y estabilidad de pisos

Módulo `nervi_core::espacial::segundo_orden` en Rust y `Modelo3D.resolver(..., segundo_orden=True)`, `Modelo3D.pandeo` y `Modelo3D.estabilidad` en Python (issue #19, tarea C6). Solo para el pórtico espacial. El análisis lineal y su contrato no cambian.

- **P-Δ.** Cada combinación se resuelve aparte, `[K + Kg(N)] u = P`, porque no vale la superposición: los casos sueltos y `Resultados3D.combinar` siguen siendo lineales. `Kg` lleva solo el giro de la cuerda, `N/L·[[1, -1], [-1, 1]]` en las dos traslaciones transversales (McGuire, Gallagher y Ziemian, ec. 9.9, sin el término axil), con `N` el axil medio de la barra, positivo en tracción. Se itera desde el análisis lineal hasta que ningún axil cambia más de `1e-12` por el mayor.
- **P-δ** (la curvatura de la barra entre nudos) no entra en el P-Δ: lo cubre la magnificación de momentos de la norma o partir la barra en varios tramos.
- **Brazos rígidos.** Los que siguen el eje de la barra también giran: aportan `N·a·θ` en su nudo, así que el equilibrio deformado se cumple en toda la altura de la columna.
- **Fuerzas de extremo y reacciones:** en ejes locales sin deformar, en equilibrio con las cargas en la geometría deformada. **Diagramas:** con los cortantes perpendiculares a la cuerda deformada, para que siga valiendo `Vy = dMz/dx` y `Vz = dMy/dx`. Por eso en segundo orden el cortante del diagrama en un extremo difiere de la fuerza de extremo en `N·Δ/L`; los momentos y el axil coinciden.
- **Inestabilidad:** si las cargas superan la crítica, `K + Kg` deja de ser definida positiva y se lanza `nervi.InestabilidadError`.
- **Carga crítica:** `([K] + λ[Kg]) Δ = 0` con los axiles lineales de la combinación (ec. 8.6). `λ` multiplica todas las cargas de la combinación. Por defecto usa la matriz consistente (ec. 9.18, incluye P-δ); en las barras con giros liberados, la del P-Δ. Conviene partir en dos o más tramos las barras que puedan pandear entre nudos. Las formas se escalan a una traslación máxima de 1.
- **Índice de estabilidad de un piso:** `Q = ΣPu·Δo / (Vus·lc)`, con `ΣPu` la carga vertical que cruza la media altura del piso en la combinación, `Δo` la deriva entre maestros y `Vus` el cortante del piso, los dos del análisis lineal de una carga lateral: el caso que se indique o, si no, una fuerza igual en cada diafragma. `lc` es la altura entre diafragmas y el primer piso se mide desde la cota más baja.
- **Primer orden en la misma llamada:** con `segundo_orden=True`, `resolver` también superpone las combinaciones (con su envolvente y sus `grupos`) y las deja en `Resultados3D.primer_orden`, bit a bit iguales al análisis lineal, para comparar. Los `grupos` (ELU, ELS) valen también en segundo orden: la envolvente de cada uno es la de sus combinaciones P-Δ.
- **Amplificación** (`nervi.amplificacion`): `|P-Δ| / |primer orden|` de un valor; donde el primer orden es menor que `1e-9` del mayor de su columna no hay amplificación (`nan`). En la ventana se informa la del `|M| máx.` de cada elemento y la de la deriva de cada piso, junto con `1/(1 - Q)` del índice de estabilidad con las mismas inercias para comparar.
- **Pasar la carga crítica:** si con la matriz geométrica un GDL cargado queda sin rigidez, también es `InestabilidadError` (antes salía como carga sin rigidez).
- **En el edificio:** el dimensionamiento y la memoria usan siempre el análisis lineal y amplifican con `δs` (ACI 318-19 §6.6.4.6) aunque P-Δ esté prendido: sumar los dos contaría el efecto dos veces.
- **Inercias:** las tres herramientas usan las del modelo. Quien calcula tiene que cargarlas reducidas por fisuración si la norma lo pide; `estabilidad` acepta además `factores_inercia`, un factor por barra que multiplica `Iy` e `Iz`.

## Dinámica: masas, modal y espectro (Fase 2b)

Módulo `nervi_core::espacial::dinamica` en Rust y `Modelo3D.modal` / `nervi.dinamica` en Python (issues #16, #17 y #18). Solo para el pórtico espacial; las masas se dan aparte del modelo estático, así que el análisis estático y su contrato no cambian.

### Unidades

Las del modelo: con fuerzas en kN y longitudes en m, la masa va en **t** (kN·s²/m), las inercias de rotación en t·m², la gravedad en m/s² (9.80665 por defecto; en cm, 980.665) y la aceleración espectral `Sa` en m/s². Los periodos, en s.

### Masas

- **Nodales**: `[mx, my, mz, Jx, Jy, Jz]` en ejes globales (`masa_nodal(nudo, m)` pone `m` en las tres traslaciones).
- **De las barras**: masa por unidad de longitud `m` (por ejemplo `ρ·A`). **Concentrada** (por defecto): `m L/2` en las tres traslaciones de cada extremo; se **desprecia la inercia rotacional**. **Consistente**: matriz 12×12 de Przemieniecki (cap. 11) con las mismas funciones de forma de la rigidez; la torsión usa el momento polar `Iy + Iz` y no hay inercia rotacional de flexión. Las barras con liberaciones usan siempre masa concentrada.
- **Desde los casos de carga**: `m = -Fz · factor / g` con la componente vertical global de las cargas (las que apuntan hacia abajo dan masa positiva). Las cargas en barras se reparten a sus nudos como las reacciones de una viga simplemente apoyada. Va como masa traslacional en X, Y y Z. Si las cargas netas de un nudo apuntan hacia arriba, el modelo es inválido.
- La masa de los GDL restringidos no participa. Un GDL libre con masa y sin rigidez es un error (`MecanismoError`).
- **Con diafragma rígido** la masa se lleva a los GDL independientes con `Tᵀ M T`: la masa horizontal de los nudos del piso queda **concentrada en el maestro**, con la inercia de rotación `Σ m (dx² + dy²)` respecto de él; la vertical queda en cada nudo. `ResultadosModal3D.diafragmas` da para cada piso la masa en X e Y, el **centro de masa** y la inercia de rotación alrededor de él. Las inercias `M φ` de los modos se informan en los GDL independientes (las horizontales del piso, en el maestro).

### Modos

- `[K]{φ} = ω²[M]{φ}` en los GDL libres. Se devuelven los `n_modos` de menor frecuencia, ordenados de menor a mayor `ω` (o menos, si el modelo tiene menos GDL con masa).
- **Normalización a masa**: `φᵀ M φ = 1`. **Signo**: la componente traslacional de mayor valor absoluto de cada modo es positiva.
- Factor de participación `Γ = φᵀ M r`, con `r` la traslación rígida unitaria en X, Y o Z (los giros de `r` valen cero); masa modal efectiva `Γ²`; masa total `rᵀ M r` en los GDL libres. Con todos los modos, la suma de masas efectivas es la masa total.
- Métodos: **denso exacto** hasta 1500 GDL con masa (la condensación de los GDL sin masa es exacta) y **Lanczos** con transformación espectral (`σ = 0`) y bloqueo de los modos hallados por encima; los dos dan el mismo resultado, incluidas las frecuencias repetidas.

### Espectro de respuesta

- Espectro dado como pares `(T, Sa)` con periodos crecientes, interpolado linealmente; fuera del rango se toma el extremo más cercano.
- Dirección de la excitación: un vector en globales, usado tal cual (`"X"` es `(1, 0, 0)`).
- Respuesta de cada modo: la estática con `uₙ = Γₙ Sa(Tₙ)/ωₙ² φₙ` y fuerzas `fₙ = Γₙ Sa(Tₙ) M φₙ`. Cortante basal del modo: suma de sus reacciones.
- **Combinación** de cada magnitud por separado (desplazamientos, reacciones, fuerzas de extremo, cada esfuerzo en cada estación y el cortante basal de cada modo): SRSS o CQC con el coeficiente de Der Kiureghian para amortiguamiento igual en todos los modos (Chopra, ec. 13.7.10). El resultado es un **valor absoluto**, sin signo: no se suma con signo a otros casos.
- Los diagramas combinados se dan en estaciones equidistantes, porque la combinación no es lineal entre ellas.
- El espectro también puede ser el de una norma (`EspectroASCE7_16`), que se evalúa con su fórmula cerrada en cada periodo, sin tabular.

### Sismo normativo (C11, issue #81)

Módulo `nervi_core::espacial::sismo` y, en Python, `nervi.dinamica.EspectroASCE7_16`, `EscaladoASCE7_16` y `ResultadosModal3D.sismo`. Experimental, sin revisión de un ingeniero estructural.

- **Espectro de ASCE 7-16** (§11.4.6, ec. 11.4-5 a 11.4-8): `T0 = 0,2 SD1/SDS`, `TS = SD1/SDS`; `Sa = SDS (0,4 + 0,6 T/T0)` hasta `T0`, `SDS` hasta `TS`, `SD1/T` hasta `TL` y `SD1 TL/T²` después, en `g`. Para el análisis se divide por `R/Ie` (§12.9.1.2) y se multiplica por `g` en las unidades del modelo. `SDS`, `SD1`, `TL`, `R`, `Cd` e `Ie` los da quien proyecta: Nervi no trae los mapas ni las tablas de la norma.
- **Desplazamientos**: los del análisis con `Sa·Ie/R` se multiplican por `Cd/Ie` (§12.9.1.2); esfuerzos, reacciones y cortante quedan con `Ie/R`.
- **Coeficiente sísmico** `Cs` (§12.8.1.1): `SDS/(R/Ie)` (12.8-2), acotado por `SD1/(T R/Ie)` si `T ≤ TL` (12.8-3) o `SD1 TL/(T² R/Ie)` si no (12.8-4), y con mínimos `0,044 SDS Ie ≥ 0,01` (12.8-5) y, si `S1 ≥ 0,6 g`, `0,5 S1/(R/Ie)` (12.8-6). El periodo `T` lo indica quien proyecta (§12.8.2 lo acota con `Cu Ta`).
- **Escalado** (§12.9.1.4): por dirección, `Vt` es la combinación entre modos de la proyección del cortante basal de cada modo sobre la dirección. Si `Vt < V = Cs W`, las fuerzas se multiplican por `V/Vt` (§12.9.1.4.1); si `Vt < Cs W` con el `Cs` de (12.8-6), las derivas y desplazamientos por `Cs W/Vt` (§12.9.1.4.2). `W` es el peso sísmico efectivo (§12.7.2), en unidades de fuerza.
- **Direcciones**: cada dirección se combina entre modos (SRSS o CQC) y se escala; después se combinan las direcciones magnitud por magnitud, en valor absoluto: `máxᵢ (rᵢ + 0,3 Σⱼ≠ᵢ rⱼ)` (100 % + 30 %, §12.5.3.1(a), o con otro porcentaje) o `√Σ rᵢ²` (SRSS, EN 1998-1 §4.3.3.5.1). Cada esfuerzo de cada estación se combina por separado.
- **El sismo en las combinaciones**: como `E` no tiene signo, la combinación `Σ f·caso + fE·E` se resuelve como dos estados, `(+E)` con `+|fE|·|E|` y `(-E)` con `-|fE|·|E|` en **cada** magnitud (desplazamientos, reacciones, fuerzas de extremo y esfuerzos de cada estación). Es la práctica habitual con la respuesta espectral; los esfuerzos simultáneos de un estado (por ejemplo `N` y `M` para una columna) no están en equilibrio entre sí y quedan del lado seguro. Los dos estados entran en las envolventes; las estaciones son las de la parte estática (la respuesta espectral no tiene cargas en el tramo). Una combinación sin sismo da lo mismo que antes, bit a bit.
- **Efecto sísmico en las combinaciones** (§12.4.2): `E = Eh ± Ev` con `Eh = ρ QE` (§12.4.2.1) y `Ev = 0,2 SDS D` (§12.4.2.2). `nervi.design.combinaciones.generar(..., sismo_vertical=0.2·SDS, redundancia=ρ)` lo aplica en 2.3.6 (6) (`(1,2 + 0,2 SDS) D + ρ E`) y (7) (`(0,9 - 0,2 SDS) D + ρ E`), que son 5.3.1e y g de ACI 318-19; sin esas opciones, lo mismo que antes. `ρ` (1 o 1,3 según §12.3.4) lo elige quien proyecta. El factor de `D` se aplica a todo el caso `D`, como en la norma.
- **Sismo del edificio** (`ModeloCalculo.sismo`, `edificio.json` → `sismo`): sale de los modos del modelo generado con la masa del edificio (`modal.masa`). El peso sísmico `W` de cada dirección es la masa que puede participar en ella por `g` (`masa_total · g`, §12.7.2), en kN. En las combinaciones de la norma entra el caso `E` una vez por combinación sísmica (la variante con `-E` es la misma, porque el sismo no tiene signo) y después cada una se resuelve como `(+E)` y `(-E)` (`nervi.idealizacion.expandir_sismo`); el estado límite de los dos es el de la combinación.
- **Pisos desplazables con sismo** (ACI 318-19 §6.6.4.6): el sismo es una carga lateral, como el viento y el empuje. En las columnas, `Ms` de un estado sísmico es `fE·|E|` con los diagramas del sismo en las mismas estaciones; en las vigas, la envolvente amplificada multiplica también el factor del sismo por `δs` (`Modelo3D.envolvente_amplificada(..., sismo=)`). `ΣPu` del índice `Q` sale de las combinaciones sin el sismo: el sismo horizontal no agrega carga vertical neta (`Ev` ya está en el factor de `D`).
- Todavía no: la excentricidad accidental (§12.8.4.2), la deriva combinada de piso del sismo y su límite, segundo orden con sismo, otras normas sísmicas y la interfaz.

### Pórtico plano (`nervi.dinamica_plana`)

- El pórtico plano no tiene motor dinámico propio: `modelo_espacial` lo lleva al plano XZ (`(x, y) → (x, 0, y)`), con `Iz = I`, el vector de referencia igual al eje `y` local plano y `uy`, `rx`, `rz` restringidos en todos los nudos. Así `N`, `Vy` y `Mz` espaciales son `N`, `V` y `M` del plano y el giro plano `rz` es `-ry` (ver «Ejes locales» del pórtico espacial).
- La masa sale solo de los casos (`-Fy · factor / g`) o de masas nodales, siempre concentrada en los nudos y en X e Y del plano. Las cargas térmicas y los momentos en el tramo no aportan masa.
- Las magnitudes vuelven al plano como `ux, uy, rz`, `Rx, Ry, Mz` y `N, V, M`. La dirección `"Y"` del espectro es la vertical del plano.
- **Forma modal dibujada** (`ResultadosModalPlano.modos`): el modo escalado para que su mayor traslación valga 1 en unidades de longitud, con los esfuerzos de esa deformada. Se obtiene resolviendo el modelo con las fuerzas `ω² M φ`, que con masa concentrada reproducen `φ` exactamente. Sus esfuerzos solo muestran la forma: no son solicitaciones.
- En la interfaz y en `.nrv` (módulo `dinamica`), los espectros se dan en **`Sa/g`** y se multiplican por `g` de la unidad de longitud del modelo antes de calcular.
