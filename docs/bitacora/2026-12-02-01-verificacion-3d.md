# 2026-12-02-01 · Verificación del pórtico espacial contra ejemplos publicados

- **Agente:** Claude (Claude Code)
- **Pedido por:** Jerónimo Bareiro
- **Rama / PR / commit:** `claude/project-thread-rgfueg`, PR #121
- **Fase de la hoja de ruta:** Fase 2a, tarea C3 del cronograma, issue #15

## Qué se pidió

Tarea C3 del cronograma: verificar el análisis 3D del motor contra ejemplos publicados, con un edificio con diafragma rígido, citando las fuentes y los errores obtenidos, y reportar antes de corregir cualquier discrepancia real del motor.

## Qué se hizo

- El ejecutor de la biblioteca de casos (`tests/test_verificacion.py`) acepta casos del pórtico espacial con `dimension = 3` en `[modelo]`: nudos `[x, y, z]`, barras con `E, G, A, Iy, Iz, J`, vector de referencia, articulaciones, liberaciones, brazos rígidos y bielas, apoyos y resortes de seis GDL, diafragmas, cargas nodales, uniformes, puntuales, trapezoidales y asentamientos, y valores esperados de desplazamientos (también del maestro de un diafragma), reacciones, esfuerzos de sección y fuerzas de extremo. Los casos 2D no cambian.
- El ejecutor también verifica el análisis modal y por espectro: masas en `[modelo]`, tabla `[modal]` (con `signo` para comparar los modos con el signo del libro), `[[espectros]]` y valores esperados de periodo, frecuencia, factor de participación, masa participante, forma modal, cortante basal (combinado o de un modo) y desplazamientos y reacciones combinados.
- Carpeta nueva `verification/espacial/` con seis casos y sus soluciones a mano en `verification/espacial/derivaciones.py` (`sympy` y `mpmath`, sin usar Nervi):

| Caso | Fuente | Valores | Diferencia máxima |
|---|---|---|---|
| Parrilla con torsión | McGuire, Gallagher y Ziemian, *Matrix Structural Analysis*, 2.ª ed., ej. 5.8, p. 116-118 | 9 (desplazamiento y giros de b, reacciones y torsores) | 0,10 % |
| Cercha espacial | Ídem, ej. 5.4, p. 104-106 | 15 (desplazamiento de a y 12 reacciones) | 0,24 % (`u_a`); el resto, 0,08 % |
| Pórtico espacial de un piso con columna girada | Datos propios, método directo de la rigidez del mismo libro (ec. 4.34 y 5.16) en racionales | 30 | 1e-13 |
| Edificio de tres pisos con diafragma rígido y planta asimétrica | Datos propios, rigidez de piso de Chopra, *Dynamics of Structures*, 1.ª ed. (1995), cap. 9 | 16 | 3e-15 |
| Edificio de dos pisos con diafragmas rígidos y planta asimétrica | Chopra, *Dynamics of Structures*, 1.ª ed. (1995), ej. 13.13, p. 537-540 | 36 (periodos, frecuencias, Γ, modos, cortes del pórtico A por modo y SRSS y CQC) | 0,27 % |
| Sistema de un piso con planta asimétrica | Ídem, ej. 13.7, p. 494, y ej. 13.12, p. 534-536 | 20 (frecuencias, Γ, modos, masas efectivas, desplazamientos y cortes SRSS y CQC) | 0,07 % |

- Errores de cada valor de los ejemplos del libro (Nervi contra el libro): parrilla `w_b` -0,065 %, `θx_b` +0,042 %, `θy_b` +0,016 %, `R_za` +0,084 %, `R_mxa` -0,102 %, `R_mya` -0,097 %, `R_zc` -0,046 %, `R_mxc` -0,082 %, `R_myc` -0,008 %; cercha `u_a` -0,243 %, `v_a` -0,001 %, `w_a` -0,045 % y reacciones entre 0,005 % y 0,075 %.
- Errores contra Chopra (Nervi contra el libro), ej. 13.13: periodos -0,028 %, +0,066 %, -0,028 % y -0,011 %; Γ entre -0,008 % y +0,082 %; modos hasta 0,14 % (giros de 3 cifras); corte del pórtico A por modo +0,18 %, +0,21 %, +0,27 % y -0,02 %; SRSS 74,78 contra 74,7 (+0,11 %) y CQC 86,52 contra 86,4 (+0,14 %). Ej. 13.7 y 13.12: frecuencias +0,008 % y +0,002 %, Γ +0,02 %, masas efectivas ±0,07 %, respuestas combinadas entre -0,005 % y +0,043 %.
- `scripts/preparar_sitio.py` y las traducciones del sitio suman el grupo *Pórtico espacial* a la tabla de casos.

## Cómo se verificó

- `pytest tests/test_verificacion.py`: los 25 casos pasan (los 6 del pórtico espacial, 2 con modos y espectro), cada caso 3D falla si se altera un valor esperado y los casos 3D tienen su `[referencia]` revisada (página y ejemplo, o función de `derivaciones.py`).
- Las diferencias con el libro vienen de su redondeo: `mgz_5_4_redondeo()` y `mgz_5_8_redondeo()` resuelven el sistema con los coeficientes que imprime el libro (por ejemplo 0.00949 en lugar de 0.0094875, sin sumar 7.692 y 14.423 de la torsión) y dan exactamente sus resultados. Nervi da la solución exacta, así que esos casos usan `tolerancia = 1e-3` (y `3e-3` en `u_a` de la cercha, el valor más chico).
- En los ejemplos de Chopra la diferencia también es del redondeo: `chopra_13_13_redondeo()` rehace el corte del modo 1 con el Γ, D y φ que imprime el libro y da 48,43 (publicado 48,4; exacto 48,489), y los cortes combinados salen de sumar los términos redondeados de su tabla E13.13c (74,65 y 86,37). `chopra_13_13()` y `chopra_13_12()` resuelven el problema de autovalores y el espectro con 40 dígitos y Nervi coincide con ellos a menos de 5e-15. Tolerancia `1e-3`, y `2e-3` o `3e-3` en los valores de 3 cifras.
- Los dos casos con datos propios coinciden con la solución exacta a precisión de máquina. En el pórtico, cada carga por separado (nodal, uniforme y puntual en ejes locales y globales) se comparó contra la derivación antes de juntarlas.
- No se tocó el motor ni la API: no hace falta medir con el banco de tiempos.

## Decisiones tomadas

- Fuente principal: el libro de McGuire, Gallagher y Ziemian, que sus autores distribuyen gratis (Bucknell University) y que Jerónimo subió al proyecto. Del libro se usan solo los datos y los resultados numéricos, con la cita.
- El libro no trae un pórtico espacial ni un edificio con diafragma resueltos con resultados lineales (el capítulo 9 da cargas críticas y el ejemplo 13.9 es plano). Por eso esos dos casos son de datos propios, resueltos aparte con el método del libro y con el de Chopra, como los de `verification/libros/`.
- Se descartó el ejemplo 13.9 (brazos rígidos): el libro no da las propiedades de los perfiles W14x68 y W18x35 y con las del manual AISC el desplazamiento lateral sale 1,02 in contra 0,630 in publicados, aunque la relación con y sin brazos (0,866 contra 0,862) coincide. Hace falta saber qué propiedades usó el libro.
- La cercha espacial está en kN y m aunque el libro usa mm (ver problemas conocidos).
- Chopra idealiza cada pórtico como plano, con su matriz de rigidez lateral. En Nervi cada pórtico es una columna empotrada con los giros del piso impedidos: con `E = 144` kips/ft² y `h = 12` ft, `12EI/h³ = I`, así que la inercia es la rigidez de piso publicada; la flexión en la otra dirección y la torsión se liberan para que no aporten rigidez. Los pisos no tienen masa en X porque el libro solo excita en Y. El libro da el espectro solo por sus ordenadas en cada periodo: el caso usa un espectro en escalones que contiene esos valores.
- Los capítulos 9 y 13 de Chopra los subió Jerónimo desde su ejemplar (1.ª ed., Prentice Hall, 1995, según la ficha de catalogación). Del libro se usan solo datos y resultados numéricos, con la cita.

- Firma DCO: Jerónimo autorizó por escrito en el hilo de trabajo (02/12/2026) que el agente agregue su `Signed-off-by` a los commits de este PR.

## Documentación actualizada

- `verification/README.md`: sección *Pórtico espacial* con el formato 3D, la tabla de casos, fuentes y diferencias.
- `docs/ESTADO.md`: verificación del pórtico espacial, cantidad de casos y pruebas, y siguiente paso.
- `docs/hoja-de-ruta.md`: Fase 2a, tarea C3 y fila del #15 en curso.
- `scripts/preparar_sitio.py` y `sitio/idiomas/*/config.yml`: grupo *Pórtico espacial* en la tabla de casos del sitio.
- README y traducciones, `CONTRIBUTING.md` y `AGENTS.md` no cambian: lo que Nervi hace y cómo se aporta un caso siguen igual (el README ya nombra la verificación 3D como pendiente del #15, que sigue abierto).

## Pendiente y problemas conocidos

- **Discrepancia del motor (reportada, sin corregir):** `Modelo3D.agregar_biela` falla con "estructura inestable (mecanismo)" en la cercha del ejemplo 5.4 si se modela en kN y mm (`E = 200`, `A = 20 000`), y funciona en kN y m. La biela usa `A²` como inercias y `J` "porque se condensan por completo", pero en mm esos valores son enormes y el resto numérico de la condensación de la torsión supera el umbral relativo (`1e-14`) con que el análisis detecta los giros sin rigidez. Depende de las unidades, no de la estructura.
- El pórtico espacial de un piso sigue con datos propios: no se encontró uno publicado con resultados lineales.
- El ejemplo 13.9 queda pendiente de las propiedades de perfil que usó el libro.

## Para quien siga

- Para sumar un caso 3D, copiá uno de `verification/espacial/` y leé `verification/README.md` §Pórtico espacial.
- Si se corrige la biela, conviene sumar la cercha del ejemplo 5.4 también en mm como prueba de que no depende de las unidades.
