# Capa de normas

Nervi se rige hoy por ACI 318 (hormigón), AISC 360 (acero) y ASCE 7 (cargas, sismo y viento), decididas el 01/12/2026 (#20). La capa de normas deja el modelo, el motor y la interfaz preparados para sumar otras (otra edición de ACI 318, CIRSOC 201, NBR 6118, EN 1992-1-1…) sin tocar los resultados de las que ya están.

## Familias

Cada proyecto elige una norma por **familia**. Se guardan en `diseno.json` → `normas` ([`formato-nrv.md`](formato-nrv.md) §4b).

| Familia | Qué decide | Por defecto | Estado |
|---|---|---|---|
| `cargas` | Tipos de carga y combinaciones (más adelante viento y espectro) | ASCE 7-16 | Implementada: combinaciones de resistencia de ASCE/SEI 7-16 §2.3.1 y §2.3.6 (los mismos factores que ACI 318-19 §5.3.1), citadas como ASCE 7-16 |
| `hormigon` | Materiales, `φ`, bloque de tensiones, armaduras mínimas, separaciones, verificaciones | ACI 318-19 | ACI 318-19 implementada (experimental); ACI 318-25 registrada, en preparación |
| `acero` | Perfiles, pandeo, uniones (Fase 9) | AISC 360-22 | Registrada, sin implementar |

## Dónde vive cada parte

- **Registro** (`python/nervi/normas.py`): `Norma` (identificador, familia, cita para la memoria, módulo que la implementa, prefijo de artículos, alias), `registrar`, `obtener`, `disponibles`, `activas(diseno)` y `POR_DEFECTO`. Nada fuera del registro nombra una norma a mano.
- **Combinaciones** (`nervi.design.combinaciones`): `generar(norma=...)` busca la norma de cargas en el registro y llama a `combinaciones(grupos, opciones)` de su módulo en `nervi/design/normas/`. `"ASCE 7-16"` (`asce7_16.py`) cita ASCE 7-16 §2.3.1 y §2.3.6; el nombre de siempre, `"aci318-19"` (`aci318_19.py`), sigue valiendo y da los mismos factores citando ACI 318-19 §5.3.1. Los dos comparten el generador (`aci318_19.combinaciones_con`) y solo cambia la tabla de artículos. El empuje de suelo `H` (tipo nuevo del issue #150) entra en cada combinación de resistencia con 1,6 (cuando suma) y con 0,9 (cuando se opone, si es permanente; `generar(..., empuje_permanente=False)` lo deja afuera en ese caso), según ASCE 7-16 §2.3.1 y ACI 318-19 §5.3.8, y con 1,0 en las de servicio.
- **Edificio** (`Proyecto.combinaciones_edificio()`): el modelo físico calcula sus combinaciones de resistencia con la norma de cargas del proyecto (`idealizacion.combinaciones(norma, casos)`, con los casos que tiene el edificio: `D` y `L` siempre y `Lr`, `S`, `H`, `Wx` y `Wy` si los usa, issue #150). Con ASCE 7-16 son `2.3.1(1): 1.4·D` y `2.3.1(2): 1.2·D + 1.6·L`; así se llaman en el desplegable de combinaciones y en las tablas de *Cargas* y *Cálculo*. Si el proyecto guarda combinaciones propias (`edificio.json`, [`formato-nrv.md`](formato-nrv.md) §4g), esas reemplazan a las de la norma. La masa del análisis modal del edificio también sale del módulo de la norma de cargas: `FACTORES_MASA` (con ASCE 7-16 §12.7.2, `{"D": 1.0}`; la parte de la sobrecarga la agrega quien proyecta); una norma de cargas nueva puede declarar la suya, y si no, vale `D` completo.
- **Diseño de elementos** (`nervi.design.proyecto`): `DISENADORES_POR_NORMA[id]` tiene los diseñadores de cada tipo de elemento de cada norma de hormigón; `disenar` usa los de la norma activa (`norma_hormigon(diseno)`). Una norma sin diseñadores da un error claro.
- **Motor** (`crates/nervi-core/src/diseno/norma.rs`): el trait `NormaHormigon` reúne lo que cambia de una norma a otra (`Es`, `εcu`, `α1`, `β1`, `φ` a flexión y a flexocompresión, armadura mínima de vigas y separaciones, y desde la entrada 2026-12-10-02 el cortante de vigas: `φ`, `√f'c` de cortante, `Vc` con y sin estribos, tope de la sección, armadura mínima y separación máxima de estribos). `MaterialViga<N>`, `MaterialColumna<N>` y `MaterialCortante<N>` llevan la norma y las funciones de `viga.rs`, `cortante.rs` y `columna.rs` son genéricas sobre ella (despacho estático: se compilan una vez por norma, sin costo de tiempo y con la misma aritmética). `Aci318_19` es la única implementación y es el valor por defecto del tipo. `nervi._core.NORMAS_HORMIGON` lista las que sabe calcular el motor.
- **Memoria**: la hoja de normativa toma la cita de la norma activa (`Norma.titulo`) y el capítulo de diseño su identificador.
- **Interfaz** ([`diseno-interfaz.md`](diseno-interfaz.md) §Normas): Configuración del proyecto › Normas tiene un desplegable por familia y la barra de *Dimensionamiento*, el ícono `norma` y el desplegable de la norma de hormigón. Las normas registradas sin implementar aparecen deshabilitadas (*en preparación*). El encabezado de artículos de la tabla de verificaciones y el título *Diseño* de Propiedades leen la norma activa.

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
- Materiales del modelo por norma: hoy `Ec = 4700 √f'c` (ACI 318-19 §19.2.2.1) está fijo en `nervi.idealizacion`.
