# Capa de normas

Nervi se rige hoy por ACI 318 (hormigón), AISC 360 (acero) y ASCE 7 (cargas, sismo y viento), decididas el 01/12/2026 (#20). La capa de normas deja el modelo, el motor y la interfaz preparados para sumar otras (otra edición de ACI 318, CIRSOC 201, NBR 6118, EN 1992-1-1…) sin tocar los resultados de las que ya están.

## Familias

Cada proyecto elige una norma por **familia**. Se guardan en `diseno.json` → `normas` ([`formato-nrv.md`](formato-nrv.md) §4b).

| Familia | Qué decide | Por defecto | Estado |
|---|---|---|---|
| `cargas` | Tipos de carga y combinaciones (más adelante viento y espectro) | ASCE 7-16 | Implementadas: combinaciones de resistencia de ASCE/SEI 7-16 §2.3.1 y §2.3.6 (los mismos factores que ACI 318-19 §5.3.1), citadas como ASCE 7-16, y CIRSOC 101-2005 con las combinaciones de CIRSOC 201-2005 §9.2.1 (experimental) |
| `hormigon` | Materiales, `φ`, bloque de tensiones, armaduras mínimas, separaciones, verificaciones | ACI 318-19 | ACI 318-19 implementada (experimental); ACI 318-25 registrada, en preparación; CIRSOC 201-2005 calculada por el motor para secciones sueltas (`nervi.design.cirsoc201`), con el diseño del proyecto en preparación |
| `acero` | Perfiles, pandeo, uniones (Fase 9) | AISC 360-22 | Verificación de barras I en el motor (`nervi.design.aisc360`, experimental); falta el diseño de los elementos del proyecto, así que sigue *en preparación* en la interfaz |

## Dónde vive cada parte

- **Registro** (`python/nervi/normas.py`): `Norma` (identificador, familia, cita para la memoria, módulo que la implementa, prefijo de artículos, alias), `registrar`, `obtener`, `disponibles`, `activas(diseno)` y `POR_DEFECTO`. Nada fuera del registro nombra una norma a mano.
- **Combinaciones** (`nervi.design.combinaciones`): `generar(norma=...)` busca la norma de cargas en el registro y llama a `combinaciones(grupos, opciones)` de su módulo en `nervi/design/normas/`. `"ASCE 7-16"` (`asce7_16.py`) cita ASCE 7-16 §2.3.1 y §2.3.6; el nombre de siempre, `"aci318-19"` (`aci318_19.py`), sigue valiendo y da los mismos factores citando ACI 318-19 §5.3.1. Los dos comparten el generador (`aci318_19.combinaciones_con`) y solo cambia la tabla de artículos. El empuje de suelo `H` (tipo nuevo del issue #150) entra en cada combinación de resistencia con 1,6 (cuando suma) y con 0,9 (cuando se opone, si es permanente; `generar(..., empuje_permanente=False)` lo deja afuera en ese caso), según ASCE 7-16 §2.3.1 y ACI 318-19 §5.3.8, y con 1,0 en las de servicio.
- **Edificio** (`Proyecto.combinaciones_edificio()`): el modelo físico calcula sus combinaciones de resistencia con la norma de cargas del proyecto (`idealizacion.combinaciones(norma, casos)`, con los casos que tiene el edificio: `D` y `L` siempre y `Lr`, `S`, `H`, `Wx` y `Wy` si los usa, issue #150). Con ASCE 7-16 son `2.3.1(1): 1.4·D` y `2.3.1(2): 1.2·D + 1.6·L`; así se llaman en el desplegable de combinaciones y en las tablas de *Cargas* y *Cálculo*. Si el proyecto guarda combinaciones propias (`edificio.json`, [`formato-nrv.md`](formato-nrv.md) §4g), esas reemplazan a las de la norma. La masa del análisis modal del edificio también sale del módulo de la norma de cargas: `FACTORES_MASA` (con ASCE 7-16 §12.7.2, `{"D": 1.0}`; la parte de la sobrecarga la agrega quien proyecta); una norma de cargas nueva puede declarar la suya, y si no, vale `D` completo.
- **Diseño de elementos** (`nervi.design.proyecto`): `DISENADORES_POR_NORMA[id]` tiene los diseñadores de cada tipo de elemento de cada norma de hormigón; `disenar` usa los de la norma activa (`norma_hormigon(diseno)`). Una norma sin diseñadores da un error claro.
- **Motor** (`crates/nervi-core/src/diseno/norma.rs`): el trait `NormaHormigon` reúne lo que cambia de una norma a otra (`Es`, `εcu`, `α1`, `β1`, `φ` a flexión y a flexocompresión, armadura mínima de vigas y separaciones, y desde la entrada 2026-12-10-02 el cortante de vigas: `φ`, `√f'c` de cortante, `Vc` con y sin estribos, tope de la sección, armadura mínima y separación máxima de estribos). `MaterialViga<N>`, `MaterialColumna<N>` y `MaterialCortante<N>` llevan la norma y las funciones de `viga.rs`, `cortante.rs` y `columna.rs` son genéricas sobre ella (despacho estático: se compilan una vez por norma, sin costo de tiempo y con la misma aritmética). `Aci318_19` es el valor por defecto del tipo y `Cirsoc201_2005` la segunda implementación. `nervi._core.NORMAS_HORMIGON` lista las que sabe calcular el motor; las funciones de sección de `nervi-py` eligen el tipo con el argumento `norma` (macro `con_norma!`, contrato del diseño 3).
- **Memoria**: la hoja de normativa toma la cita de la norma activa (`Norma.titulo`) y el capítulo de diseño su identificador.
- **Interfaz** ([`diseno-interfaz.md`](diseno-interfaz.md) §Normas): Configuración del proyecto › Normas tiene un desplegable por familia y la barra de *Dimensionamiento*, el ícono `norma` y el desplegable de la norma de hormigón. Las normas registradas sin implementar aparecen deshabilitadas (*en preparación*). El encabezado de artículos de la tabla de verificaciones y el título *Diseño* de Propiedades leen la norma activa.

## Normativa argentina (CIRSOC)

Idea 7 de la bitácora, entrada 2026-12-28-01. Experimental, sin revisión de un ingeniero estructural.

- **Cargas, `CIRSOC 101-2005`** (`nervi/design/normas/cirsoc101_2005.py`): CIRSOC 101-2005 define las cargas nominales y remite las combinaciones al reglamento de cada material (§1.1.3); se usan las de hormigón, CIRSOC 201-2005 §9.2.1, ecuaciones (9-1) a (9-7), que se llaman así en las listas (`(9-2): 1.2·D + 1.6·L`). Diferencias con ASCE 7-16: el viento `W` es el **de servicio** de CIRSOC 102-2005 (factores 1,6 y 0,8, no 1,0 y 0,5), así que al cambiar de norma hay que cargar el viento que corresponde; `H` entra con 1,6 solo en (9-2), (9-6) y (9-7) y, si se opone, se omite (no hay 0,9); `f1` = 0,5 con `reducir_sobrecarga` y `f2` = 0,7 con `nieve_sin_evacuar` (opción nueva de `generar`, que las demás normas ignoran). Servicio: CIRSOC 201-2005 §9.5. `CITAS_CASOS` cita CIRSOC 101 §3.1, §4.1 y §4.9, CIRSOC 104 (nieve) y 102 (viento).
- **Hormigón, `CIRSOC 201-2005`** (`Cirsoc201_2005` en `norma.rs`): sigue el método de ACI 318-05. Cambia respecto de ACI 318-19 en `β1` (desde 30 MPa, §10.2.7.3), en `φ` (transición entre `fy/Es` y 0,005, §10.3.3 y §10.3.4; 0,70 con zunchos, §9.3.2.2), en el cortante (`Vc = √f'c bw d / 6` sin efecto de tamaño, §11.3.1.1; `Vs ≤ (2/3) √f'c bw d`, §11.5.7.9; `Av,min` con 1/16 y 1/3, §11.5.6.3; estribos a `d/2 ≤ 400 mm` o `d/4 ≤ 200 mm`, §11.5.5). Python: `nervi.design.cirsoc201` (flexión simple, resistencia a flexión, cortante y estribos de vigas); las funciones de columnas del motor reciben `norma="CIRSOC 201-2005"`. Verificado con los ejemplos 2.I.1 (flexión) y 3.I (cortante) de los *Ejemplos de aplicación* de INTI-CIRSOC (2005).
- En el registro, `CIRSOC 201-2005` figura sin módulo (*en preparación* en la interfaz) hasta que tenga sus diseñadores en `DISENADORES_POR_NORMA`, con las citas de sus artículos, y el diseño por lotes del edificio.

## Cómo sumar una norma

1. **Hormigón:** un tipo nuevo en `norma.rs` que implemente `NormaHormigon`, con cada artículo citado en un comentario y su prueba de valores de referencia; su `ID` en `NORMAS_HORMIGON` de `nervi-py` y el argumento `norma` en las funciones de `nervi-py/src/diseno.rs` que lo necesiten (sube `VERSION_CONTRATO_DISENO`). Si el método es muy distinto (por ejemplo el diagrama parábola-rectángulo), los núcleos numéricos se reutilizan y lo distinto va en el trait o en un módulo propio.
2. Su paquete de Python (como `nervi.design.aci318`) y sus diseñadores en `DISENADORES_POR_NORMA`.
3. **Cargas:** un módulo en `nervi/design/normas/` con `combinaciones(grupos, opciones)` y `CITAS_CASOS`, el artículo donde la norma define cada tipo de carga (`D`, `L`, `Lr`, `S`, `W`, `H` y `combinaciones`), que la etapa Cargas muestra al lado de cada campo (`normas.cita_caso`; sin él, los campos van sin cita). Como se carga por nombre (`importlib`), los instaladores lo incluyen porque la receta de PyInstaller (`packaging/pyinstaller/nervi.spec`) suma entero ese paquete (`PAQUETES_POR_NOMBRE`). Una norma cuyo módulo quede en otro paquete que nadie importe con `import` va en esa lista; `tests/test_empaquetado.py` lo controla.
4. `registrar(Norma(...))` en `nervi/normas.py` con su cita completa.
5. Ejemplos resueltos publicados reproducidos con < 0,5 % y revisión de un ingeniero estructural antes de quitarle el aviso de experimental (`AGENTS.md` §4).

No se transcriben textos, tablas ni figuras de las normas: se implementa el método y se cita el artículo.

## Pendientes

- Sismo en el modelo físico (los casos de techo, nieve, empuje y viento llegaron con el issue #150; las fuerzas de viento las da quien proyecta hasta que llegue el cálculo de viento, #80, y el empuje hasta el #151).
- Implementar ACI 318-25 (ya registrada, sin diseño; C7 de la hoja de ruta).
- CIRSOC 201-2005: diseñadores del proyecto (vigas, columnas con `Pn,max` y esbeltez, servicio), doble armadura, el diseño por lotes del edificio (`vigas_continuas`, `columnas_tramos`, armado) con el argumento `norma`, y la revisión de un ingeniero estructural. CIRSOC 301 (acero), 102 (viento), 104 (nieve) e INPRES-CIRSOC 103 (sismo) siguen sin estudiar. ABNT NBR (Idea 7) también.
- Materiales del modelo por norma: hoy `Ec = 4700 √f'c` (ACI 318-19 §19.2.2.1) está fijo en `nervi.idealizacion`.
