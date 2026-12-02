# Casos de verificación

Esta carpeta es la biblioteca de casos de referencia de Nervi. Cada archivo `.toml` es un caso: un modelo, los resultados esperados y la **fuente** de donde salen (fórmula cerrada, libro con página o ejemplo publicado). El CI resuelve todos los casos en cada aporte y falla si algún valor se aleja del esperado más que la tolerancia.

Para aportar un caso **no hace falta saber Rust ni tocar el motor**: alcanza con escribir un archivo de texto.

## Cómo agregar un caso

1. Copiá un caso parecido (por ejemplo `vigas/biempotrada-carga-uniforme.toml`) a la subcarpeta que corresponda (`vigas/`, `porticos/`, `cerchas/`, `espacial/` para el pórtico espacial, o una nueva) con un nombre corto en minúsculas y con guiones.
2. Cambiá el título, la fuente, el modelo y los valores esperados.
3. Corré las pruebas: `pytest tests/test_verificacion.py` (después de `maturin develop --release`).
4. Mandá el PR con su entrada en `docs/bitacora/` (ver `CONTRIBUTING.md`).

Si el ejemplo es de un libro, citá autor, título, edición, página y número de ejemplo, y escribí los datos y resultados con tus palabras y números: **no copies el enunciado ni las figuras** (derechos de autor). Si el libro da resultados redondeados, poné la tolerancia que corresponda (por ejemplo `tolerancia = 1e-3`).

## Ejemplos de libros

La carpeta [`libros/`](libros/) junta problemas de los libros de Análisis Estructural que se usan en las cátedras (issue [#6](https://github.com/jeronimobareiro/nervi/issues/6)). Cada caso lleva, además de `fuente`, una tabla `[referencia]` que el CI revisa:

```toml
[referencia]               # valores ilustrativos
libro = "Apellido, N., Título del libro"
edicion = "3.ª"
seccion = "cap. 4, método de las fuerzas"
datos = "libro"          # o "propios"
pagina = 123             # obligatorio si datos = "libro"
ejemplo = "4.2"          # obligatorio si datos = "libro"
# derivacion = "derivaciones.py, viga_tres_tramos()"   # obligatorio si datos = "propios"
```

- **`datos = "libro"`**: el ejemplo resuelto del libro, con sus datos y los resultados que publica. Citá página y número de ejemplo, y poné una `tolerancia` acorde a las cifras que da el libro (por ejemplo `1e-3`).
- **`datos = "propios"`**: un problema del mismo tipo con datos elegidos por quien lo aporta, resuelto a mano con el método de la sección citada. La solución va como función en [`libros/derivaciones.py`](libros/derivaciones.py), con aritmética exacta (`sympy`), sin usar el motor de Nervi. Así el resultado esperado se puede revisar y reproducir aunque no se tenga el libro.

Hoy hay un ejemplo transcripto (`merriman-cercha-fink.toml`, Merriman y Jacoby, 1907, art. 5) y cinco casos con datos propios: viga continua de tres tramos, viga con asentamiento y voladizo, pórtico con columnas desiguales y desplazamiento lateral, pórtico de dos pisos y cercha Pratt (con su flecha por trabajo virtual). Si tenés el libro a mano, transcribir un ejemplo resuelto con `datos = "libro"` es un muy buen primer aporte.

Dos claves opcionales ayudan a quien revise: `derechos` (por qué se puede usar la fuente) y `consulta` (dónde leerla, por ejemplo Internet Archive). De cualquier libro se pueden usar los datos y los resultados numéricos; el texto y las figuras solo si la obra es de dominio público o tiene licencia compatible con GPL-3.0. Son de dominio público, por ejemplo, las obras del gobierno de EE. UU. y los libros de autores fallecidos hace más de 70 años. Los libros de la editorial Mir, en general, no lo son.

Cuando la solución a mano supone barras axialmente rígidas (pendiente-deflexión, distribución de momentos), usá `A = 1.0e4` y `tolerancia = 1e-6`: con áreas menores pesa el acortamiento de las barras y con áreas mucho mayores aparece error de redondeo.

## Formato

```toml
titulo = "Viga biempotrada con carga uniforme"
fuente = "Roark's Formulas for Stress and Strain, 8.ª ed., tabla 8.1"
descripcion = "M_extremos = -qL²/12, M_centro = qL²/24"   # opcional
unidades = "kN, m"                                      # informativo
estaciones = 11      # opcional: puntos del diagrama por barra (11 por defecto)
tolerancia = 1e-9    # opcional: tolerancia relativa (1e-9 por defecto)
tolerancia_abs = 1e-12  # opcional: tolerancia absoluta, útil si el esperado es 0

[parametros]         # opcional: nombres que se pueden usar en cualquier número
E = 2.0e8
I = 1.0e-4
L = 5.0
q = 8.0
k = "q*L**2"         # un parámetro puede usar los anteriores

[modelo]
nudos = [[0, 0], ["L", 0]]                          # [x, y]
barras = [{ i = 0, j = 1, E = "E", A = 0.01, I = "I" }]
# Opcional en cada barra: articulada_i = true, articulada_j = true
apoyos = [
    { nudo = 0, ux = true, uy = true, rz = true },  # empotramiento
    { nudo = 1, uy = true },                        # carrito
]
resortes = [{ nudo = 1, kx = 1.0e5 }]               # opcional: kx, ky, krz

[[cargas]]           # una tabla por carga
caso = "q"
tipo = "uniforme"
barra = 0
qy = "-q"

[[esperado]]         # una tabla por valor a comparar
caso = "q"
que = "seccion"
barra = 0
x = "L/2"
componente = "M"
valor = "q*L**2/24"
```

Cualquier número puede escribirse como expresión entre comillas: `+ - * / **`, paréntesis, los parámetros, `pi` y las funciones `sqrt`, `sin`, `cos`, `tan`, `radianes` y `abs`. Así el valor esperado queda escrito igual que la fórmula del libro.

### Cargas

| `tipo` | Claves | Significado |
|---|---|---|
| `nodal` | `nudo`, `fx`, `fy`, `mz` | Fuerzas en ejes globales |
| `uniforme` | `barra`, `qx`, `qy`, `ejes` | En toda la luz |
| `puntual` | `barra`, `a`, `px`, `py`, `ejes` | A la distancia `a` del nudo i |
| `trapezoidal` | `barra`, `a`, `b`, `qx1`, `qy1`, `qx2`, `qy2`, `ejes` | Lineal de `a` a `b` (sin `a` = 0, sin `b` = hasta el nudo j) |
| `momento` | `barra`, `a`, `mz` | Momento concentrado antihorario a la distancia `a` del nudo i |
| `termica` | `barra`, `alfa`, `dt`, `gradiente`, `h` | `ΔT` uniforme y `T(cara -y) - T(cara +y)` en una sección de canto `h` |
| `desplazamiento_impuesto` | `nudo`, `ux`, `uy`, `rz` | Asentamiento de un apoyo |

`ejes` es `"local"` (por defecto) o `"global"`. Las convenciones de signos están en [`docs/convenciones.md`](../docs/convenciones.md): `y` hacia arriba, giros antihorarios positivos, momento positivo si tracciona la fibra de abajo, axil positivo en tracción, reacciones como fuerzas del apoyo sobre la estructura.

### Valores esperados

| `que` | Claves | `componente` |
|---|---|---|
| `desplazamiento` | `nudo` | `ux`, `uy`, `rz` |
| `reaccion` | `nudo` | `Rx`, `Ry`, `Mz` |
| `seccion` | `barra` y `x` (distancia desde el nudo i) **o** `extremo = "max"` / `"min"` | `N`, `V`, `M`, `u`, `v` (`u`, `v` en ejes locales) |

- `x` tiene que caer en una estación del diagrama: los extremos de la barra, las `estaciones` equidistantes, los puntos de cargas puntuales y momentos, los extremos de las trapezoidales y los de cortante nulo. Si no cae, el ejecutor lo dice; ajustá `estaciones`.
- Bajo una carga puntual o un momento concentrado hay dos valores; `lado = "izquierda"` (por defecto) o `lado = "derecha"` elige cuál.
- `extremo` toma el máximo o el mínimo del diagrama de la barra, útil para `M_máx` y flechas máximas.
- Cada valor esperado puede tener su propia `tolerancia`, `tolerancia_abs` y una `descripcion` que aparece si falla.

## Pórtico espacial

La carpeta [`espacial/`](espacial/) junta los casos del pórtico espacial (`nervi.Modelo3D`, issue [#15](https://github.com/jeronimobareiro/nervi/issues/15)). Llevan la misma tabla `[referencia]` que los ejemplos de libros, y las soluciones a mano están en [`espacial/derivaciones.py`](espacial/derivaciones.py).

| Caso | Fuente | Qué verifica | Diferencia con la fuente |
|---|---|---|---|
| `mgz-5-8-parrilla.toml` | McGuire, Gallagher y Ziemian, *Matrix Structural Analysis*, 2.ª ed., ej. 5.8, p. 116-118 | Parrilla en L con flexión y torsión, carga uniforme y puntual | 0,006 % a 0,10 % |
| `mgz-5-4-cercha-espacial.toml` | Ídem, ej. 5.4, p. 104-106 | Cercha espacial de cuatro bielas | 0,001 % a 0,24 % |
| `portico-espacial-un-piso.toml` | Datos propios, método directo de la rigidez del mismo libro (ec. 4.34 y 5.16) | Pórtico de un piso con una columna girada por vector de referencia, cargas en ejes locales y globales | menos de 1e-13 |
| `edificio-tres-pisos-diafragma.toml` | Datos propios, rigidez de piso de Chopra, *Dynamics of Structures*, 1.ª ed. (1995), cap. 9 | Edificio de tres pisos con diafragma rígido y planta asimétrica | menos de 1e-14 |
| `chopra-13-13-edificio-dos-pisos.toml` | Chopra, *Dynamics of Structures*, 1.ª ed. (1995), ej. 13.13, p. 537-540 | Edificio de dos pisos con diafragmas rígidos y planta asimétrica: periodos, modos, Γ y corte basal del pórtico A por espectro (SRSS y CQC) | 0,003 % a 0,27 % |
| `chopra-13-12-un-piso.toml` | Ídem, ej. 13.7, p. 494, y ej. 13.12, p. 534-536 | Sistema de un piso con planta asimétrica: frecuencias, modos, Γ, masas efectivas y respuesta por espectro | 0,002 % a 0,07 % |

En los dos ejemplos del libro la diferencia sale de que el libro arma el sistema con coeficientes redondeados a 3 o 4 cifras: con su matriz impresa se obtienen exactamente sus resultados (`mgz_5_4_redondeo()` y `mgz_5_8_redondeo()`), y Nervi da la solución exacta. Por eso esos casos usan `tolerancia = 1e-3` (y `3e-3` en el valor más chico de la cercha). El libro lo distribuyen gratis sus autores en [Bucknell University](https://digitalcommons.bucknell.edu/books/7/).

Con los ejemplos de Chopra pasa lo mismo: el libro calcula con Γ, φ y D redondeados (`chopra_13_13_redondeo()` da 48.43 kips para el corte del modo 1, contra 48.4 publicado y 48.489 exacto), y Nervi coincide con la solución exacta de `chopra_13_13()` y `chopra_13_12()` (40 dígitos) a menos de 5e-15. Los valores de 3 cifras llevan `tolerancia = 2e-3` o `3e-3`. Cada pórtico del libro se modela como una columna empotrada con los giros del piso impedidos y la flexión de la otra dirección y la torsión liberadas: con `E = 144` y `h = 12`, `12EI/h³ = I`, así que la inercia es la rigidez de piso publicada.

Un caso es espacial cuando `[modelo]` lleva `dimension = 3`:

```toml
[modelo]
dimension = 3
nudos = [[0, 0, 0], [5, 0, 0], [5, 0, 3]]           # [x, y, z], Z vertical
barras = [
    { i = 0, j = 1, E = "E", G = "G", A = 0.1, Iy = 1e-3, Iz = 2e-3, J = 5e-4 },
    { i = 1, j = 2, E = "E", G = "G", A = 0.1, Iy = 1e-3, Iz = 2e-3, J = 5e-4, referencia = [1, 0, 0] },
    { i = 0, j = 2, biela = true, E = "E", A = 0.01 },  # solo axil
]
# Opcional en cada barra: articulada_i, articulada_j, liberaciones (12 valores),
# brazo_i y brazo_j (largo sobre el eje o vector [x, y, z]).
apoyos = [{ nudo = 0, ux = true, uy = true, uz = true, rx = true, ry = true, rz = true }]
resortes = [{ nudo = 2, kx = 1.0e4 }]                # kx, ky, kz, krx, kry, krz
diafragmas = [{ nudos = [1, 2] }]                    # maestro opcional; si no, se crea uno
```

Los maestros que se crean solos toman los números que siguen a los nudos declarados, en el orden de los diafragmas (con 16 nudos, el primero es el 16), y así se les pueden aplicar cargas.

Para verificar el análisis modal y por espectro, el caso suma masas, la tabla `[modal]` y uno o más `[[espectros]]` (si no tiene `[[cargas]]`, no se resuelve ningún caso estático):

```toml
[modelo]
masas = [{ nudo = 3, mx = 0, my = "m1", mz = 0, Jz = "m1*r2" }]  # m o mx, my, mz; Jx, Jy, Jz

[modal]
n_modos = 4
signo = "Y"          # opcional: cada modo se compara con Γ positivo en esa dirección

[[espectros]]
nombre = "CQC"
direccion = "Y"      # X, Y o Z
combinacion = "CQC"  # o SRSS
amortiguamiento = 0.05
puntos = [[0.6, "1.355*g"], [2.0, "0.595*g"]]  # pares (T, Sa)
```

Los modos de Nervi tienen la traslación mayor positiva; con `signo` se les cambia el signo para que coincidan con los del libro (Γ y φ cambian juntos y la respuesta espectral no cambia).

| Carga (`tipo`) | Claves |
|---|---|
| `nodal` | `nudo`, `fx`, `fy`, `fz`, `mx`, `my`, `mz` (globales) |
| `uniforme` | `barra`, `qx`, `qy`, `qz`, `ejes` |
| `puntual` | `barra`, `a`, `px`, `py`, `pz`, `ejes` |
| `trapezoidal` | `barra`, `q1 = [qx, qy, qz]`, `q2`, `a`, `b`, `ejes` |
| `desplazamiento_impuesto` | `nudo`, `ux`, `uy`, `uz`, `rx`, `ry`, `rz` |

| `que` | Claves | `componente` |
|---|---|---|
| `desplazamiento` | `nudo` o `diafragma` (número del diafragma: su maestro) | `ux`, `uy`, `uz`, `rx`, `ry`, `rz` |
| `reaccion` | `nudo` | `Rx`, `Ry`, `Rz`, `Mx`, `My`, `Mz` |
| `seccion` | `barra` y `x`, o `extremo` | `N`, `Vy`, `Vz`, `T`, `My`, `Mz`, `u`, `v`, `w`, `rx` |
| `fuerza_extremo` | `barra` y `en = "i"` o `"j"` | `Fx`, `Fy`, `Fz`, `Mx`, `My`, `Mz` (locales, sobre la barra) |
| `periodo`, `omega` | `modo` (desde 1) | no lleva |
| `participacion`, `masa_participante` | `modo` | `X`, `Y`, `Z` (Γ con el signo de `[modal]`; fracción de la masa total) |
| `modo` | `modo` y `nudo` o `diafragma` | `ux` … `rz` (normalizado a masa) |
| `cortante_basal` | `espectro` y, para un modo, `modo` | `X`, `Y`, `Z` (combinado: valor absoluto; de un modo: con signo de reacción) |

Con `espectro = "nombre"` en lugar de `caso`, `desplazamiento` y `reaccion` dan la respuesta combinada de ese espectro (valores absolutos).

Ejes locales, signos y diafragmas siguen [`docs/convenciones.md`](../docs/convenciones.md) §Pórtico espacial. Para que la torsión del modelo sea la de la fuente, fijate qué inercia usa cada plano: con los ejes por defecto, la flexión vertical de una viga usa `Iz`.

## Cómo se ejecuta

`tests/test_verificacion.py` lee todos los `.toml` de esta carpeta (también en subcarpetas), arma el modelo con la API Python (`nervi.Modelo` o, con `dimension = 3`, `nervi.Modelo3D`), lo resuelve y compara. Un valor pasa si `|calculado - esperado| ≤ tolerancia·|esperado| + tolerancia_abs`. La misma prueba comprueba que, si se altera un valor esperado, el caso falla.

En Python 3.10 hace falta el paquete `tomli` (`pip install tomli`); desde 3.11 viene incluido como `tomllib`.
